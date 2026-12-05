#!/usr/bin/env python3
"""
Grok (xAI API) Shorts Script & Metadata Generator for AutoShorts.

Uses xAI's OpenAI-compatible Chat Completions API (https://api.x.ai/v1/chat/completions)
to generate retention-optimized YouTube Shorts scripts, hooks, seamless loop endings,
titles, descriptions, and tags ready for Lumean TTS and `scripts/register_video.py`.

Usage:
  # Preview prompt without calling the API
  python3 scripts/grok_scriptgen.py --topic "Why the $1M empty website worked" --dry-run

  # Generate script.txt + meta.json into a folder
  python3 scripts/grok_scriptgen.py \
    --topic "How LEGO avoided bankruptcy in 2004" \
    --lang en \
    --duration 35 \
    --out-dir videos/lego-turnaround
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"
XAI_API_URL = "https://api.x.ai/v1/chat/completions"


def load_env_var(name: str, default: str | None = None) -> str | None:
    val = os.getenv(name)
    if val:
        return val.strip()
    if ENV_FILE.exists():
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith(f"{name}="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return default


def build_messages(topic: str, lang: str, duration: int, style: str) -> list[dict]:
    word_budget = max(55, int(duration * 2.5))
    system_prompt = (
        "You are an expert YouTube Shorts scriptwriter and retention engineer. "
        "Return ONLY valid JSON with keys: "
        "`title` (string, <=70 chars), "
        "`description` (string, 2-3 lines + 3-5 hashtags), "
        "`tags` (array of 6-10 short strings), "
        "`hook` (first 2.5s sentence, curiosity gap, no greeting), "
        "`script` (full voiceover text including the hook and a seamless loop ending, "
        f"around {word_budget} words for a ~{duration}s Short), "
        "`visual_beats` (array of objects with `t_sec` and `visual` describing a visual change every 2s)."
    )
    user_prompt = (
        f"Topic: {topic}\n"
        f"Language: {lang}\n"
        f"Target duration: {duration} seconds\n"
        f"Style / tone: {style}\n\n"
        "Constraints:\n"
        "- No generic intros ('Hi guys', 'Today we will talk about'). Start directly with a high-tension fact or paradox.\n"
        "- End with a seamless loop line that grammatically flows back into the hook.\n"
        "- No outro CTAs ('Like and subscribe').\n"
        "- Output strict JSON only, without markdown fences."
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def call_grok(api_key: str, model: str, messages: list[dict], temperature: float = 0.7) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }
    req = urllib.request.Request(
        XAI_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "AutoShorts-GrokScriptGen/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"xAI API HTTP {err.code}: {detail}") from err

    content = body["choices"][0]["message"]["content"]
    return json.loads(content)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate YouTube Shorts scripts using xAI Grok API")
    parser.add_argument("--topic", required=True, help="Core topic, paradox, or story hook")
    parser.add_argument("--lang", default="en", help="Output language (e.g. en, ru)")
    parser.add_argument("--duration", type=int, default=35, help="Target Short duration in seconds")
    parser.add_argument("--style", default="fast-paced documentary explainer", help="Narrative tone")
    parser.add_argument("--model", default=None, help="xAI model override (default: XAI_MODEL or grok-3-latest)")
    parser.add_argument("--out-dir", help="Optional directory to save script.txt and grok_meta.json")
    parser.add_argument("--dry-run", action="store_true", help="Print the prompt payload without calling xAI API")
    args = parser.parse_args()

    model = args.model or load_env_var("XAI_MODEL", "grok-3-latest")
    messages = build_messages(args.topic, args.lang, args.duration, args.style)

    if args.dry_run:
        print(json.dumps({"endpoint": XAI_API_URL, "model": model, "messages": messages}, ensure_ascii=False, indent=2))
        return

    api_key = load_env_var("XAI_API_KEY")
    if not api_key or api_key == "your_xai_api_key_here":
        print("Error: XAI_API_KEY is not set. Add it to .env or export XAI_API_KEY.", file=sys.stderr)
        sys.exit(1)

    result = call_grok(api_key=api_key, model=model, messages=messages)

    if args.out_dir:
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "script.txt").write_text(result.get("script", "").strip() + "\n", encoding="utf-8")
        (out_dir / "grok_meta.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"Saved script.txt and grok_meta.json to {out_dir}")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
