"""FastAPI web server providing REST API and dashboard for YouTube Multi-Account Uploader."""
import shutil
import uuid
import threading
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.auth.account_manager import AccountManager
from src.config.settings import (
    BASE_DIR,
    CLIENT_SECRET_FILE,
    DEFAULT_CATEGORY_ID,
    DEFAULT_PRIVACY_STATUS,
    UPLOADS_DIR,
    VALID_PRIVACY_STATUSES,
    YOUTUBE_CATEGORIES,
)
from src.uploader.youtube_uploader import YouTubeUploader, parse_publish_at

app = FastAPI(
    title="YouTube Multi-Account Studio API",
    description=(
        "REST API для управления несколькими YouTube-каналами и одновременной выгрузки видео на несколько каналов "
        "с поддержкой метаданных (категория, теги, описание, приватность, обложки), "
        "**отложенной публикации (scheduled publish)**, гарантированной установки превью и протокола Resumable Upload.\n\n"
        "**Категория по умолчанию:** `20` (Gaming / Игры)."
    ),
    version="1.3.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

account_manager = AccountManager()

# Mount static directory
STATIC_DIR = BASE_DIR / "src" / "web" / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# In-memory store for active upload tasks and batches
upload_tasks: dict[str, dict[str, Any]] = {}
batch_tasks: dict[str, dict[str, Any]] = {}
tasks_lock = threading.Lock()


# ---------------------------------------------------------------------------
# UI Dashboard
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def serve_dashboard():
    """Serves the main interactive dashboard."""
    html_file = BASE_DIR / "src" / "web" / "index.html"
    if not html_file.exists():
        raise HTTPException(status_code=404, detail="Dashboard UI file not found")
    with open(html_file, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


# ---------------------------------------------------------------------------
# System & Categories API
# ---------------------------------------------------------------------------

@app.get(
    "/api/v1/status",
    tags=["System & Config"],
    summary="Статус конфигурации системы",
    description="Проверяет наличие файла `client_secret.json` и количество привязанных каналов.",
)
@app.get("/api/status", include_in_schema=False)
async def get_system_status():
    accounts = account_manager.list_accounts()
    return {
        "is_configured": CLIENT_SECRET_FILE.exists(),
        "client_secret_path": str(CLIENT_SECRET_FILE),
        "accounts_count": len(accounts),
        "default_category_id": DEFAULT_CATEGORY_ID,
        "default_privacy_status": DEFAULT_PRIVACY_STATUS,
    }


@app.get(
    "/api/v1/categories",
    tags=["System & Config"],
    summary="Список категорий YouTube",
    description="Возвращает справочник категорий YouTube с их числовыми идентификаторами (ID).",
)
@app.get("/api/categories", include_in_schema=False)
async def get_categories():
    return {
        "default_category_id": DEFAULT_CATEGORY_ID,
        "categories": YOUTUBE_CATEGORIES,
    }


# ---------------------------------------------------------------------------
# Accounts & OAuth API
# ---------------------------------------------------------------------------

@app.get(
    "/api/v1/accounts",
    tags=["Accounts"],
    summary="Список подключенных YouTube каналов",
    description="Возвращает список всех авторизованных каналов (название, ID, хэндл, статистика).",
)
@app.get("/api/accounts", include_in_schema=False)
async def list_accounts():
    return account_manager.list_accounts()


@app.get(
    "/api/auth/login",
    tags=["Accounts"],
    summary="Инициализация OAuth 2.0 авторизации",
    description="Генерирует ссылку и перенаправляет пользователя на страницу входа Google.",
)
async def start_oauth(request: Request):
    if not CLIENT_SECRET_FILE.exists():
        raise HTTPException(
            status_code=400,
            detail=f"client_secret.json was not found at {CLIENT_SECRET_FILE.resolve()}. "
                   "Please put your Google Cloud OAuth 2.0 Client credentials file there."
        )

    base_url = str(request.base_url).rstrip("/")
    redirect_uri = f"{base_url}/api/auth/callback"
    auth_url = account_manager.generate_auth_url(redirect_uri=redirect_uri)
    return RedirectResponse(auth_url)


@app.get("/api/auth/callback", include_in_schema=False)
async def oauth_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
):
    """Handles OAuth callback and saves channel credentials."""
    if error:
        return RedirectResponse(url=f"/?auth_error={error}")

    if not code:
        return RedirectResponse(url="/?auth_error=No+code+provided")

    base_url = str(request.base_url).rstrip("/")
    redirect_uri = f"{base_url}/api/auth/callback"

    try:
        account_info = account_manager.handle_oauth_callback(
            code=code,
            redirect_uri=redirect_uri,
            state=state,
        )
        channel_title = account_info.get("title", "Channel")
        return RedirectResponse(url=f"/?auth_success={channel_title}")
    except Exception as exc:
        return RedirectResponse(url=f"/?auth_error={str(exc)}")


@app.delete(
    "/api/v1/accounts/{account_id}",
    tags=["Accounts"],
    summary="Отвязать канал",
    description="Удаляет сохраненный токен и профиль указанного YouTube-канала.",
)
@app.delete("/api/accounts/{account_id}", include_in_schema=False)
async def delete_account(account_id: str):
    success = account_manager.delete_account(account_id)
    if not success:
        raise HTTPException(status_code=404, detail="Account not found")
    return {"status": "success", "account_id": account_id}


# ---------------------------------------------------------------------------
# Video Upload API (Single & Multi-Account)
# ---------------------------------------------------------------------------

def _run_channel_upload(
    batch_id: str,
    task_id: str,
    account_id: str,
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    category_id: str,
    privacy_status: str,
    thumbnail_path: Optional[Path],
    made_for_kids: bool,
    publish_at: Optional[str],
    cleanup_callback: Optional[Any] = None,
):
    """Executes YouTube upload for a single channel in a thread."""
    try:
        service = account_manager.get_authenticated_service(account_id)
        uploader = YouTubeUploader(service=service)

        def on_progress(bytes_sent: int, total_bytes: int, pct: float):
            with tasks_lock:
                if task_id in upload_tasks:
                    upload_tasks[task_id].update({
                        "bytes_sent": bytes_sent,
                        "total_bytes": total_bytes,
                        "progress": round(pct, 1),
                        "status": "uploading",
                        "status_message": "Передача блоков данных на серверы YouTube",
                    })

        def on_status_change(message: str):
            with tasks_lock:
                if task_id in upload_tasks:
                    upload_tasks[task_id].update({
                        "status": "processing_thumbnail",
                        "status_message": message,
                    })

        result = uploader.upload_video(
            file_path=video_path,
            title=title,
            description=description,
            tags=tags,
            category_id=category_id,
            privacy_status=privacy_status,
            thumbnail_path=thumbnail_path,
            made_for_kids=made_for_kids,
            publish_at=publish_at,
            progress_callback=on_progress,
            status_callback=on_status_change,
        )

        account = account_manager.get_account(account_id)
        channel_title = account.get("title", "Unknown") if account else "Unknown"

        history_item = {
            "task_id": task_id,
            "batch_id": batch_id,
            "account_id": account_id,
            "channel_title": channel_title,
            "video_id": result["video_id"],
            "url": result["url"],
            "title": title,
            "privacy_status": result["privacy_status"],
            "publish_at": result.get("publish_at"),
            "category_id": category_id,
            "thumbnail_uploaded": result["thumbnail_uploaded"],
        }
        account_manager.log_upload(history_item)

        with tasks_lock:
            if task_id in upload_tasks:
                upload_tasks[task_id].update({
                    "status": "completed",
                    "progress": 100.0,
                    "video_id": result["video_id"],
                    "url": result["url"],
                    "publish_at": result.get("publish_at"),
                    "thumbnail_uploaded": result["thumbnail_uploaded"],
                    "status_message": "Видео опубликовано и превью установлено!",
                    "error": None,
                })

    except Exception as exc:
        with tasks_lock:
            if task_id in upload_tasks:
                upload_tasks[task_id].update({
                    "status": "failed",
                    "error": str(exc),
                    "status_message": f"Ошибка: {str(exc)}",
                })
    finally:
        if cleanup_callback:
            cleanup_callback()


@app.post(
    "/api/v1/upload",
    tags=["Upload"],
    summary="Выгрузка видео на YouTube (на один или несколько каналов)",
    description=(
        "Принимает видеофайл и метаданные, запускает процесс фоновой возобновляемой загрузки "
        "сразу на **один или несколько выбранных каналов одновременно**.\n\n"
        "- **account_ids**: Список ID каналов через запятую (например: `UC1,UC2`). Если не указан — берется первый канал.\n"
        "- **category_id**: ID категории YouTube (по умолчанию `20` — Gaming / Игры).\n"
        "- **privacy_status**: `private`, `unlisted` или `public` (по умолчанию `private`).\n"
        "- **publish_at**: Дата и время отложенной публикации (ISO 8601 в UTC или локальном формате).\n"
        "- **thumbnail_file**: Изображение обложки. Устанавливается после проверки завершения транскодирования на каждом канале."
    ),
)
@app.post("/api/upload", include_in_schema=False)
async def start_upload(
    video_file: UploadFile = File(..., description="Видеофайл (MP4, MOV, AVI, WebM, MKV)"),
    title: str = Form(..., description="Название видео на YouTube"),
    account_ids: Optional[str] = Form(None, description="Список ID каналов через запятую (или один ID)"),
    account_id: Optional[str] = Form(None, description="Альтернативный одиночный ID канала"),
    description: str = Form("", description="Описание ролика, таймкоды, ссылки"),
    tags: str = Form("", description="Теги через запятую (например: gaming, walkthrough)"),
    category_id: str = Form(DEFAULT_CATEGORY_ID, description="Числовой ID категории (по умолчанию 20 - Gaming)"),
    privacy_status: str = Form(DEFAULT_PRIVACY_STATUS, description="private | unlisted | public"),
    publish_at: Optional[str] = Form(None, description="Дата и время отложенной публикации (ISO 8601)"),
    made_for_kids: bool = Form(False, description="Флаг COPPA (видео специально для детей)"),
    thumbnail_file: Optional[UploadFile] = File(None, description="Обложка ролика (JPEG или PNG)"),
):
    accounts = account_manager.list_accounts()
    if not accounts:
        raise HTTPException(
            status_code=400,
            detail="No connected YouTube accounts found. Please connect an account first.",
        )

    # Parse target accounts
    selected_ids = []
    raw_ids = account_ids or account_id
    if raw_ids:
        selected_ids = [acc.strip() for acc in raw_ids.split(",") if acc.strip()]

    if not selected_ids:
        # Default to first connected account
        selected_ids = [accounts[0]["account_id"]]

    # Validate accounts exist
    all_acc_ids = {a["account_id"]: a for a in accounts}
    target_accounts = []
    for acc_id in selected_ids:
        if acc_id not in all_acc_ids:
            raise HTTPException(
                status_code=400,
                detail=f"Account '{acc_id}' not found. Available accounts: {list(all_acc_ids.keys())}",
            )
        target_accounts.append(all_acc_ids[acc_id])

    norm_privacy = privacy_status.lower().strip()
    if norm_privacy not in VALID_PRIVACY_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid privacy_status '{privacy_status}'. Allowed: {VALID_PRIVACY_STATUSES}",
        )

    formatted_publish_at = None
    if publish_at and publish_at.strip():
        try:
            formatted_publish_at = parse_publish_at(publish_at)
            norm_privacy = "private"
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err))

    batch_id = str(uuid.uuid4())
    temp_dir = UPLOADS_DIR / batch_id
    temp_dir.mkdir(parents=True, exist_ok=True)

    # Save video file once
    video_dest = temp_dir / (video_file.filename or f"{batch_id}.mp4")
    with open(video_dest, "wb") as f_out:
        shutil.copyfileobj(video_file.file, f_out)

    # Save thumbnail if provided
    thumb_dest: Optional[Path] = None
    if thumbnail_file and thumbnail_file.filename:
        thumb_dest = temp_dir / thumbnail_file.filename
        with open(thumb_dest, "wb") as f_out:
            shutil.copyfileobj(thumbnail_file.file, f_out)

    parsed_tags = [t.strip() for t in tags.split(",") if t.strip()] if tags else []

    file_size = video_dest.stat().st_size
    tasks_info = []
    active_counter = len(target_accounts)
    cleanup_lock = threading.Lock()

    def make_cleanup():
        nonlocal active_counter
        with cleanup_lock:
            active_counter -= 1
            if active_counter <= 0:
                try:
                    if video_dest.exists():
                        video_dest.unlink()
                    if thumb_dest and thumb_dest.exists():
                        thumb_dest.unlink()
                    if temp_dir.exists():
                        temp_dir.rmdir()
                except OSError:
                    pass

    # Launch parallel uploads for each channel
    for acc in target_accounts:
        task_id = str(uuid.uuid4())
        acc_id = acc["account_id"]

        with tasks_lock:
            upload_tasks[task_id] = {
                "task_id": task_id,
                "batch_id": batch_id,
                "account_id": acc_id,
                "channel_title": acc.get("title", "Channel"),
                "avatar_url": acc.get("avatar_url", ""),
                "title": title,
                "category_id": category_id,
                "privacy_status": norm_privacy,
                "publish_at": formatted_publish_at,
                "status": "queued",
                "progress": 0.0,
                "bytes_sent": 0,
                "total_bytes": file_size,
                "video_id": None,
                "url": None,
                "status_message": "В очереди на загрузку",
                "error": None,
            }

        tasks_info.append({
            "task_id": task_id,
            "account_id": acc_id,
            "channel_title": acc.get("title", "Channel"),
            "avatar_url": acc.get("avatar_url", ""),
        })

        thread = threading.Thread(
            target=_run_channel_upload,
            kwargs={
                "batch_id": batch_id,
                "task_id": task_id,
                "account_id": acc_id,
                "video_path": video_dest,
                "title": title,
                "description": description,
                "tags": parsed_tags,
                "category_id": category_id,
                "privacy_status": norm_privacy,
                "thumbnail_path": thumb_dest,
                "made_for_kids": made_for_kids,
                "publish_at": formatted_publish_at,
                "cleanup_callback": make_cleanup,
            },
            daemon=True,
        )
        thread.start()

    with tasks_lock:
        batch_tasks[batch_id] = {
            "batch_id": batch_id,
            "total_channels": len(target_accounts),
            "task_ids": [t["task_id"] for t in tasks_info],
            "title": title,
        }

    return {
        "status": "started",
        "batch_id": batch_id,
        "total_channels": len(target_accounts),
        "tasks": tasks_info,
        "category_id": category_id,
        "privacy_status": norm_privacy,
        "publish_at": formatted_publish_at,
    }


