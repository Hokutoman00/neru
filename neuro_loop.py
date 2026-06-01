"""ネル メインループ (prompter相当).

8秒tickで:
1. chat queue を読む → あれば最優先で応答
2. screen を取り、前回と diff があれば commentary
3. 30秒以上喋ってなければ idle remark

中央決定ロジック (decide_action) が「いつ・何について」喋るかを決める。
Vedalの prompter.py に相当する層。

v0.1:
- 発話はスレッド queue 経由で順次再生 (音被り防止)
- 直近の chat↔応答 を会話履歴として brain に渡す
"""

from __future__ import annotations

import queue
import signal
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import brain
import perception
import speak
from avatar import server as avatar_server

TICK_SEC = 8.0
MIN_GAP_SEC = 3.0
IDLE_REMARK_SEC = 35.0
# vision call が main loop を blockすると chat が遅延するので、screen commentary は
# v0.2 で thread 化するまで OFF (999=実質無効化)。chat 内の screen 質問だけ最新 vision 取る
SCREEN_COMMENT_EVERY_TICKS = 999
PHASH_DIFF_THRESHOLD = 4
CONVERSATION_KEEP = 12

NEURO_DIR = Path(__file__).parent
ACTIVE_FLAG = NEURO_DIR / ".active"
LOG_PATH = NEURO_DIR / "state" / "neuro.log"


def log(msg: str, **_ignore) -> None:
    """stdout buffering を avoid: 直接 file に append. **_ignore で print 互換 (flush 等を吸収)."""
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}\n"
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass
    print(line, end="", flush=True)


def stage_log(stage: str, **fields) -> None:
    """Structured per-stage observability. Pairs each tick boundary with a
    grep-able [stage:X] marker + key=value fields. Added 2026-06-02 to make
    silent-failure modes observable — the lesson from the v0 abandoned state
    was that 'tick fires, brain stays silent' is the worst class of bug.
    """
    parts = " ".join(f"{k}={v}" for k, v in fields.items())
    log(f"[stage:{stage}] {parts}")


@dataclass
class State:
    tick: int = 0
    last_phash: str = ""
    last_screen_desc: str = ""
    ticks_since_screen_comment: int = 0
    started_at: float = field(default_factory=time.time)
    # 会話履歴 (role: 'user' | 'assistant')
    conversation: deque = field(default_factory=lambda: deque(maxlen=CONVERSATION_KEEP))


# ===== Speech queue (音被り防止) =====
_speech_q: "queue.Queue[str | None]" = queue.Queue()


def _speech_worker():
    while True:
        text = _speech_q.get()
        if text is None:
            break
        try:
            speak.speak(text, blocking=True)
        except Exception as e:
            log(f"[speech_worker] {e}")
        finally:
            _speech_q.task_done()


def enqueue_speech(text: str) -> None:
    text = (text or "").strip()
    if not text or text == "..." or text.startswith("["):
        return
    _speech_q.put(text)


# ===== cleanup =====
def _cleanup(*_):
    try:
        ACTIVE_FLAG.unlink(missing_ok=True)
    except Exception:
        pass
    _speech_q.put(None)  # worker stop
    print("\n[neuro] bye")
    sys.exit(0)


# ===== prompter =====
def decide_action(state: State) -> tuple[str, dict]:
    """次に喋るべき trigger を決める. ('chat'|'screen'|'idle'|'silent', context)."""
    new_chats = perception.read_new_chats()
    last_ts = speak.last_speech_ts()
    # gap: speech.jsonl がまだ無い起動直後は started_at を起点に
    if last_ts:
        gap = time.time() - last_ts
    else:
        gap = time.time() - state.started_at

    # 1. chat 優先 (queue が空いていれば即受理)
    if new_chats:
        return "chat", {"chats": new_chats}

    # speech queue が詰まっている / cooldown 中
    if not _speech_q.empty() or gap < MIN_GAP_SEC:
        return "silent", {}

    # 2. screen commentary (一定tickごと)
    if state.ticks_since_screen_comment >= SCREEN_COMMENT_EVERY_TICKS:
        b64, phash = perception.screenshot_b64()
        diff = perception.hamming_distance(phash, state.last_phash) if state.last_phash else 999
        if diff >= PHASH_DIFF_THRESHOLD:
            desc = brain.describe_screen(b64, prev_description=state.last_screen_desc or None)
            state.last_phash = phash
            state.ticks_since_screen_comment = 0
            if desc and "変化なし" not in desc and not desc.startswith("["):
                state.last_screen_desc = desc
                return "screen", {"description": desc}
            return "silent", {}
        state.ticks_since_screen_comment = 0
        return "silent", {}

    # 3. idle remark
    if gap >= IDLE_REMARK_SEC:
        return "idle", {"silence_sec": int(gap)}

    return "silent", {}


