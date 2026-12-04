#!/usr/bin/env python3
"""
Утилита для регистрации готового ролика в единый дашборд AutomatedShorts.

Пример использования агентом после рендера ролика:
  python3 scripts/register_video.py \
    --id "my-short-01" \
    --title "Заголовок для YouTube Shorts" \
    --description "Описание ролика #shorts" \
    --tags "shorts,факты,история" \
    --category 24 \
    --channel "my-channel-id" \
    --video "/path/to/final.mp4" \
    --thumbnail "/path/to/cover.jpg" \
    --voice "/path/to/vo.mp3" \
    --words "/path/to/words.json" \
    --script "/path/to/script.txt"
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
VIDEOS_JSON = DATA_DIR / "videos.json"
VIDEOS_DIR = ROOT / "videos"


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9а-яА-ЯёЁ_-]+", "-", text.strip()).strip("-").lower()
    if not slug:
        slug = f"video-{int(datetime.now().timestamp())}"
    return slug[:64]


def probe_duration(video_path: Path) -> float | None:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return round(float(out), 2)
    except Exception:
        return None


def copy_if_needed(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() != dst.resolve():
        shutil.copy2(src, dst)
    return dst


def main() -> None:
    parser = argparse.ArgumentParser(description="Загрузить готовый ролик в единый дашборд AutomatedShorts")
    parser.add_argument("--id", help="Уникальный slug/ID ролика (по умолчанию генерируется из title)")
    parser.add_argument("--title", required=True, help="Заголовок ролика для YouTube")
    parser.add_argument("--description", default="", help="Описание ролика для YouTube")
    parser.add_argument("--tags", default="shorts", help="Теги через запятую")
    parser.add_argument("--category", default="24", help="ID категории YouTube (20=Gaming, 22=People, 24=Entertainment, 27=Education, 28=Science)")
    parser.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"], help="Статус доступа по умолчанию")
    parser.add_argument("--channel", default="", help="ID канала из data/channels.json (опционально)")
    parser.add_argument("--account-id", default="", help="ID YouTube-аккаунта из youtube-uploader (опционально)")
    parser.add_argument("--video", required=True, help="Путь к готовому видеофайлу (.mp4/.mov/.webm)")
    parser.add_argument("--thumbnail", help="Путь к обложке (.jpg/.png/.webp)")
    parser.add_argument("--voice", help="Путь к файлу озвучки (.mp3/.wav)")
    parser.add_argument("--words", help="Путь к файлу пословных таймингов (words.json)")
    parser.add_argument("--script", help="Путь к текстовому файлу сценария или сам текст сценария")
    parser.add_argument("--notes", default="", help="Заметки/комментарии по ролику")
    parser.add_argument("--status", default="ready", choices=["draft", "ready", "scheduled", "published"], help="Статус ролика")
    args = parser.parse_args()

    video_src = Path(args.video).expanduser().resolve()
    if not video_src.exists():
        raise SystemExit(f"Видеофайл не найден: {video_src}")

    video_id = slugify(args.id or args.title)
    dest_dir = VIDEOS_DIR / video_id
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Копируем видео
    video_ext = video_src.suffix.lower() or ".mp4"
    video_dst = copy_if_needed(video_src, dest_dir / f"final{video_ext}")
    duration = probe_duration(video_dst)

    # Копируем обложку
    thumb_rel = None
    if args.thumbnail:
        thumb_src = Path(args.thumbnail).expanduser().resolve()
        if thumb_src.exists():
            thumb_ext = thumb_src.suffix.lower() or ".jpg"
            thumb_dst = copy_if_needed(thumb_src, dest_dir / f"thumbnail{thumb_ext}")
            thumb_rel = f"{video_id}/{thumb_dst.name}"

    # Копируем озвучку
    voice_rel = None
    if args.voice:
        voice_src = Path(args.voice).expanduser().resolve()
        if voice_src.exists():
            voice_ext = voice_src.suffix.lower() or ".mp3"
            voice_dst = copy_if_needed(voice_src, dest_dir / "voice" / f"vo{voice_ext}")
            voice_rel = f"{video_id}/voice/{voice_dst.name}"

    # Копируем words.json
    words_rel = None
    if args.words:
        words_src = Path(args.words).expanduser().resolve()
        if words_src.exists():
            words_dst = copy_if_needed(words_src, dest_dir / "voice" / "words.json")
            words_rel = f"{video_id}/voice/{words_dst.name}"

    # Сохраняем текст сценария
    script_text = ""
    if args.script:
        maybe_path = Path(args.script).expanduser()
        if maybe_path.exists() and maybe_path.is_file():
            script_text = maybe_path.read_text(encoding="utf-8")
        else:
            script_text = args.script
        (dest_dir / "script.txt").write_text(script_text, encoding="utf-8")

    now_iso = datetime.now(timezone.utc).isoformat()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    videos = []
    if VIDEOS_JSON.exists():
        try:
            videos = json.loads(VIDEOS_JSON.read_text(encoding="utf-8"))
        except Exception:
            videos = []

    existing = next((v for v in videos if v.get("id") == video_id), None)

    channel_id = args.channel or (existing.get("channelId", "") if existing else "")
    account_id = args.account_id or (existing.get("accountId", "") if existing else "")
    if not account_id and channel_id and (DATA_DIR / "channels.json").exists():
        try:
            chs = json.loads((DATA_DIR / "channels.json").read_text(encoding="utf-8"))
            matched_ch = next((c for c in chs if c.get("id") == channel_id), None)
            if matched_ch and matched_ch.get("youtubeAccountId"):
                account_id = matched_ch["youtubeAccountId"]
        except Exception:
            pass

    record = {
        "id": video_id,
        "title": args.title,
        "description": args.description,
        "tags": args.tags,
        "categoryId": str(args.category),
        "privacyStatus": args.privacy,
        "channelId": channel_id,
        "accountId": account_id,
        "status": args.status,
        "durationSec": duration,
        "fileSizeBytes": video_dst.stat().st_size,
        "videoPath": f"{video_id}/{video_dst.name}",
        "thumbnailPath": thumb_rel or (existing.get("thumbnailPath") if existing else None),
        "voicePath": voice_rel or (existing.get("voicePath") if existing else None),
        "wordsPath": words_rel or (existing.get("wordsPath") if existing else None),
        "script": script_text or (existing.get("script", "") if existing else ""),
        "notes": args.notes or (existing.get("notes", "") if existing else ""),
        "publishAt": existing.get("publishAt") if existing else None,
        "youtubeUrl": existing.get("youtubeUrl") if existing else None,
        "youtubeVideoId": existing.get("youtubeVideoId") if existing else None,
        "createdAt": existing.get("createdAt", now_iso) if existing else now_iso,
        "updatedAt": now_iso,
    }

    if existing:
        videos = [record if v.get("id") == video_id else v for v in videos]
    else:
        videos.insert(0, record)

    VIDEOS_JSON.write_text(json.dumps(videos, ensure_ascii=False, indent=2), encoding="utf-8")
    (dest_dir / "meta.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"OK: Ролик '{video_id}' зарегистрирован в дашборде ({dest_dir})")


if __name__ == "__main__":
    main()
