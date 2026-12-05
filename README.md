<p align="right">
  <strong>🇬🇧 English</strong> | <a href="README.ru.md">🇷🇺 Русский</a>
</p>

# AutoShorts — Automated YouTube Shorts Studio & Multi-Account Uploader

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-Vite%20+%20Tailwind-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-YouTube%20Data%20API%20v3-009688?logo=fastapi&logoColor=white)
![xAI Grok](https://img.shields.io/badge/xAI-Grok%20API%20Integrated-000000?logo=x&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-22C55E)

An all-in-one local open-source studio for scripting, managing, previewing, scheduling, and publishing YouTube Shorts across multiple channels. The project combines three tightly integrated layers:

1. **xAI Grok Script & Metadata Engine (`scripts/grok_scriptgen.py`)** — generates retention-engineered Shorts scripts, curiosity-gap hooks, seamless loop endings, visual beat sheets, titles, descriptions, and tags via the xAI API (`https://api.x.ai/v1/chat/completions`).
2. **AutoShorts Studio Dashboard (`dashboard/` + `scripts/` + `tools/flow/`)** — a React + Vite + Tailwind web UI for browsing rendered Shorts, editing YouTube metadata, previewing voiceovers/scripts, generating TTS via Lumean, and automating Google Flow.
3. **YouTube Uploader (`youtube-uploader/`)** — a local FastAPI service & REST API (`http://localhost:8000/api/v1`) for multi-account publishing via the official **YouTube Data API v3** (OAuth 2.0 + Resumable Upload).

> **Security:** No API keys, OAuth tokens, `client_secret.json`, or personal channel data are committed to this repository. All secrets are configured locally and ignored via `.gitignore`.

---

## Screenshots

### Studio Dashboard — Videos, Channels & Statuses
![AutoShorts Studio Dashboard](docs/screenshots/dashboard-grid.jpg)

### Video Preview, Multi-Channel Selection & Scheduling
![Video Upload and Scheduling Modal](docs/screenshots/video-upload-modal.jpg)

---

## End-to-End AI Pipeline

```text
  [ Topic / X Trend ]
          │
          ▼
  scripts/grok_scriptgen.py   ──► xAI Grok API (hooks, loop script, visual beats, SEO metadata)
          │
          ▼
  scripts/lumean_tts.py       ──► Voiceover (vo.mp3) + word-level timestamps (words.json)
          │
          ▼
  scripts/register_video.py   ──► AutoShorts Dashboard (preview, edit, schedule)
          │
          ▼
  youtube-uploader (FastAPI)  ──► Multi-Account YouTube Data API v3 (Resumable Upload)
```

---

## Project Structure

```text
AutoShorts/
├── dashboard/                   # Studio Web UI (React + Vite + Tailwind)
├── youtube-uploader/            # YouTube publishing service (FastAPI + YouTube Data API v3)
│   ├── src/                     # API, OAuth 2.0, and Resumable Upload source code
│   ├── docs/API.md              # Uploader REST API reference
│   └── client_secret.json       # <-- Created by you via the guide (NOT committed)
├── scripts/
│   ├── grok_scriptgen.py        # xAI Grok API Shorts script, visual beats & metadata generator
│   ├── start_all.sh             # Launch YouTube Uploader API + Dashboard in one command
│   ├── register_video.py        # Register a finished video into the dashboard
│   └── lumean_tts.py            # Generate voiceovers via Lumean TTS API
├── tools/flow/                  # Google Flow + nodriver automation helpers
├── docs/
│   ├── GOOGLE_OAUTH_SETUP.md    # Step-by-step Google Cloud OAuth 2.0 guide (EN)
│   ├── GOOGLE_OAUTH_SETUP.ru.md # Step-by-step Google Cloud OAuth 2.0 guide (RU)
│   └── screenshots/             # Dashboard screenshots
├── data/                        # Local JSON storage (created automatically)
├── videos/                      # Rendered video folders (<video_id>/final.mp4, ...)
├── .env.example                 # Environment variables template (XAI_API_KEY, LUMEAN_API_KEY)
├── LICENSE                      # MIT License
└── requirements.txt             # Python dependencies for studio scripts
```

---

## Quick Start

### 1. Clone the repository
```bash
git clone https://github.com/milky-viber/AutoShorts.git
cd AutoShorts
```

### 2. Configure API keys (`.env`)
```bash
cp .env.example .env
# Add your XAI_API_KEY (from https://console.x.ai) and LUMEAN_API_KEY
```

### 3. Set up Google Cloud & `client_secret.json`
Follow the step-by-step guide: **[docs/GOOGLE_OAUTH_SETUP.md](docs/GOOGLE_OAUTH_SETUP.md)** (or [Russian version](docs/GOOGLE_OAUTH_SETUP.ru.md)).

Place your downloaded OAuth credentials file at:
```text
youtube-uploader/client_secret.json
```

### 4. Install dependencies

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

### 5. Launch everything in one command
```bash
chmod +x scripts/start_all.sh
./scripts/start_all.sh
```

This starts:
- **YouTube Uploader API** at [http://localhost:8000](http://localhost:8000) (Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs))
- **AutoShorts Dashboard** at [http://localhost:5173](http://localhost:5173)

---

## xAI Grok Integration

Generate a retention-focused Shorts script, 2-second visual beat sheet, and YouTube SEO metadata directly via xAI's Grok API:

```bash
# Dry-run to inspect the structured prompt without spending credits
python3 scripts/grok_scriptgen.py --topic "How the $1M empty website worked" --dry-run

# Generate script.txt + grok_meta.json via xAI Grok API
python3 scripts/grok_scriptgen.py \
  --topic "How the $1M empty website worked" \
  --lang en \
  --duration 35 \
  --out-dir videos/empty-website-1m
```

---

## Registering a Video into the Dashboard

```bash
python3 scripts/register_video.py \
  --id "empty-website-1m" \
  --title "How an Empty Website Made $1,000,000" \
  --description "The story behind the million-dollar pixel page #shorts" \
  --tags "shorts,business,internet" \
  --category 24 \
  --video "/path/to/final.mp4" \
  --thumbnail "/path/to/thumbnail.jpg" \
  --voice "/path/to/vo.mp3" \
  --words "/path/to/words.json" \
  --script "/path/to/script.txt"
```

The video immediately appears in the dashboard with status `ready`, where you can preview it, edit metadata, and publish it to one or more YouTube channels immediately or on a schedule.

---

## Roadmap (xAI Grok & Automation)

- [x] Multi-account YouTube Data API v3 uploader with OAuth 2.0 & resumable uploads
- [x] Unified React Studio Dashboard with video/voice preview & scheduled publishing
- [x] xAI Grok API script, visual beat sheet & SEO metadata generator (`scripts/grok_scriptgen.py`)
- [ ] **Real-Time X Trend Scouting (Grok Live Search):** automatically discover breakout topics on X and convert them into ready-to-render Shorts briefs inside the dashboard
- [ ] **Grok Vision Thumbnail & Frame Critique:** score candidate thumbnails and opening 3-second frames for CTR and visual clarity before publishing
- [ ] **Multi-Language Shorts Localization via Grok:** one-click script adaptation & cultural localization (EN / RU / ES) across regional channels
- [ ] **Hook A/B Scoring & Retention Analytics:** feed YouTube retention metrics back into Grok prompts to iteratively improve opening hooks

---

## License

Released under the [MIT License](LICENSE).
