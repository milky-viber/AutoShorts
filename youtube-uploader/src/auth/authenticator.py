"""Google OAuth 2.0 Authentication module for YouTube Data API."""
from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import Resource, build

from src.config.settings import (
    DEFAULT_CLIENT_SECRET_FILE,
    DEFAULT_TOKEN_FILE,
    YOUTUBE_UPLOAD_SCOPE,
)


class YouTubeAuthError(Exception):
    """Custom exception raised for authentication failures."""
    pass


class YouTubeAuthenticator:
    """Handles OAuth 2.0 authorization and creates authenticated YouTube API client."""

    def __init__(
        self,
        client_secret_file: str = DEFAULT_CLIENT_SECRET_FILE,
        token_file: str = DEFAULT_TOKEN_FILE,
        scopes: Optional[list[str]] = None,
    ):
        self.client_secret_file = Path(client_secret_file)
        self.token_file = Path(token_file)
        self.scopes = scopes or YOUTUBE_UPLOAD_SCOPE

    def get_credentials(self) -> Credentials:
        """Loads existing credentials or guides user through OAuth 2.0 authorization."""
        creds: Optional[Credentials] = None

        # 1. Try to load cached token
        if self.token_file.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(self.token_file), self.scopes)
            except Exception as err:
                print(f"[AUTH] Failed to load {self.token_file}: {err}. Re-authenticating...")
                creds = None

        # 2. Refresh or authenticate if credentials are not valid
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    print("[AUTH] Refreshing expired credentials...")
                    creds.refresh(Request())
                except Exception as err:
                    print(f"[AUTH] Failed to refresh token: {err}. Starting new authorization flow...")
                    creds = None

            if not creds:
                if not self.client_secret_file.exists():
                    raise YouTubeAuthError(
                        f"Client secret file not found: '{self.client_secret_file.resolve()}'.\n"
                        "Please download your OAuth 2.0 Client credentials JSON from Google Cloud Console "
                        "and place it here or configure YOUTUBE_CLIENT_SECRET_FILE."
                    )

                print("[AUTH] Starting browser authorization...")
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.client_secret_file),
                    self.scopes,
                )
                creds = flow.run_local_server(port=0)

            # 3. Save refreshed or newly acquired credentials
            self.token_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.token_file, "w", encoding="utf-8") as token_out:
                token_out.write(creds.to_json())
            print(f"[AUTH] Credentials saved to {self.token_file.name}")

        return creds

    def get_youtube_service(self) -> Resource:
        """Returns an authenticated YouTube API service resource."""
        credentials = self.get_credentials()
        return build("youtube", "v3", credentials=credentials)

