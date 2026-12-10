"""Headless operator entry point. Run only in the api-providers container."""
import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import getpass
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import warnings
from urllib.parse import quote

from omniroute_client import NO_APPROVED_MODELS, ROUTES
from provider_metadata import ENDPOINTS, bearer, discover, http, model_id, test_free
from provider_env import PROVIDER_FIELDS, read_env

GATEWAY = "http://127.0.0.1:20128"
CREDENTIALS = Path("/credentials")
INVENTORY = Path("/inventory")


def local(path, *, inference=False, payload=None, method=None):
    key_name = "STUDIO_OMNIROUTE_API_KEY" if inference else "STUDIO_OMNIROUTE_POLICY_KEY"
    key = os.environ.get(key_name)
    if not key:
        raise ValueError(f"{key_name} is missing")
    return http(GATEWAY + path, bearer(key), payload, method=method)


def read_key(provider):
    path = CREDENTIALS / provider
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, encoding="utf-8") as handle:
        mode = os.fstat(handle.fileno()).st_mode
        if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != 0o600:
            raise ValueError("Credential file must be a regular file with mode 0600")
        return validate_key(handle.read(4097).strip())


def validate_key(key):
    if not re.fullmatch(r"[!-~]{1,4096}", key):
        raise ValueError("Expected one non-empty, whitespace-free API key")
    return key


def save(path, content):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def safe_connections():
    status, data = local("/api/providers")
    rows = data.get("connections")
    if status != 200 or not isinstance(rows, list):
        raise ValueError(f"OmniRoute connection inventory unavailable (HTTP {status})")
    return [row for row in rows if isinstance(row, dict) and row.get("provider") in ENDPOINTS]


