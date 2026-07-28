"""Notification delivery adapters."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage

import structlog

from kazikmi.config import get_settings

logger = structlog.get_logger()


def send_price_alert_email(
    *,
    recipient: str,
    listing_url: str,
    current_price: int,
    target_price: int,
) -> bool:
    """Send a price alert; return False when SMTP is intentionally unconfigured."""
    settings = get_settings().notifications
    if not settings.host or not settings.from_email:
        logger.warning("notification.smtp_not_configured")
        return False

    message = EmailMessage()
    message["Subject"] = "KazikMi fiyat alarmın tetiklendi"
    message["From"] = settings.from_email
    message["To"] = recipient
    message.set_content(
        "İzlediğin ilan hedef fiyatına ulaştı.\n\n"
        f"Güncel fiyat: {current_price:,.0f} TL\n"
        f"Hedef fiyat: {target_price:,.0f} TL\n"
        f"İlan: {listing_url}\n"
    )

    with smtplib.SMTP(settings.host, settings.port, timeout=20) as client:
        if settings.use_tls:
            client.starttls()
        if settings.username and settings.password:
            client.login(settings.username, settings.password)
        client.send_message(message)
    return True