@app.get(
    "/api/v1/upload/{task_id}/status",
    tags=["Upload"],
    summary="Статус задачи выгрузки",
    description="Возвращает процент загрузки, объем отправленных байтов, этап обработки и прямую ссылку при успехе.",
)
@app.get("/api/upload/{task_id}/status", include_in_schema=False)
async def get_upload_status(task_id: str):
    with tasks_lock:
        task = upload_tasks.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Upload task not found")
    return task


@app.get(
    "/api/v1/batch/{batch_id}/status",
    tags=["Upload"],
    summary="Сводный статус мультиканальной выгрузки",
    description="Возвращает статус и прогресс по каждому каналу в рамках пакетной одновременной выгрузки.",
)
async def get_batch_status(batch_id: str):
    with tasks_lock:
        batch = batch_tasks.get(batch_id)
        if not batch:
            raise HTTPException(status_code=404, detail="Batch task not found")

        tasks_data = [upload_tasks.get(tid) for tid in batch.get("task_ids", []) if tid in upload_tasks]

    all_completed = all(t.get("status") in ["completed", "failed"] for t in tasks_data)
    all_success = all(t.get("status") == "completed" for t in tasks_data)

    return {
        "batch_id": batch_id,
        "total_channels": batch.get("total_channels", len(tasks_data)),
        "all_completed": all_completed,
        "all_success": all_success,
        "tasks": tasks_data,
    }


