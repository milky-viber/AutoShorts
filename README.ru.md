<p align="right">
  <a href="README.md">🇬🇧 English</a> | <strong>🇷🇺 Русский</strong>
</p>

# AutoShorts — Студия автоматических YouTube Shorts и мультиаккаунтной выгрузки

Единое локальное рабочее пространство для производства, хранения, предпросмотра и автоматической публикации YouTube Shorts. Состоит из двух связанных компонентов:

1. **AutoShorts Dashboard (`dashboard/` + `scripts/` + `tools/flow/`)** — веб-дашборд (React + Vite + Tailwind), скрипты озвучки (Lumean TTS), регистрации роликов и инструменты Google Flow.
2. **YouTube Uploader (`youtube-uploader/`)** — локальный FastAPI-сервис и REST API (`http://localhost:8000/api/v1`) для мультиаккаунтной загрузки видео на YouTube через официальный **YouTube Data API v3** (OAuth 2.0 + Resumable Upload).

> **Безопасность:** в репозитории нет никаких API-ключей, OAuth-токенов, `client_secret.json` и личных данных каналов. Все секреты настраиваются локально и исключены в `.gitignore`.

---

## Скриншоты

### Главный экран студии — ролики, каналы и статусы
![Дашборд AutoShorts](docs/screenshots/dashboard-grid.jpg)

### Карточка ролика — предпросмотр, выбор каналов и отложенная публикация
![Выгрузка и расписание ролика](docs/screenshots/video-upload-modal.jpg)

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
├── .env.example                 # Пример файла переменных окружения
└── requirements.txt             # Зависимости Python для инструментов
```

---

## Быстрый старт

### 1. Клонируй репозиторий
```bash
git clone https://github.com/milky-viber/AutoShorts.git
cd AutoShorts
```

### 2. Настрой приложение в Google Cloud (`client_secret.json`)
Следуй пошаговой инструкции: **[docs/GOOGLE_OAUTH_SETUP.ru.md](docs/GOOGLE_OAUTH_SETUP.ru.md)** (или [English version](docs/GOOGLE_OAUTH_SETUP.md)).

В результате у тебя должен появиться файл:
```text
youtube-uploader/client_secret.json
```

### 3. Установи зависимости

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

**Опционально — переменные окружения (для Lumean TTS):**
```bash
cp .env.example .env
# Укажи свой LUMEAN_API_KEY в .env
```

### 4. Запусти студию одной командой
```bash
chmod +x scripts/start_all.sh
./scripts/start_all.sh
```

Скрипт поднимет:
- **YouTube Uploader API** на [http://localhost:8000](http://localhost:8000) (Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs))
- **Дашборд AutoShorts** на [http://localhost:5173](http://localhost:5173)

---

## Регистрация готового ролика в дашборд

```bash
python3 scripts/register_video.py \
  --id "my-short-01" \
  --title "Заголовок ролика" \
  --description "Описание и хэштеги" \
  --tags "shorts,video" \
  --category 24 \
  --video "/path/to/final.mp4" \
  --thumbnail "/path/to/thumbnail.jpg" \
  --voice "/path/to/vo.mp3" \
  --words "/path/to/words.json" \
  --script "/path/to/script.txt"
```

После регистрации ролик сразу появится в дашборде со статусом `ready` — его можно просмотреть, отредактировать метаданные и выгрузить на YouTube (мгновенно или по расписанию).
