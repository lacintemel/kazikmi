"""Validate optional listing references submitted with product feedback."""

from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit

from kazikmi.config import get_settings


class UnsafeUrlError(ValueError):
    """Raised when a URL is outside the configured marketplace boundary."""


def allowed_marketplace_hosts() -> tuple[str, ...]:
    """Return normalized marketplace host names from configuration."""
    configured = get_settings().feedback_allowed_hosts
    return tuple(
        host.strip().lower().rstrip(".")
        for host in configured.split(",")
        if host.strip()
    )


def validate_marketplace_url(url: str, *, require_listing: bool = False) -> str:
    """Validate feedback links without opening them."""
    candidate = url.strip()
    if not candidate or len(candidate) > 2048:
        raise UnsafeUrlError("Geçerli bir ilan adresi girin")

    parsed = urlsplit(candidate)
    if parsed.scheme.lower() != "https":
        raise UnsafeUrlError("Yalnızca HTTPS ilan adresleri desteklenir")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("Kullanıcı bilgisi içeren adresler desteklenmez")
    if parsed.port not in (None, 443):
        raise UnsafeUrlError("Standart dışı portlar desteklenmez")

    hostname = (parsed.hostname or "").lower().rstrip(".")
    allowed = allowed_marketplace_hosts()
    if not hostname or not any(
        hostname == root or hostname.endswith(f".{root}") for root in allowed
    ):
        raise UnsafeUrlError("Bu pazar yeri desteklenmiyor")
    if require_listing and "/ilan/" not in parsed.path:
        raise UnsafeUrlError("Adres bir ilan detay sayfasına ait değil")

    # Remove fragments for stable IDs.
    return urlunsplit(("https", parsed.netloc.lower(), parsed.path, parsed.query, ""))
