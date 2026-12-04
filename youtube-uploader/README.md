# YouTube Studio Hub (Мультиаккаунтный загрузчик & REST API)

Инструмент, интерактивный веб-дашборд и полноценный REST API для управления несколькими YouTube-каналами и выгрузки видео через официальный **YouTube Data API v3** с поддержкой протокола возобновляемой загрузки (Resumable Upload).

---

## Ключевые возможности

- **Категория по умолчанию:** **Игры / Gaming (ID: 20)** во всех формах публикации и API.
- **Поддержка нескольких аккаунтов (Multi-Account):**
  - Подключение неограниченного числа YouTube-каналов через Google OAuth 2.0.
  - Автоматическое сохранение токенов с фоновым обновлением (`refresh_token`).
  - Отображение аватара, названия канала, хэндла, количества подписчиков и видео.
  - Быстрое переключение между каналами и отвязка ненужных.
- **Интерактивный веб-дашборд:**
  - Drag & drop видеофайлов любого размера.
  - Задание названия, описания, тегов, категории, статуса доступа (`private`, `unlisted`, `public`), флага COPPA (видео для детей) и загрузка обложки (thumbnail).
  - Индикатор выгрузки в реальном времени с прогресс-баром, объемом переданных мегабайт и прямой ссылкой на опубликованное видео.
  - Журнал истории загрузок с переходами к просмотру на YouTube.
  - Дизайн по стандартам: строго векторные SVG-иконки Lucide, концентрические скругления, микроанимации `active:scale-[0.96]`, `tabular-nums` для числовых данных.
- **REST API и документация:**
  - Эндпоинты `/api/v1/upload`, `/api/v1/accounts`, `/api/v1/categories`, `/api/v1/history`.
  - Интерактивный **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
  - Подробное руководство со скриптами на Python, cURL и JS: [docs/API.md](docs/API.md)
- **CLI-режим:**
  - Возможность управления каналами и скриптовой выгрузки видео прямо из терминала.

---

## Структура проекта

```text
├── docs/                  # Документация проекта
│   └── API.md             # Полное руководство по REST API с примерами на Python, JS, cURL
├── storage/               # Хранилище данных (токены каналов, журнал, временные загрузки)
│   ├── accounts/          # Токены авторизации отдельных аккаунтов (*.json)
│   ├── uploads/           # Временные файлы при загрузке
│   └── app_data.json      # Профили подключенных каналов и история
├── src/
│   ├── auth/              # Менеджер аккаунтов и OAuth 2.0
│   │   ├── account_manager.py
│   │   └── authenticator.py
│   ├── cli/               # Консольный интерфейс (CLI)
│   │   └── parser.py
│   ├── config/            # Настройки, пути и категории YouTube
│   │   └── settings.py
│   ├── server/            # FastAPI веб-сервер и фоновые задачи
│   │   └── app.py
│   ├── uploader/          # Модуль Resumable Upload на YouTube
│   │   └── youtube_uploader.py
│   └── web/               # Веб-дашборд
│       └── index.html
├── client_secret.json     # Ключи OAuth 2.0 (Google Cloud Console)
├── .env.example           # Пример конфигурации окружения
├── .gitignore             # Исключение токенов, кэша и видеофайлов
├── requirements.txt       # Зависимости Python
└── README.md              # Документация
```

---

## Быстрый старт

### 1. Установка окружения
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Запуск веб-дашборда
```bash
./venv/bin/python3 -m src.main server
```
Откройте браузер по адресу: **[http://localhost:8000](http://localhost:8000)**.
Интерактивная документация REST API доступна по адресу: **[http://localhost:8000/docs](http://localhost:8000/docs)**.

---

## Использование через консоль (CLI)

### Просмотр списка подключенных каналов:
```bash
./venv/bin/python3 -m src.main accounts
```

### Загрузка игрового видео:
```bash
./venv/bin/python3 -m src.main upload \
  --file "/path/to/gameplay.mp4" \
  --title "Minecraft Прохождение #1" \
  --description "Новый летсплей!" \
  --privacy "unlisted" \
  --tags "minecraft,gaming,letsplay" \
  --category 20
```

Полная спецификация REST API и примеры скриптов интеграции находятся в [docs/API.md](docs/API.md).
