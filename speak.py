"""TTS出力 + subtitle file 更新 + 履歴記録."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

NEURO_DIR = Path(__file__).parent
SUBTITLE_PATH = NEURO_DIR / "state" / "subtitle.txt"
SPEECH_LOG_PATH = NEURO_DIR / "state" / "speech.jsonl"
SPEAKING_FLAG = NEURO_DIR / "state" / "speaking.flag"
SPEAK_MJS = NEURO_DIR.parent / "voice" / "speak.mjs"


def speak(text: str, blocking: bool = True) -> None:
    """msedge-tts で発話。subtitle ファイルと履歴も更新."""
    text = (text or "").strip()
    if not text or text == "..." or text.startswith("["):
        return
    # subtitle (OBS overlay 用)
    SUBTITLE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SUBTITLE_PATH.write_text(text, encoding="utf-8")
    # 履歴
    rec = {"ts": time.time(), "text": text}
    with SPEECH_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    # TTS
    if not SPEAK_MJS.exists():
        print(f"[speak] missing: {SPEAK_MJS}")
        return
    cmd = ["node", str(SPEAK_MJS), text]
    # 喋り始める前に speaking.flag を立てる (avatar が口パク開始)
    try:
        SPEAKING_FLAG.write_text(str(time.time()), encoding="utf-8")
    except Exception:
        pass
    try:
        if blocking:
            subprocess.run(cmd, check=False)
        else:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        try:
            SPEAKING_FLAG.unlink(missing_ok=True)
        except Exception:
            pass


def recent_speech(n: int = 5) -> list[str]:
    if not SPEECH_LOG_PATH.exists():
        return []
    lines = SPEECH_LOG_PATH.read_text(encoding="utf-8").splitlines()[-n:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line)["text"])
        except Exception:
            pass
    return out


def last_speech_ts() -> float:
    if not SPEECH_LOG_PATH.exists():
        return 0.0
    try:
        last = SPEECH_LOG_PATH.read_text(encoding="utf-8").splitlines()[-1]
        return float(json.loads(last)["ts"])
    except Exception:
        return 0.0


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) or "こんにちは、ネルです"
    speak(text)
