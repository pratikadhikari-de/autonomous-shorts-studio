"""Shared structured-output client for independently selected free-only API modes."""
import base64
import json
import os
import re
import stat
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


class GatewayCompletionRejected(GatewayUnavailable):
    """A received completion failed validation; retain its usage without retrying."""

    def __init__(self, reason, metrics):
        super().__init__(reason)
        self.metrics = metrics


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def backend():
    name = os.environ.get("STUDIO_INFERENCE_BACKEND", "ollama")
    if name not in ("ollama", "omniroute", "openrouter-free", "hub-pilot"):
        raise ValueError("Unknown inference backend")
    return name


def hub_base():
    value = os.environ.get("STUDIO_HUB_BASE", "http://127.0.0.1:21130")
    if value not in ("http://127.0.0.1:21130", "http://gateway:20128"):
        raise GatewayUnavailable("Hub pilot requires the reviewed loopback or isolated Compose gateway")
    return value


def hub_key():
    path = os.environ.get("STUDIO_HUB_KEY_FILE")
    if not path:
        raise GatewayUnavailable("Missing private Hub project key file")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as file:
            st = os.fstat(file.fileno())
            if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid()
                    or stat.S_IMODE(st.st_mode) != 0o600 or st.st_size > 4096):
                raise ValueError("Unsafe credential file")
            key = file.read(4097).decode("utf-8").strip()
        if not re.fullmatch(r"[^\s,]{1,4096}", key):
            raise ValueError("Invalid key")
        return key
    except (OSError, ValueError):
        raise GatewayUnavailable("Hub project key file must be private and readable") from None


def hub_output_cap():
    try:
        cap = int(os.environ.get("STUDIO_HUB_MAX_OUTPUT", ""))
        if not 1 <= cap <= 2048:
            raise ValueError
        return cap
    except ValueError:
        raise GatewayUnavailable("Set STUDIO_HUB_MAX_OUTPUT to the reviewed bound (1–2048)") from None


def hub_routes():
    result = {role: os.environ.get("STUDIO_" + role.upper() + "_MODEL", "") for role in ROUTES}
    groq = {"groq/openai/gpt-oss-120b", "groq/openai/gpt-oss-20b", "groq/qwen/qwen3.8-27b"}
    if (result["review"] != "groq/qwen/qwen3.8-27b" or
            any(model not in groq and not re.fullmatch(
                r"openrouter/[a-z0-9._-]+/[a-z0-9._-]+:free", model)
                for model in result.values())):
        raise GatewayUnavailable("Configure explicit reviewed Hub models for writer, scene and vision")
    return result


def route(role, preferred=None):
    if role not in ROUTES:
        raise ValueError("Unknown inference role")
    if backend() == "hub-pilot":
        chosen = hub_routes()[role]
        if preferred is not None and preferred != chosen:
            raise ValueError("Requested model differs from configured Hub role")
        return chosen
    chosen = preferred or os.environ.get("STUDIO_" + role.upper() + "_MODEL") or ROUTES[role]
    if chosen != ROUTES[role]:
        raise ValueError(f"{role} requires {ROUTES[role]} in free-only API mode")
    return chosen