def saved_models(row):
    connection = row.get("id")
    if not isinstance(connection, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", connection):
        return {"source": "INVALID_CONNECTION_ID"}
    details = row.get("providerSpecificData") or {}
    # Do not let a local discovery command send a saved key via a configured custom endpoint.
    forbidden = {"baseUrl", "modelsUrl", "modelListUrl", "headers", "customHeaders",
                 "headerOverrides", "proxyUrl", "customHeaderOverrideNames"}
    if row.get("proxyEnabled") is True:
        return {"source": "PROXY_ENABLED_REFRESH_SKIPPED", "active": row.get("isActive") is True}
    if not isinstance(details, dict) or any(details.get(field) for field in forbidden):
        return {"source": "CUSTOM_CONNECTION_SKIPPED", "active": row.get("isActive") is True}
    if row["provider"] != "nvidia":
        return {"source": "PROVIDER_REFRESH_NOT_REVIEWED", "active": row.get("isActive") is True}
    status, data = local("/api/providers/" + quote(connection, safe="") + "/models?refresh=true")
    models = data.get("models")
    source = data.get("source")
    return {"http": status, "active": row.get("isActive") is True,
            "source": source if source in ("api", "cache", "local_catalog") else "UNKNOWN",
            "models": sorted({x["id"] for x in models if isinstance(x, dict) and model_id(x.get("id"))})
                      if isinstance(models, list) else [],
            "authentication": "UNKNOWN",
            "authentication_note": "Gateway model discovery can use a public listing or a fallback"}


def routing():
    status, settings = local("/api/settings")
    allowlist = settings.get("modelVisibilityAllowlist")
    strict = (status == 200 and settings.get("freeAccessPolicy") == "strict"
              and settings.get("hidePaidModels") is True and settings.get("excludeTosAvoid") is True
              and isinstance(allowlist, list) and bool(allowlist))
    approved = [x for x in allowlist if model_id(x) and x != NO_APPROVED_MODELS] if strict else []
    report = {"strict": strict, "approved_patterns": approved,
              "policy_status": "READY_FOR_CHECKS" if approved else "BLOCKED_NO_APPROVED_MODELS",
              "roles": {}}
    for role, route in ROUTES.items():
        channel = route.split("/", 1)[1]
        status, data = local("/v1/auto-combo/" + quote(channel, safe=":") + "/candidates", inference=True)
        rows = data.get("candidates")
        candidates = []
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or not model_id(row.get("modelStr")):
                continue
            reason = row.get("freeAccessExclusion")
            candidates.append({"model": row["modelStr"], "reachable": row.get("reachable") is True,
                               "key_excluded": row.get("excluded") is True,
                               "free_exclusion": reason if isinstance(reason, str) and
                               re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", reason) else None})
        report["roles"][role] = {"route": route, "http": status, "candidates": candidates}
    return report


def free_inventory():
    fresh_since = datetime.now(timezone.utc) - timedelta(days=1)
    evaluated, verified = [], []
    for path in sorted(INVENTORY.glob("*.json")):
        item = json.loads(path.read_text(encoding="utf-8"))
        fresh = datetime.fromisoformat(item["checked_at"]) > fresh_since
        models = [row for row in item["models"] if fresh and row["classification"] in
                  ("FREE_BUT_GATEWAY_UNSUPPORTED", "FREE_TRIAL_ONLY", "FREE_PLAN_CANDIDATE")]
        inference = item.get("inference", item.get("last_inference", {"status": "NOT_TESTED"}))
        checked = inference.get("checked_at")
        if (inference["status"] == "PASS" and inference.get("reported_zero_cost") is True
                and checked and datetime.fromisoformat(checked) > fresh_since
                and any(row["id"] == inference.get("model") for row in models)
                and item["authentication"] == "VALID"):
            verified.append({"provider": item["provider"], "model": inference["model"],
                             "scope": "internal_evaluation"})
        evaluated.append({
            "provider": item["provider"], "checked_at": item["checked_at"], "stale": not fresh,
            "models": models, "inference": inference,
        })
    return {"verified_free": verified, "production_eligible": [], "evaluated_variants": evaluated}


def sync_env(replace=False):
    values = read_env()
    # Check all inputs and conflicts before writing any file.
    pending, results = [], []
    for provider, name in PROVIDER_FIELDS.items():
        key = values.get(name, "")
        if not key:
            results.append({"provider": provider, "status": "BLANK_SKIPPED"})
            continue
        key = validate_key(key)
        current = read_key(provider)
        if current == key:
            results.append({"provider": provider, "status": "UNCHANGED"})
        elif current and not replace:
            results.append({"provider": provider, "status": "CONFLICT_USE_REPLACE"})
        else:
            pending.append((provider, key))
    if any(row["status"] == "CONFLICT_USE_REPLACE" for row in results):
        return {"status": "CONFLICT_NO_CHANGES", "providers": results}, 1
    for provider, key in pending:
        save(CREDENTIALS / provider, key + "\n")
        # Previous evidence is no longer applicable to a changed credential.
        save(INVENTORY / (provider + ".json"), json.dumps({
            "provider": provider, "checked_at": datetime.now(timezone.utc).isoformat(),
            "authentication": "NOT_TESTED", "models": [], "production_eligible": False,
        }) + "\n")
        results.append({"provider": provider, "status": "STAGED"})
    return {"status": "SYNCED", "providers": results,
            "next": "Run check, free and routing. No inference or gateway registration performed."}, 0


def command(args):
    if args.command == "sync-env":
        return sync_env(args.replace)
    if args.command == "configure-groq":
        from gateway_configure import configure_groq
        return configure_groq(args.apply)
    if args.command == "routing":
        return routing(), 0
    if args.command == "free":
        return free_inventory(), 0
    if args.command == "quota":
        path = INVENTORY / (args.provider + ".json")
        if not path.is_file():
            return {"provider": args.provider, "status": "RUN_CHECK_FIRST"}, 1
        item = json.loads(path.read_text(encoding="utf-8"))
        fields = ("provider", "checked_at", "authentication", "account_quota",
                  "quota_note", "published_free_variant_limits", "published_free_plan_limits")
        return {field: item[field] for field in fields if field in item}, 0
    rows = safe_connections()
    providers = [args.provider] if args.provider else sorted({row["provider"] for row in rows} |
                {provider for provider in ENDPOINTS if (CREDENTIALS / provider).is_file()})
    reports = []
    for provider in providers:
        stored = [row for row in rows if row["provider"] == provider]
        key = read_key(provider)
        if args.command == "add":
            if key and not args.replace:
                raise ValueError("A local credential exists. Use --replace to replace that file explicitly")
            if args.stdin:
                key = validate_key(sys.stdin.read(4097).strip())
            elif sys.stdin.isatty() and sys.stderr.isatty():
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    key = validate_key(getpass.getpass("Provider API key: ").strip())
            else:
                raise ValueError("Use a terminal or --stdin with a private input stream")
        report = discover(provider, key)
        report.update({"checked_at": datetime.now(timezone.utc).isoformat(),
                       "gateway_connections": [saved_models(row) for row in stored],
                       "production_eligible": False})
        if args.command == "add":
            if report["authentication"] not in ("AUTH_FAILED", "FORBIDDEN"):
                save(CREDENTIALS / provider, key + "\n")
                report["credential_staged"] = True
            else:
                report["credential_staged"] = False
            report["registration"] = ("EXISTING_CONNECTION_REUSED_FOR_DISCOVERY" if stored
                                      else "BLOCKED_NO_VERIFIED_STRICT_ROUTE")
        if args.command == "test":
            report["inference"] = test_free(provider, key, args.model, report)
            report["inference"]["checked_at"] = report["checked_at"]
            if provider == "openrouter" and report["inference"]["status"] == "PASS":
                from openrouter_studio import RECEIPT, STUDIO_MODELS, sign_receipt
                if args.model in STUDIO_MODELS:
                    save(RECEIPT, json.dumps({"inference": report["inference"],
                                             "signature": sign_receipt(key, report["inference"])}))
        else:
            previous = INVENTORY / (provider + ".json")
            if previous.is_file() and args.command != "add":
                prior = json.loads(previous.read_text(encoding="utf-8"))
                if "inference" in prior:
                    report["last_inference"] = prior["inference"]
                elif "last_inference" in prior:
                    report["last_inference"] = prior["last_inference"]
        save(INVENTORY / (provider + ".json"), json.dumps(report, indent=2) + "\n")
        reports.append(report)
    failed = any((args.command == "add" and not row["credential_staged"])
                 or (args.command == "test" and row["inference"]["status"] != "PASS") for row in reports)
    return reports, int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="Stage a provider credential and check official metadata")
    add.add_argument("provider", choices=ENDPOINTS)
    add.add_argument("--stdin", action="store_true", help="Read one secret from a private stream")
    add.add_argument("--replace", action="store_true", help="Replace the staged credential")
    for name in ("check", "discover"):
        inspect = sub.add_parser(name, help="Refresh metadata and saved gateway discovery")
        inspect.add_argument("provider", choices=ENDPOINTS, nargs="?")
    test = sub.add_parser("test", help="Run a single verified zero-price internal evaluation")
    test.add_argument("provider", choices=ENDPOINTS)
    test.add_argument("model")
    quota = sub.add_parser("quota", help="Display the last measured allowance and reset evidence")
    quota.add_argument("provider", choices=ENDPOINTS)
    sync = sub.add_parser("sync-env", help="Stage nonblank provider keys from the protected .env")
    sync.add_argument("--replace", action="store_true", help="Explicitly replace differing staged keys")
    config = sub.add_parser("configure-groq", help="Plan or apply native strict routing for a confirmed Groq Free organization")
    config.add_argument("--apply", action="store_true", help="Import the verified connection and apply an exact allowlist")
    for name in ("free", "routing"):
        sub.add_parser(name)
    args = parser.parse_args()
    try:
        with (INVENTORY / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            report, code = command(args)
        print(json.dumps(report, indent=2))
        return code
    except ValueError as error:
        # Only deliberately constructed operator errors may include a message.
        if type(error) is ValueError and not isinstance(error, UnicodeError):
            print(str(error), file=sys.stderr)
        else:
            print("Invalid provider or inventory data", file=sys.stderr)
        return 2
    except (OSError, EOFError, getpass.GetPassWarning):
        print("Provider operation failed to access local input or storage", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
