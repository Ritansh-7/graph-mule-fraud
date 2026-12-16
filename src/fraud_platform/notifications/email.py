"""Gmail API alert delivery using OAuth refresh-token credentials."""

from __future__ import annotations

import base64
import logging
from email.message import EmailMessage

import httpx

from fraud_platform.common.config import Settings, get_settings

logger = logging.getLogger(__name__)
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


def is_email_configured(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return bool(
        settings.gmail_client_id
        and settings.gmail_client_secret
        and settings.gmail_client_secret.get_secret_value()
        and settings.gmail_refresh_token
        and settings.gmail_refresh_token.get_secret_value()
        and settings.gmail_sender
        and settings.alert_email_to
    )


def send_fraud_alert_email(
    *,
    transaction_id: str,
    risk_score: float,
    decision: str,
    model_version: str,
    reason_codes: list[str],
) -> bool:
    """Send one alert; return False and log a reason if configuration or delivery fails."""
    settings = get_settings()
    if not is_email_configured(settings):
        logger.warning("Email alert skipped: Gmail OAuth settings are incomplete")
        return False

    try:
        token_response = httpx.post(
            TOKEN_URL,
            data={
                "client_id": settings.gmail_client_id,
                "client_secret": settings.gmail_client_secret.get_secret_value(),
                "refresh_token": settings.gmail_refresh_token.get_secret_value(),
                "grant_type": "refresh_token",
            },
            timeout=15,
        )
        token_response.raise_for_status()
        access_token = token_response.json()["access_token"]

        message = EmailMessage()
        message["From"] = settings.gmail_sender
        message["To"] = settings.alert_email_to
        message["Subject"] = f"Fraud platform alert: {decision} ({transaction_id})"
        message.set_content(
            "A transaction requires review.\n\n"
            f"Transaction ID: {transaction_id}\n"
            f"Risk score: {risk_score:.4f}\n"
            f"Decision: {decision}\n"
            f"Model version: {model_version}\n"
            f"Reason codes: {', '.join(reason_codes) if reason_codes else 'none'}\n"
        )
        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii").rstrip("=")
        send_response = httpx.post(
            SEND_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            json={"raw": raw_message},
            timeout=15,
        )
        send_response.raise_for_status()
        logger.info("Fraud alert email sent for transaction %s", transaction_id)
        return True
    except (httpx.HTTPError, KeyError, ValueError):
        logger.exception("Unable to send fraud alert email for transaction %s", transaction_id)
        return False
