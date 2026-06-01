"""LLM wrapper: ollama HTTP API (vision + text)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import requests

OLLAMA_URL = "http://localhost:11434"
VISION_MODEL = "qwen2.5vl:7b"
BRAIN_MODEL = "qwen2.5vl:7b"  # text-only利用。日本語強い & 既ロード済 (vision と共有)

NEURO_DIR = Path(__file__).parent
PERSONA_PATH = NEURO_DIR / "persona.md"


def _persona() -> str:
    if PERSONA_PATH.exists():
        return PERSONA_PATH.read_text(encoding="utf-8")
    return "あなたは AI VTuber ネル。短く砕けた日本語で。"


def describe_screen(image_b64: str, prev_description: Optional[str] = None) -> str:
    """qwen2.5vl で画面を1-2文の日本語で記述."""
    hint = ""
    if prev_description:
        hint = f"\n\n前回の説明: {prev_description}\n変化があれば変化を、無ければ '変化なし' とだけ返してください。"
    prompt = (
        "この画面で何が起きているか、日本語で1-2文だけ簡潔に答えてください。"
        "アプリ名・主な要素・目立つ動きだけ。装飾語は不要。"
        + hint
    )
    body = {
        "model": VISION_MODEL,
        "prompt": prompt,
        "images": [image_b64],
        "stream": False,
        "keep_alive": -1,
        "options": {
            "temperature": 0.2,
            "num_predict": 120,
            "num_gpu": -1,  # full GPU offload (8GB VRAM ≥ model 5.97GB)
        },
    }
    try:
        r = requests.post(f"{OLLAMA_URL}/api/generate", json=body, timeout=60)
        r.raise_for_status()
        return r.json().get("response", "").strip()
    except Exception as e:
        return f"[vision_error: {e}]"


def speak_as_persona(
    trigger: str,
    screen_desc: Optional[str] = None,
    recent_chat: Optional[list[dict]] = None,
    conversation: Optional[list[dict]] = None,
) -> str:
    """ネル人格でリアクションを1発話生成.

    conversation: [{role: 'user'|'assistant', content: str}, ...] 直近の往復
    chat-style API で role-separation を保ち、persona を system に固定.
    """
    messages: list[dict] = [{"role": "system", "content": _persona()}]
    # 直近の会話履歴 (assistantはネル, userは視聴者)
    if conversation:
        for m in conversation[-8:]:
            role = m.get("role", "user")
            content = (m.get("content") or "").strip()
            if not content:
                continue
            messages.append({"role": role, "content": content})
    # 現在のturn (situation + trigger)
    parts: list[str] = []
    if screen_desc:
        parts.append(f"[画面] {screen_desc}")
    if recent_chat:
        chat_lines = "\n".join(
            f"- {m.get('from','anon')}: {m.get('text','')}" for m in recent_chat[-5:]
        )
        parts.append(f"[視聴者の新着]\n{chat_lines}")
    parts.append(f"[今のトリガー] {trigger}")
    parts.append(
        "↑を踏まえ、ネルとして **1発話だけ** 喋って。"
        "20-60字、タメ口、persona.md の発話例の調子。"
        "言うこと無ければ '...' のみ。前置き・地の文・括弧書きは禁止、発話本文のみ。"
    )
    messages.append({"role": "user", "content": "\n\n".join(parts)})

    body = {
        "model": BRAIN_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": -1,
        "options": {
            "temperature": 0.9,
            "num_predict": 80,
            "top_p": 0.92,
            "repeat_penalty": 1.3,
            "frequency_penalty": 0.4,
            "num_gpu": -1,  # full GPU offload
        },
    }
    try:
        r = requests.post(f"{OLLAMA_URL}/api/chat", json=body, timeout=180)
        r.raise_for_status()
        text = (r.json().get("message", {}) or {}).get("content", "").strip()
        # 余計な引用符・括弧・改行の除去
        for ch in ['"', "「", "」", "『", "』", "*"]:
            text = text.strip(ch)
        text = text.split("\n")[0].strip()  # 万一複数行返ったら最初の1行
        return text
    except Exception as e:
        return f"[brain_error: {e}]"


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "vision":
        from perception import screenshot_b64
        b64, _ = screenshot_b64()
        print(describe_screen(b64))
    else:
        out = speak_as_persona(
            trigger="視聴者から発言があった。応答して",
            recent_chat=[{"from": "user", "text": "はじめまして、自己紹介して"}],
        )
        print(out)
