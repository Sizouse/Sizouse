# -*- coding: utf-8 -*-
"""Sizouse - canlı sohbet sunucusu.

Yalnızca Python standart kütüphanesini kullanır. İki şekilde çalışır:
  1) Program içinden:  Yönetim > Ayarlar > "Bu bilgisayar sohbet sunucusu olsun"
  2) Tek başına:        python SohbetSunucu.py [port] [anahtar]
"""
from __future__ import annotations

import base64
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse

MAX_TEXT = 500
MAX_KEEP = 400
MAX_AVATAR = 120_000  # bayt
ONLINE_SEC = 12
RATE_PER_MIN = 30


class ChatState:
    def __init__(self, store: Optional[Path] = None):
        self.lock = threading.RLock()
        self.store = store
        self.messages: list[dict] = []
        self.seen: dict[str, float] = {}
        self.avatars: dict[str, tuple[int, bytes]] = {}
        self.sent: dict[str, list[float]] = {}
        self.next_id = 1
        if store and store.exists():
            try:
                data = json.loads(store.read_text("utf-8"))
                self.messages = [m for m in data.get("messages", []) if isinstance(m, dict) and "id" in m][-MAX_KEEP:]
                self.next_id = (self.messages[-1]["id"] + 1) if self.messages else 1
            except (OSError, ValueError, KeyError, TypeError):
                pass

    def _save(self) -> None:
        if not self.store:
            return
        try:
            tmp = self.store.with_suffix(".tmp")
            tmp.write_text(json.dumps({"messages": self.messages[-MAX_KEEP:]}, ensure_ascii=False), "utf-8")
            os.replace(tmp, self.store)
        except OSError:
            pass

    def touch(self, user: str) -> None:
        if user:
            with self.lock:
                self.seen[user] = time.time()

    def online(self) -> list[str]:
        now = time.time()
        with self.lock:
            return sorted(u for u, t in self.seen.items() if now - t <= ONLINE_SEC)

    def add(self, user: str, text: str, role: str) -> Optional[dict]:
        text = text.strip()[:MAX_TEXT]
        user = user.strip()[:32]
        if not text or not user:
            return None
        now = time.time()
        with self.lock:
            hist = [t for t in self.sent.get(user, []) if now - t < 60]
            if len(hist) >= RATE_PER_MIN:
                return None
            hist.append(now)
            self.sent[user] = hist
            m = {"id": self.next_id, "ts": now, "user": user, "text": text,
                 "role": role if role in ("admin", "user", "guest") else "user"}
            self.next_id += 1
            self.messages.append(m)
            self.messages = self.messages[-MAX_KEEP:]
            self._save()
            return m

    def since(self, last: int) -> list[dict]:
        with self.lock:
            return [m for m in self.messages if m["id"] > last]


def _make_handler(state: ChatState, key: str):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, *a) -> None:  # sessiz
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _authed(self) -> bool:
            if self.headers.get("X-Key", "") == key:
                return True
            self._json({"error": "anahtar hatalı"}, 403)
            return False

        def _body(self) -> dict:
            try:
                n = min(int(self.headers.get("Content-Length", "0")), 400_000)
                data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                return data if isinstance(data, dict) else {}
            except (ValueError, OSError):
                return {}

        def do_GET(self) -> None:  # noqa: N802
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/ping":
                return self._json({"ok": True, "name": "Sizouse Sohbet"})
            if not self._authed():
                return
            if u.path == "/poll":
                try:
                    last = int(q.get("since", "0"))
                except ValueError:
                    last = 0
                state.touch(q.get("user", ""))
                with state.lock:
                    avs = {n: v[0] for n, v in state.avatars.items()}
                return self._json({"messages": state.since(last), "online": state.online(), "avatars": avs})
            if u.path == "/avatar":
                with state.lock:
                    a = state.avatars.get(q.get("user", ""))
                if not a:
                    return self._send(404, b"", "text/plain")
                return self._send(200, a[1], "image/png")
            self._send(404, b"", "text/plain")

        def do_POST(self) -> None:  # noqa: N802
            if not self._authed():
                return
            d = self._body()
            path = urlparse(self.path).path
            if path == "/send":
                m = state.add(str(d.get("user", "")), str(d.get("text", "")), str(d.get("role", "user")))
                state.touch(str(d.get("user", "")))
                return self._json({"ok": bool(m), "message": m}, 200 if m else 400)
            if path == "/avatar":
                user = str(d.get("user", "")).strip()[:32]
                try:
                    raw = base64.b64decode(str(d.get("png", "")), validate=True)
                except ValueError:
                    raw = b""
                if not user or not raw or len(raw) > MAX_AVATAR or not raw.startswith(b"\x89PNG"):
                    return self._json({"ok": False}, 400)
                with state.lock:
                    state.avatars[user] = (int(time.time()), raw)
                return self._json({"ok": True})
            if path == "/avatar/delete":
                with state.lock:
                    state.avatars.pop(str(d.get("user", "")), None)
                return self._json({"ok": True})
            self._send(404, b"", "text/plain")

    return Handler


class ChatServer:
    def __init__(self, port: int, key: str, store: Optional[Path] = None, host: str = "0.0.0.0"):
        self.port, self.key, self.host = int(port), key, host
        self.state = ChatState(store)
        self.httpd: Optional[ThreadingHTTPServer] = None
        self.error = ""

    def start(self) -> bool:
        try:
            self.httpd = ThreadingHTTPServer((self.host, self.port), _make_handler(self.state, self.key))
        except OSError as e:
            self.error = str(e)
            return False
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="sizouse-chat-server").start()
        return True

    def stop(self) -> None:
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except OSError:
                pass
            self.httpd = None


def main(argv: Optional[list[str]] = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    port = int(argv[0]) if argv and argv[0].isdigit() else 8765
    key = argv[1] if len(argv) > 1 else "falcon"
    store = Path(os.environ.get("SIZOUSE_HOME") or Path.home() / ".sizouse")
    store.mkdir(parents=True, exist_ok=True)
    srv = ChatServer(port, key, store / "chat_server.json")
    if not srv.start():
        print(f"Sunucu başlatılamadı: {srv.error}")
        sys.exit(1)
    print(f"Sizouse sohbet sunucusu çalışıyor  ->  port {port}   anahtar: {key}")
    print("Durdurmak için Ctrl+C.")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        srv.stop()


if __name__ == "__main__":
    main()
