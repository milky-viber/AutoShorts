"""Local-only receiver that saves Flow collection exports into this project."""

from __future__ import annotations

import html
import json
import re
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urlparse
from urllib.request import urlopen


PROJECT_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = PROJECT_DIR / "downloads"
DASHBOARD_URL = "http://192.168.0.107:8765"
REMOTE_API = DASHBOARD_URL + "/api/workflows/{workflow_id}/download-archive"
HOST = "127.0.0.1"
PORT = 8766
download_lock = threading.Lock()


def page(title: str, message: str, success: bool) -> bytes:
    color = "#155c31" if success else "#8a2424"
    redirect = '<script>setTimeout(()=>history.back(),1800)</script>' if success else ""
    body = f"""<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{html.escape(title)}</title>
<body style="margin:0;background:#101312;color:#f0f4ef;font:16px/1.5 -apple-system,sans-serif">
<main style="max-width:680px;margin:12vh auto;padding:28px;background:#171b19;border:1px solid #303934;border-radius:16px">
<h1 style="font-size:24px">{html.escape(title)}</h1>
<p>{html.escape(message)}</p>
<p style="color:{color}">{'Кадры сохранены в папку images.' if success else 'Кадры не удалось сохранить.'}</p>
<a href="{DASHBOARD_URL}" style="color:#baffc2">Вернуться в дашборд</a>
</main>{redirect}</body></html>"""
    return body.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        return

    def respond(self, status: int, title: str, message: str, success: bool = False) -> None:
        payload = page(title, message, success)
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/download":
            self.respond(404, "Не найдено", "Открой эту страницу кнопкой скачивания в Flow Workshop.")
            return
        workflow_id = parse_qs(parsed.query).get("workflow_id", [""])[0]
        if not re.fullmatch(r"[a-f0-9]{10}", workflow_id):
            self.respond(400, "Неверный воркфлоу", "Не удалось определить проект для экспорта.")
            return
        if not download_lock.acquire(blocking=False):
            self.respond(409, "Экспорт уже идёт", "Дождись завершения текущего скачивания.")
            return

        temp_path: Path | None = None
        try:
            DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
            with urlopen(DASHBOARD_URL + "/api/state", timeout=30) as response:
                state = json.load(response)
            workflow = next(
                (item for item in state.get("workflows", []) if item.get("id") == workflow_id),
                None,
            )
            if workflow is None:
                self.respond(404, "Воркфлоу не найден", "Не удалось определить папку проекта на Mac.")
                return
            folder_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", workflow.get("name", "")).strip(" .")
            if not folder_name:
                folder_name = "project"
            images_dir = PROJECT_DIR / "assets" / folder_name / "images"
            images_dir.mkdir(parents=True, exist_ok=True)

            request = urlopen(REMOTE_API.format(workflow_id=workflow_id), timeout=1800)
            with request:
                if request.headers.get_content_type() != "application/zip":
                    error_payload = request.read(64 * 1024)
                    try:
                        detail = json.loads(error_payload.decode("utf-8")).get("error", "Flow не вернул архив.")
                    except Exception:
                        detail = "Flow не вернул архив. Проверь состояние браузера и повтори попытку."
                    self.respond(502, "Экспорт не получен", str(detail))
                    return

                with tempfile.NamedTemporaryFile(prefix=".flow-export-", suffix=".part", dir=DOWNLOAD_DIR, delete=False) as temp:
                    temp_path = Path(temp.name)
                    while chunk := request.read(1024 * 1024):
                        temp.write(chunk)

            frame_pattern = re.compile(
                r"^(series_\d+_block_[1-3]_frame_\d+)(?:\.png(?:_[^.]+)?)?\.(?:jpg|jpeg|png)$",
                re.IGNORECASE,
            )
            with zipfile.ZipFile(temp_path) as archive:
                newest_frames: dict[str, zipfile.ZipInfo] = {}
                for info in archive.infolist():
                    if info.is_dir():
                        continue
                    match = frame_pattern.fullmatch(Path(info.filename).name)
                    if not match:
                        continue
                    stem = match.group(1).lower()
                    previous = newest_frames.get(stem)
                    if previous is None or info.date_time >= previous.date_time:
                        newest_frames[stem] = info

                if not newest_frames:
                    self.respond(502, "Кадры не найдены", "В архиве Flow нет файлов серийных блоков.")
                    return

                from PIL import Image

                for stem, info in newest_frames.items():
                    destination = images_dir / f"{stem}.png"
                    with archive.open(info) as source, Image.open(source) as image:
                        image.load()
                        if image.mode not in {"RGB", "RGBA"}:
                            image = image.convert("RGBA" if "transparency" in image.info else "RGB")
                        with tempfile.NamedTemporaryFile(prefix=".frame-", suffix=".png", dir=images_dir, delete=False) as temp:
                            image.save(temp, format="PNG")
                            image_temp = Path(temp.name)
                        image_temp.replace(destination)

            # Series 1 is already archived locally from the first Flow profile.
            # Merge those frames into the same images folder without exporting profile 1 again.
            existing_archive = DOWNLOAD_DIR / f"{folder_name}.zip"
            if existing_archive.is_file():
                with zipfile.ZipFile(existing_archive) as archive:
                    series1_frames: dict[str, zipfile.ZipInfo] = {}
                    for info in archive.infolist():
                        if info.is_dir():
                            continue
                        match = frame_pattern.fullmatch(Path(info.filename).name)
                        if not match or not match.group(1).lower().startswith("series_1_"):
                            continue
                        stem = match.group(1).lower()
                        previous = series1_frames.get(stem)
                        if previous is None or info.date_time >= previous.date_time:
                            series1_frames[stem] = info
                    for stem, info in series1_frames.items():
                        destination = images_dir / f"{stem}.png"
                        with archive.open(info) as source, Image.open(source) as image:
                            image.load()
                            if image.mode not in {"RGB", "RGBA"}:
                                image = image.convert("RGBA" if "transparency" in image.info else "RGB")
                            with tempfile.NamedTemporaryFile(prefix=".frame-", suffix=".png", dir=images_dir, delete=False) as temp:
                                image.save(temp, format="PNG")
                                image_temp = Path(temp.name)
                            image_temp.replace(destination)

            total_frames = len(list(images_dir.glob("series_*_block_*_frame_*.png")))

            self.respond(
                200,
                "Кадры скачаны на Mac",
                f"Всего кадров в images: {total_frames} · {images_dir}",
                success=True,
            )
        except HTTPError as exc:
            detail = exc.read(64 * 1024).decode("utf-8", "replace")
            self.respond(exc.code, "Экспорт не получен", detail or "Сервер Flow Workshop отклонил запрос.")
        except (URLError, TimeoutError, OSError) as exc:
            self.respond(502, "Не удалось скачать архив", f"{exc}. Проверь, что Mac и сервер находятся в одной сети.")
        except Exception as exc:
            self.respond(500, "Ошибка скачивания", str(exc))
        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink(missing_ok=True)
            download_lock.release()


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.serve_forever()
