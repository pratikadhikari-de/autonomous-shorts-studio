"""Native OmniRoute configuration for the reviewed Groq Free-plan route.

No inference, no catalog override and no policy relaxation. The account tier is
owner-confirmed because the public API does not expose an authoritative plan field.
"""
import hmac
import hashlib
import json
import re

from omniroute_client import NO_APPROVED_MODELS
from provider_metadata import GROQ_CANDIDATES, discover, groq_quota_sample
from provider_env import read_env


def signature(key, connection_id):
    return hmac.new(key.encode(), ("studio-groq:" + connection_id).encode(), hashlib.sha256).hexdigest()


def strict_settings(settings):
    return (settings.get("freeAccessPolicy") == "strict"
            and settings.get("hidePaidModels") is True
            and settings.get("excludeTosAvoid") is True
            and settings.get("cloudEnabled") is False
            and type(settings.get("settingsRevision")) is int
            and isinstance(settings.get("modelVisibilityAllowlist"), list))


def is_studio_connection(row, connection_id):
    return (row.get("id") == connection_id
            and row.get("name") == "studio-groq-free"
            and row.get("authType") == "apikey"
            and row.get("isActive") is True
            and not row.get("providerSpecificData"))


def configure_groq(apply=False):
    import provider_operator as op
    values = read_env()
    key = op.read_key("groq")
    if not key or key != values.get("GROQ_API_KEY"):
        return {"status": "BLOCKED_SYNC_GROQ_KEY"}, 1
    report = discover("groq", key)
    models = sorted("groq/" + row["id"] for row in report["models"]
                    if row["id"] in GROQ_CANDIDATES)
    result = {"provider": "groq", "authentication": report["authentication"],
              "candidate_models": models, "plan_confirmation": values.get("STUDIO_GROQ_FREE_PLAN_CONFIRMED") == "1",
              "inference": "NOT_TESTED", "production_eligible": False}
    if report["authentication"] != "VALID" or not models:
        return {**result, "status": "BLOCKED_AUTH_OR_DISCOVERY"}, 1
    if not result["plan_confirmation"]:
        return {**result, "status": "BLOCKED_CONFIRM_FREE_ORGANIZATION"}, 1
    sample = groq_quota_sample(key)
    result["live_quota_sample"] = sample
    if not all(sample.get(window, {}).get("remaining", 0) > 0
               for window in ("requests_per_day", "tokens_per_minute")):
        return {**result, "status": "BLOCKED_NO_POSITIVE_LIVE_QUOTA"}, 1
    status, settings = op.local("/api/settings")
    if status != 200 or not strict_settings(settings):
        return {**result, "status": "BLOCKED_STRICT_OR_CLOUD_POLICY"}, 1
    current = settings["modelVisibilityAllowlist"]
    # Preserve other operators' settings. This dedicated workflow starts from
    # the existing closed placeholder or its own exact allowlist.
    record_path = op.CREDENTIALS / "groq-gateway.json"
    existing = [row for row in op.safe_connections() if row["provider"] == "groq"]
    connection_id = None
    if existing:
        if len(existing) != 1 or not record_path.is_file():
            return {**result, "status": "BLOCKED_EXISTING_GROQ_REVIEW_REQUIRED"}, 1
        record = json.loads(record_path.read_text(encoding="utf-8"))
        row = existing[0]
        connection_id = row.get("id")
        if (not isinstance(connection_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", connection_id)
                or record.get("id") != connection_id
                or not hmac.compare_digest(str(record.get("signature")), signature(key, connection_id))
                or not is_studio_connection(row, connection_id)
                or (row.get("proxyEnabled") is not False and current != [NO_APPROVED_MODELS])):
            return {**result, "status": "BLOCKED_EXISTING_GROQ_REVIEW_REQUIRED"}, 1
    if current != [NO_APPROVED_MODELS] and not (connection_id and current and set(current) <= set(models)):
        return {**result, "status": "BLOCKED_EXISTING_ALLOWLIST_REVIEW_REQUIRED"}, 1
    if not apply:
        return {**result, "status": "PLAN_READY", "note": "No writes or inference. Confirm exact Free organization, then --apply."}, 0
    if connection_id is None:
        # Import endpoint with validateKeys=false avoids its paid-capable
        # validation completion. Strict placeholder remains closed during import.
        status, created = op.local("/api/providers/import", payload={
            "entries": [{"provider": "groq", "name": "studio-groq-free", "apiKey": key}],
            "validateKeys": False,
        })
        rows = created.get("created")
        if (status != 200 or created.get("success") != 1 or created.get("failed") != 0
                or not isinstance(rows, list) or len(rows) != 1):
            return {**result, "status": "IMPORT_FAILED_INSPECT_LOCALLY"}, 1
        connection_id = rows[0].get("id")
        if not isinstance(connection_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", connection_id):
            return {**result, "status": "IMPORT_ID_MISSING"}, 1
        existing = [row for row in op.safe_connections() if row["provider"] == "groq"]
        if len(existing) != 1 or not is_studio_connection(existing[0], connection_id):
            return {**result, "status": "IMPORT_READBACK_FAILED_ALLOWLIST_UNCHANGED"}, 1
        op.save(record_path, json.dumps({"id": connection_id, "signature": signature(key, connection_id)}))
    if existing[0].get("proxyEnabled") is not False:
        # The pinned import API ignores proxyEnabled and creates rows with it enabled.
        # The connection PATCH only persists the setting. The allowlist is still closed.
        status, _ = op.local("/api/providers/" + connection_id,
                             payload={"proxyEnabled": False}, method="PATCH")
        if status != 200:
            return {**result, "status": "PROXY_DISABLE_FAILED_ALLOWLIST_UNCHANGED"}, 1
        actual = [row for row in op.safe_connections() if row["provider"] == "groq"]
        if (len(actual) != 1 or not is_studio_connection(actual[0], connection_id)
                or actual[0].get("proxyEnabled") is not False):
            return {**result, "status": "PROXY_READBACK_FAILED_ALLOWLIST_UNCHANGED"}, 1
    status, fresh = op.local("/api/settings")
    if status != 200 or not strict_settings(fresh) or fresh["modelVisibilityAllowlist"] != current:
        return {**result, "status": "BLOCKED_SETTINGS_CHANGED"}, 1
    if current != models:
        status, _ = op.local("/api/settings", payload={"modelVisibilityAllowlist": models,
                              "expectedRevision": fresh["settingsRevision"]}, method="PATCH")
        if status != 200:
            return {**result, "status": "ALLOWLIST_UPDATE_FAILED"}, 1
    status, after = op.local("/api/settings")
    if status != 200 or not strict_settings(after) or set(after["modelVisibilityAllowlist"]) != set(models):
        return {**result, "status": "ALLOWLIST_READBACK_FAILED"}, 1
    # Strict routing owns live quota refresh, exclusions and candidate selection.
    # This is configuration, not a successful live inference receipt.
    return {**result, "status": "CONFIGURED_PENDING_STRICT_QUOTA_AND_LIVE_TEST",
            "routing": op.routing()}, 0
