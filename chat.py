# -*- coding: utf-8 -*-
"""Sizouse - sohbet istemcisi (arayüzden bağımsız).

İki arka uç vardır:
  * YEREL   : sunucu adresi boşken kullanılır; mesajlar bu bilgisayarda tutulur.
  * SUNUCU  : ayarlarda adres varsa (ya da bu PC sunucuysa) HTTP ile bağlanılır.
"""
from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from .core import JsonFile, Settings, data_dir, safe_name
from .chat_server import ChatServer, MAX_TEXT

POLL_SEC = 1.5


def remote_avatar_dir() -> Path:
    p = data_dir() / "avatars_remote"
    p.mkdir(parents=True, exist_ok=True)
    return p


def remote_avatar_file(name: str) -> Path:
    return remote_avatar_dir() / f"{safe_name(name) or 'x'}.png"


# --------------------------------------------------------------------------- arka uçlar
class LocalBackend:
    kind = "local"

    def __init__(self) -> None:
        self.f = JsonFile("chat_local.json", {"messages": []})

    def _msgs(self) -> list[dict]:
        d = self.f.load()
        m = d.get("messages") if isinstance(d, dict) else None
        return [x for x in m if isinstance(x, dict)] if isinstance(m, list) else []

    def poll(self, since: int, user: str) -> dict:
        return {"messages": [m for m in self._msgs() if m.get("id", 0) > since], "online": [user], "avatars": {}}

    def send(self, user: str, text: str, role: str) -> bool:
        msgs = self._msgs()
        nid = (msgs[-1]["id"] + 1) if msgs else 1
        msgs.append({"id": nid, "ts": time.time(), "user": user, "text": text[:MAX_TEXT], "role": role})
        self.f.save({"messages": msgs[-300:]})
        return True

    def push_avatar(self, user: str, path: Optional[Path]) -> None:  # yerelde gerek yok
        pass

    def fetch_avatar(self, user: str, dest: Path) -> bool:
        return False


class HttpBackend:
    kind = "server"

    def __init__(self, url: str, key: str) -> None:
        url = url.strip().rstrip("/")
        if not url.lower().startswith(("http://", "https://")):
            url = "http://" + url
        self.url, self.key = url, key

    def _call(self, path: str, data: Optional[dict] = None, timeout: float = 4.0) -> bytes:
        body = json.dumps(data).encode("utf-8") if data is not None else None
        req = urllib.request.Request(self.url + path, data=body, method="POST" if data is not None else "GET")
        req.add_header("X-Key", self.key)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def poll(self, since: int, user: str) -> dict:
        q = urllib.parse.urlencode({"since": since, "user": user})
        return json.loads(self._call(f"/poll?{q}").decode("utf-8"))

    def send(self, user: str, text: str, role: str) -> bool:
        try:
            r = json.loads(self._call("/send", {"user": user, "text": text, "role": role}).decode("utf-8"))
            return bool(r.get("ok"))
        except (urllib.error.URLError, OSError, ValueError):
            return False

    def push_avatar(self, user: str, path: Optional[Path]) -> None:
        try:
            if path is None:
                self._call("/avatar/delete", {"user": user})
                return
            from PIL import Image

            with Image.open(path) as im:
                im = im.convert("RGBA").resize((96, 96), Image.Resampling.LANCZOS)
                import io

                buf = io.BytesIO()
                im.save(buf, "PNG", optimize=True)
            self._call("/avatar", {"user": user, "png": base64.b64encode(buf.getvalue()).decode("ascii")}, 8)
        except Exception:  # noqa: BLE001
            pass

    def fetch_avatar(self, user: str, dest: Path) -> bool:
        try:
            raw = self._call("/avatar?" + urllib.parse.urlencode({"user": user}), None, 6)
            if raw.startswith(b"\x89PNG"):
                dest.write_bytes(raw)
                return True
        except (urllib.error.URLError, OSError):
            pass
        return False


def test_server(url: str, key: str) -> tuple[bool, str]:
    """Ayarlardaki adrese bağlanılabiliyor mu? (anahtar da doğrulanır)"""
    try:
        HttpBackend(url, key).poll(0, "")
        return True, "Bağlantı başarılı."
    except urllib.error.HTTPError as e:
        return False, "Anahtar hatalı." if e.code == 403 else f"Sunucu hata verdi ({e.code})."
    except (urllib.error.URLError, OSError, ValueError):
        return False, "Sunucuya ulaşılamadı. Adres, port ve güvenlik duvarını kontrol edin."


