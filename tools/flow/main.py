"""Последовательная отправка промптов в Google Flow через nodriver."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any

import nodriver as uc


ROOT = Path(__file__).resolve().parent
PROFILE_DIR = Path(os.environ.get("NODRIVER_PROFILE_DIR", ROOT / "data" / "nodriver-profile")).expanduser()
PROJECT_URL = os.environ.get(
    "FLOW_PROJECT_URL",
    "https://flow.google.com/project/4d3354c5-0047-493f-a686-aeed9069def0",
)
PROMPT_SELECTOR = "flow-rich-text-editor.prompt-input [contenteditable=\"true\"]"
SUBMIT_SELECTOR = 'button[aria-label="Start generation"]'
FILE_SELECTOR = 'input[type="file"]'


def load_jobs(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    jobs = data.get("jobs") if isinstance(data, dict) else data
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("В JSON нужен непустой список jobs.")

    for index, job in enumerate(jobs, start=1):
        if not isinstance(job, dict) or not isinstance(job.get("prompt"), str):
            raise ValueError(f"Элемент {index}: укажи строковое поле prompt.")
        refs = job.get("references", [])
        if not isinstance(refs, list):
            raise ValueError(f"Элемент {index}: references должен быть списком путей.")
        for ref in refs:
            ref_path = (path.parent / ref).resolve()
            if not ref_path.is_file():
                raise FileNotFoundError(f"Не найден референс: {ref_path}")
    return jobs


def parse_markdown(path: Path) -> list[dict[str, Any]]:
    """Разбирает список референсов вида **`name.png`** prompt text."""
    return parse_markdown_text(path.read_text(encoding="utf-8"))


def parse_markdown_text(text: str) -> list[dict[str, Any]]:
    """Разбирает вставленный пользователем Markdown без привязки к файлу."""
    # Предпочтительный формат: явные поля Файл / Требуемые референсы / Промпт.
    structured = list(re.finditer(r"(?im)^\s*Файл:\s*`?([\w.-]+\.png)`?\s*$", text))
    if structured:
        jobs = []
        for index, match in enumerate(structured):
            end = structured[index + 1].start() if index + 1 < len(structured) else len(text)
            block = text[match.end():end]
            refs_match = re.search(r"(?im)^\s*Требуемые референсы:\s*(.*?)\s*$", block)
            prompt_match = re.search(r"(?im)^\s*Промпт:\s*", block)
            if not prompt_match:
                raise ValueError(f"Для {match.group(1)} не найдено поле «Промпт:».")
            prompt_body = block[prompt_match.end():]
            next_step = re.search(r"(?im)^\s*(?:#{1,6}\s*)?Шаг\b", prompt_body)
            if next_step:
                prompt_body = prompt_body[:next_step.start()]
            prompt = prompt_body.strip()
            raw_refs = refs_match.group(1) if refs_match else "нет"
            references = [] if raw_refs.casefold() in {"нет", "—", "-", "none"} else re.findall(r"[\w.-]+\.png", raw_refs, re.IGNORECASE)
            filename = match.group(1)
            step_matches = list(re.finditer(r"(?im)^\s*(?:#{1,6}\s*)?Шаг\s*(\d+)\b", text[:match.start()]))
            jobs.append({
                "name": Path(filename).stem,
                "filename": filename,
                "step": int(step_matches[-1].group(1)) if step_matches else 1,
                "prompt": prompt,
                "reference_names": references,
            })
        return jobs

    filename_pattern = re.compile(
        r"\*\*\s*`?([\w.-]+\.png)`?\s*\*\*",
        re.IGNORECASE,
    )
    matches = list(filename_pattern.finditer(text))
    if not matches:
        # При копировании из редакторов иногда теряются обратные кавычки или
        # добавляются пробелы/переносы внутри жирного выделения.
        filename_pattern = re.compile(
            r"\*\*[^*\n]*?([\w-]+\.png)[^*\n]*\*\*",
            re.IGNORECASE,
        )
        matches = list(filename_pattern.finditer(text))
    if not matches:
        raise ValueError(
            "Не нашёл имена файлов изображений. Проверь, что каждый промпт начинается "
            "с выделенного имени, например **`char_classmate.png`**."
        )

    jobs: list[dict[str, Any]] = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[match.end():end].strip()
        ref_header = re.match(
            r"Требуемые референсы:\s*((?:`?[\w-]+\.png`?(?:\s*,\s*)?)+)\s*",
            body,
            re.IGNORECASE,
        )
        references = re.findall(r"[\w-]+\.png", ref_header.group(1), re.IGNORECASE) if ref_header else []
        if ref_header:
            body = body[ref_header.end():].lstrip()
        filename = match.group(1)
        references = [ref for ref in references if ref.casefold() != filename.casefold()]
        step_matches = list(re.finditer(r"(?im)^\s*(?:#{1,6}\s*)?Шаг\s*(\d+)\b", text[:match.start()]))
        jobs.append({
            "name": Path(filename).stem,
            "filename": filename,
            "step": int(step_matches[-1].group(1)) if step_matches else 1,
            "prompt": body,
            "reference_names": references,
        })
    return jobs


async def attach_references(tab: Any, paths: list[Path]) -> None:
    """Прикрепляет файлы к активному промпту через file input Flow."""
    for path in paths:
        file_input = await tab.select(FILE_SELECTOR, timeout=3)
        if not file_input:
            raise RuntimeError(
                "Flow пока не показывает input загрузки. Откройте добавление референса "
                "в панели промпта и повторите запуск."
            )
        await file_input.send_file(str(path))
        await tab.sleep(1)


async def run(jobs: list[dict[str, Any]], jobs_file: Path) -> None:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    browser = await uc.start(headless=False, user_data_dir=str(PROFILE_DIR))
    try:
        tab = await browser.get(PROJECT_URL)
        print(f"Проект Flow: {PROJECT_URL}")
        print(f"Постоянный профиль: {PROFILE_DIR}")

        for index, job in enumerate(jobs, start=1):
            name = job.get("name", f"asset_{index:02d}")
            refs = [(jobs_file.parent / p).resolve() for p in job.get("references", [])]
            if refs:
                await attach_references(tab, refs)

            editor = await tab.select(PROMPT_SELECTOR, timeout=20)
            if not editor:
                raise RuntimeError("Не найдено поле ввода промпта Flow.")
            await editor.click()
            await editor.clear_input()
            await editor.send_keys(job["prompt"])

            submit = await tab.select(SUBMIT_SELECTOR, timeout=10)
            if not submit:
                raise RuntimeError("Не найдена кнопка Start generation.")
            await tab.sleep(0.5)
            if await submit.get_attribute("disabled") is not None:
                raise RuntimeError(f"Flow не активировал отправку для задания {name}.")

            print(f"[{index}/{len(jobs)}] Отправляю: {name}")
            await submit.click()
            # Даём Flow принять отправку до перехода к следующему заданию.
            await tab.sleep(float(job.get("submit_wait_seconds", 2)))

        print("Очередь отправлена. Профиль сохранён для следующего запуска.")
    finally:
        browser.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, default=ROOT / "jobs.json")
    parser.add_argument("--parse-only", action="store_true", help="Разобрать Markdown в JSON и показать результат")
    args = parser.parse_args()
    input_file = args.input.resolve()
    if input_file.suffix.lower() in {".md", ".markdown", ".txt"}:
        jobs = parse_markdown(input_file)
        if args.parse_only:
            print(json.dumps(jobs, ensure_ascii=False, indent=2))
            return
        ready_jobs = [job for job in jobs if not job["reference_names"]]
        waiting_jobs = [job for job in jobs if job["reference_names"]]
        if not ready_jobs:
            raise SystemExit("В этом Markdown у всех изображений есть зависимости-референсы; пока нечего отправить без них.")
        uc.loop().run_until_complete(run(ready_jobs, input_file))
        if waiting_jobs:
            print("\nПока пропущены задания с референсами:")
            for job in waiting_jobs:
                print(f"- {job['name']}: {', '.join(job['reference_names'])}")
        return
    jobs_file = input_file
    jobs = load_jobs(jobs_file)
    uc.loop().run_until_complete(run(jobs, jobs_file))


if __name__ == "__main__":
    main()