@app.post(
    "/api/v1/videos/{video_id}/thumbnail",
    tags=["Upload"],
    summary="Установить или заменить обложку существующего видео",
    description="Загружает кастомную обложку (JPEG/PNG) к любому уже опубликованному или обработанному видео на YouTube.",
)
async def upload_video_thumbnail(
    video_id: str,
    thumbnail_file: UploadFile = File(..., description="Файл изображения обложки (JPEG или PNG)"),
    account_id: Optional[str] = Form(None, description="ID канала. Если не указан, берется из истории или первый активный"),
):
    target_account_id = account_id.strip() if account_id else None
    if not target_account_id:
        history = account_manager.get_uploads()
        for item in history:
            if item.get("video_id") == video_id:
                target_account_id = item.get("account_id")
                break

    if not target_account_id:
        accounts = account_manager.list_accounts()
        if not accounts:
            raise HTTPException(status_code=400, detail="No connected accounts found")
        target_account_id = accounts[0]["account_id"]

    temp_path = UPLOADS_DIR / f"thumb_{video_id}_{thumbnail_file.filename}"
    try:
        with open(temp_path, "wb") as f_out:
            shutil.copyfileobj(thumbnail_file.file, f_out)

        service = account_manager.get_authenticated_service(target_account_id)
        uploader = YouTubeUploader(service=service)

        success = uploader.set_thumbnail(video_id=video_id, thumbnail_path=temp_path, retries=3)
        if not success:
            raise HTTPException(
                status_code=500,
                detail="YouTube rejected thumbnail upload. Ensure your channel has custom thumbnail permissions enabled.",
            )

        return {
            "status": "success",
            "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "message": "Thumbnail updated successfully",
        }
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


@app.get(
    "/api/v1/history",
    tags=["Upload"],
    summary="История выгрузок",
    description="Возвращает список последних загруженных роликов, опционально отфильтрованный по account_id.",
)
@app.get("/api/history", include_in_schema=False)
async def get_history(account_id: Optional[str] = None):
    return account_manager.get_uploads(account_id=account_id)
