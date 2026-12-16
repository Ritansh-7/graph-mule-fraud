"""Obtain a Gmail send-scope refresh token and store secrets in the ignored .env."""

from __future__ import annotations

import json
import sys
from getpass import getpass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPE = "https://www.googleapis.com/auth/gmail.send"
DEFAULT_RECIPIENT = "ritanshshrivastava6@gmail.com"


def upsert_env(path: Path, values: dict[str, str]) -> None:
    existing = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    keys = set(values)
    retained = [line for line in existing if not any(line.startswith(f"{key}=") for key in keys)]
    retained.extend(f"{key}={json.dumps(value)}" for key, value in values.items())
    path.write_text("\n".join(retained).rstrip() + "\n", encoding="utf-8")


def main() -> None:
    print("Enter the Gmail OAuth client values locally. They are not printed or sent to this chat.")
    client_id = getpass("Google OAuth client ID: ").strip()
    client_secret = getpass("Google OAuth client secret: ").strip()
    client_type = input("OAuth client type [desktop/web] (default desktop): ").strip().lower()
    sender = input("Authorized Gmail sender address: ").strip()
    recipient = (
        input(f"Alert recipient (default {DEFAULT_RECIPIENT}): ").strip() or DEFAULT_RECIPIENT
    )
    if not client_id or not client_secret or not sender or not recipient:
        raise SystemExit("Client ID, client secret, sender, and recipient are required")

    section = "web" if client_type == "web" else "installed"
    client_config = {
        section: {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost:8765/"],
        }
    }
    flow = InstalledAppFlow.from_client_config(client_config, scopes=[SCOPE])
    credentials = flow.run_local_server(
        host="localhost",
        port=8765,
        open_browser=True,
        access_type="offline",
        prompt="consent",
        success_message="Gmail alert authorization completed. You can close this browser tab.",
    )
    if not credentials.refresh_token:
        raise SystemExit(
            "Google did not return a refresh token. Revoke the app grant and run this setup again."
        )

    env_path = Path(__file__).resolve().parents[1] / ".env"
    upsert_env(
        env_path,
        {
            "FRAUD_GMAIL_CLIENT_ID": client_id,
            "FRAUD_GMAIL_CLIENT_SECRET": client_secret,
            "FRAUD_GMAIL_REFRESH_TOKEN": credentials.refresh_token,
            "FRAUD_GMAIL_SENDER": sender,
            "FRAUD_ALERT_EMAIL_TO": recipient,
        },
    )
    print(f"Gmail alert credentials saved to the Git-ignored file: {env_path}")
    print("Restart the API to load them. The client secret and refresh token were not displayed.")


if __name__ == "__main__":
    main()
