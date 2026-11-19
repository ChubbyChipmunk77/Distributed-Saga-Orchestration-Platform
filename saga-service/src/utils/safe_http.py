"""Every outbound call to a tenant URL goes through here (SSRF protection)."""
import ipaddress
import json
import socket
import time
from dataclasses import dataclass

import httpx

from src.utils.constants import MAX_RESPONSE_BYTES
from src.utils.helper import is_storable
from src.utils.settings import settings

class BlockedURL(Exception):
    pass

@dataclass
class HttpResult:
    status: int | None  # None means we never got a full answer
    body: dict | None = None
    error: str | None = None

def resolve_public_ip(host: str, port: int) -> str:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = [info[4][0] for info in infos]
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global or ip.is_multicast:
            raise BlockedURL(f"{host} resolves to a non public address")
    return addresses[0]

def post(url: str, body: bytes, headers: dict, timeout: float, method: str = "POST") -> HttpResult:
    target = httpx.URL(url)
    headers = {"Content-Type": "application/json", **headers}
    extensions = {}

    try:
        if not settings.DEV_MODE:
            if target.scheme != "https":
                raise BlockedURL("only https URLs are allowed")
            ip = resolve_public_ip(target.host, target.port or 443)
            # connect to the exact IP we checked, so a second DNS lookup cannot swap it
            headers["Host"] = target.netloc.decode()
            extensions["sni_hostname"] = target.host
            target = target.copy_with(host=ip)

        started = time.monotonic()
        with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
            with client.stream(method, target, content=body, headers=headers,
                extensions=extensions) as response:
                raw = b""
                for chunk in response.iter_bytes():
                    raw += chunk
                    # httpx timeout is per read, a slow drip could go on forever
                    if time.monotonic() - started > timeout:
                        return HttpResult(None, error="timeout")
                    if len(raw) > MAX_RESPONSE_BYTES:
                        raw = b""
                        break
                return HttpResult(response.status_code, parse_body(raw))
    except BlockedURL:
        raise
    except httpx.TimeoutException:
        return HttpResult(None, error="timeout")
    except (httpx.HTTPError, OSError) as exc:
        return HttpResult(None, error=type(exc).__name__)

def parse_body(raw: bytes) -> dict | None:
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    # one reply that the database refuses must not jam the saga forever
    return data if isinstance(data, dict) and is_storable(data) else None
