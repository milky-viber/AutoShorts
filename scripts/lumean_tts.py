#!/usr/bin/env python3
"""
Lumean TTS CLI & Automation Client for YTShorts.
API Docs: https://lumean.app/developers/docs | https://api.lumean.app/docs/llm.md

Usage:
  # Check connection & key info
  python3 scripts/lumean_tts.py --status

  # List user templates
  python3 scripts/lumean_tts.py --templates

  # List voices
  python3 scripts/lumean_tts.py --voices --search "Russian" --provider elevenlabs

  # Dry-run preview calculation (free)
  python3 scripts/lumean_tts.py --preview --text "Привет! Это проверка {{pause=1.0s}} студии озвучки."

  # Generate audio for raw text
  python3 scripts/lumean_tts.py --generate --text "Текст для озвучки" --out output.mp3

  # Generate voiceover for a specific episode from episodes.json
  python3 scripts/lumean_tts.py --channel 01_neizvedannoe --day 1 --index 1
"""

import os
import sys
import json
import time
import urllib.request
import urllib.error
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"
EPISODES_FILE = BASE_DIR / "data" / "episodes.json"
PRODUCTION_DIR = BASE_DIR / "production"

API_BASE = "https://api.lumean.app/api/public"


def get_api_key():
    """Load API key from environment variable or .env file."""
    key = os.getenv("LUMEAN_API_KEY")
    if key:
        return key.strip()

    if ENV_FILE.exists():
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("LUMEAN_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")

    raise RuntimeError(
        "LUMEAN_API_KEY not found! Set LUMEAN_API_KEY in environment or in .env file."
    )


