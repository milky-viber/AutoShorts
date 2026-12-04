"""Multi-account manager for YouTube OAuth2 authentication and channel profiles."""
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import Resource, build

from src.config.settings import (
    ACCOUNTS_DIR,
    CLIENT_SECRET_FILE,
    DATABASE_FILE,
    YOUTUBE_SCOPES,
)

# Allow HTTP redirect in development
os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"


class AccountManager:
    """Manages multiple YouTube channel accounts and persistent upload history."""

    def __init__(self, db_file: Path = DATABASE_FILE, accounts_dir: Path = ACCOUNTS_DIR):
        self.db_file = Path(db_file)
        self.accounts_dir = Path(accounts_dir)
        self.accounts_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._pending_oauth: dict[str, str] = {}
        self._init_db()

    def _init_db(self) -> None:
        """Initializes JSON data storage if not present."""
        with self._lock:
            if not self.db_file.exists():
                initial_data = {"accounts": {}, "uploads": []}
                self.db_file.parent.mkdir(parents=True, exist_ok=True)
                with open(self.db_file, "w", encoding="utf-8") as f:
                    json.dump(initial_data, f, indent=2, ensure_ascii=False)

    def _read_data(self) -> dict[str, Any]:
        """Reads application data."""
        with self._lock:
            try:
                with open(self.db_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {"accounts": {}, "uploads": []}

    def _write_data(self, data: dict[str, Any]) -> None:
        """Writes application data."""
        with self._lock:
            with open(self.db_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

    def is_configured(self) -> bool:
        """Checks if client_secret.json is available."""
        return CLIENT_SECRET_FILE.exists()

    def generate_auth_url(self, redirect_uri: str) -> str:
        """Generates Google OAuth 2.0 authorization URL and tracks PKCE code_verifier."""
        if not self.is_configured():
            raise FileNotFoundError(
                f"Client secret file not found: {CLIENT_SECRET_FILE.resolve()}. "
                "Download OAuth 2.0 Client credentials JSON from Google Cloud Console."
            )

        flow = Flow.from_client_secrets_file(
            str(CLIENT_SECRET_FILE),
            scopes=YOUTUBE_SCOPES,
            redirect_uri=redirect_uri,
        )
        auth_url, state = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",
        )

        with self._lock:
            if getattr(flow, "code_verifier", None):
                self._pending_oauth[state] = flow.code_verifier

        return auth_url

    def list_accounts(self) -> list[dict[str, Any]]:
        """Returns list of connected accounts with status."""
        data = self._read_data()
        accounts_map = data.get("accounts", {})
        result = []

        for acc_id, acc_info in accounts_map.items():
            token_path = self.accounts_dir / f"{acc_id}.json"
            acc_copy = dict(acc_info)
            acc_copy["has_token"] = token_path.exists()
            result.append(acc_copy)

        return sorted(result, key=lambda x: x.get("created_at", ""), reverse=True)

    def get_account(self, account_id: str) -> Optional[dict[str, Any]]:
        """Retrieves details of a single account."""
        data = self._read_data()
        return data.get("accounts", {}).get(account_id)

    def get_credentials(self, account_id: str) -> Credentials:
        """Retrieves and refreshes credentials for a given account."""
        token_path = self.accounts_dir / f"{account_id}.json"
        if not token_path.exists():
            raise FileNotFoundError(f"Credentials for account {account_id} not found.")

        creds = Credentials.from_authorized_user_file(str(token_path), YOUTUBE_SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
                with open(token_path, "w", encoding="utf-8") as f:
                    f.write(creds.to_json())
            else:
                raise ValueError(f"Credentials for account {account_id} are invalid or expired.")

        return creds

    def get_authenticated_service(self, account_id: str) -> Resource:
        """Returns authenticated YouTube API Resource for an account."""
        creds = self.get_credentials(account_id)
        return build("youtube", "v3", credentials=creds)

    def handle_oauth_callback(
        self,
        code: str,
        redirect_uri: str,
        state: Optional[str] = None,
    ) -> dict[str, Any]:
        """Exchanges authorization code for credentials and saves channel account."""
        with self._lock:
            code_verifier = self._pending_oauth.pop(state, None) if state else None

        flow = Flow.from_client_secrets_file(
            str(CLIENT_SECRET_FILE),
            scopes=YOUTUBE_SCOPES,
            redirect_uri=redirect_uri,
            state=state,
        )
        if code_verifier:
            flow.code_verifier = code_verifier

        flow.fetch_token(code=code)
        creds = flow.credentials

        # Fetch channel metadata
        service = build("youtube", "v3", credentials=creds)
        response = service.channels().list(part="snippet,statistics", mine=True).execute()

        items = response.get("items", [])
        if not items:
            raise ValueError("No YouTube channel found for the authenticated Google account.")

        channel = items[0]
        channel_id = channel["id"]
        snippet = channel.get("snippet", {})
        statistics = channel.get("statistics", {})

        account_info = {
            "account_id": channel_id,
            "channel_id": channel_id,
            "title": snippet.get("title", "Untitled Channel"),
            "custom_url": snippet.get("customUrl", ""),
            "description": snippet.get("description", ""),
            "avatar_url": snippet.get("thumbnails", {}).get("default", {}).get("url", ""),
            "subscriber_count": statistics.get("subscriberCount", "0"),
            "video_count": statistics.get("videoCount", "0"),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        # Save credentials to dedicated file
        token_path = self.accounts_dir / f"{channel_id}.json"
        with open(token_path, "w", encoding="utf-8") as f:
            f.write(creds.to_json())

        # Update database
        data = self._read_data()
        data["accounts"][channel_id] = account_info
        self._write_data(data)

        return account_info

    def delete_account(self, account_id: str) -> bool:
        """Removes an account and its saved token."""
        token_path = self.accounts_dir / f"{account_id}.json"
        if token_path.exists():
            try:
                token_path.unlink()
            except OSError:
                pass

        data = self._read_data()
        if account_id in data.get("accounts", {}):
            del data["accounts"][account_id]
            self._write_data(data)
            return True
        return False

    def log_upload(self, upload_record: dict[str, Any]) -> None:
        """Appends an upload event to the history log."""
        data = self._read_data()
        uploads = data.get("uploads", [])
        upload_record["timestamp"] = datetime.now(timezone.utc).isoformat()
        uploads.insert(0, upload_record)
        data["uploads"] = uploads[:100]  # Keep recent 100 uploads
        self._write_data(data)

    def get_uploads(self, account_id: Optional[str] = None) -> list[dict[str, Any]]:
        """Retrieves upload history, optionally filtered by account."""
        data = self._read_data()
        uploads = data.get("uploads", [])
        if account_id:
            return [u for u in uploads if u.get("account_id") == account_id]
        return uploads
