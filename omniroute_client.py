"""Shared structured-output client for independently selected free-only API modes."""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.request

ROUTES = {"writer": "auto/reasoning:free", "scene": "auto/coding:free",
          "review": "auto/vision:free"}
BASE = "http://omniroute:20128"
MAX_BODY = 8 * 1024 * 1024
NO_APPROVED_MODELS = "studio-disabled/no-approved-models"


class GatewayUnavailable(RuntimeError):
    """Stop the job and preserve its checkpoints; do not retry quota failures blindly."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def backend():
    name = os.environ.get("STUDIO_INFERENCE_BACKEND", "ollama")
    if name not in ("ollama", "omniroute", "openrouter-free"):
        raise ValueError("Unknown inference backend")
    return name


def route(role, preferred=None):
    if role not in ROUTES:
        raise ValueError("Unknown inference role")
    chosen = preferred or os.environ.get("STUDIO_" + role.upper() + "_MODEL") or ROUTES[role]
    if chosen != ROUTES[role]:
        raise ValueError(f"{role} requires {ROUTES[role]} in free-only API mode")
    return chosen


def request(path, key_name, payload=None, timeout=30):
    key = os.environ.get(key_name, "").strip()
    if not key:
        raise GatewayUnavailable(f"Missing {key_name}; configure OmniRoute first")
    if path not in ("/api/settings", "/v1/models", "/v1/chat/completions"):
        raise ValueError("Unsupported gateway endpoint")
    req = urllib.request.Request(BASE + path, headers={"Authorization": "Bearer " + key,
        "Content-Type": "application/json", "Accept": "application/json"},
        data=None if payload is None else json.dumps(payload).encode())
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=timeout) as response:
            data = response.read(MAX_BODY + 1)
            if len(data) > MAX_BODY:
                raise GatewayUnavailable("Gateway response exceeded size limit")
            return json.loads(data), response.headers
    except urllib.error.HTTPError as error:
        # Never log error bodies, credentials, or request content. Preserve only status.
        retry = error.headers.get("Retry-After", "")
        suffix = f"; retry after {retry} seconds" if retry.isdecimal() else ""
        raise GatewayUnavailable(f"OmniRoute returned HTTP {error.code}{suffix}; job paused") from None
    except (OSError, ValueError) as error:
        raise GatewayUnavailable(f"OmniRoute transport or response failure: {type(error).__name__}") from None


def check_policy():
    if backend() == "openrouter-free":
        from openrouter_studio import policy
        return policy()
    settings, _ = request("/api/settings", "STUDIO_OMNIROUTE_POLICY_KEY")
    allow = settings.get("modelVisibilityAllowlist") if isinstance(settings, dict) else None
    if (not isinstance(settings, dict) or settings.get("freeAccessPolicy") != "strict"
            or settings.get("hidePaidModels") is not True or settings.get("excludeTosAvoid") is not True
            or not isinstance(allow, list) or not allow
            or not all(isinstance(item, str) and re.fullmatch(r"[a-zA-Z0-9_-]+/[^\s]+", item)
                       for item in allow)):
        raise GatewayUnavailable("Enable strict free access, hide paid models, exclude ToS-avoid, "
                                 "and a provider-qualified model allowlist in OmniRoute")
    return sorted(item for item in allow if item != NO_APPROVED_MODELS)


def describe():
    allow = check_policy()
    if backend() == "openrouter-free":
        return {"backend": backend(), "routes": ROUTES, "approved_patterns": allow,
                "visible_models": allow, "catalog_status": "live-zero-price"}
    if not allow:
        return {"backend": "omniroute", "routes": ROUTES, "approved_patterns": [],
                "visible_models": [], "catalog_status": "blocked-no-approved-models"}
    data, _ = request("/v1/models", "STUDIO_OMNIROUTE_API_KEY")
    return {"backend": "omniroute", "routes": ROUTES, "approved_patterns": allow,
            "visible_models": [item["id"] for item in data.get("data", []) if "id" in item]}


def generate(model, prompt, schema, *, max_tokens, images=None, seed=None, timeout=480):
    from jsonschema import Draft202012Validator
    if model not in ROUTES.values() or (images and model != ROUTES["review"]):
        raise ValueError("Use only approved free-only role routes; images require the vision route")
    allow = check_policy()
    if not allow:
        raise GatewayUnavailable("No provider models have been approved in OmniRoute")
    # JSON object envelope works for both array and object schemas.
    envelope = {"type": "object", "properties": {"result": schema}, "required": ["result"],
                "additionalProperties": False}
    content = [{"type": "text", "text": prompt}]
    for encoded in images or []:
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError) as error:
            raise ValueError("Invalid review image") from error
        if not raw.startswith(b"\xff\xd8") or len(raw) > 2 * 1024 * 1024:
            raise ValueError("Expected bounded JPEG review image")
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}})
    payload = {"model": model, "messages": [
        {"role": "system", "content": "Return one JSON object only, matching this schema. No markdown. "
                                      + json.dumps(envelope, separators=(",", ":"))},
        {"role": "user", "content": content if images else prompt}],
        "max_tokens": max_tokens, "stream": False}
    # Some upstreams reject native structured output. Prompt + local validation is the default.
    mode = os.environ.get("STUDIO_OMNIROUTE_JSON_MODE", "prompt")
    if mode == "json_object":
        payload["response_format"] = {"type": "json_object"}
    elif mode == "json_schema":
        payload["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "studio_result", "strict": True, "schema": envelope}}
    elif mode != "prompt":
        raise ValueError("Unknown JSON mode")
    if seed is not None:
        payload["seed"] = seed
    start = time.monotonic()
    if backend() == "openrouter-free":
        from openrouter_studio import dispatch
        response, usage = dispatch(payload, images=bool(images), timeout=timeout)
        headers = {}
    else:
        response, headers = request("/v1/chat/completions", "STUDIO_OMNIROUTE_API_KEY", payload, timeout)
        usage = response.get("usage")
    try:
        choice = response["choices"][0]
        if choice.get("finish_reason") not in ("stop", None):
            raise ValueError("Incomplete gateway completion")
        value = json.loads(choice["message"]["content"])
        if list(Draft202012Validator(envelope).iter_errors(value)):
            raise ValueError("Gateway response failed the requested JSON schema")
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise ValueError("Malformed structured gateway completion") from None
    metrics = {"backend": backend() if backend() == "openrouter-free" else "omniroute", "requested_route": model,
               "reported_model": response.get("model"), "request_id": response.get("id"),
               "usage": usage if isinstance(usage, dict) else {}, "wall_seconds": time.monotonic()-start,
               "approved_patterns": allow,
               "finish_reason": choice.get("finish_reason"), "local_model_loaded": False}
    for name in ("x-omniroute-provider", "x-omniroute-model", "x-actual-model", "x-provider"):
        if headers.get(name):
            metrics[name] = headers[name]
    return value["result"], metrics


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Inspect strict gateway configuration; optional live free-route probes")
    parser.add_argument("--probe", action="store_true", help="Make one small text request per writer and scene route")
    parser.add_argument("--vision-jpeg", help="Explicitly send this JPEG to the free vision route")
    args = parser.parse_args()
    print(json.dumps(describe(), indent=2))
    if args.probe:
        schema = {"type":"object","properties":{"answer":{"type":"string"}},"required":["answer"],
                  "additionalProperties":False}
        for role in ("writer","scene"):
            value, metrics = generate(ROUTES[role], "Return the word ready in answer.", schema, max_tokens=512)
            print(json.dumps({"role":role,"answer":value,"metrics":metrics}, indent=2))
    if args.vision_jpeg:
        from pathlib import Path
        encoded = base64.b64encode(Path(args.vision_jpeg).read_bytes()).decode()
        schema = {"type":"object","properties":{"description":{"type":"string"}},
                  "required":["description"],"additionalProperties":False}
        value, metrics = generate(ROUTES["review"], "Briefly describe this image.", schema,
                                  max_tokens=512, images=[encoded])
        print(json.dumps({"role":"review","answer":value,"metrics":metrics}, indent=2))
