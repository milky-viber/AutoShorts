# Документация REST API: YouTube Studio Hub

REST API позволяет программно управлять привязанными YouTube-каналами, получать справочники категорий, автоматически выгружать одно и то же видео на **один или сразу несколько каналов одновременно**, управлять отложенными публикациями и заменять обложки.

- **Базовый URL:** `http://localhost:8000` (или `http://127.0.0.1:8000`)
- **Интерактивная документация (Swagger UI):** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Альтернативная документация (ReDoc):** [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## 1. Параметры по умолчанию

- **Категория:** `20` — **Gaming (Игры)**
- **Статус доступа (Privacy):** `private` (Ограниченный доступ)
- **Флаг COPPA (made_for_kids):** `false`

---

## 2. Справочник эндпоинтов

### 2.1. Получить список подключенных каналов
Возвращает массив всех авторизованных YouTube-аккаунтов.

```http
GET /api/v1/accounts
```

#### Пример ответа (`200 OK`):
```json
[
  {
    "account_id": "UCxxxxxxxxxxxxxxxxxxxxxx",
    "channel_id": "UCxxxxxxxxxxxxxxxxxxxxxx",
    "title": "НЕИЗВЕДАННОЕ",
    "custom_url": "@неизведанное-911",
    "avatar_url": "https://yt3.ggpht.com/...",
    "subscriber_count": "2",
    "video_count": "3",
    "has_token": true
  }
]
```

---

### 2.2. Выгрузка видео на YouTube (Одиночная или Мультиканальная)
Запускает асинхронную возобновляемую загрузку видео на **один или несколько выбранных каналов одновременно**. Видео загружается на сервер один раз и параллельно передается в YouTube API каждого канала.

```http
POST /api/v1/upload
Content-Type: multipart/form-data
```

#### Параметры запроса (`multipart/form-data`):

| Поле | Тип | Обязательный | По умолчанию | Описание |
| :--- | :--- | :---: | :---: | :--- |
| `video_file` | File | **Да** | — | Видеофайл (MP4, MOV, AVI, MKV, WebM) |
| `title` | String | **Да** | — | Заголовок видео на YouTube |
| `account_ids` | String | Нет | *Первый канал* | **Список ID каналов через запятую** (например: `UC1,UC2,UC3`). Если не передан — берется первый подключенный |
| `description` | String | Нет | `""` | Описание ролика, ссылки, таймкоды |
| `tags` | String | Нет | `""` | Теги через запятую (например: `gaming, letsplay`) |
| `category_id` | String | Нет | `"20"` | Числовой ID категории (**20 = Gaming / Игры**) |
| `privacy_status` | String | Нет | `"private"` | `private`, `unlisted` или `public` |
| `publish_at` | String | Нет | `null` | **Отложенная публикация** (ISO 8601: `2026-11-20T18:00:00Z`). До наступления даты видео остается приватным |
| `thumbnail_file` | File | Нет | `null` | Изображение обложки (JPEG или PNG). Устанавливается после проверки завершения обработки YouTube |
| `made_for_kids` | Boolean | Нет | `false` | Флаг COPPA (контент специально для детей) |

#### Пример ответа при мультиканальной выгрузке (`200 OK`):
```json
{
  "status": "started",
  "batch_id": "4a7f052e-ec5a-4b95-a46c-e66fa6443c68",
  "total_channels": 2,
  "tasks": [
    {
      "task_id": "893c5c11-9a70-4f9e-a89e-4a6c888d3f74",
      "account_id": "UCxxxxxxxxxxxxxxxxxxxxxx",
      "channel_title": "НЕИЗВЕДАННОЕ",
      "avatar_url": "https://yt3.ggpht.com/..."
    },
    {
      "task_id": "fa2f641c-3b95-46aa-bd28-2efc464c802b",
      "account_id": "UCyyyyyyyyyyyyyyyyyyyyyy",
      "channel_title": "Банановый Спецназ",
      "avatar_url": "https://yt3.ggpht.com/..."
    }
  ],
  "category_id": "20",
  "privacy_status": "private",
  "publish_at": null
}
```

---

### 2.3. Сводный статус мультиканальной выгрузки (Batch Status)
Опрос состояния выполнения пакетной выгрузки по всем каналам сразу.

```http
GET /api/v1/batch/{batch_id}/status
```

#### Пример ответа (`200 OK`):
```json
{
  "batch_id": "4a7f052e-ec5a-4b95-a46c-e66fa6443c68",
  "total_channels": 2,
  "all_completed": false,
  "all_success": false,
  "tasks": [
    {
      "task_id": "893c5c11-9a70-4f9e-a89e-4a6c888d3f74",
      "account_id": "UCxxxxxxxxxxxxxxxxxxxxxx",
      "channel_title": "НЕИЗВЕДАННОЕ",
      "status": "completed",
      "progress": 100.0,
      "video_id": "W67rlyYPDJs",
      "url": "https://www.youtube.com/watch?v=W67rlyYPDJs"
    },
    {
      "task_id": "fa2f641c-3b95-46aa-bd28-2efc464c802b",
      "account_id": "UCyyyyyyyyyyyyyyyyyyyyyy",
      "channel_title": "Банановый Спецназ",
      "status": "uploading",
      "progress": 68.4,
      "video_id": null,
      "url": null
    }
  ]
}
```

---

### 2.4. Статус одиночной задачи
Опрос состояния конкретной задачи загрузки.

```http
GET /api/v1/upload/{task_id}/status
```

---

### 2.5. Установка или замена обложки к существующему видео
Позволяет в любой момент прикрепить или обновить обложку к любому ролику на YouTube.

```http
POST /api/v1/videos/{video_id}/thumbnail
Content-Type: multipart/form-data
```

---

### 2.6. История выгрузок
Возвращает список последних загруженных видео с прямыми ссылками.

```http
GET /api/v1/history
```

---

## 3. Примеры использования

### Вариант 1: cURL (Выгрузка на 2 канала одновременно)

```bash
curl -X POST http://localhost:8000/api/v1/upload \
  -F "video_file=@/path/to/gameplay.mp4" \
  -F "title=Новый эпичный летсплей #1" \
  -F "account_ids=UCxxxxxxxxxxxxxxxxxxxxxx,UCyyyyyyyyyyyyyyyyyyyyyy" \
  -F "category_id=20" \
  -F "privacy_status=public" \
  -F "thumbnail_file=@/path/to/cover.jpg"

# В ответе вернется: {"status":"started","batch_id":"<BATCH_UUID>", ...}

# Проверка сводного статуса всех каналов:
curl http://localhost:8000/api/v1/batch/<BATCH_UUID>/status
```

---

### Вариант 2: Python (Мультиканальная загрузка с поллингом)

```python
import time
import requests

API_URL = "http://localhost:8000/api/v1"

# 1. Получаем список каналов
accounts = requests.get(f"{API_URL}/accounts").json()
channel_ids = [acc["account_id"] for acc in accounts[:2]] # Берем первые 2 канала

# 2. Запускаем одновременную выгрузку
files = {
    "video_file": open("gameplay.mp4", "rb"),
    "thumbnail_file": open("cover.jpg", "rb"),
}
data = {
    "title": "Синхронный релиз на всех каналах!",
    "description": "Смотрите наше новое видео!",
    "account_ids": ",".join(channel_ids),
    "category_id": "20",
    "privacy_status": "unlisted",
}

res = requests.post(f"{API_URL}/upload", files=files, data=data).json()
batch_id = res["batch_id"]
print(f"Пакет запущен! Batch ID: {batch_id}, каналов: {res['total_channels']}")

# 3. Отслеживаем общий прогресс
while True:
    status_data = requests.get(f"{API_URL}/batch/{batch_id}/status").json()
    
    for task in status_data["tasks"]:
        print(f"Канал [{task['channel_title']}]: {task.get('progress', 0)}% [{task.get('status')}]")

    if status_data["all_completed"]:
        print("\nВсе каналы завершили выгрузку!")
        for task in status_data["tasks"]:
            print(f"- {task['channel_title']}: {task.get('url')}")
        break

    time.sleep(2)
```
