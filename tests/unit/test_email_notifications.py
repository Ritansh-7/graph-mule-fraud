from __future__ import annotations

import base64
from email import message_from_bytes

import httpx
from pydantic import SecretStr

from fraud_platform.common.config import Settings
from fraud_platform.notifications import email


def _settings(**overrides):
    values = {
        "gmail_client_id": "client-id",
        "gmail_client_secret": SecretStr("client-secret"),
        "gmail_refresh_token": SecretStr("refresh-token"),
        "gmail_sender": "sender@example.com",
        "alert_email_to": "recipient@example.com",
    }
    values.update(overrides)
    return Settings(**values)


def test_email_configuration_rejects_blank_oauth_values():
    settings = _settings(gmail_client_id="", gmail_client_secret=SecretStr(""))
    assert email.is_email_configured(settings) is False
    assert email.is_email_configured(_settings()) is True


def test_gmail_sender_refreshes_token_and_sends_alert(monkeypatch):
    calls = []

    class FakeResponse:
        def __init__(self, body):
            self.body = body

        def json(self):
            return self.body

        def raise_for_status(self):
            return None

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return FakeResponse({"access_token": "access-token"})

    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    monkeypatch.setattr(email.httpx, "post", fake_post)
    sent = email.send_fraud_alert_email(
        transaction_id="tx-1",
        risk_score=0.91,
        decision="SIMULATED_HOLD",
        model_version="candidate-v1",
        reason_codes=["ELEVATED_SOURCE_ACCOUNT_RISK"],
    )

    assert sent is True
    assert calls[0][0] == email.TOKEN_URL
    assert calls[0][1]["data"]["grant_type"] == "refresh_token"
    assert calls[1][0] == email.SEND_URL
    assert calls[1][1]["headers"]["Authorization"] == "Bearer access-token"
    raw = calls[1][1]["json"]["raw"]
    raw += "=" * (-len(raw) % 4)
    message = message_from_bytes(base64.urlsafe_b64decode(raw))
    assert message["To"] == "recipient@example.com"
    assert "tx-1" in message.get_payload(decode=True).decode()


def test_email_delivery_failure_is_reported_without_raising(monkeypatch):
    class FailedResponse:
        def json(self):
            return {"access_token": "access-token"}

        def raise_for_status(self):
            raise httpx.HTTPStatusError("failed", request=None, response=None)

    monkeypatch.setattr(email, "get_settings", lambda: _settings())
    monkeypatch.setattr(email.httpx, "post", lambda *args, **kwargs: FailedResponse())
    assert (
        email.send_fraud_alert_email(
            transaction_id="tx-2",
            risk_score=0.8,
            decision="REVIEW",
            model_version="v1",
            reason_codes=[],
        )
        is False
    )
