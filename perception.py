"""画面取得 + chat queue 読み取り (perception layer)."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import time
from pathlib import Path
from typing import Optional

import mss
from PIL import Image

NEURO_DIR = Path(__file__).parent
CHAT_PATH = NEURO_DIR / "state" / "chat.jsonl"
CHAT_CURSOR_PATH = NEURO_DIR / "state" / ".chat-cursor"


def take_screenshot(downscale: int = 2) -> tuple[bytes, str]:
    """プライマリモニタを取って (PNG bytes, perceptual hash) を返す."""
    with mss.mss() as sct:
        mon = sct.monitors[1]  # primary
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.rgb)
    if downscale > 1:
        img = img.resize((img.width // downscale, img.height // downscale), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=70)
    data = buf.getvalue()
    # 粗いhash: 32x32グレースケールの平均値の二値化
    small = img.convert("L").resize((32, 32), Image.LANCZOS)
    pixels = list(small.getdata())
    avg = sum(pixels) / len(pixels)
    bits = "".join("1" if p > avg else "0" for p in pixels)
    phash = hashlib.md5(bits.encode()).hexdigest()[:16]
    return data, phash


def screenshot_b64(downscale: int = 2) -> tuple[str, str]:
    data, phash = take_screenshot(downscale=downscale)
    return base64.b64encode(data).decode("ascii"), phash


def hamming_distance(a: str, b: str) -> int:
    """16文字hex hash の差分bit数 (素朴版: 文字一致で代用)."""
    if len(a) != len(b):
        return 999
    return sum(1 for x, y in zip(a, b) if x != y)


def read_new_chats() -> list[dict]:
    """chat.jsonl の未読分を返す. cursor (byte offset) で追跡."""
    if not CHAT_PATH.exists():
        return []
    cursor = 0
    if CHAT_CURSOR_PATH.exists():
        try:
            cursor = int(CHAT_CURSOR_PATH.read_text().strip())
        except Exception:
            cursor = 0
    size = CHAT_PATH.stat().st_size
    if cursor > size:
        cursor = 0  # ファイルが小さくなった (rotate) → 頭から
    if cursor == size:
        return []
    out: list[dict] = []
    with CHAT_PATH.open("rb") as f:
        f.seek(cursor)
        chunk = f.read()
        new_cursor = f.tell()
    for line in chunk.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except Exception:
            out.append({"ts": time.time(), "from": "anon", "text": line})
    CHAT_CURSOR_PATH.write_text(str(new_cursor))
    return out


def append_chat(text: str, sender: str = "user") -> None:
    """外部から chat を投入するヘルパ (テスト用)."""
    CHAT_PATH.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": time.time(), "from": sender, "text": text}
    with CHAT_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "chat":
        text = " ".join(sys.argv[2:])
        append_chat(text)
        print(f"[chat] appended: {text}")
    else:
        b64, h = screenshot_b64()
        print(f"[screen] hash={h} bytes={len(b64)*3//4}")
        new = read_new_chats()
        print(f"[chat] {len(new)} new messages")
        for m in new:
            print(f"  {m}")
