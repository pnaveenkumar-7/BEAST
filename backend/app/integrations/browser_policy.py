import ipaddress
from collections.abc import Iterable
from typing import NoReturn
from urllib.parse import parse_qsl, urlparse, urlunparse

from app.core.errors import PolicyDeniedError

ALLOWED_ACTIONS = frozenset({"navigate", "read_page"})
SENSITIVE_QUERY_KEYS = frozenset(
    {
        "access_token",
        "api_key",
        "apikey",
        "auth",
        "authorization",
        "code",
        "key",
        "password",
        "secret",
        "session",
        "sid",
        "token",
    }
)
MAX_PATH_LENGTH = 512
MAX_QUERY_LENGTH = 1024
MAX_QUERY_PARAMS = 20


def _deny(code: str, message: str) -> NoReturn:
    raise PolicyDeniedError(message, code=code)


def enforce_browser_policy(
    payload: dict[str, object],
    *,
    action: str,
    allowed_domains: Iterable[str],
) -> dict[str, object]:
    """Validate and normalize a preview-only browser action."""
    if action not in ALLOWED_ACTIONS:
        _deny("BROWSER_ACTION_DENIED", "Browser action is not in the read-only allowlist")

    raw_url = str(payload.get("url", "")).strip()
    if any(character in raw_url for character in "\r\n\t\\\x00"):
        _deny("BROWSER_URL_DENIED", "Browser URL contains unsupported characters")
    parsed = urlparse(raw_url)
    if parsed.scheme != "https" or not parsed.hostname:
        _deny("BROWSER_URL_DENIED", "Browser actions require an absolute HTTPS URL")
    if parsed.username or parsed.password:
        _deny("BROWSER_URL_DENIED", "Browser URLs must not contain credentials")
    if parsed.port not in (None, 443):
        _deny("BROWSER_URL_DENIED", "Browser actions allow only the standard HTTPS port")
    if parsed.fragment:
        _deny("BROWSER_URL_DENIED", "Browser URL fragments are not allowed")

    host = parsed.hostname.lower().rstrip(".")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
    ):
        _deny("BROWSER_DOMAIN_DENIED", "Private or local browser targets are not allowed")

    allowed = {
        item.strip().lower().removeprefix(".").rstrip(".")
        for item in allowed_domains
        if item.strip()
    }
    if not any(host == domain or host.endswith(f".{domain}") for domain in allowed):
        _deny("BROWSER_DOMAIN_DENIED", "Browser domain is not in the approved allowlist")

    path = parsed.path or "/"
    if ".." in path or len(path) > MAX_PATH_LENGTH:
        _deny("BROWSER_URL_DENIED", "Browser URL path is not allowed")
    if len(parsed.query) > MAX_QUERY_LENGTH:
        _deny("BROWSER_PAYLOAD_TOO_LARGE", "Browser URL query is too long")

    query_pairs = parse_qsl(parsed.query, keep_blank_values=True)
    if len(query_pairs) > MAX_QUERY_PARAMS:
        _deny("BROWSER_PAYLOAD_TOO_LARGE", "Browser URL has too many query parameters")
    for key, _ in query_pairs:
        if key.strip().lower() in SENSITIVE_QUERY_KEYS:
            _deny("BROWSER_QUERY_DENIED", "Browser URLs must not carry secrets or OAuth codes")

    normalized = urlunparse(("https", host, path, "", parsed.query, ""))
    return {
        "url": normalized,
        "host": host,
        "action": action,
        "isolated_context": True,
        "permissions": ["no_popups", "no_downloads", "no_clipboard", "no_extensions"],
        "allowed_domains": sorted(allowed),
        "query_parameter_count": len(query_pairs),
    }
