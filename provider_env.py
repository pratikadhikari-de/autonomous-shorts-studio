"""Read only recognized provider assignments from the operator-only .env mount."""
import os
from pathlib import Path
import re
import stat

ENV_FILE = Path("/studio-config/providers.env")
PROVIDER_FIELDS = {
    "nvidia": "NVIDIA_API_KEY", "groq": "GROQ_API_KEY",
    "openrouter": "OPENROUTER_API_KEY", "zai": "ZAI_API_KEY",
    "gemini": "GEMINI_API_KEY", "vercel": "VERCEL_AI_GATEWAY_API_KEY",
    "cloudflare-ai": "CLOUDFLARE_API_TOKEN",
}
FIELDS = set(PROVIDER_FIELDS.values()) | {"CLOUDFLARE_ACCOUNT_ID", "STUDIO_GROQ_FREE_PLAN_CONFIRMED"}


def parse_env(text):
    """Literal assignments only. No shell execution, interpolation or arbitrary keys."""
    values = {}
    for line in text.splitlines():
        match = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", line)
        if not match or match[1] not in FIELDS:
            continue
        name, value = match.groups()
        if name in values:
            raise ValueError(f"Duplicate assignment: {name}")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if value and not re.fullmatch(r"[!-~]{1,4096}", value):
            raise ValueError(f"Invalid value for {name}; use a single literal value without spaces")
        if any(c in value for c in ("'", '"', "$", "`", "\\")):
            raise ValueError(f"Invalid literal assignment for {name}")
        if name == "STUDIO_GROQ_FREE_PLAN_CONFIRMED" and value not in ("", "0", "1"):
            raise ValueError(f"{name} must be 0 or 1")
        if name == "CLOUDFLARE_ACCOUNT_ID" and value and not re.fullmatch(r"[0-9a-fA-F]{32}", value):
            raise ValueError(f"{name} must be a 32-character hexadecimal account ID")
        values[name] = value
    return values


def read_env(path=None):
    path = path or ENV_FILE
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, encoding="utf-8") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
            raise ValueError(".env must be a regular file with mode 0600")
        text = handle.read(131073)
        if len(text) > 131072:
            raise ValueError(".env exceeds size limit")
        return parse_env(text)
