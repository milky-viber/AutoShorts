<p align="right">
  <a href="README.md">🇬🇧 English</a> | <strong>🇷🇺 Русский</strong>
</p>

# AutoShorts — Студия автоматических YouTube Shorts и мультиаккаунтной выгрузки

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-Vite%20+%20Tailwind-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-YouTube%20Data%20API%20v3-009688?logo=fastapi&logoColor=white)
![xAI Grok](https://img.shields.io/badge/xAI-Grok%20API%20Integrated-000000?logo=x&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-22C55E)

Единая локальная open-source студия для написания сценариев, хранения, предпросмотра, планирования и автоматической публикации YouTube Shorts на несколько каналов. Состоит из трёх связанных модулей:

1. **Генератор сценариев на xAI Grok API (`scripts/grok_scriptgen.py`)** — создаёт сценарии Shorts с сильным хуком, бесшовным лупом, раскадровкой каждые 2 секунды, заголовком, описанием и тегами через официальный API xAI (`https://api.x.ai/v1/chat/completions`).
2. **AutoShorts Dashboard (`dashboard/` + `scripts/` + `tools/flow/`)** — веб-дашборд (React + Vite + Tailwind), скрипты озвучки (Lumean TTS), регистрации роликов и инструменты Google Flow.
3. **YouTube Uploader (`youtube-uploader/`)** — локальный FastAPI-сервис и REST API (`http://localhost:8000/api/v1`) для мультиаккаунтной загрузки видео на YouTube через официальный **YouTube Data API v3** (OAuth 2.0 + Resumable Upload).

> **Безопасность:** в репозитории нет никаких API-ключей, OAuth-токенов, `client_secret.json` и личных данных каналов. Все секреты настраиваются локально и исключены в `.gitignore`.

---

## Скриншоты

### Главный экран студии — ролики, каналы и статусы
![Дашборд AutoShorts](docs/screenshots/dashboard-grid.jpg)

### Карточка ролика — предпросмотр, выбор каналов и отложенная публикация
![Выгрузка и расписание ролика](docs/screenshots/video-upload-modal.jpg)

---

## Сквозной AI-пайплайн

```text
  [ Тема / Тренд из X ]
          │
          ▼
  scripts/grok_scriptgen.py   ──► xAI Grok API (хуки, сценарий-луп, раскадровка, SEO-метаданные)
          │
          ▼
  scripts/lumean_tts.py       ──► Озвучка (vo.mp3) + пословные тайминги (words.json)
          │
          ▼
  scripts/register_video.py   ──► Дашборд AutoShorts (предпросмотр, правка, расписание)
          │
          ▼
  youtube-uploader (FastAPI)  ──► Мультиаккаунтный YouTube Data API v3 (Resumable Upload)
```

---

## Структура проекта

```text
AutoShorts/
├── dashboard/                   # Веб-дашборд студии (React + Vite + Tailwind)
├── youtube-uploader/            # Сервис выгрузки на YouTube (FastAPI + YouTube Data API v3)
│   ├── src/                     # Исходный код API, OAuth 2.0 и Resumable Upload
│   ├── docs/API.md              # Документация REST API загрузчика
│   └── client_secret.json       # <-- Создаётся вами по гайду (НЕ коммитится)
├── scripts/
│   ├── grok_scriptgen.py        # Генерация сценариев и метаданных Shorts через xAI Grok API
│   ├── start_all.sh             # Запуск YouTube Uploader API и дашборда одной командой
│   ├── register_video.py        # Регистрация готового ролика в дашборд
│   └── lumean_tts.py            # Генерация озвучки через Lumean TTS API
├── tools/flow/                  # Инструменты автоматизации Google Flow + nodriver
├── docs/
│   ├── GOOGLE_OAUTH_SETUP.md    # Гайд по Google Cloud OAuth 2.0 (EN)
│   ├── GOOGLE_OAUTH_SETUP.ru.md # Гайд по Google Cloud OAuth 2.0 (RU)
│   └── screenshots/             # Скриншоты интерфейса
├── data/                        # Локальное JSON-хранилище (создаётся автоматически)
├── videos/                      # Папки готовых роликов (<video_id>/final.mp4, ...)
├── .env.example                 # Пример переменных окружения (XAI_API_KEY, LUMEAN_API_KEY)
├── LICENSE                      # Лицензия MIT
└── requirements.txt             # Зависимости Python для инструментов
```

---

## Быстрый старт

### 1. Клонируй репозиторий
```bash
git clone https://github.com/milky-viber/AutoShorts.git
cd AutoShorts
```

### 2. Настрой API-ключи (`.env`)
```bash
cp .env.example .env
# Укажи свой XAI_API_KEY (из https://console.x.ai) и LUMEAN_API_KEY
```

### 3. Настрой приложение в Google Cloud (`client_secret.json`)
Следуй пошаговой инструкции: **[docs/GOOGLE_OAUTH_SETUP.ru.md](docs/GOOGLE_OAUTH_SETUP.ru.md)** (или [English version](docs/GOOGLE_OAUTH_SETUP.md)).

Положи скачанный файл по пути:
```text
youtube-uploader/client_secret.json
```

### 4. Установи зависимости

**YouTube Uploader (Python):**
```bash
cd youtube-uploader
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cd ..
```

**Дашборд (Node.js):**
```bash
cd dashboard
npm install
cd ..
```

### 5. Запусти студию одной командой
```bash
chmod +x scripts/start_all.sh
./scripts/start_all.sh
```

Скрипт поднимет:
- **YouTube Uploader API** на [http://localhost:8000](http://localhost:8000) (Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs))
- **Дашборд AutoShorts** на [http://localhost:5173](http://localhost:5173)

---

## Интеграция с xAI Grok API

Генерация сценария Shorts с хуком, раскадровкой и метаданными через Grok:

```bash
# Предпросмотр промпта без траты кредитов API
python3 scripts/grok_scriptgen.py --topic "Как пустой сайт заработал $1 млн" --lang ru --dry-run

# Генерация script.txt и grok_meta.json через xAI Grok API
python3 scripts/grok_scriptgen.py \
  --topic "Как пустой сайт заработал $1 млн" \
  --lang ru \
  --duration 35 \
  --out-dir videos/empty-website-1m
```

---

## Регистрация готового ролика в дашборд

```bash
python3 scripts/register_video.py \
  --id "empty-website-1m" \
  --title "Как пустой сайт заработал $1 000 000" \
  --description "История самой необычной интернет-сделки #shorts" \
  --tags "shorts,бизнес,история" \
  --category 24 \
  --video "/path/to/final.mp4" \
  --thumbnail "/path/to/thumbnail.jpg" \
  --voice "/path/to/vo.mp3" \
  --words "/path/to/words.json" \
  --script "/path/to/script.txt"
```

---

## Roadmap (xAI Grok и автоматизация)

- [x] Мультиаккаунтный загрузчик на YouTube Data API v3 (OAuth 2.0 + Resumable Upload)
- [x] Единый React-дашборд с предпросмотром видео/озвучки и отложенной публикацией
- [x] Генератор сценариев, раскадровки и метаданных на xAI Grok API (`scripts/grok_scriptgen.py`)
- [ ] **Поиск трендов X в реальном времени (Grok Live Search):** автоматический сбор горячих тем в X и превращение их в брифы для Shorts прямо в дашборде
- [ ] **Оценка обложек и первых 3 секунд через Grok Vision:** автоматический разбор CTR и читаемости кадра до публикации
- [ ] **Мультиязычная локализация Shorts через Grok:** адаптация сценариев (EN / RU / ES) под региональные каналы в один клик
- [ ] **A/B-оценка хуков и обратная связь по удержанию:** передача метрик удержания YouTube обратно в промпты Grok

---

## Лицензия

Проект распространяется по лицензии [MIT](LICENSE).