def request(path, key_name, payload=None, timeout=30):
    pilot = backend() == "hub-pilot"
    if pilot and (path not in ("/v1/models", "/v1/chat/completions") or key_name != "STUDIO_HUB_PROJECT_KEY"):
        raise ValueError("Pilot uses only its scoped project credential")
    key = hub_key() if pilot else os.environ.get(key_name, "").strip()
    if not key:
        raise GatewayUnavailable(f"Missing {key_name}; configure OmniRoute first")
    if path not in ("/api/settings", "/v1/models", "/v1/chat/completions"):
        raise ValueError("Unsupported gateway endpoint")
    base = hub_base() if pilot else BASE
    if pilot and payload is not None and len(json.dumps(payload).encode()) > 2 * 1024 * 1024:
        raise GatewayUnavailable("Hub pilot request exceeds the 2 MiB wire limit")
    req = urllib.request.Request(base + path, headers={"Authorization": "Bearer " + key,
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
    if backend() == "hub-pilot":
        hub_base()
        hub_key()
        hub_output_cap()
        # The gateway performs actual account and wire-model authorization.
        # This is local configuration, not a provider qualification claim.
        return sorted(set(hub_routes().values()))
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
    if backend() == "hub-pilot":
        data, _ = request("/v1/models", "STUDIO_HUB_PROJECT_KEY")
        return {"backend": backend(), "routes": hub_routes(), "approved_patterns": allow,
                "visible_models": [item["id"] for item in data.get("data", []) if "id" in item],
                "catalog_status": "configured-models; gateway-enforced authorization",
                "max_output": hub_output_cap()}
    if backend() == "openrouter-free":
        return {"backend": backend(), "routes": ROUTES, "approved_patterns": allow,
                "visible_models": allow, "catalog_status": "live-zero-price"}
    if not allow:
        return {"backend": "omniroute", "routes": ROUTES, "approved_patterns": [],
                "visible_models": [], "catalog_status": "blocked-no-approved-models"}
    data, _ = request("/v1/models", "STUDIO_OMNIROUTE_API_KEY")
    return {"backend": "omniroute", "routes": ROUTES, "approved_patterns": allow,
            "visible_models": [item["id"] for item in data.get("data", []) if "id" in item]}


def generate(model, prompt, schema, *, max_tokens, images=None, seed=None, timeout=480, json_mode=None):
    from jsonschema import Draft202012Validator
    pilot = backend() == "hub-pilot"
    routes = hub_routes() if pilot else ROUTES
    if pilot and (type(max_tokens) is not int or not 1 <= max_tokens <= hub_output_cap()):
        raise GatewayUnavailable("Completion budget exceeds reviewed Hub bound")
    if model not in routes.values() or (images and model != routes["review"]):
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
    mode = json_mode or os.environ.get("STUDIO_OMNIROUTE_JSON_MODE", "prompt")
    if mode == "json_object":
        payload["response_format"] = {"type": "json_object"}
    elif mode == "json_schema":
        payload["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "studio_result", "strict": True, "schema": envelope}}
    elif mode != "prompt":
        raise ValueError("Unknown JSON mode")
    if pilot and mode == "json_schema" and model in {
            "groq/openai/gpt-oss-120b", "groq/openai/gpt-oss-20b"}:
        payload["reasoning_effort"] = "low"
    if seed is not None:
        payload["seed"] = seed
    start = time.monotonic()
    if backend() == "openrouter-free":
        from openrouter_studio import dispatch
        response, usage = dispatch(payload, images=bool(images), timeout=timeout)
        headers = {}
    else:
        key_name = "STUDIO_HUB_PROJECT_KEY" if pilot else "STUDIO_OMNIROUTE_API_KEY"
        response, headers = request("/v1/chat/completions", key_name, payload, timeout)
        usage = response.get("usage") if isinstance(response, dict) else None
    metadata = response if isinstance(response, dict) else {}
    metrics = {"backend": backend() if backend() in ("openrouter-free", "hub-pilot") else "omniroute", "requested_route": model,
               "reported_model": metadata.get("model"), "request_id": metadata.get("id"),
               "usage": usage if isinstance(usage, dict) else {}, "wall_seconds": time.monotonic()-start,
               "approved_patterns": allow, "finish_reason": None, "local_model_loaded": False}
    if pilot:
        metrics["response_format"] = mode
    for name in ("x-omniroute-provider", "x-omniroute-model", "x-actual-model", "x-provider"):
        if headers.get(name):
            metrics[name] = headers[name]

    def reject(reason):
        if pilot:
            raise GatewayCompletionRejected(reason, metrics)
        raise ValueError(reason)

    try:
        choice = response["choices"][0]
        metrics["finish_reason"] = choice.get("finish_reason")
        if metrics["finish_reason"] not in (("stop",) if pilot else ("stop", None)):
            reject("Incomplete gateway completion")
        value = json.loads(choice["message"]["content"])
        if list(Draft202012Validator(envelope).iter_errors(value)):
            reject("Gateway response failed the requested JSON schema")
    except (KeyError, IndexError, TypeError, AttributeError, json.JSONDecodeError):
        reject("Malformed structured gateway completion")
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
            cap = min(512, hub_output_cap()) if backend() == "hub-pilot" else 512
            value, metrics = generate(route(role), "Return the word ready in answer.", schema, max_tokens=cap)
            print(json.dumps({"role":role,"answer":value,"metrics":metrics}, indent=2))
    if args.vision_jpeg:
        from pathlib import Path
        encoded = base64.b64encode(Path(args.vision_jpeg).read_bytes()).decode()
        schema = {"type":"object","properties":{"description":{"type":"string"}},
                  "required":["description"],"additionalProperties":False}
        cap = min(512, hub_output_cap()) if backend() == "hub-pilot" else 512
        value, metrics = generate(route("review"), "Briefly describe this image.", schema,
                                  max_tokens=cap, images=[encoded])
        print(json.dumps({"role":"review","answer":value,"metrics":metrics}, indent=2))
