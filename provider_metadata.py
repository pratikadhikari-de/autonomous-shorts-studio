"""Non-billable provider discovery and an exact-model OpenRouter evaluation."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import re
import urllib.error
import urllib.request

from omniroute_client import MAX_BODY, NoRedirect

NVIDIA = "https://integrate.api.nvidia.com/v1"
OPENROUTER = "https://openrouter.ai/api/v1"
CLOUDFLARE = "https://api.cloudflare.com/client/v4"
ENDPOINTS = {
    "nvidia": (NVIDIA + "/models", NVIDIA + "/models"),
    "groq": ("https://api.groq.com/openai/v1/models",) * 2,
    "openrouter": (OPENROUTER + "/models", OPENROUTER + "/key"),
    "zai": ("https://api.z.ai/api/paas/v4/models",) * 2,
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/models",) * 2,
    "vercel": ("https://ai-gateway.vercel.sh/v1/models", "https://ai-gateway.vercel.sh/v1/credits"),
    "cloudflare-ai": (CLOUDFLARE + "/user/tokens/verify",) * 2,
}
NVIDIA_TRIALS = {
    "z-ai/glm-5.3-flash": "No NVIDIA free-catalog entry in OmniRoute 3.8.55",
    "nvidia/nemotron-3.5-super-vl-120b-a12b": "No hard-stop metadata in OmniRoute 3.8.55",
}
# Exact live-discovery candidates, not an assertion that the account is free.
GROQ_CANDIDATES = {"openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"}
ZAI_ZERO_PRICE = {"glm-4.7-flash", "glm-4.5-flash", "glm-4.6v-flash"}
USER_AGENT = "AutonomousShortsStudio/1.0"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def http(url, headers=None, payload=None, *, timeout=16, method=None):
    """Emit only HTTP status and parsed data. Callers project approved fields."""
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "Content-Type": "application/json", "User-Agent": USER_AGENT,
                      **(headers or {})},
        data=None if payload is None else json.dumps(payload).encode(), method=method,
    )
    try:
        with OPENER.open(request, timeout=timeout) as response:
            data = response.read(MAX_BODY + 1)
            if len(data) <= MAX_BODY:
                parsed = json.loads(data)
                if isinstance(parsed, dict):
                    return response.status, parsed
            return response.status, {}
    except urllib.error.HTTPError as error:
        status = error.code
        error.close()
        return status, {}
    except (OSError, ValueError):
        return None, {}


def bearer(key):
    return {"Authorization": "Bearer " + key} if key else {}


def model_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-zA-Z0-9_@.:-][a-zA-Z0-9_@./:-]{0,255}", value))


def model_rows(data):
    rows = data.get("data") or data.get("models") or []
    if not isinstance(rows, list):
        return {}
    return {row.get("id", row.get("name")): row for row in rows
            if isinstance(row, dict) and model_id(row.get("id", row.get("name")))}


def zero(value):
    try:
        return not isinstance(value, bool) and Decimal(str(value)).is_zero()
    except (InvalidOperation, ValueError):
        return False


def free_variant(model, row):
    pricing = row.get("pricing")
    return (model.endswith(":free") and isinstance(pricing, dict)
            and {"prompt", "completion"} <= pricing.keys()
            and all(zero(value) for value in pricing.values()))


def auth_state(provider, status, anonymous_status, data):
    if status == 401:
        return "AUTH_FAILED"
    if status == 403:
        return "FORBIDDEN"
    if status == 429:
        return "RATE_LIMITED"
    if status != 200:
        return "UNKNOWN"
    if provider == "openrouter" and isinstance(data.get("data"), dict):
        return "VALID" if data["data"].get("is_management_key") is False else "UNKNOWN"
    if provider == "vercel":
        return "VALID" if len(vercel_credit_evidence(data)) == 2 else "UNKNOWN"
    if provider == "cloudflare-ai" and data.get("success") is True:
        result = data.get("result")
        if isinstance(result, dict) and result.get("status") == "active":
            return "VALID"
    if anonymous_status in (400, 401, 403) and model_rows(data):
        return "VALID"
    return "UNKNOWN"


def key_quota(data):
    key_data = data.get("data")
    if not isinstance(key_data, dict):
        return {}
    allowed = ("limit", "limit_remaining", "usage", "usage_daily")
    result = {field: key_data[field] for field in allowed
              if type(key_data.get(field)) in (int, float)}
    reset = key_data.get("limit_reset")
    if reset in ("daily", "weekly", "monthly"):
        result["key_spend_reset"] = reset
    expiry = key_data.get("expires_at")
    if isinstance(expiry, str):
        try:
            date = datetime.fromisoformat(expiry)
            if date.tzinfo:
                result["expires_at"] = date.astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
    return result


def vercel_credit_evidence(data):
    fields = ("balance", "total_used")
    return {f"{field}_usd": str(data[field]) for field in fields
            if re.fullmatch(r"[0-9]{1,14}(?:\.[0-9]{1,12})?", str(data.get(field)))}


def discover(provider, key):
    catalog, auth_url = ENDPOINTS[provider]
    transport, public_data = http(catalog)
    auth_http, auth_data = None, {}
    credential_headers = {"x-goog-api-key": key} if provider == "gemini" and key else bearer(key)
    if key and auth_url:
        auth_http, auth_data = http(auth_url, credential_headers)
    auth = auth_state(provider, auth_http, transport, auth_data) if key else "NO_LOCAL_KEY"
    rows = model_rows(auth_data if auth_url == catalog and model_rows(auth_data) else public_data)
    quota = key_quota(auth_data) if provider == "openrouter" and auth == "VALID" else {}
    if provider == "vercel" and auth == "VALID":
        quota = vercel_credit_evidence(auth_data)
    result = {"provider": provider, "transport_http": transport, "auth_http": auth_http,
              "catalog_model_count": len(rows),
              "authentication": auth, "account_quota": quota,
              "quota_note": "No verified account-specific inference allowance or reset"}
    if provider == "groq":
        result["published_free_plan_limits"] = {"rpm": 30, "rpd": 1000, "tpm": 8000, "tpd": 200000}
        result["quota_note"] = "Published model-specific Free limits; not proof of organization tier or remaining quota"
    if provider == "openrouter":
        result["published_free_variant_limits"] = {"rpm": 20, "default_rpd": 50,
                                                      "rpd_for_eligible_funded_accounts": 1000}
        result["quota_note"] = "Key spending limit is separate from remaining free requests"
    if provider == "vercel":
        result["quota_note"] = "Team credit balance does not establish a Free tier, eligible models or disabled top-ups"
    result["models"] = [classify(provider, model, row, auth)
                        for model, row in sorted(rows.items()) if not key or key not in model]
    if provider == "nvidia" and "z-ai/glm-5.3" not in rows:
        result["models"].append({"id": "z-ai/glm-5.3", "classification": "UNKNOWN",
                                 "reason": "NVIDIA prototype is deprecated and absent from discovery"})
    return result


def groq_quota_sample(key):
    """Groq's actual response-header sample, never a fabricated account balance."""
    if not key:
        return {}
    req = urllib.request.Request(ENDPOINTS["groq"][0],
                                 headers={"Accept": "application/json", "User-Agent": USER_AGENT, **bearer(key)})
    try:
        with OPENER.open(req, timeout=16) as response:
            if response.status != 200:
                return {}
            sample = {}
            for name, window in (("requests", "requests_per_day"), ("tokens", "tokens_per_minute")):
                limit = response.headers.get("x-ratelimit-limit-" + name, "")
                left = response.headers.get("x-ratelimit-remaining-" + name, "")
                reset = response.headers.get("x-ratelimit-reset-" + name, "")
                if not (re.fullmatch(r"[0-9]{1,12}", limit) and re.fullmatch(r"[0-9]{1,12}", left)
                        and 0 <= int(left) <= int(limit) and int(limit) > 0):
                    continue
                sample[window] = {"limit": int(limit), "remaining": int(left)}
                if re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?(?:ms|s|m|h|d)){1,6}", reset):
                    sample[window]["reset_in"] = reset
            return sample
    except (OSError, ValueError):
        return {}


