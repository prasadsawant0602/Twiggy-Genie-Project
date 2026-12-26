"""Process-only deployment settings. Do not interpolate HTTP request headers."""

import base64
import os
import re
from urllib.parse import urlsplit

from mcp.server.transport_security import TransportSecuritySettings


def production():
    return (
        os.getenv("APP_ENV", "").lower() == "production"
        or os.getenv("RENDER") == "true"
    )


def internal_port():
    value = os.getenv("PORT", os.getenv("GENIE_MCP_PORT", "8000"))
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 65535:
        raise ValueError("Invalid internal MCP port")
    return int(value)


def pending_key():
    value = os.getenv("GENIE_ENCRYPTION_KEY")
    if not value and not production():
        return b""
    if value and re.fullmatch(r"[A-Za-z0-9_-]{43}=", value):
        key = base64.urlsafe_b64decode(value)
        if base64.urlsafe_b64encode(key).decode() == value and len(set(key)) > 1:
            return key
    raise ValueError("Set GENIE_ENCRYPTION_KEY to a stable Fernet key")


def split(name, default):
    return [v.strip() for v in os.getenv(name, default).split(",") if v.strip()]


def valid_host(value):
    host, _, port = value.partition(":")
    if port == "*" and host in {"localhost", "127.0.0.1"} and not production():
        return True
    if ":" in value and not (
        re.fullmatch("[0-9]{1,5}", port) and 1 <= int(port) <= 65535
    ):
        return False
    return all(
        re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
        for label in host.split(".")
    )


def settings():
    public = os.getenv("RENDER_EXTERNAL_HOSTNAME", "")
    if production():
        required = ("DATABASE_URL", "GEMINI_API_KEY", "LLM_MODEL", "PORT")
        missing = [k for k in required if not os.getenv(k, "").strip()]
        if missing:
            raise ValueError("Missing production settings: " + ", ".join(missing))
        pending_key()
    hosts = split(
        "MCP_ALLOWED_HOSTS", public if production() else "127.0.0.1:*,localhost:*"
    )
    origins = split(
        "MCP_ALLOWED_ORIGINS",
        ("https://" + public if public else "")
        if production()
        else "http://localhost:6274,http://127.0.0.1:6274",
    )
    if not hosts or not all(valid_host(h) for h in hosts):
        raise ValueError(
            "Invalid MCP_ALLOWED_HOSTS. Use comma-separated hosts without schemes or paths."
        )
    for origin in origins:
        url = urlsplit(origin)
        if (
            origin != f"{url.scheme}://{url.netloc}"
            or not valid_host(url.netloc)
            or not (
                url.scheme == "https"
                or (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1"})
            )
        ):
            raise ValueError(
                "Invalid MCP_ALLOWED_ORIGINS. Use exact origins without paths."
            )
    # A public allowlist must also allow the same-service client.
    internal = f"127.0.0.1:{internal_port()}"
    if internal not in hosts:
        hosts.append(internal)
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=origins,
    )
