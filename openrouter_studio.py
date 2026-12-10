"""Opt-in OpenRouter backend for exact, independently tested free variants."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path

from omniroute_client import GatewayUnavailable
from provider_metadata import (OPENROUTER, auth_state, bearer, completion_id, free_variant,
                               http, model_rows, openrouter_completion, zero_usage)

RECEIPT = Path("/credentials/openrouter-receipt.json")
# Meta designates this as a Standard Model. NVIDIA free prototypes have separate trial terms.
STUDIO_MODELS = {"meta/muse-ember-1.1:free"}


def sign_receipt(key, inference):
    body = json.dumps(inference, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(key.encode(), body, hashlib.sha256).hexdigest()


def verified_model(key, record, now=None):
    now = now or datetime.now(timezone.utc)
    try:
        inference = record["inference"]
        date = datetime.fromisoformat(inference["checked_at"])
        if (not hmac.compare_digest(record["signature"], sign_receipt(key, inference))
                or not now - timedelta(days=1) < date <= now
                or inference["status"] != "PASS" or inference["output_verified"] is not True
                or inference["reported_zero_cost"] is not True):
            raise ValueError
        return inference["model"]
    except (KeyError, ValueError, TypeError):
        raise GatewayUnavailable("Stage an OpenRouter key and run a fresh successful free test") from None


def authorize():
    from provider_operator import read_key
    try:
        key = read_key("openrouter")
        if not key:
            raise OSError
        receipt = json.loads(RECEIPT.read_text())
    except (OSError, ValueError):
        raise GatewayUnavailable("OpenRouter key or verified test receipt is missing") from None
    model = verified_model(key, receipt)
    if model not in STUDIO_MODELS:
        raise GatewayUnavailable("The tested model has not been approved for studio use")
    status, data = http(OPENROUTER + "/key", bearer(key))
    if auth_state("openrouter", status, None, data) != "VALID":
        raise GatewayUnavailable(f"OpenRouter key health check failed (HTTP {status})")
    return key, model


def check_live_model(model, images=False):
    status, data = http(OPENROUTER + "/models")
    row = model_rows(data).get(model, {})
    if status != 200 or not free_variant(model, row):
        raise GatewayUnavailable("Verified OpenRouter model is no longer listed at zero price")
    architecture = row.get("architecture") or {}
    inputs = architecture.get("input_modalities", [])
    if not isinstance(inputs, list) or "text" not in inputs or (images and "image" not in inputs):
        raise GatewayUnavailable("OpenRouter model does not advertise the required input modality")


def policy():
    _, model = authorize()
    check_live_model(model, images=True)
    return ["openrouter/" + model]


def dispatch(payload, *, images, timeout):
    log = os.environ.get("STUDIO_OPENROUTER_AUDIT")
    audit = Path(log).resolve() if log else None
    if audit and not audit.is_relative_to(Path("/studio/output")):
        raise GatewayUnavailable("The OpenRouter usage log must be in studio output")
    key, model = authorize()
    check_live_model(model, images=images)
    status, response = openrouter_completion(key, model, payload, timeout=min(timeout, 180))
    usage = zero_usage(response)
    request_id = completion_id(response)
    if audit:
        with audit.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"route": payload["model"], "model": model,
                                     "http": status, "request_id": request_id, "usage": usage}) + "\n")
    if status != 200:
        raise GatewayUnavailable(f"OpenRouter returned HTTP {status}; saved work can be resumed")
    if response.get("model") != model or usage is None or request_id is None:
        raise GatewayUnavailable("OpenRouter response lacked exact model identity or zero-cost token evidence")
    return response, usage