def classify(provider, model, row, auth):
    status, reason = "UNKNOWN", "No verified free billing or account hard stop"
    if auth == "AUTH_FAILED":
        status, reason = "AUTH_FAILED", "Official metadata returned HTTP 401"
    elif provider == "nvidia" and model in NVIDIA_TRIALS:
        status, reason = "FREE_TRIAL_ONLY", NVIDIA_TRIALS[model]
    elif provider == "groq" and model in GROQ_CANDIDATES:
        status, reason = "FREE_PLAN_CANDIDATE", "Published Groq Free-plan model; account plan and fresh strict quota must be verified"
    elif provider == "zai" and model.lower() in ZAI_ZERO_PRICE:
        status, reason = "FREE_PLAN_CANDIDATE", "Published zero token price; authenticated quota and routing support unverified"
    elif provider == "gemini" and model in ("models/gemini-3.8-flash", "gemini-3.8-flash"):
        status, reason = "FREE_PLAN_CANDIDATE", "Published Gemini Free tier; project billing, terms and gateway support unverified"
    elif provider in ("openrouter", "vercel"):
        if provider == "openrouter" and free_variant(model, row):
            status, reason = "FREE_BUT_GATEWAY_UNSUPPORTED", "Exact zero-price variant; pinned strict gateway lacks hard-stop evidence"
        elif any(isinstance(row.get("pricing"), dict) and field in row["pricing"]
                 and _positive(row["pricing"][field]) for field in ("prompt", "completion")):
            status, reason = "PAID", "Official catalog returns a positive token price"
    result = {"id": model, "classification": status, "reason": reason}
    architecture = row.get("architecture")
    if provider == "openrouter" and isinstance(architecture, dict):
        inputs = architecture.get("input_modalities")
        parameters = row.get("supported_parameters")
        result["advertised"] = {
            "text_input": isinstance(inputs, list) and "text" in inputs,
            "image_input": isinstance(inputs, list) and "image" in inputs,
            "structured_output": isinstance(parameters, list) and "structured_outputs" in parameters,
        }
    return result