def _refresh_screen_desc(state: State) -> Optional[str]:
    """chat branch で screen-relevant な質問が来た時、最新screen descを取りに行く."""
    try:
        b64, phash = perception.screenshot_b64()
        desc = brain.describe_screen(b64, prev_description=state.last_screen_desc or None)
        if desc and not desc.startswith("[") and "変化なし" not in desc:
            state.last_screen_desc = desc
            state.last_phash = phash
            return desc
    except Exception as e:
        log(f"[refresh_screen] {e}")
    return state.last_screen_desc or None


SCREEN_KW = ("画面", "何見", "見てる", "見える", "今何", "何やって", "何して", "なに見", "なにやって")


def _is_screen_question(text: str) -> bool:
    return any(k in text for k in SCREEN_KW)


# ===== main =====
def main() -> None:
    NEURO_DIR.joinpath("state").mkdir(parents=True, exist_ok=True)
    ACTIVE_FLAG.write_text(str(time.time()))
    signal.signal(signal.SIGINT, _cleanup)
    signal.signal(signal.SIGTERM, _cleanup)

    # avatar HTTP server (browser source 用、port 8765)
    avatar_server.start_in_thread()

    # speech worker start
    threading.Thread(target=_speech_worker, daemon=True).start()

    state = State()
    log(f"[neuro v0.1] start (tick={TICK_SEC}s, brain={brain.BRAIN_MODEL})")
    # 起動時に brain を warm up (cold load 88s 対策)
    log("[warmup] brain と vision を pre-load 中 ...")
    try:
        _ = brain.speak_as_persona(trigger="warmup", recent_chat=[{"from": "system", "text": "ping"}])
        log("[warmup] brain ready")
    except Exception as e:
        log(f"[warmup] brain failed: {e}")
    enqueue_speech("ネル、起動したよ")
    state.conversation.append({"role": "assistant", "content": "ネル、起動したよ"})

    while True:
        try:
            state.tick += 1
            state.ticks_since_screen_comment += 1
            # debug: chat queue file 直接見る
            chat_size = 0
            cursor_val = "none"
            try:
                chat_size = perception.CHAT_PATH.stat().st_size if perception.CHAT_PATH.exists() else 0
                if perception.CHAT_CURSOR_PATH.exists():
                    cursor_val = perception.CHAT_CURSOR_PATH.read_text().strip()
            except Exception:
                pass
            log(f"[tick={state.tick}] enter chat_file={chat_size}B cursor={cursor_val}")
            stage_log("tick", n=state.tick, chat_bytes=chat_size, cursor=cursor_val, qsize=_speech_q.qsize())
            t_dec_start = time.time()
            action, ctx = decide_action(state)
            t_dec = time.time() - t_dec_start
            stage_log("decide", action=action, t_dec_ms=int(t_dec * 1000))

            if action == "silent":
                log(f"[tick={state.tick} dec={t_dec:.2f}s] silent (qsize={_speech_q.qsize()})", flush=True)
            elif action == "chat":
                chats = ctx["chats"]
                # 履歴に user 側を追加
                for c in chats:
                    state.conversation.append({"role": "user", "content": c.get("text", "")})
                # screen 関連の質問なら最新 screen desc を取りに行く
                screen_for_chat = None
                if any(_is_screen_question(c.get("text", "")) for c in chats):
                    screen_for_chat = _refresh_screen_desc(state)
                line = brain.speak_as_persona(
                    trigger="視聴者から発言があった。直近の会話と画面を踏まえて応答して。前回と同じ言い回しは避けて",
                    recent_chat=chats,
                    screen_desc=screen_for_chat,
                    conversation=list(state.conversation),
                )
                log(f"[tick={state.tick}] CHAT -> {line}")
                state.conversation.append({"role": "assistant", "content": line})
                enqueue_speech(line)
            elif action == "screen":
                line = brain.speak_as_persona(
                    trigger=f"画面に変化があった: {ctx['description']}。気軽に感想を",
                    screen_desc=ctx["description"],
                    conversation=list(state.conversation),
                )
                log(f"[tick={state.tick}] SCREEN ({ctx['description'][:40]}) -> {line}")
                state.conversation.append({"role": "assistant", "content": line})
                enqueue_speech(line)
            elif action == "idle":
                line = brain.speak_as_persona(
                    trigger=f"{ctx['silence_sec']}秒くらい誰も喋ってない。短く独り言を",
                    conversation=list(state.conversation),
                )
                log(f"[tick={state.tick}] IDLE -> {line}")
                state.conversation.append({"role": "assistant", "content": line})
                enqueue_speech(line)
        except Exception as e:
            log(f"[tick={state.tick}] ERROR: {e}")

        time.sleep(TICK_SEC)


if __name__ == "__main__":
    main()
