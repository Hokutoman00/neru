"""Tiny HTTP server for ネル avatar.

Serves `.claude/neuro/` root:
- /              → redirect to /avatar/
- /avatar/...    → avatar/ static files
- /state/...     → state/ files (subtitle.txt, speaking.flag, etc)

Cache-Control: no-store で常に最新を返す。
ThreadingHTTPServer + daemon thread で neuro_loop.py から起動可能。
"""

from __future__ import annotations

import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

NEURO_DIR = Path(__file__).parent.parent.resolve()
PORT = 8765


class NeuroHandler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(NEURO_DIR), **kw)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        super().end_headers()

    def do_GET(self):
        # root → avatar に redirect
        if self.path in ("/", ""):
            self.send_response(302)
            self.send_header("Location", "/avatar/index.html")
            self.end_headers()
            return
        # /avatar または /avatar/ を index.html に明示変換 (jp path resolution 不安定対策)
        if self.path in ("/avatar", "/avatar/"):
            self.path = "/avatar/index.html"
        super().do_GET()

    def log_message(self, *a, **kw):
        # 静かに (default は stderr に毎 request log)
        pass


def serve_forever() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", PORT), NeuroHandler)
    print(f"[avatar-server] listening http://127.0.0.1:{PORT}/avatar/")
    server.serve_forever()


def start_in_thread() -> threading.Thread:
    t = threading.Thread(target=serve_forever, daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    serve_forever()