def _positive(value):
    try:
        return Decimal(str(value)) > 0
    except (InvalidOperation, ValueError):
        return False


def test_free(provider, key, model, report):
    """Run a bounded internal trial on an exact zero-price model, with no fallback."""
    if provider != "openrouter":
        return {"status": "BLOCKED", "reason": "No account-specific zero-charge inference contract verified for this provider"}
    allowed = any(row["id"] == model and row["classification"] == "FREE_BUT_GATEWAY_UNSUPPORTED"
                  for row in report["models"])
    expiry = report["account_quota"].get("expires_at")
    if (report["authentication"] != "VALID" or not allowed
            or (expiry and datetime.fromisoformat(expiry) <= datetime.now(timezone.utc))):
        return {"status": "BLOCKED", "reason": "Authenticated exact zero-price OpenRouter variant required"}
    payload = {
        "model": model, "messages": [{"role": "user", "content": "Reply with exactly STUDIO_OK."}],
        "max_tokens": 384, "stream": False,
    }
    if model == "nvidia/nemotron-3.5-super-vl:free":
        payload["reasoning"] = {"enabled": False}
    status, body = openrouter_completion(key, model, payload)
    choices = body.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else {}
    message = choice.get("message") if isinstance(choice, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    usage = zero_usage(body)
    if status == 429:
        return {"status": "RATE_LIMITED", "http": status,
                "reason": "The response does not distinguish a rate limit from exhausted daily quota"}
    passed = (status == 200 and body.get("model") == model and isinstance(content, str)
              and content.strip() == "STUDIO_OK" and usage is not None and completion_id(body) is not None)
    return {"status": "PASS" if passed else "FAILED", "http": status,
            "model": model, "output_verified": passed, "reported_zero_cost": usage is not None,
            "usage": usage, "request_id": completion_id(body),
            **({"output": "STUDIO_OK"} if passed else {})}


def openrouter_completion(key, model, payload, *, timeout=90):
    if not model_id(model) or not model.endswith(":free"):
        raise ValueError("An exact OpenRouter free variant is required")
    request = {**payload, "model": model, "usage": {"include": True}, "stream": False,
               "provider": {"allow_fallbacks": False, "max_price": {"prompt": 0, "completion": 0}}}
    return http(OPENROUTER + "/chat/completions", bearer(key), request, timeout=timeout)


def completion_id(body):
    value = body.get("id")
    return value if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value) else None


def zero_usage(body):
    usage = body.get("usage")
    if not isinstance(usage, dict) or not zero(usage.get("cost")):
        return None
    fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    if (any(type(usage.get(field)) is not int or usage[field] <= 0 for field in fields)
            or usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]):
        return None
    return {**{field: usage[field] for field in fields}, "cost_usd": 0}
