import logging
import re
import socket
from ipaddress import IPv4Address, IPv6Address, ip_address
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx

from app.core.config import get_settings

__all__ = [
    "classify_image_via_ai",
    "_resolve_local_upload_path",
    "_is_safe_remote_url",
]

logger = logging.getLogger(__name__)

_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.IGNORECASE)
_NUMERIC_HOST = re.compile(
    r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*",
    re.IGNORECASE,
)


def _resolve_local_upload_path(
    image_url: str,
    uploads_root: Path | None = None,
) -> Path | None:
    """Resolve an upload URL without allowing traversal outside the upload root."""
    if not isinstance(image_url, str) or not image_url:
        return None

    if any(ord(char) < 32 or ord(char) == 127 for char in image_url):
        return None

    try:
        parsed = urlsplit(image_url)
        if parsed.scheme or parsed.netloc or image_url.startswith("//"):
            return None

        path = unquote(parsed.path, errors="strict")
        if "\\" in path or "\x00" in path or "%" in path:
            return None

        if path.startswith("/static/uploads/"):
            relative_path = path[len("/static/uploads/"):]
        elif path.startswith("static/uploads/"):
            relative_path = path[len("static/uploads/"):]
        else:
            return None

        if not relative_path:
            return None

        parts = relative_path.split("/")
        if any(part in {"", ".", ".."} or ":" in part for part in parts):
            return None

        root = (
            uploads_root if uploads_root is not None else Path("static/uploads")
        ).resolve()
        candidate = (root / relative_path).resolve()

        if candidate == root or not candidate.is_relative_to(root):
            return None

        return candidate
    except (OSError, RuntimeError, ValueError):
        return None


def _is_public_ip(address: IPv4Address | IPv6Address) -> bool:
    """Allow only globally routable unicast IP addresses."""
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        return _is_public_ip(address.ipv4_mapped)

    return (
        address.is_global
        and not address.is_private
        and not address.is_loopback
        and not address.is_link_local
        and not address.is_multicast
        and not address.is_reserved
        and not address.is_unspecified
        and not getattr(address, "is_site_local", False)
    )


def _is_safe_remote_url(url: str) -> bool:
    """Validate a remote image URL without performing DNS or network I/O."""
    if not isinstance(url, str) or not url:
        return False

    if "\\" in url or any(
        char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url
    ):
        return False

    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"}:
            return False

        if not parsed.netloc or not parsed.hostname:
            return False

        if parsed.username is not None or parsed.password is not None:
            return False

        if "%" in parsed.netloc or parsed.netloc.endswith(":"):
            return False

        # Accessing port also validates its format and numeric range.
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            return False

        hostname = parsed.hostname.lower().removesuffix(".")
        if not hostname or hostname == "localhost" or hostname.endswith(".localhost"):
            return False

        try:
            address = ip_address(hostname)
        except ValueError:
            # Reject alternate numeric IPv4 forms accepted by some resolvers.
            if _NUMERIC_HOST.fullmatch(hostname):
                return False

            hostname = hostname.encode("idna").decode("ascii").lower()
            if (
                len(hostname) > 253
                or hostname == "localhost"
                or hostname.endswith(".localhost")
                or _NUMERIC_HOST.fullmatch(hostname)
            ):
                return False

            if not all(_HOST_LABEL.fullmatch(label) for label in hostname.split(".")):
                return False
        else:
            if not _is_public_ip(address):
                return False

        # Ensure HTTPX interprets the authority the same way as the validator.
        request_url = httpx.URL(url)
        if request_url.scheme != parsed.scheme:
            return False

        request_host = request_url.raw_host.decode("ascii").lower().removesuffix(".")
        try:
            return ip_address(request_host) == ip_address(hostname)
        except ValueError:
            return request_host == hostname
    except (ValueError, UnicodeError, httpx.InvalidURL):
        return False


def _download_remote_image(url: str) -> bytes | None:
    """Resolve and pin a public destination to prevent DNS rebinding."""
    if not _is_safe_remote_url(url):
        return None

    remote_url = httpx.URL(url)
    hostname = remote_url.raw_host.decode("ascii")
    port = remote_url.port or (443 if remote_url.scheme == "https" else 80)

    addresses = socket.getaddrinfo(
        hostname,
        port,
        family=socket.AF_UNSPEC,
        type=socket.SOCK_STREAM,
    )
    if not addresses:
        return None

    resolved_ips = []
    for _, _, _, _, sockaddr in addresses:
        address = ip_address(sockaddr[0])
        if not _is_public_ip(address):
            return None
        if address not in resolved_ips:
            resolved_ips.append(address)

    # Connect to the validated IP, preserving the original Host and TLS identity.
    # Redirects and environment proxies must not bypass destination validation.
    with httpx.Client(follow_redirects=False, trust_env=False) as client:
        for address in resolved_ips:
            pinned_url = remote_url.copy_with(host=str(address))
            try:
                response = client.get(
                    pinned_url,
                    headers={"Host": remote_url.netloc.decode("ascii")},
                    extensions={"sni_hostname": hostname},
                    timeout=5.0,
                )
                response.raise_for_status()
                return response.content
            except (httpx.ConnectError, httpx.ConnectTimeout):
                continue

    return None


def classify_image_via_ai(image_url_or_bytes: str | bytes, filename: str = "image.jpg") -> dict:
    settings = get_settings()
    url = f"{settings.ai_service_url}/classify"

    # Default safe fallback response
    fallback = {
        "primary_class": "unknown",
        "category_name": "Điện tử",
        "category_slug": "dien-tu",
        "confidence": 1.0,
        "is_prohibited": False,
        "prohibited_reason": "",
        "mock": True,
    }

    try:
        # Step 1: Resolve image bytes
        if isinstance(image_url_or_bytes, str):
            if _is_safe_remote_url(image_url_or_bytes):
                image_bytes = _download_remote_image(image_url_or_bytes)
                if image_bytes is None:
                    logger.warning("Remote image rejected or unavailable for AI classifier.")
                    return fallback

                remote_path = urlsplit(image_url_or_bytes).path
                filename = remote_path.rsplit("/", 1)[-1] or filename
            else:
                local_path = _resolve_local_upload_path(image_url_or_bytes)
                if local_path is None or not local_path.is_file():
                    logger.warning("Invalid or unavailable image path for AI classifier.")
                    return fallback

                image_bytes = local_path.read_bytes()
                filename = local_path.name
        else:
            image_bytes = image_url_or_bytes

        # Step 2: Post to AI Service
        with httpx.Client() as client:
            files = {"file": (filename, image_bytes, "image/jpeg")}
            response = client.post(url, files=files, timeout=8.0)
            response.raise_for_status()
            return response.json()

    except Exception:
        logger.error("Error processing image with AI Service. Using default safe fallback.")
        return fallback
