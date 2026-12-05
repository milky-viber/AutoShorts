<p align="right">
  <strong>🇬🇧 English</strong> | <a href="README.ru.md">🇷🇺 Русский</a>
</p>

# AutoShorts — Automated YouTube Shorts Studio & Multi-Account Uploader

An all-in-one local studio for managing, previewing, scheduling, and publishing YouTube Shorts across multiple channels. The project combines two components:

1. **AutoShorts Dashboard (`dashboard/` + `scripts/` + `tools/flow/`)** — a React + Vite + Tailwind web studio for browsing videos, editing metadata, previewing voiceovers/scripts, generating TTS via Lumean, and automating Google Flow.
2. **YouTube Uploader (`youtube-uploader/`)** — a local FastAPI service & REST API (`http://localhost:8000/api/v1`) for multi-account publishing via the official **YouTube Data API v3** (OAuth 2.0 + Resumable Upload).

> **Security:** No API keys, OAuth tokens, `client_secret.json`, or personal channel data are included in this repository. All secrets are configured locally and ignored via `.gitignore`.

---

## Screenshots

### Studio Dashboard — Videos, Channels & Statuses
![AutoShorts Studio Dashboard](docs/screenshots/dashboard-grid.jpg)

### Video Preview, Multi-Channel Selection & Scheduling
![Video Upload and Scheduling Modal](docs/screenshots/video-upload-modal.jpg)

---

## Project Structure

```text
AutoShorts/
├── dashboard/                  # Studio Web UI (React + Vite + Tailwind)
├── youtube-uploader/           # YouTube publishing service (FastAPI + YouTube Data API v3)
│   ├── src/                    # API, OAuth 2.0, and Resumable Upload source code
│   ├── docs/API.md             # Uploader REST API reference
│   └── client_secret.json      # <-- Created by you via the guide (NOT committed)
├── scripts/
│   ├── start_all.sh            # Launch YouTube Uploader API + Dashboard in one command
│   ├── register_video.py       # Register a finished video into the dashboard
│   └── lumean_tts.py           # Generate voiceovers via Lumean TTS API
├── tools/flow/                 # Google Flow + nodriver automation helpers
├── docs/
│   ├── GOOGLE_OAUTH_SETUP.md   # Step-by-step Google Cloud OAuth 2.0 guide (EN)
│   ├── GOOGLE_OAUTH_SETUP.ru.md# Step-by-step Google Cloud OAuth 2.0 guide (RU)
│   └── screenshots/            # Dashboard screenshots
├── data/                       # Local JSON storage (created automatically)
├── videos/                     # Rendered video folders (<video_id>/final.mp4, ...)
├── .env.example                # Environment variables template
└── requirements.txt            # Python dependencies for studio scripts
```

---

## Quick Start

### 1. Clone the repository
```bash
git clone https://github.com/milky-viber/AutoShorts.git
cd AutoShorts
```

### 2. Set up Google Cloud & `client_secret.json`
Follow the step-by-step guide: **[docs/GOOGLE_OAUTH_SETUP.md](docs/GOOGLE_OAUTH_SETUP.md)** (or [Russian version](docs/GOOGLE_OAUTH_SETUP.ru.md)).

When finished, place your downloaded credentials file at:
```text
youtube-uploader/client_secret.json
```

### 3. Install dependencies

**YouTube Uploader (Python):**
```bash
cd youtube-uploader
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cd ..
```

**Dashboard (Node.js):**
```bash
cd dashboard
npm install
cd ..
```

**Optional — Environment variables (for Lumean TTS):**
```bash
cp .env.example .env
# Add your LUMEAN_API_KEY inside .env
```

### 4. Launch everything in one command
```bash
chmod +x scripts/start_all.sh
./scripts/start_all.sh
```

This starts:
- **YouTube Uploader API** at [http://localhost:8000](http://localhost:8000) (Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs))
- **AutoShorts Dashboard** at [http://localhost:5173](http://localhost:5173)

---

## Registering a Video into the Dashboard

```bash
python3 scripts/register_video.py \
  --id "my-short-01" \
  --title "Video Title" \
  --description "Description and #shorts" \
  --tags "shorts,video" \
  --category 24 \
  --video "/path/to/final.mp4" \
  --thumbnail "/path/to/thumbnail.jpg" \
  --voice "/path/to/vo.mp3" \
  --words "/path/to/words.json" \
  --script "/path/to/script.txt"
```

The video will immediately appear in the dashboard with status `ready`, where you can preview it, edit metadata, and publish it to one or more YouTube channels immediately or on a schedule.