# --------------------------------------------------------------------------- istemci
class ChatClient:
    """Arka planda sohbeti yoklar; sonuçları `on_update` ile ana iş parçacığına iletir."""

    def __init__(self, settings: Settings, post: Callable[[Callable[[], None]], None]) -> None:
        self.settings = settings
        self.post = post
        self.server: Optional[ChatServer] = None
        self.backend = LocalBackend()
        self.user = ""
        self.role = "user"
        self.last_id = 0
        self.online: list[str] = []
        self.messages: list[dict] = []
        self.status = "local"  # local | ok | error
        self.av_ver: dict[str, int] = {}
        self.on_update: Optional[Callable[[list[dict]], None]] = None
        self._stop = threading.Event()
        self._gen = 0
        self.unread = 0
        self.on_unread: Optional[Callable[[int], None]] = None

    # ---- sunucu / ayar
    def apply_settings(self) -> str:
        """Ayarlara göre sunucuyu başlatır/durdurur ve arka ucu seçer. Hata mesajı ya da '' döndürür."""
        s = self.settings
        err = ""
        if self.server:
            self.server.stop()
            self.server = None
        port = int(s.get("chat_port") or 8765)
        key = str(s.get("chat_key") or "falcon")
        url = str(s.get("chat_server") or "").strip()
        if s.get("chat_host"):
            srv = ChatServer(port, key, data_dir() / "chat_server.json")
            if srv.start():
                self.server = srv
                url = url or f"http://127.0.0.1:{port}"
            else:
                err = f"Sohbet sunucusu başlatılamadı (port {port} kullanımda olabilir): {srv.error}"
        self.backend = HttpBackend(url, key) if url else LocalBackend()
        self.status = "local" if self.backend.kind == "local" else "ok"
        self.reset()
        return err

    def reset(self) -> None:
        self.last_id = 0
        self.messages = []
        self.online = []
        self.unread = 0
        self.av_ver = {}

    # ---- oturum
    def start(self, user: str, role: str) -> None:
        self.user, self.role = user, role
        self.reset()
        self._gen += 1
        gen = self._gen
        self._stop.clear()
        threading.Thread(target=self._loop, args=(gen,), daemon=True, name="sizouse-chat").start()

    def stop(self) -> None:
        self._gen += 1
        self.user = ""

    def _poll_once(self, gen: int, first: bool = False) -> None:
        try:
            data = self.backend.poll(self.last_id, self.user)
            new = [m for m in data.get("messages", []) if isinstance(m, dict) and m.get("id", 0) > self.last_id]
            avs = data.get("avatars") or {}
            for name, ver in avs.items():
                if name != self.user and self.av_ver.get(name) != ver:
                    if self.backend.fetch_avatar(name, remote_avatar_file(name)):
                        self.av_ver[name] = ver
            status = "local" if self.backend.kind == "local" else "ok"
            online = [str(x) for x in data.get("online", [])]
            if gen == self._gen:
                self.post(lambda n=new, o=online, st=status, f=first: self._apply(n, o, st, f))
        except (urllib.error.URLError, OSError, ValueError, KeyError):
            if gen == self._gen:
                self.post(lambda: self._apply([], self.online, "error", False))

    def _loop(self, gen: int) -> None:
        first = True
        while gen == self._gen and self.user:
            self._poll_once(gen, first)
            first = False
            time.sleep(POLL_SEC)

    def _apply(self, new: list[dict], online: list[str], status: str, first: bool) -> None:
        self.status = status
        self.online = online
        new = [m for m in new if int(m["id"]) > self.last_id]
        if new:
            self.last_id = max(self.last_id, max(int(m["id"]) for m in new))
            self.messages.extend(new)
            self.messages = self.messages[-300:]
            if not first:
                self.unread += sum(1 for m in new if m.get("user") != self.user)
        if self.on_update:
            self.on_update(new)
        if self.on_unread:
            self.on_unread(self.unread)

    # ---- gönderme
    def send(self, text: str) -> None:
        text = text.strip()
        if not text or not self.user:
            return
        user, role, backend, gen = self.user, self.role, self.backend, self._gen

        def work() -> None:
            ok = backend.send(user, text, role)
            if not ok:
                self.post(lambda: self._apply([], self.online, "error", False))
            else:
                self._poll_once(gen)

        threading.Thread(target=work, daemon=True).start()

    def mark_read(self) -> None:
        self.unread = 0
        if self.on_unread:
            self.on_unread(0)

    # ---- profil resmi
    def sync_avatar_async(self, path: Optional[Path] = None, clear: bool = False) -> None:
        if not self.user or self.backend.kind != "server":
            return
        user, backend = self.user, self.backend
        threading.Thread(target=lambda: backend.push_avatar(user, None if clear else path), daemon=True).start()