class LumeanClient:
    def __init__(self, api_key=None):
        self.api_key = api_key or get_api_key()

    def _request(self, method, endpoint, payload=None, retries=3):
        url = f"{API_BASE}{endpoint}" if endpoint.startswith("/") else f"{API_BASE}/{endpoint}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None

        headers = {
            "X-API-KEY": self.api_key,
            "Accept": "application/json",
            "User-Agent": "YTShorts-LumeanStudio/1.0",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)

        for attempt in range(retries):
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="replace")
                try:
                    err_json = json.loads(err_body)
                except Exception:
                    err_json = {"raw": err_body}

                # Retry on 429 rate limit or 5xx server error
                if e.code in (429, 502, 503, 504) and attempt < retries - 1:
                    retry_after = float(e.headers.get("Retry-After", 2.0 * (attempt + 1)))
                    time.sleep(retry_after)
                    continue

                raise RuntimeError(f"HTTP {e.code} for {method} {url}: {err_json}")
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < retries - 1:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise RuntimeError(f"Network error for {method} {url}: {e}")

    def get_key_info(self):
        return self._request("GET", "/key")

    def get_templates(self, page=1, per_page=30):
        return self._request("GET", f"/templates?page={page}&per_page={min(per_page, 30)}")

    def get_voices(self, provider="elevenlabs", search=None, page=1, per_page=30, language=None):
        query = [f"provider={provider}", f"page={page}", f"per_page={per_page}"]
        if search:
            query.append(f"search={urllib.parse.quote(search)}")
        if language:
            query.append(f"language={urllib.parse.quote(language)}")
        return self._request("GET", f"/voices?{'&'.join(query)}")

    def preview_chunks(self, template_id, input_text):
        """Free preview of text chunks and token/cost estimate."""
        payload = {
            "template_id": template_id,
            "input_text": input_text,
            "task_type": "tts",
        }
        return self._request("POST", "/orders/chunks/preview", payload)

    def create_order(self, template_id, input_text, name=None, config_override=None):
        payload = {
            "template_id": template_id,
            "input_text": input_text,
            "task_type": "tts",
        }
        if name:
            payload["name"] = name
        if config_override:
            payload["config_override"] = config_override
        return self._request("POST", "/orders", payload)

    def get_order(self, order_id):
        return self._request("GET", f"/orders/{order_id}")

    def get_storage_url(self, path):
        """Exchange storage path for a signed download URL."""
        res = self._request("POST", "/storage/url", {"path": path})
        return res.get("data", {}).get("url")

    def download_file(self, path, dest_file_path):
        """Download file by storage path."""
        url = self.get_storage_url(path)
        if not url:
            raise RuntimeError(f"Could not get download URL for storage path: {path}")

        req = urllib.request.Request(url, headers={"User-Agent": "YTShorts-LumeanStudio/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            content = resp.read()
            dest_file_path = Path(dest_file_path)
            dest_file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(dest_file_path, "wb") as f:
                f.write(content)
        return dest_file_path

    def wait_for_order(self, order_id, poll_interval=2.0, timeout=180, on_progress=None):
        """Poll order until completed or failed."""
        start = time.time()
        last_status = None

        while time.time() - start < timeout:
            res = self.get_order(order_id)
            order = res.get("data", {})
            status = order.get("status")

            if status != last_status:
                last_status = status
                if on_progress:
                    on_progress(status, order)

            if status in ("completed", "result_delivered"):
                return order
            elif status in ("failed", "compensated", "cancelled"):
                err_msg = order.get("result", {}).get("user_message") or "Order failed without specific message"
                raise RuntimeError(f"Order {order_id} finished with status '{status}': {err_msg}")

            time.sleep(poll_interval)

        raise TimeoutError(f"Order {order_id} timed out after {timeout} seconds (last status: {last_status})")


def parse_result_json_to_words(result_json_path):
    """
    Convert Lumean's result.json alignment into the standard words.json format
    expected by Remotion edit scripts: [ {"w": "слово", "s": 0.0, "e": 0.25}, ... ]
    """
    with open(result_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    words = []

    # Case A: el-timestamps with characters/words
    if isinstance(data, dict):
        if "words" in data and isinstance(data["words"], list):
            for item in data["words"]:
                w = item.get("word") or item.get("text") or item.get("w")
                s = item["start"] if "start" in item else item.get("s", 0.0)
                e = item["end"] if "end" in item else item.get("e", 0.0)
                if w:
                    words.append({"w": str(w).strip(), "s": round(float(s), 2), "e": round(float(e), 2)})
        elif "characters" in data and "character_start_times_seconds" in data:
            # ElevenLabs raw alignment reconstruction
            chars = data.get("characters", [])
            starts = data.get("character_start_times_seconds", [])
            ends = data.get("character_end_times_seconds", [])
            
            cur_word = ""
            w_start = 0.0
            w_end = 0.0
            
            for ch, st, en in zip(chars, starts, ends):
                if ch.isspace():
                    if cur_word:
                        words.append({"w": cur_word, "s": round(w_start, 2), "e": round(w_end, 2)})
                        cur_word = ""
                else:
                    if not cur_word:
                        w_start = st
                    cur_word += ch
                    w_end = en
            if cur_word:
                words.append({"w": cur_word, "s": round(w_start, 2), "e": round(w_end, 2)})
        elif "items" in data and isinstance(data["items"], list):
            for item in data["items"]:
                w = item.get("w") or item.get("word")
                s = item.get("s") if "s" in item else item.get("start", 0)
                e = item.get("e") if "e" in item else item.get("end", 0)
                if w:
                    words.append({"w": str(w).strip(), "s": round(float(s), 2), "e": round(float(e), 2)})
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                w = item.get("w") or item.get("word") or item.get("text")
                s = item.get("s", item.get("start", 0))
                e = item.get("e", item.get("end", 0))
                if w:
                    words.append({"w": str(w).strip(), "s": round(float(s), 2), "e": round(float(e), 2)})

    return words


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Lumean TTS CLI for YTShorts")
    parser.add_argument("--status", action="store_true", help="Check Lumean API connection and key info")
    parser.add_argument("--templates", action="store_true", help="List user templates")
    parser.add_argument("--voices", action="store_true", help="List available voices")
    parser.add_argument("--provider", default="elevenlabs", choices=["elevenlabs", "cartesia", "heygen", "lumvoice"])
    parser.add_argument("--search", help="Search query for voices")
    parser.add_argument("--lang", default=None, help="Filter voices by language (e.g. ru)")
    parser.add_argument("--preview", action="store_true", help="Dry-run preview chunks and token cost")
    parser.add_argument("--generate", action="store_true", help="Generate speech")
    parser.add_argument("--text", help="Text to synthesize or preview")
    parser.add_argument("--template-id", help="Template UUID to use")
    parser.add_argument("--out", default="vo.mp3", help="Output audio file path")
    parser.add_argument("--channel", help="Channel ID (e.g. 01_neizvedannoe)")
    parser.add_argument("--day", type=int, help="Day number (e.g. 1)")
    parser.add_argument("--index", type=int, help="Episode index (e.g. 1)")
    parser.add_argument("--episode", help="Episode ID (e.g. 01_01_tokyo_2124)")

    args = parser.parse_args()

    client = LumeanClient()

    if args.status:
        info = client.get_key_info()
        data = info.get("data", {})
        print(f"✅ Lumean API Connected!")
        print(f"Key ID: {data.get('id')} | Name: '{data.get('name')}'")
        print(f"Permissions: {', '.join(data.get('permissions', []))}")
        return

    if args.templates:
        res = client.get_templates()
        items = res.get("data", {}).get("items", [])
        print(f"Found {len(items)} templates:")
        for t in items:
            cfg = t.get("config", {}) or {}
            tts = cfg.get("tts_settings", {}) or {}
            voice_id = tts.get("voice_id", "none")
            model = tts.get("model_id", "default")
            print(f"- [{t.get('id')}] '{t.get('name')}' (service: {t.get('service_key')}, model: {model}, voice: {voice_id})")
        return

    if args.voices:
        res = client.get_voices(provider=args.provider, search=args.search, language=args.lang)
        items = res.get("data", {}).get("items", [])
        print(f"Found {len(items)} voices ({args.provider}):")
        for v in items:
            print(f"- {v.get('name')} (ID: {v.get('voice_id')})")
            if v.get("preview_url"):
                print(f"  Preview: {v.get('preview_url')}")
        return

    # Determine template
    template_id = args.template_id
    if not template_id:
        tmpl_res = client.get_templates()
        items = tmpl_res.get("data", {}).get("items", [])
        if not items:
            print("❌ No templates found in your Lumean account. Please create one on lumean.app first.")
            sys.exit(1)
        template_id = items[0]["id"]
        tmpl_name = items[0]["name"]
    else:
        tmpl_name = template_id

    # Find episode if specified
    target_text = args.text
    target_out_dir = None

    if args.channel or args.episode:
        if not EPISODES_FILE.exists():
            print(f"❌ Episodes file not found: {EPISODES_FILE}")
            sys.exit(1)
        with open(EPISODES_FILE, "r", encoding="utf-8") as f:
            episodes = json.load(f)

        matched = None
        for ep in episodes:
            if args.episode and (ep.get("id") == args.episode or ep.get("slug") == args.episode):
                matched = ep
                break
            if args.channel and ep.get("channelId") == args.channel:
                if args.day is not None and ep.get("dayNumber") != args.day:
                    continue
                if args.index is not None and ep.get("episodeIndex") != args.index:
                    continue
                matched = ep
                break

        if not matched:
            print(f"❌ Could not find episode matching parameters (channel={args.channel}, day={args.day}, index={args.index}, ep={args.episode})")
            sys.exit(1)

        print(f"🎬 Target Episode: {matched.get('title')} ({matched.get('id')})")
        target_text = matched.get("voiceoverText")
        
        # Locate production dir
        ch_id = matched.get("channelId")
        day_str = f"day_{matched.get('dayNumber'):02d}"
        slug = matched.get("slug", f"short_{matched.get('episodeIndex'):02d}")
        
        day_path = PRODUCTION_DIR / ch_id / day_str
        short_folders = list(day_path.glob(f"short_{matched.get('episodeIndex'):02d}_*")) if day_path.exists() else []
        target_out_dir = short_folders[0] / "voiceover" if short_folders else day_path / f"short_{matched.get('episodeIndex'):02d}_{slug}" / "voiceover"
        print(f"📁 Output Directory: {target_out_dir}")

    if not target_text:
        print("❌ No text provided. Pass --text '...' or specify --channel/--episode.")
        sys.exit(1)

    if args.preview:
        print(f"🔍 Calculating preview for {len(target_text)} chars with template '{tmpl_name}'...")
        prev = client.preview_chunks(template_id, target_text)
        summary = prev.get("data", {}).get("summary", {})
        print("--- Preview Summary ---")
        print(f"Chunks: {summary.get('chunks_count')}")
        print(f"Voiced chars: {summary.get('voiced_length')}")
        print(f"Pauses: {summary.get('pause_count')} ({summary.get('total_pause_seconds')}s)")
        cost = summary.get("cost_display", {}).get("amounts", {})
        rub = cost.get("rub", {}).get("amount_formatted")
        lmc = cost.get("lmc", {}).get("amount_formatted")
        print(f"Estimated Cost: {rub} ₽ ({lmc} LUMC)")
        return

    if args.generate or target_out_dir:
        print(f"🚀 Creating Lumean order using template [{template_id}]...")
        order_res = client.create_order(template_id, target_text)
        order_data = order_res.get("data", {})
        order_id = order_data.get("id")
        print(f"Order created! ID: {order_id} (Status: {order_data.get('status')})")

        print("⏳ Waiting for synthesis to complete...")
        final_order = client.wait_for_order(
            order_id,
            on_progress=lambda st, o: print(f"  → Status: {st} (chunks: {o.get('completed_chunks', 0)}/{o.get('total_chunks', 1)})")
        )

        res_files = final_order.get("result", {}).get("files", [])
        service_files = final_order.get("result", {}).get("service_files", [])

        if not res_files:
            print("❌ Order completed but no audio files returned in result.files[]")
            sys.exit(1)

        main_audio_path = res_files[0]

        if target_out_dir:
            target_out_dir.mkdir(parents=True, exist_ok=True)
            audio_dest = target_out_dir / "vo.mp3"
        else:
            audio_dest = Path(args.out)

        print(f"⬇️ Downloading generated audio from {main_audio_path}...")
        client.download_file(main_audio_path, audio_dest)
        print(f"✅ Audio saved: {audio_dest} ({round(audio_dest.stat().st_size / 1024, 1)} KB)")

        # Download service files (subtitles / result.json)
        result_json_storage = next((p for p in service_files if p.endswith("result.json")), None)
        srt_storage = next((p for p in service_files if p.endswith("subtitles.srt")), None)

        if srt_storage and target_out_dir:
            srt_dest = target_out_dir / "subtitles.srt"
            client.download_file(srt_storage, srt_dest)
            print(f"✅ Subtitles saved: {srt_dest}")

        if result_json_storage and target_out_dir:
            temp_json_dest = target_out_dir / "lumean_result.json"
            client.download_file(result_json_storage, temp_json_dest)
            try:
                words = parse_result_json_to_words(temp_json_dest)
                if words:
                    words_dest = target_out_dir / "words.json"
                    with open(words_dest, "w", encoding="utf-8") as wf:
                        json.dump(words, wf, ensure_ascii=False, indent=2)
                    print(f"✅ Karaoke words.json generated directly from Lumean! ({len(words)} words) -> {words_dest}")
            except Exception as e:
                print(f"⚠️ Note on result.json parsing: {e}")

        print("🎉 Voiceover generation complete!")


if __name__ == "__main__":
    main()
