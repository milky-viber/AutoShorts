<p align="right">
  <strong>🇬🇧 English</strong> | <a href="GOOGLE_OAUTH_SETUP.ru.md">🇷🇺 Русский</a>
</p>

# Google Cloud & YouTube Data API v3 Setup Guide (OAuth 2.0)

This guide explains how to create your own Google Cloud app, download `client_secret.json`, and connect YouTube channels to `youtube-uploader` and the **AutoShorts** dashboard.

> **Important:** Never commit `client_secret.json` or `youtube-uploader/storage/` (where OAuth tokens are saved) to Git. Both are already excluded in `.gitignore`.

---

## Step 1. Create a Project in Google Cloud Console

1. Open [Google Cloud Console](https://console.cloud.google.com/).
2. Click the project selector in the top bar → **New Project**.
3. Enter a project name (e.g. `AutoShorts-Uploader`) and click **Create**.
4. Select your newly created project from the top bar.

---

## Step 2. Enable YouTube Data API v3

1. In the left menu, go to **APIs & Services → Library**.
2. Search for **YouTube Data API v3**.
3. Open it and click **Enable**.

---

## Step 3. Configure the OAuth Consent Screen

1. Go to **APIs & Services → OAuth consent screen** (or **Google Auth Platform → Overview / Branding**).
2. Choose **External** as the user type and click **Create / Get Started**.
3. Fill in the required fields:
   - **App name:** `AutoShorts` (or any name you prefer).
   - **User support email:** your Google email.
   - **Developer contact information:** your Google email.
4. Go to **Data Access / Scopes** → click **Add or Remove Scopes** and add these two scopes:
   - `https://www.googleapis.com/auth/youtube.upload` — upload videos to YouTube;
   - `https://www.googleapis.com/auth/youtube.readonly` — read channel metadata (title, avatar, handle).
5. Go to **Audience / Test users** → click **Add Users** and add **every Google account email** that owns the YouTube channels you want to connect.
   - While the app is in **Testing** mode, only emails listed in **Test users** can sign in.
   - *(Optional)* In `Testing` mode, Google refresh tokens may expire after 7 days. For long-lived tokens without re-authenticating, click **Publish App** (for personal use, Google verification is not required — you can proceed past the "unverified app" warning during login).

---

## Step 4. Create an OAuth 2.0 Client ID & Download `client_secret.json`

1. Go to **APIs & Services → Credentials** (or **Google Auth Platform → Clients**).
2. Click **+ Create Credentials → OAuth client ID**.
3. Select **Application type:** **Web application**.
4. Give it a name, e.g. `AutoShorts Local`.
5. Under **Authorized redirect URIs**, add both local callback URLs:
   ```text
   http://localhost:8000/api/auth/callback
   http://127.0.0.1:8000/api/auth/callback
   ```
6. Click **Create**.
7. Click **Download JSON** to download a file named `client_secret_....json`.
8. Rename it to **`client_secret.json`** and place it inside `youtube-uploader/`:
   ```text
   AutoShorts/
   └── youtube-uploader/
       └── client_secret.json
   ```

---

## Step 5. Connect Your YouTube Channel

1. Launch the studio:
   ```bash
   ./scripts/start_all.sh
   ```
2. Open YouTube Uploader in your browser: [http://localhost:8000](http://localhost:8000) (or the AutoShorts dashboard at [http://localhost:5173](http://localhost:5173)).
3. Click **Add Account / Connect YouTube Account**.
4. Sign in with a Google account from your **Test users** list and select the desired YouTube channel.
   - If Google displays *"Google hasn't verified this app"*, click **Advanced → Go to AutoShorts (unsafe)** → **Continue**.
5. After redirecting back to `localhost:8000`, the channel will appear in the list and its token will be stored locally in `youtube-uploader/storage/accounts/`.

---

## Troubleshooting

| Error | Cause & Fix |
| --- | --- |
| `Error 400: redirect_uri_mismatch` | The exact callback URL (`http://localhost:8000/api/auth/callback` or `http://127.0.0.1:8000/api/auth/callback`) is missing from **Authorized redirect URIs**. Check `localhost` vs `127.0.0.1` and port `8000`. |
| `Error 403: access_denied` | Your Google email was not added to **Test users** in Step 3. |
| `Client secret file not found` | Make sure the file is located at `youtube-uploader/client_secret.json` with that exact filename. |
| `quotaExceeded` | Daily YouTube Data API v3 quota reached (default is 10,000 units/day; one video upload uses ~1,600 units, i.e. ~6 uploads/day per Google Cloud project). |
