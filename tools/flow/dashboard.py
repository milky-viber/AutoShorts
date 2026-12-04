"""Локальный дашборд Google Flow + nodriver."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import subprocess
import threading
import traceback
import uuid
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import nodriver as uc
from nodriver import cdp

from main import PROFILE_DIR, PROJECT_URL, PROMPT_SELECTOR, SUBMIT_SELECTOR, parse_markdown_text


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data" / "workflows"
WORKFLOWS_FILE = DATA_DIR / "workflows.json"
STATIC_DIR = ROOT / "dashboard"
ASSETS_DIR = ROOT / "assets"
EXPORTS_DIR = ROOT / "downloads" / "exports"
VERTICAL_FRAME_RULE = "Формат итогового изображения строго вертикальный: 9:16."
STORYBOARD_BATCH_SIZE = 24


def create_project_assets(name: str, workflow_id: str) -> str:
    """Create the local asset folders for a workflow and return its folder name."""
    folder_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    if not folder_name:
        folder_name = "project"

    project_dir = ASSETS_DIR / folder_name
    if project_dir.exists():
        base_folder_name = f"{folder_name}-{workflow_id}"
        folder_name = base_folder_name
        project_dir = ASSETS_DIR / folder_name
        suffix = 2
        while project_dir.exists():
            folder_name = f"{base_folder_name}-{suffix}"
            project_dir = ASSETS_DIR / folder_name
            suffix += 1

    for subfolder in ("voice", "out", "images"):
        (project_dir / subfolder).mkdir(parents=True, exist_ok=True)
    return folder_name


def ensure_vertical_frame(prompt: str) -> str:
    if re.search(r"(?<!\d)9\s*:\s*16(?!\d)", prompt):
        return prompt
    return prompt.rstrip() + "\n" + VERTICAL_FRAME_RULE


def storyboard_visual_lock(job: dict[str, Any]) -> str:
    """Attach per-frame identity and set continuity rules to every Flow request."""
    refs = [Path(name).name for name in job.get("reference_names", [])]
    characters = [name for name in refs if name.casefold().startswith("char_")]
    locations = [name for name in refs if name.casefold().startswith("loc_")]
    props = [name for name in refs if name.casefold().startswith("prop_")]
    rules = ["СТРОГАЯ ФИКСАЦИЯ ЭТОГО КАДРА:"]
    if characters:
        rules.append(
            "Каждый персонаж должен точно соответствовать только своему файлу-референсу "
            f"({', '.join(characters)}): сохранить голову, лицо, причёску, одежду, цвета, аксессуары, "
            "пропорции и силуэт. Не смешивать дизайны персонажей, не менять их внешность и не добавлять "
            "дубликаты. Если в описании показана только часть тела или силуэт, не помещать персонажа целиком."
        )
    else:
        rules.append(
            "Не добавлять узнаваемых персонажей или части тел, если они прямо не описаны в этом кадре. "
            "Фоновых учеников показывать только когда они явно указаны; они не должны быть копиями главного героя."
        )
    if locations:
        rules.append(
            "Локацию сверять с точными референсами " + ", ".join(locations) + ": сохранять архитектуру, "
            "планировку, расположение дверей, окон, парт, шкафчиков, стен и пола, материалы, погоду и освещение. "
            "Не подменять место похожим интерьером и не переставлять постоянные элементы; менять только ракурс "
            "и композицию, заданные промптом."
        )
    else:
        rules.append(
            "Сохранить указанное в промпте место действия, не придумывать новый интерьер или фон и не переносить сцену."
        )
    if props:
        rules.append(
            "Предметы сверять с точными референсами " + ", ".join(props) + ": сохранить форму, цвет, модель "
            "и состояние; не заменять и не дублировать их."
        )
    rules.append(
        "Показать ровно одну сцену и только явно заданное действие; не добавлять случайных персонажей, предметов, "
        "надписей или деталей. Сохранить 2D рисованную стилистику, чёткий чёрный контур и композицию 9:16."
    )
    return "\n".join(rules)


def parse_storyboard_text(source: str, series: int, block: int) -> list[dict[str, Any]]:
    """Parse one storyboard block made of Кадр / Нужные референсы / Промпт sections."""
    headers = list(re.finditer(
        r"(?im)^\s*Кадр\s+(\d+)\s*(?:\([^\n)]*\))?\s*:\s*(.*?)\s*$",
        source,
    ))
    if not headers:
        raise ValueError("Не нашёл кадры. Каждый фрагмент должен начинаться с «Кадр 1 (0:00 - 0:02): …».")

    jobs: list[dict[str, Any]] = []
    seen_frames: set[int] = set()
    for index, header in enumerate(headers):
        frame_number = int(header.group(1))
        if frame_number in seen_frames:
            raise ValueError(f"Номер кадра {frame_number} повторяется в этом блоке.")
        seen_frames.add(frame_number)
        end = headers[index + 1].start() if index + 1 < len(headers) else len(source)
        body = source[header.end():end]
        refs_match = re.search(r"(?im)^\s*Нужные референсы:\s*(.*?)\s*$", body)
        prompt_match = re.search(r"(?im)^\s*Промпт:\s*", body)
        if not prompt_match:
            raise ValueError(f"Для кадра {frame_number} не найдено поле «Промпт:».")
        references_text = refs_match.group(1).strip() if refs_match else "нет"
        references = [] if references_text.casefold() in {"нет", "—", "-", "none"} else re.findall(
            r"[\w.-]+\.png", references_text, re.IGNORECASE
        )
        prompt = ensure_vertical_frame(body[prompt_match.end():].strip())
        if not prompt:
            raise ValueError(f"Для кадра {frame_number} пустой промпт.")
        filename = f"series_{series}_block_{block}_frame_{frame_number:03d}.png"
        jobs.append({
            "name": f"Кадр {frame_number}",
            "filename": filename,
            "step": 4,
            "frame_number": frame_number,
            "frame_label": header.group(2).strip(),
            "prompt": prompt,
            "reference_names": references,
            "kind": "storyboard",
            "series": series,
            "block": block,
        })
    return jobs


class FlowRunner:
    """Keeps one nodriver browser alive; stopping a queue never closes Chrome."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._serve_loop, daemon=True, name="flow-nodriver")
        self.thread.start()
        self.ready = threading.Event()
        self.browser: Any = None
        self.browser_port: int | None = None
        self.tab: Any = None
        self.stop_requested = False
        self.task: asyncio.Task | None = None
        self.state: dict[str, Any] = {
            "browser": "closed",
            "status": "idle",
            "workflow_id": None,
            "current": 0,
            "total": 0,
            "current_name": None,
            "message": "Создай воркфлоу и вставь текст с референсами.",
            "logs": [],
        }
        self.ready.set()

    def _serve_loop(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return dict(self.state)

    def _log(self, message: str) -> None:
        with self.lock:
            stamp = datetime.now().astimezone().strftime("%H:%M:%S")
            self.state["logs"].append(f"{stamp}  {message}")
            self.state["logs"] = self.state["logs"][-100:]
            self.state["message"] = message

    def start(
        self,
        workflow_id: str,
        jobs: list[dict[str, Any]],
        block_numbers: list[int],
        target_collection: str | None = None,
        validate_dependencies: bool = True,
    ) -> None:
        with self.lock:
            if self.state["status"] in {"starting", "running", "stopping"}:
                raise RuntimeError("Генерация уже запущена.")
            signature = hashlib.sha256(json.dumps(
                [{key: job.get(key) for key in ("filename", "prompt", "reference_names", "series", "block")} for job in jobs],
                ensure_ascii=False,
                sort_keys=True,
            ).encode("utf-8")).hexdigest()
            workflows = read_workflows()
            workflow = next((item for item in workflows if item["id"] == workflow_id), None)
            if workflow is None:
                raise RuntimeError("Воркфлоу не найден.")
            progress = workflow.get("generation_progress", {})
            if progress.get("queue_signature") != signature:
                progress = {
                    "queue_signature": signature,
                    "queue_filenames": [job["filename"] for job in jobs],
                    "completed_filenames": [],
                    "next_index": 0,
                }
            completed = {str(name).casefold() for name in progress.get("completed_filenames", [])}
            filenames = [job["filename"] for job in jobs]
            next_index = 0
            while next_index < len(filenames) and filenames[next_index].casefold() in completed:
                next_index += 1
            progress.update({"next_index": next_index, "status": "running", "last_error": None})
            progress["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            workflow["generation_progress"] = progress
            write_workflows(workflows)
            self.stop_requested = False
            self.state.update({
                "status": "starting",
                "workflow_id": workflow_id,
                "current": next_index,
                "total": len(jobs),
                "current_name": None,
            })
        self.task = asyncio.run_coroutine_threadsafe(
            self._run_jobs(workflow_id, jobs, block_numbers, target_collection, validate_dependencies, signature), self.loop
        )

    def _save_progress(self, workflow_id: str, **updates: Any) -> None:
        workflows = read_workflows()
        workflow = next((item for item in workflows if item["id"] == workflow_id), None)
        if workflow is None:
            return
        progress = workflow.setdefault("generation_progress", {})
        progress.update(updates)
        progress["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        write_workflows(workflows)

    def _mark_job_complete(self, workflow_id: str, filename: str, jobs: list[dict[str, Any]]) -> None:
        workflows = read_workflows()
        workflow = next((item for item in workflows if item["id"] == workflow_id), None)
        if workflow is None:
            return
        progress = workflow.setdefault("generation_progress", {})
        completed = {str(name).casefold() for name in progress.get("completed_filenames", [])}
        completed.add(filename.casefold())
        progress["completed_filenames"] = [job["filename"] for job in jobs if job["filename"].casefold() in completed]
        contiguous = 0
        while contiguous < len(jobs) and jobs[contiguous]["filename"].casefold() in completed:
            contiguous += 1
        progress["next_index"] = contiguous
        progress["queue_filenames"] = [job["filename"] for job in jobs]
        progress["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        workflow["generation_progress"] = progress
        write_workflows(workflows)

    def stop(self) -> None:
        with self.lock:
            self.stop_requested = True
            if self.state["status"] in {"running", "starting"}:
                self.state["status"] = "stopping"
                self.state["message"] = "Остановка после текущего промпта…"
                self._log("Запрошена остановка очереди; окно браузера остаётся открытым.")

    def open_browser(self) -> None:
        future = asyncio.run_coroutine_threadsafe(self._ensure_browser(), self.loop)
        try:
            future.result(timeout=90)
        except Exception as exc:
            self._log("Не удалось открыть Flow:\n" + "".join(traceback.format_exception(exc)))
            raise

    def prepare_libraries(self, workflow_id: str, block_numbers: list[int]) -> None:
        with self.lock:
            if self.state["status"] in {"running", "starting", "stopping"}:
                raise RuntimeError("Сначала останови активную очередь генерации.")
        future = asyncio.run_coroutine_threadsafe(self._prepare_libraries(workflow_id, block_numbers), self.loop)
        try:
            future.result(timeout=120)
        except Exception as exc:
            self._log("Подготовка библиотек завершилась исключением:\n" + "".join(traceback.format_exception(exc)))
            raise

    def prepare_series_libraries(self, workflow_id: str) -> None:
        with self.lock:
            if self.state["status"] in {"running", "starting", "stopping"}:
                raise RuntimeError("Сначала останови очередь генерации.")
        future = asyncio.run_coroutine_threadsafe(self._prepare_series_libraries(workflow_id), self.loop)
        try:
            future.result(timeout=180)
        except Exception as exc:
            self._log("Подготовка папок серий завершилась исключением:\n" + "".join(traceback.format_exception(exc)))
            raise

    async def _prepare_series_libraries(self, workflow_id: str) -> None:
        await self._ensure_browser()
        workflow = next((w for w in read_workflows() if w["id"] == workflow_id), None)
        if not workflow:
            raise RuntimeError("Воркфлоу не найден.")
        if not await self._find_collection(workflow["name"]):
            raise RuntimeError(f"Сначала создай основную библиотеку «{workflow['name']}».")
        await self._open_collection(workflow["name"])
        created: list[str] = []
        for series in (1, 2):
            for block in (1, 2, 3):
                name = f"Серия {series} — Блок {block}"
                await self._create_collection(name, parent_name=workflow["name"])
                created.append(name)
        self._log("Папки серий готовы: " + ", ".join(created))

    def close_browser(self) -> None:
        with self.lock:
            if self.state["status"] in {"running", "starting", "stopping"}:
                raise RuntimeError("Сначала останови очередь генерации.")
        future = asyncio.run_coroutine_threadsafe(self._close_browser(), self.loop)
        future.result(timeout=30)

    def download_project_archive(self, workflow_id: str) -> Path:
        with self.lock:
            if self.state["status"] in {"running", "starting", "stopping"}:
                raise RuntimeError("Дождись окончания генерации или останови очередь перед скачиванием архива.")
        future = asyncio.run_coroutine_threadsafe(self._download_project_archive(workflow_id), self.loop)
        return future.result(timeout=600)

    async def _ensure_browser(self) -> None:
        if self.browser is not None and self.browser_port and not self._port_is_alive(self.browser_port):
            self.browser = None
            self.browser_port = None
            self.tab = None
            with self.lock:
                self.state["browser"] = "closed"
            self._log("Chrome был закрыт; переподключаюсь к профилю.")

        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        for attempt in range(2):
            if self.browser is None:
                port = self._existing_profile_port()
                if port:
                    self.browser = await uc.start(host="127.0.0.1", port=port)
                    self.browser_port = port
                else:
                    try:
                        self.browser = await uc.start(
                            headless=False,
                            user_data_dir=str(PROFILE_DIR),
                            browser_args=["--start-maximized"],
                        )
                        self.browser_port = self._existing_profile_port() or self.browser.config.port
                    except Exception as launch_error:
                        # Large transferred profiles can take longer than nodriver's
                        # short initial CDP probe. Chrome may be ready even when that
                        # probe raises, so attach to the process it just launched.
                        deadline = asyncio.get_running_loop().time() + 30
                        attached = False
                        while asyncio.get_running_loop().time() < deadline:
                            port = self._existing_profile_port()
                            if port:
                                try:
                                    self.browser = await uc.start(host="127.0.0.1", port=port)
                                    self.browser_port = port
                                    attached = True
                                    break
                                except Exception:
                                    await asyncio.sleep(0.5)
                            else:
                                await asyncio.sleep(0.5)
                        if not attached:
                            raise RuntimeError("Chrome запустился, но nodriver не смог подключиться к его CDP.") from launch_error

            try:
                # Browser.get() uses next() on its target list and raises
                # StopIteration if Cmd+Q closed the last page. Refresh targets
                # and create a page directly through CDP instead.
                await self.browser.update_targets()
                pages = list(self.browser.tabs)
                flow_pages = [page for page in pages if page.url.startswith(PROJECT_URL)]
                if flow_pages:
                    self.tab = flow_pages[0]
                else:
                    await self.browser.send(cdp.target.create_target(PROJECT_URL))
                    await self.browser.update_targets()
                    pages = list(self.browser.tabs)
                    flow_pages = [page for page in pages if page.url.startswith(PROJECT_URL)]
                    self.tab = flow_pages[0] if flow_pages else None
                if not self.tab:
                    raise RuntimeError("Chrome подключён, но не открыл вкладку Flow.")
                await self.tab.select("div.nested-list-row", timeout=30)
                break
            except Exception as exc:
                self.browser = None
                self.browser_port = None
                self.tab = None
                if attempt:
                    raise RuntimeError("Не удалось восстановить вкладку Flow после закрытия Chrome.") from exc
                self._log("Обновляю CDP-подключение после закрытия или устаревшей вкладки.")
        with self.lock:
            self.state["browser"] = "open"
        self._log(f"Flow открыт с постоянным профилем: {PROFILE_DIR}")

    @staticmethod
    def _existing_profile_port() -> int | None:
        try:
            processes = subprocess.run(["ps", "-Ao", "command"], capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            return None
        profile_arg = f"--user-data-dir={PROFILE_DIR}"
        for command in processes.splitlines():
            is_chrome = (
                "Google Chrome.app/Contents/MacOS/Google Chrome" in command
                or re.search(r"(?:^|/)chrome(?:\s|$)", command) is not None
            )
            if profile_arg not in command or not is_chrome or " --type=" in command:
                continue
            match = re.search(r"--remote-debugging-port=(\d+)", command)
            if match:
                port = int(match.group(1))
                if FlowRunner._port_is_alive(port):
                    return port
        return None

    @staticmethod
    def _port_is_alive(port: int) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=0.8) as response:
                return response.status == 200
        except Exception:
            return False

    async def _collection_entries(self) -> list[dict[str, Any]]:
        await self.tab.select('div.nested-list-row[data-depth="0"]', timeout=20)
        raw = await self.tab.evaluate(
            "JSON.stringify([...document.querySelectorAll('div.nested-list-row')].map(row => ({"
            "id:row.getAttribute('data-item-id'), depth:Number(row.getAttribute('data-depth')||0),"
            "label:row.querySelector('.item-label')?.textContent?.trim()||''})))",
            return_by_value=True,
        )
        return json.loads(raw or "[]")

    async def _set_collection_expanded(self, item_id: str, expanded: bool) -> None:
        row_selector = f'div.nested-list-row[data-item-id="{item_id}"]'
        row = await self.tab.select(row_selector)
        if not row:
            raise RuntimeError("Не найдена папка Flow для проверки её состояния раскрытия.")
        is_expanded = "expanded" in (row.attrs.get("class_", row.attrs.get("class", "")) or "").split()
        if is_expanded == expanded:
            return
        toggle = await self.tab.select(row_selector + " button.expand-toggle-button")
        if not toggle:
            raise RuntimeError("У папки Flow не найдена кнопка раскрытия.")
        await toggle.click()
        for _ in range(40):
            row = await self.tab.select(row_selector)
            classes = row.attrs.get("class_", row.attrs.get("class", "")) if row else ""
            is_expanded = bool(row and "expanded" in (classes or "").split())
            if is_expanded == expanded:
                return
            await asyncio.sleep(0.1)
        expected = "раскрыта" if expanded else "свернута"
        raise RuntimeError(f"Flow не подтвердил, что папка стала {expected}.")

    async def _find_collection(self, name: str, parent_name: str | None = None) -> Any | None:
        entries = await self._collection_entries()
        if parent_name is None:
            return next((e for e in entries if e["label"] == name and e["depth"] == 0), None)
        parent_index = next((i for i, e in enumerate(entries) if e["label"] == parent_name and e["depth"] == 0), None)
        if parent_index is None:
            return None
        parent = entries[parent_index]
        await self._set_collection_expanded(parent["id"], True)
        entries = await self._collection_entries()
        parent_index = next(
            (i for i, e in enumerate(entries) if e["label"] == parent_name and e["depth"] == 0),
            None,
        )
        if parent_index is None:
            return None
        parent_depth = entries[parent_index]["depth"]
        for entry in entries[parent_index + 1:]:
            if entry["depth"] <= parent_depth:
                break
            if entry["depth"] == parent_depth + 1 and entry["label"] == name:
                return entry
        return None

    async def _rename_collection(self, field: Any, item_id: str, name: str, parent_name: str | None) -> None:
        await field.click()
        await field.clear_input()
        await field.send_keys(name)
        expected = json.dumps(name, ensure_ascii=False)
        actual = await self.tab.evaluate(
            "JSON.stringify(document.querySelector('input.item-rename-input')?.value||'')",
            return_by_value=True,
        )
        if actual != expected:
            await self.tab.evaluate(
                "(()=>{const input=document.querySelector('input.item-rename-input');if(!input)return false;"
                "const setter=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;"
                "setter.call(input," + expected + ");input.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:" + expected + "}));"
                "input.dispatchEvent(new Event('change',{bubbles:true}));return true;})()",
                return_by_value=True,
            )
        await self.tab.send(cdp.input_.dispatch_key_event(
            "keyDown", key="Enter", code="Enter", windows_virtual_key_code=13, native_virtual_key_code=36
        ))
        await self.tab.send(cdp.input_.dispatch_key_event(
            "keyUp", key="Enter", code="Enter", windows_virtual_key_code=13, native_virtual_key_code=36
        ))
        for _ in range(40):
            if await self._find_collection(name, parent_name):
                return
            await asyncio.sleep(0.2)
        raise RuntimeError(f"Flow не подтвердил имя коллекции «{name}» после Enter.")

    async def _rename_named_collection(self, old_name: str, new_name: str) -> None:
        entry = await self._find_collection(old_name)
        if not entry:
            raise RuntimeError(f"Не найдена коллекция «{old_name}» для переименования.")
        button = await self.tab.select(
            f'div.nested-list-row[data-item-id="{entry["id"]}"] button.nested-list-item-button', timeout=5
        )
        position = await button.get_position()
        if not position or not position.center:
            raise RuntimeError("Не удалось открыть меню коллекции для переименования.")
        await self.tab.mouse_click(position.center[0], position.center[1], button="right")
        menu_items = await self.tab.select_all('button[role="menuitem"]')
        rename_item = next((item for item in menu_items if "Rename" in (item.text_all or "")), None)
        if not rename_item:
            raise RuntimeError("В меню коллекции не найдена команда Rename.")
        await rename_item.click()
        field = await self.tab.select("input.item-rename-input", timeout=5)
        if not field:
            raise RuntimeError("Flow не открыл поле переименования коллекции.")
        await self._rename_collection(field, entry["id"], new_name, None)
        self._log(f"Коллекция переименована: {old_name} → {new_name}")

    async def _open_collection(self, name: str, parent_name: str | None = None) -> None:
        button = await self._find_collection(name, parent_name)
        if not button:
            raise RuntimeError(f"Не найдена коллекция «{name}».")
        item_id = button["id"]
        if not item_id:
            raise RuntimeError(f"Не удалось получить идентификатор коллекции «{name}».")
        element = await self.tab.select(f'div.nested-list-row[data-item-id="{item_id}"] button.nested-list-item-button', timeout=5)
        await element.click()
        for _ in range(30):
            if f"/collection/{item_id}" in (self.tab.url or ""):
                return
            await self.tab.sleep(0.2)
        raise RuntimeError(f"Flow не открыл коллекцию «{name}».")

    async def _create_collection(self, name: str, parent_name: str | None = None) -> None:
        pending_rename = await self.tab.select("input.item-rename-input", timeout=0.3)
        if pending_rename:
            await self.tab.send(cdp.input_.dispatch_key_event("keyDown", key="Escape", code="Escape", windows_virtual_key_code=27))
            await self.tab.send(cdp.input_.dispatch_key_event("keyUp", key="Escape", code="Escape", windows_virtual_key_code=27))
            await self.tab.sleep(0.3)

        existing = await self._find_collection(name, parent_name)
        if existing:
            element = await self.tab.select(f'div.nested-list-row[data-item-id="{existing["id"]}"] button.nested-list-item-button', timeout=5)
            await element.click()
            return
        if parent_name:
            await self._open_collection(parent_name)

        unnamed = await self._find_collection("Untitled collection", parent_name)
        field = await self.tab.select("input.item-rename-input", timeout=0.3)
        if not unnamed and not field:
            create = await self.tab.select('button[aria-label="Create collection"]', timeout=10)
            if not create:
                raise RuntimeError("В библиотеке Flow не найдена кнопка Create collection.")
            await create.click()
            for _ in range(40):
                field = await self.tab.select("input.item-rename-input", timeout=0.2)
                unnamed = await self._find_collection("Untitled collection", parent_name)
                if field or unnamed:
                    break
                await self.tab.sleep(0.2)
        if not unnamed and not field:
            raise RuntimeError("Flow не создал новую коллекцию Untitled collection.")
        if not field:
            item_id = unnamed["id"]
            element = await self.tab.select(f'div.nested-list-row[data-item-id="{item_id}"] button.nested-list-item-button', timeout=5)
            position = await element.get_position()
            if not item_id or not position or not position.center:
                raise RuntimeError("Не удалось открыть контекстное меню коллекции.")
            await self.tab.mouse_click(position.center[0], position.center[1], button="right")
            rename_items = await self.tab.select_all('button[role="menuitem"]')
            rename_item = next((item for item in rename_items if "Rename" in (item.text_all or "")), None)
            if not rename_item:
                raise RuntimeError("В контекстном меню не найдена команда Rename.")
            await rename_item.click()
            field = await self.tab.select("input.item-rename-input", timeout=5)
            if not field:
                raise RuntimeError("Flow не открыл поле для переименования коллекции.")
        else:
            item_id = await self.tab.evaluate(
                "document.querySelector('input.item-rename-input')?.closest('.nested-list-row')?.getAttribute('data-item-id')",
                return_by_value=True,
            )
        if not item_id:
            raise RuntimeError("Не удалось определить созданную коллекцию для переименования.")
        await self._rename_collection(field, str(item_id), name, parent_name)
        self._log(f"Создана коллекция: {name}")

    async def _ensure_collections(self, workflow_name: str, block_numbers: list[int], legacy_names: list[str] | None = None) -> None:
        existing = await self._find_collection(workflow_name)
        if not existing:
            for legacy_name in dict.fromkeys(legacy_names or []):
                if not legacy_name or legacy_name == workflow_name:
                    continue
                if await self._find_collection(legacy_name):
                    await self._rename_named_collection(legacy_name, workflow_name)
                    break
        if not await self._find_collection(workflow_name):
            await self._create_collection(workflow_name)
        await self._open_collection(workflow_name)
        for number in block_numbers:
            await self._create_collection(f"Блок {number}", parent_name=workflow_name)

    @staticmethod
    def _save_flow_collection_name(workflow_id: str, name: str) -> None:
        workflows = read_workflows()
        for workflow in workflows:
            if workflow["id"] == workflow_id:
                workflow["flow_collection_name"] = name
                break
        write_workflows(workflows)

    async def _prepare_libraries(self, workflow_id: str, block_numbers: list[int]) -> None:
        await self._ensure_browser()
        workflow = next((w for w in read_workflows() if w["id"] == workflow_id), None)
        if not workflow:
            raise RuntimeError("Воркфлоу не найден.")
        legacy_names = [workflow.get("flow_collection_name"), workflow.get("video_title")]
        await self._ensure_collections(workflow["name"], block_numbers, legacy_names)
        self._save_flow_collection_name(workflow_id, workflow["name"])
        self._log(f"Библиотеки подготовлены для «{workflow['name']}».")

    async def _close_browser(self) -> None:
        if self.browser is not None:
            self.browser.stop()
            self.browser = None
            self.browser_port = None
            self.tab = None
        with self.lock:
            self.state["browser"] = "closed"
        self._log("Браузер закрыт вручную.")

    async def _download_project_archive(self, workflow_id: str) -> Path:
        await self._ensure_browser()
        workflow = next((w for w in read_workflows() if w["id"] == workflow_id), None)
        if not workflow:
            raise RuntimeError("Воркфлоу не найден.")

        EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
        original_url = self.tab.url
        before = {path.name for path in EXPORTS_DIR.iterdir() if path.is_file()}
        default_download_dir = Path.home() / "Downloads"
        default_download_dir.mkdir(parents=True, exist_ok=True)

        try:
            await self.browser.send(cdp.browser.set_download_behavior(
                "allow", download_path=str(EXPORTS_DIR), events_enabled=True
            ))
            await self.tab.send(cdp.page.navigate(PROJECT_URL))
            deadline = asyncio.get_running_loop().time() + 45
            tile_position: dict[str, float] | None = None
            while asyncio.get_running_loop().time() < deadline:
                raw = await self.tab.evaluate(
                    "(()=>{const name=" + json.dumps(workflow["name"], ensure_ascii=False) + ";"
                    "const tile=[...document.querySelectorAll('flow-collection-tile')].find(x=>"
                    "x.querySelector('.title-text')?.textContent?.trim()===name);if(!tile)return 'null';"
                    "const r=tile.getBoundingClientRect();return JSON.stringify({x:r.x+r.width/2,y:r.y+r.height/2});})()",
                    return_by_value=True,
                )
                if raw and raw != "null":
                    tile_position = json.loads(raw)
                    break
                await asyncio.sleep(0.25)
            if not tile_position:
                raise RuntimeError(f"В Flow не найдена карточка коллекции «{workflow['name']}».")

            await self.tab.mouse_click(tile_position["x"], tile_position["y"], button="right")
            menu_items = await self.tab.select_all('button[role="menuitem"]')
            download_item = next((item for item in menu_items if any(
                label in (item.text_all or "").casefold() for label in ("download collection", "скачать коллекцию")
            )), None)
            if not download_item:
                raise RuntimeError("В меню коллекции Flow не найдена команда Download collection.")
            await download_item.click()

            download_deadline = asyncio.get_running_loop().time() + 300
            candidate: Path | None = None
            last_size = -1
            stable_since: float | None = None
            while asyncio.get_running_loop().time() < download_deadline:
                partial = list(EXPORTS_DIR.glob("*.crdownload"))
                new_files = [
                    path for path in EXPORTS_DIR.glob("*.zip")
                    if path.name not in before and path.is_file()
                ]
                if new_files and not partial:
                    candidate = max(new_files, key=lambda path: path.stat().st_mtime)
                    size = candidate.stat().st_size
                    now = asyncio.get_running_loop().time()
                    if size > 0 and size == last_size:
                        if stable_since is not None and now - stable_since >= 2:
                            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                            safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", workflow["name"]).strip(" .")
                            target = EXPORTS_DIR / f"{safe_name}_{stamp}.zip"
                            candidate.rename(target)
                            self._log(f"Архив коллекции подготовлен: {target.name}")
                            return target
                    else:
                        last_size = size
                        stable_since = now
                else:
                    candidate = None
                    last_size = -1
                    stable_since = None
                await asyncio.sleep(0.5)
            raise RuntimeError("Flow не завершил скачивание коллекции за 5 минут.")
        finally:
            try:
                await self.browser.send(cdp.browser.set_download_behavior(
                    "allow", download_path=str(default_download_dir), events_enabled=False
                ))
            except Exception:
                pass
            if original_url and original_url != (self.tab.url or ""):
                try:
                    await self.tab.send(cdp.page.navigate(original_url))
                except Exception:
                    pass

    async def _wait_for_submit(self, timeout: float = 45) -> Any:
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            if self.stop_requested:
                raise RuntimeError("Остановка очереди запрошена пользователем.")
            submit = await self.tab.select(SUBMIT_SELECTOR, timeout=2)
            enabled = await self.tab.evaluate(
                "JSON.stringify((()=>{const button=document.querySelector('" + SUBMIT_SELECTOR + "');return !!button&&!button.disabled;})())",
                return_by_value=True,
            )
            if submit and enabled == "true":
                return submit
            await asyncio.sleep(0.2)
        raise RuntimeError("Flow не включил кнопку Start generation после ввода промпта.")

    async def _select_asset(self, asset_name: str) -> None:
        before = int(await self.tab.evaluate(
            "JSON.stringify(document.querySelectorAll('flow-ingredient-bar flow-image-ingredient-chip').length)",
            return_by_value=True,
        ))
        picker_search = await self.tab.select('input[aria-label="Search assets"]', timeout=0.2)
        if not picker_search:
            toggle = await self.tab.select('button[aria-label="Add ingredients to the prompt box"]', timeout=5)
            if not toggle:
                raise RuntimeError("Не найдена кнопка добавления референсов в Flow.")
            await toggle.click()
            picker_search = await self.tab.select('input[aria-label="Search assets"]', timeout=5)
        if not picker_search:
            raise RuntimeError("Flow не открыл поиск по библиотеке референсов.")
        await picker_search.clear_input()
        await picker_search.send_keys(Path(asset_name).name)
        await asyncio.sleep(0.5)
        needle = json.dumps(Path(asset_name).name.casefold(), ensure_ascii=False)
        clicked = await self.tab.evaluate(
            "(()=>{const wanted=" + needle + ";const stem=wanted.replace(/\\.png$/,'');"
            "const norm=value=>(value||'').replace(/\\s+/g,' ').trim().toLocaleLowerCase();"
            "const options=[...document.querySelectorAll("
            "'flow-add-menu-asset-list button[role=option]'"
            ")];const target=options.find(option=>{const title=norm(option.querySelector('.asset-title')?.textContent);"
            "const label=norm(option.getAttribute('aria-label'));const tooltip=norm(option.getAttribute('title'));"
            "const imageAlt=norm(option.querySelector('img')?.alt);const text=norm(option.innerText||option.textContent);"
            "return [title,label,tooltip,imageAlt,text].some(value=>value===wanted||value===stem||"
            "value.startsWith(wanted+' ')||value.startsWith(stem+' '));})|| (options.length===1?options[0]:null);"
            "if(!target)return 'false';target.click();return 'true';})()",
            return_by_value=True,
        )
        if clicked != "true":
            raise RuntimeError(f"Референс «{asset_name}» ещё не найден в библиотеке Flow.")
        deadline = asyncio.get_running_loop().time() + 5
        while asyncio.get_running_loop().time() < deadline:
            add_result = await self.tab.evaluate(
                "(()=>{const before=" + str(before) + ";const chips=()=>document.querySelectorAll("
                "'flow-ingredient-bar flow-image-ingredient-chip').length;if(chips()>before)return 'attached';"
                "const roots=[document];for(let i=0;i<roots.length;i++){const root=roots[i];"
                "for(const el of root.querySelectorAll('*'))if(el.shadowRoot)roots.push(el.shadowRoot);"
                "for(const button of root.querySelectorAll('button')){const label=(button.innerText||button.textContent||"
                "button.getAttribute('aria-label')||'').trim().toLocaleLowerCase().replace(/\\s+/g,' ');"
                "if(label==='add to prompt'){if(button.disabled)return 'disabled';button.click();return 'clicked';}}}"
                "return 'waiting';})()",
                return_by_value=True,
            )
            if add_result in {"attached", "clicked"}:
                return
            if add_result == "disabled":
                raise RuntimeError(f"Кнопка Add to prompt неактивна для референса «{asset_name}».")
            await asyncio.sleep(0.2)
        raise RuntimeError(f"Flow оставил «{asset_name}» выделенным, но кнопку Add to prompt не показал.")

    async def _attach_flow_references(self, names: list[str]) -> None:
        old_chips = await self.tab.select_all("flow-ingredient-bar flow-image-ingredient-chip button[aria-label='Ingredient']")
        for chip in old_chips:
            await chip.click()
        for name in names:
            if self.stop_requested:
                raise RuntimeError("Остановка очереди запрошена пользователем.")
            before = await self.tab.evaluate(
                "JSON.stringify(document.querySelectorAll('flow-ingredient-bar flow-image-ingredient-chip').length)",
                return_by_value=True,
            )
            await self._select_asset(name)
            after = await self.tab.evaluate(
                "JSON.stringify(document.querySelectorAll('flow-ingredient-bar flow-image-ingredient-chip').length)",
                return_by_value=True,
            )
            deadline = asyncio.get_running_loop().time() + 8
            while int(after) != int(before) + 1 and asyncio.get_running_loop().time() < deadline:
                await asyncio.sleep(0.2)
                after = await self.tab.evaluate(
                    "JSON.stringify(document.querySelectorAll('flow-ingredient-bar flow-image-ingredient-chip').length)",
                    return_by_value=True,
                )
            if int(after) != int(before) + 1:
                raise RuntimeError(f"Flow не подтвердил прикрепление референса «{name}».")
            self._log(f"Прикреплён референс: {name}")

    async def _clear_prompt_text(self) -> Any:
        editor = await self.tab.select(PROMPT_SELECTOR, timeout=15)
        if not editor:
            raise RuntimeError("Не найдено поле промпта Flow.")
        await editor.click()
        await self.tab.evaluate(
            "(()=>{const editor=document.querySelector('flow-rich-text-editor.prompt-input [contenteditable=true]');"
            "if(!editor)return false;editor.focus();const selection=window.getSelection();selection.selectAllChildren(editor);"
            "return document.execCommand('delete');})()",
            return_by_value=True,
        )
        return editor

    async def _press_enter(self) -> None:
        await self.tab.send(cdp.input_.dispatch_key_event(
            "keyDown", key="Enter", code="Enter", windows_virtual_key_code=13, native_virtual_key_code=36
        ))
        await self.tab.send(cdp.input_.dispatch_key_event("char", text="\r", unmodified_text="\r"))
        await self.tab.send(cdp.input_.dispatch_key_event(
            "keyUp", key="Enter", code="Enter", windows_virtual_key_code=13, native_virtual_key_code=36
        ))

    async def _send_agent_prompt(self, prompt: str) -> int:
        before = await self.tab.evaluate(
            "JSON.stringify(document.querySelectorAll('flow-chat-scroller .agent-row.message-row').length)",
            return_by_value=True,
        )
        editor = await self._clear_prompt_text()
        await self.tab.send(cdp.input_.insert_text(prompt))
        actual = await self.tab.evaluate(
            "document.querySelector('flow-rich-text-editor.prompt-input [contenteditable=true]').innerText",
            return_by_value=True,
        )
        normalize = lambda value: "".join(str(value or "").split())
        if normalize(actual) != normalize(prompt):
            raise RuntimeError("Введённый промпт не совпал с текстом задания; отправка отменена.")
        await self._wait_for_submit()
        await self._press_enter()
        return int(before or 0)

    async def _wait_for_agent_reply(self, previous_count: int, timeout: float = 600) -> dict[str, Any]:
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            if self.stop_requested:
                raise RuntimeError("Остановка очереди запрошена пользователем.")
            result = await self.tab.evaluate(
                "(()=>{const rows=[...document.querySelectorAll('flow-chat-scroller .agent-row.message-row')];"
                "const fresh=rows.slice(" + str(previous_count) + ");return JSON.stringify({count:rows.length,"
                "thinking:!!document.querySelector('[aria-label=Thinking]'),"
                "text:fresh.map(row=>row.innerText||'').join('\\n'),"
                "alts:fresh.flatMap(row=>[...row.querySelectorAll('img')].map(image=>image.alt||''))});})()",
                return_by_value=True,
            )
            state = json.loads(result or "{}")
            if state.get("count", 0) > previous_count and not state.get("thinking"):
                return state
            await asyncio.sleep(1)
        raise RuntimeError("Flow не завершил ответ агента за 10 минут.")

    async def _generate_reference(self, job: dict[str, Any], index: int, total: int) -> None:
        filename = job["filename"]
        if job.get("kind") == "storyboard":
            target_folder = f"Серия {job['series']} — Блок {job['block']}"
            visual_lock = "" if "СТРОГАЯ ФИКСАЦИЯ ПЕРСОНАЖЕЙ" in job["prompt"] else storyboard_visual_lock(job)
            prompt = (
                f"Создай один кадр раскадровки в текущей коллекции «{target_folder}». "
                f"Сохрани результат под точным именем файла «{filename}». "
                f"{VERTICAL_FRAME_RULE} "
                "После генерации проверь имя файла на карточке. Если оно отличается, переименуй результат "
                "и повторно проверь подпись файла. В ответе напиши подтверждённое имя. "
                f"{visual_lock}\nОписание кадра: {job.get('frame_label', '')}\nПромпт кадра: {job['prompt']}"
            )
        else:
            prompt = (
                f"Создай один референс в текущей основной папке воркфлоу. Точное имя файла: «{filename}». "
                f"{VERTICAL_FRAME_RULE} "
                "После генерации проверь имя. Если оно отличается, переименуй файл точно в указанное имя и проверь ещё раз. "
                "В ответе напиши подтверждённое точное имя. Текст задания: "
                + ensure_vertical_frame(job["prompt"])
            )
        for correction in range(4):
            before = await self._send_agent_prompt(prompt)
            self._log(f"Отправлен агенту {index}/{total}: {filename}" if correction == 0 else f"Попросил проверить и переименовать: {filename}")
            reply = await self._wait_for_agent_reply(before)
            reply_text = str(reply.get("text", "")).casefold()
            if "you are asking too fast" in reply_text or "please slow down" in reply_text:
                raise RuntimeError(
                    f"Flow временно ограничил частоту запросов на кадре «{filename}». "
                    "Кадр не отмечен готовым; следующий запуск продолжит с него."
                )
            if await self._wait_for_collection_filename(filename, timeout=12):
                self._log(f"Имя файла подтверждено в плитках коллекции: {filename}")
                return
            if correction == 3:
                break
            prompt = (
                f"Проверь имя последнего созданного изображения. Требуемое точное имя: «{filename}». "
                "Если имя отличается, переименуй созданный файл, затем проверь его название в текущей коллекции. "
                "В ответе укажи точное имя файла."
            )
        raise RuntimeError(f"Агент Flow не подтвердил имя «{filename}» после повторных проверок.")

    async def _generate_storyboard_batch(
        self, jobs: list[dict[str, Any]], first_index: int, total: int
    ) -> tuple[set[str], set[str]]:
        """Send up to 24 storyboard prompts in one Flow agent request."""
        references = sorted({
            Path(name).name for job in jobs for name in job.get("reference_names", [])
        }, key=str.casefold)
        folder = f"Серия {jobs[0]['series']} — Блок {jobs[0]['block']}"
        entries = []
        for offset, job in enumerate(jobs, start=1):
            required = ", ".join(Path(name).name for name in job.get("reference_names", [])) or "нет"
            visual_lock = "" if "СТРОГАЯ ФИКСАЦИЯ ПЕРСОНАЖЕЙ" in job["prompt"] else storyboard_visual_lock(job)
            entries.append(
                f"КАДР {offset}:\nИмя выходного файла: {job['filename']}\n"
                f"Нужные референсы для этого кадра: {required}\n"
                f"{visual_lock}\n"
                f"Описание кадра: {job.get('frame_label', '')}\n"
                f"Промпт изображения: {ensure_vertical_frame(job['prompt'])}"
            )
        prompt = (
            f"Создай в текущей коллекции «{folder}» отдельное изображение для каждого из {len(jobs)} кадров ниже. "
            "Это отдельные файлы, не коллаж, не сетка и не одно изображение с несколькими сценами. "
            "Каждому кадру соответствует ровно один файл с указанным точным именем. "
            f"{VERTICAL_FRAME_RULE} "
            "Для каждого кадра используй только его собственные перечисленные референсы. Никогда не переноси "
            "персонажей, одежду, предметы или архитектуру из соседнего кадра; не смешивай похожие референсы. "
            "Файл loc_ задаёт неизменную локацию, файл char_ задаёт точную внешность конкретного персонажа, "
            "файл prop_ задаёт точный вид предмета. При расхождении текста с референсом исправь текстовую деталь "
            "по референсу, кроме действия и ракурса, прямо указанных для кадра. "
            "Проверь подпись каждого созданного файла и исправь любое несовпадение с требуемым именем. "
            "Проверь результаты на предупреждения Flow о возможном нарушении правил. Если появилось такое предупреждение, "
            "переформулируй только соответствующий кадр в безопасном не графичном виде: без крови, открытых ран и "
            "детализированных травм, сохраняя смысл сцены, и перегенерируй его под тем же именем. "
            "Выполни все кадры из списка и в конце перечисли подтверждённые имена файлов.\n\n"
            + "\n\n".join(entries)
        )
        before = await self._send_agent_prompt(prompt)
        last_index = first_index + len(jobs) - 1
        self._log(f"Отправлена пачка кадров {first_index}–{last_index} из {total}: {len(jobs)} промптов одним запросом.")
        reply = await self._wait_for_agent_reply(before)
        reply_text = str(reply.get("text", "")).casefold()
        if "you are asking too fast" in reply_text or "please slow down" in reply_text:
            raise RuntimeError("Flow временно ограничил частоту запросов; пачка не отмечена готовой.")

        warned, unknown_warning = await self._policy_warning_result(
            [job["filename"] for job in jobs], before
        )
        if warned or unknown_warning:
            affected = [job for job in jobs if job["filename"].casefold() in set(warned)] or jobs
            warning_names = ", ".join(job["filename"] for job in affected)
            correction = (
                "На результате Flow обнаружено предупреждение о возможном нарушении правил. Проверь последние карточки "
                "этой пачки и перегенерируй только отмеченные предупреждением кадры. Смягчи действие до безопасного "
                "не графичного изображения: без крови, открытых ран, детализированных травм и чрезмерного насилия; "
                "передай смысл через позу, реакцию и композицию. Сохрани стиль, нужные референсы и точные имена файлов. "
                "Не создавай дополнительные варианты. Кандидаты для проверки: " + warning_names
            )
            correction_before = await self._send_agent_prompt(correction)
            self._log(f"Flow показал предупреждение; отправил на безопасную перегенерацию: {warning_names}")
            await self._wait_for_agent_reply(correction_before)
            still_warned, unknown_warning = await self._policy_warning_result(
                [job["filename"] for job in affected], correction_before
            )
            if still_warned or unknown_warning:
                raise RuntimeError(
                    "После безопасной перегенерации Flow всё ещё показывает предупреждение; "
                    "кадры не отмечены готовыми. Проверь карточки в Flow вручную."
                )

        expected = {job["filename"].casefold(): job["filename"] for job in jobs}
        deadline = asyncio.get_running_loop().time() + 45
        found: set[str] = set()
        while asyncio.get_running_loop().time() < deadline:
            visible = {name.casefold() for name in await self._collection_filenames()}
            found = {filename for key, filename in expected.items() if key in visible}
            if len(found) == len(expected):
                break
            await asyncio.sleep(0.5)
        return found, set(expected.values()) - found

    async def _collection_filenames(self) -> tuple[str, ...]:
        raw = await self.tab.evaluate(
            "JSON.stringify((()=>{const names=new Set([...document.querySelectorAll('flow-grid-tile-container[aria-label]')]"
            ".map(tile=>tile.getAttribute('aria-label')||''));"
            "for(const image of document.querySelectorAll('flow-chat-scroller .agent-row.message-row img')){"
            "const match=(image.alt||'').match(/^([\\w.-]+\\.png)(?:\\b|\\s)/i);if(match)names.add(match[1]);}"
            "return [...names];})())",
            return_by_value=True,
        )
        return tuple(json.loads(raw or "[]"))

    async def _policy_warning_result(self, filenames: list[str], previous_count: int) -> tuple[list[str], bool]:
        expected = json.dumps([name.casefold() for name in filenames], ensure_ascii=False)
        raw = await self.tab.evaluate(
            "(()=>{const expected=" + expected + ";const phrases=['may violate our policies','might violate our policies',"
            "'may violate policy','may violate our guidelines','might violate our guidelines','content policy',"
            "'violates our policies','does not meet our policies'];const hasWarning=value=>{const text=(value||'').toLocaleLowerCase();"
            "return phrases.some(phrase=>text.includes(phrase));};const warned=new Set();let unknown=false;"
            "for(const tile of document.querySelectorAll('flow-grid-tile-container[aria-label]')){"
            "const name=(tile.getAttribute('aria-label')||'').toLocaleLowerCase();"
            "if(expected.some(file=>name.includes(file))&&hasWarning(tile.innerText+' '+tile.getAttribute('title'))){"
            "const match=expected.find(file=>name.includes(file));if(match)warned.add(match);}}"
            "const rows=[...document.querySelectorAll('flow-chat-scroller .agent-row.message-row')].slice(" + str(previous_count) + ");"
            "for(const row of rows){const text=row.innerText||'';if(!hasWarning(text))continue;"
            "const match=expected.find(file=>text.toLocaleLowerCase().includes(file));if(match)warned.add(match);else unknown=true;}"
            "return JSON.stringify({warned:[...warned],unknown});})()",
            return_by_value=True,
        )
        result = json.loads(raw or "{}")
        return result.get("warned", []), bool(result.get("unknown"))

    async def _wait_for_collection_filename(self, filename: str, timeout: float = 45) -> bool:
        """Check the filename shown on the selected collection's media tiles."""
        expected = filename.casefold()
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            if any(name.casefold() == expected for name in await self._collection_filenames()):
                return True
            await asyncio.sleep(0.25)
        return False

    async def _wait_for_collection_files(self, jobs: list[dict[str, Any]]) -> tuple[str, ...]:
        """Wait for the selected collection's media tiles to finish rendering."""
        expected = {job["filename"].casefold() for job in jobs}
        deadline = asyncio.get_running_loop().time() + 45
        last_signature: tuple[str, ...] | None = None
        stable_since: float | None = None
        while asyncio.get_running_loop().time() < deadline:
            names = await self._collection_filenames()
            now = asyncio.get_running_loop().time()
            if names != last_signature:
                last_signature = names
                stable_since = now
            elif stable_since is not None:
                matched = any(name.casefold() in expected for name in names)
                if matched and now - stable_since >= 2:
                    return names
                if not matched and now - stable_since >= 5:
                    return names
            await asyncio.sleep(0.25)
        raise RuntimeError("Flow не загрузил имена файлов коллекции за 45 секунд; запуск остановлен без повторной генерации.")

    async def _run_jobs(
        self,
        workflow_id: str,
        jobs: list[dict[str, Any]],
        block_numbers: list[int],
        target_collection: str | None = None,
        validate_dependencies: bool = True,
        queue_signature: str = "",
    ) -> None:
        try:
            if validate_dependencies:
                available: set[str] = set()
                for job in jobs:
                    missing = [name for name in job.get("reference_names", []) if name not in available]
                    if missing:
                        raise RuntimeError(
                            f"Для {job['filename']} сначала нужно сгенерировать референсы: {', '.join(missing)}."
                        )
                    available.add(job["filename"])

            await self._ensure_browser()
            workflow = next((w for w in read_workflows() if w["id"] == workflow_id), None)
            if not workflow:
                raise RuntimeError("Воркфлоу не найден.")
            progress = workflow.get("generation_progress", {})
            if progress.get("queue_signature") != queue_signature:
                progress = {"queue_signature": queue_signature, "completed_filenames": [], "next_index": 0}
            completed = {str(name).casefold() for name in progress.get("completed_filenames", [])}
            resume_from = max(0, min(int(progress.get("next_index", 0)), len(jobs)))
            index_by_filename = {job["filename"].casefold(): index for index, job in enumerate(jobs)}
            self._save_progress(
                workflow_id,
                queue_signature=queue_signature,
                queue_filenames=[job["filename"] for job in jobs],
                completed_filenames=[job["filename"] for job in jobs if job["filename"].casefold() in completed],
                next_index=resume_from,
                status="running",
                last_error=None,
            )
            root = await self._find_collection(workflow["name"])
            if not root:
                raise RuntimeError(
                    f"В Flow не найдена папка «{workflow['name']}». Сначала нажми «Создать библиотеки в Flow». "
                    "Запуск генерации не создаёт новые папки."
                )
            storyboard_mode = bool(jobs) and all(job.get("kind") == "storyboard" for job in jobs)
            grouped_jobs: dict[str, list[dict[str, Any]]] = {}
            if storyboard_mode:
                for index, job in enumerate(jobs):
                    if index < resume_from or job["filename"].casefold() in completed:
                        continue
                    folder = target_collection or f"Серия {job['series']} — Блок {job['block']}"
                    grouped_jobs.setdefault(folder, []).append(job)
            else:
                pending = [
                    job for index, job in enumerate(jobs)
                    if index >= resume_from and job["filename"].casefold() not in completed
                ]
                if pending:
                    grouped_jobs[target_collection or workflow["name"]] = pending
            with self.lock:
                self.state["status"] = "running"
                self.state["total"] = len(jobs)
                self.state["current"] = resume_from
            cursor = resume_from
            if resume_from:
                self._log(f"Продолжаю с кадра {resume_from + 1} из {len(jobs)}.")
            for folder, folder_jobs in grouped_jobs.items():
                if self.stop_requested:
                    break
                if folder != workflow["name"] and not await self._find_collection(folder, parent_name=workflow["name"]):
                    raise RuntimeError(
                        f"В Flow не найдена папка «{folder}». Сначала нажми «Создать папки серий в Flow»."
                    )
                with self.lock:
                    self.state["current"] = cursor
                    self.state["current_name"] = f"Проверяю папку: {folder}"
                await self._open_collection(folder, parent_name=workflow["name"] if folder != workflow["name"] else None)
                collection_files = await self._wait_for_collection_files(folder_jobs)
                existing_files = {filename.casefold() for filename in collection_files}
                missing_jobs = [job for job in folder_jobs if job["filename"].casefold() not in existing_files]
                already_present = [job for job in folder_jobs if job["filename"].casefold() in existing_files]
                for job in already_present:
                    self._mark_job_complete(workflow_id, job["filename"], jobs)
                completed_in_folder = len(already_present)
                cursor += completed_in_folder
                self._log(
                    f"{folder}: найдено {completed_in_folder} из {len(folder_jobs)} файлов; "
                    f"генерирую этот блок перед переходом к следующему."
                )
                if storyboard_mode:
                    for batch_start in range(0, len(missing_jobs), STORYBOARD_BATCH_SIZE):
                        if self.stop_requested:
                            break
                        batch = missing_jobs[batch_start:batch_start + STORYBOARD_BATCH_SIZE]
                        first_job_index = index_by_filename.get(batch[0]["filename"].casefold(), cursor)
                        cursor = max(cursor, first_job_index + len(batch))
                        with self.lock:
                            self.state["current"] = cursor
                            self.state["current_name"] = (
                                f"Серия {batch[0]['series']} · Блок {batch[0]['block']} · "
                                f"Пачка {batch_start + 1}–{batch_start + len(batch)}"
                            )
                        reference_names = sorted({
                            Path(name).name for job in batch for name in job.get("reference_names", [])
                        }, key=str.casefold)
                        await self._attach_flow_references(reference_names)
                        found, missing = await self._generate_storyboard_batch(
                            batch, first_job_index + 1, len(jobs)
                        )
                        for filename in found:
                            self._mark_job_complete(workflow_id, filename, jobs)
                        if missing:
                            missing_text = ", ".join(sorted(missing, key=str.casefold))
                            raise RuntimeError(
                                f"Flow завершил запрос, но в коллекции не найдены файлы: {missing_text}. "
                                "Уже найденные кадры сохранены; повторный запуск продолжит с отсутствующих."
                            )
                else:
                    for job in missing_jobs:
                        if self.stop_requested:
                            break
                        job_index = index_by_filename.get(job["filename"].casefold(), cursor)
                        cursor = max(cursor, job_index + 1)
                        with self.lock:
                            self.state["current"] = cursor
                            self.state["current_name"] = job["name"]
                        await self._attach_flow_references(job.get("reference_names", []))
                        await self._generate_reference(job, cursor, len(jobs))
                        self._mark_job_complete(workflow_id, job["filename"], jobs)
            if self.stop_requested:
                self._save_progress(workflow_id, status="stopped", last_error=None)
            else:
                self._save_progress(workflow_id, status="completed", next_index=len(jobs), last_error=None)

            with self.lock:
                stopped = self.stop_requested
                self.state["status"] = "stopped" if stopped else "completed"
                self.state["current_name"] = None
            self._log("Очередь остановлена. Браузер оставлен открытым." if stopped else "Очередь завершена. Браузер оставлен открытым.")
        except Exception as exc:
            stopped = self.stop_requested
            self._save_progress(
                workflow_id,
                status="stopped" if stopped else "error",
                last_error=str(exc) if not stopped else None,
            )
            with self.lock:
                self.state["status"] = "stopped" if stopped else "error"
                self.state["current_name"] = None
            if stopped:
                self._log("Очередь остановлена. Браузер оставлен открытым.")
            else:
                self._log("Ошибка выполнения:\n" + "".join(traceback.format_exception(exc)))


RUNNER = FlowRunner()


def read_workflows() -> list[dict[str, Any]]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not WORKFLOWS_FILE.exists():
        return []
    return json.loads(WORKFLOWS_FILE.read_text(encoding="utf-8"))


def write_workflows(workflows: list[dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    WORKFLOWS_FILE.write_text(json.dumps(workflows, ensure_ascii=False, indent=2), encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _json(self, status: int, data: Any) -> None:
        payload = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self) -> None:
        route = urlparse(self.path).path
        if route == "/api/state":
            self._json(200, {"workflows": read_workflows(), "runner": RUNNER.snapshot()})
            return
        if route.startswith("/api/workflows/") and route.endswith("/download-archive"):
            workflow_id = route.split("/")[3]
            try:
                archive = RUNNER.download_project_archive(workflow_id)
                size = archive.stat().st_size
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(size))
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(archive.name)}")
                self.end_headers()
                with archive.open("rb") as stream:
                    while chunk := stream.read(1024 * 1024):
                        self.wfile.write(chunk)
            except Exception as exc:
                self._json(400, {"error": str(exc)})
            return
        if route == "/":
            page = (STATIC_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
            return
        self._json(404, {"error": "Не найдено"})

    def do_POST(self) -> None:
        route = urlparse(self.path).path
        try:
            body = self._body()
            if route == "/api/workflows":
                name = str(body.get("name", "")).strip()
                title = str(body.get("video_title", "")).strip()
                if not name or not title:
                    raise ValueError("Укажи название воркфлоу и название видео.")
                workflows = read_workflows()
                workflow_id = uuid.uuid4().hex[:10]
                workflow = {
                    "id": workflow_id,
                    "name": name,
                    "video_title": title,
                    "source": "",
                    "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                }
                workflow["assets_folder"] = create_project_assets(name, workflow_id)
                workflows.insert(0, workflow)
                write_workflows(workflows)
                self._json(201, workflow)
                return
            if route.startswith("/api/workflows/") and route.endswith("/rename"):
                workflow_id = route.split("/")[3]
                name = str(body.get("name", "")).strip()
                if not name:
                    raise ValueError("Название воркфлоу не может быть пустым.")
                if len(name) > 120:
                    raise ValueError("Название воркфлоу должно быть короче 120 символов.")
                workflows = read_workflows()
                workflow = next((w for w in workflows if w["id"] == workflow_id), None)
                if workflow is None:
                    raise ValueError("Воркфлоу не найден.")
                workflow.setdefault("flow_collection_name", workflow["name"])
                workflow["name"] = name
                write_workflows(workflows)
                self._json(200, workflow)
                return
            if route == "/api/parse":
                jobs = parse_markdown_text(str(body.get("source", "")))
                self._json(200, jobs)
                return
            if route == "/api/parse-storyboard":
                try:
                    series = int(body.get("series", 0))
                    block = int(body.get("block", 0))
                except (TypeError, ValueError) as exc:
                    raise ValueError("Выбери серию и блок от 1 до 3.") from exc
                if series not in (1, 2) or block not in (1, 2, 3):
                    raise ValueError("Поддерживаются серии 1–2 и блоки 1–3.")
                jobs = parse_storyboard_text(str(body.get("source", "")), series, block)
                self._json(200, jobs)
                return
            if route.startswith("/api/workflows/") and route.endswith("/storyboard"):
                workflow_id = route.split("/")[3]
                workflows = read_workflows()
                workflow = next((w for w in workflows if w["id"] == workflow_id), None)
                if workflow is None:
                    raise ValueError("Воркфлоу не найден.")
                series = str(body.get("series", ""))
                block = str(body.get("block", ""))
                if series not in {"1", "2"} or block not in {"1", "2", "3"}:
                    raise ValueError("Поддерживаются серии 1–2 и блоки 1–3.")
                storyboard = workflow.setdefault("storyboard", {})
                storyboard.setdefault(series, {})[block] = str(body.get("source", ""))
                write_workflows(workflows)
                self._json(200, {"ok": True, "storyboard": storyboard})
                return
            if route.startswith("/api/workflows/") and route.endswith("/storyboard-all"):
                workflow_id = route.split("/")[3]
                workflows = read_workflows()
                workflow = next((w for w in workflows if w["id"] == workflow_id), None)
                if workflow is None:
                    raise ValueError("Воркфлоу не найден.")
                submitted = body.get("storyboard", {})
                if not isinstance(submitted, dict):
                    raise ValueError("Промпты серий должны быть объектом с блоками 1–3.")
                storyboard: dict[str, dict[str, str]] = {}
                for series in ("1", "2"):
                    series_data = submitted.get(series, {})
                    if not isinstance(series_data, dict):
                        raise ValueError(f"Серия {series}: ожидаются блоки 1–3.")
                    storyboard[series] = {
                        str(block): str(series_data.get(str(block), ""))
                        for block in (1, 2, 3)
                    }
                workflow["storyboard"] = storyboard
                write_workflows(workflows)
                self._json(200, {"ok": True, "storyboard": storyboard})
                return
            if route.startswith("/api/workflows/") and route.endswith("/prepare-series-libraries"):
                workflow_id = route.split("/")[3]
                RUNNER.prepare_series_libraries(workflow_id)
                self._json(200, {"ok": True, "series": [1, 2], "blocks": [1, 2, 3]})
                return
            if route.startswith("/api/workflows/") and route.endswith("/prepare-libraries"):
                workflow_id = route.split("/")[3]
                source = str(body.get("source", "")).strip()
                if not source:
                    raise ValueError("Вставь промпты, чтобы определить блоки.")
                workflows = read_workflows()
                workflow = next((w for w in workflows if w["id"] == workflow_id), None)
                if not workflow:
                    raise ValueError("Воркфлоу не найден.")
                workflow["source"] = source
                write_workflows(workflows)
                jobs = parse_markdown_text(source)
                # Flow library layout for this workflow is fixed to three blocks;
                # step 4 remains in the prompt queue but shares the final block.
                block_numbers = [1, 2, 3]
                RUNNER.prepare_libraries(workflow_id, block_numbers)
                self._json(200, {"ok": True, "jobs": jobs, "blocks": block_numbers})
                return
            if route.startswith("/api/workflows/") and route.endswith("/source"):
                workflow_id = route.split("/")[3]
                workflows = read_workflows()
                workflow = next((w for w in workflows if w["id"] == workflow_id), None)
                if workflow is None:
                    raise ValueError("Воркфлоу не найден.")
                workflow["source"] = str(body.get("source", ""))
                write_workflows(workflows)
                self._json(200, {"ok": True})
                return
            if route.startswith("/api/workflows/") and route.endswith("/start"):
                workflow_id = route.split("/")[3]
                workflow = next((w for w in read_workflows() if w["id"] == workflow_id), None)
                if workflow is None:
                    raise ValueError("Воркфлоу не найден.")
                workflows = read_workflows()
                mode = str(body.get("mode", "references"))
                target_collection = None
                validate_dependencies = True
                block_numbers: list[int] = []
                if mode == "storyboard_batch":
                    workflow = next(item for item in workflows if item["id"] == workflow_id)
                    storyboard = workflow.get("storyboard", {})
                    jobs = []
                    empty_blocks = []
                    for series in (1, 2):
                        for block in (1, 2, 3):
                            source = str(storyboard.get(str(series), {}).get(str(block), "")).strip()
                            if source:
                                jobs.extend(parse_storyboard_text(source, series, block))
                            else:
                                empty_blocks.append(f"Серия {series} · Блок {block}")
                    if empty_blocks:
                        raise ValueError("Заполни все шесть блоков перед общей генерацией. Пустые: " + ", ".join(empty_blocks))
                    if not jobs:
                        raise ValueError("Вставь промпты хотя бы в один блок серии.")
                    validate_dependencies = False
                elif mode == "storyboard":
                    source = str(body.get("source", "")).strip()
                    if not source:
                        raise ValueError("Вставь промпты кадров выбранного блока.")
                    try:
                        series = int(body.get("series", 0))
                        block = int(body.get("block", 0))
                    except (TypeError, ValueError) as exc:
                        raise ValueError("Выбери серию и блок от 1 до 3.") from exc
                    if series not in (1, 2) or block not in (1, 2, 3):
                        raise ValueError("Поддерживаются серии 1–2 и блоки 1–3.")
                    workflow = next(item for item in workflows if item["id"] == workflow_id)
                    storyboard = workflow.setdefault("storyboard", {})
                    storyboard.setdefault(str(series), {})[str(block)] = source
                    jobs = parse_storyboard_text(source, series, block)
                    target_collection = f"Серия {series} — Блок {block}"
                    validate_dependencies = False
                else:
                    source = str(body.get("source", workflow.get("source", ""))).strip()
                    if not source:
                        raise ValueError("Вставь текст с референсами перед запуском.")
                    workflow = next(item for item in workflows if item["id"] == workflow_id)
                    workflow["source"] = source
                    jobs = parse_markdown_text(source)
                    block_numbers = [1, 2, 3]
                write_workflows(workflows)
                RUNNER.start(
                    workflow_id,
                    jobs,
                    block_numbers,
                    target_collection=target_collection,
                    validate_dependencies=validate_dependencies,
                )
                self._json(202, {"ok": True, "jobs": jobs})
                return
            if route == "/api/stop":
                RUNNER.stop()
                self._json(200, {"ok": True})
                return
            if route == "/api/open-browser":
                RUNNER.open_browser()
                self._json(200, {"ok": True})
                return
            if route == "/api/close-browser":
                RUNNER.close_browser()
                self._json(200, {"ok": True})
                return
            self._json(404, {"error": "Не найдено"})
        except Exception as exc:
            self._json(400, {"error": str(exc)})


if __name__ == "__main__":
    bind_host = os.environ.get("DASHBOARD_HOST", "127.0.0.1")
    server = ThreadingHTTPServer((bind_host, 8765), Handler)
    print(f"Flow dashboard listening on {bind_host}:8765")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
