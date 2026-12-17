# -*- coding: utf-8 -*-
"""Sizouse - bildirimler (çan simgesi) ve bildirim sesleri.

* NotificationStore : kullanıcı başına kalıcı bildirim listesi (notifications.json).
* SoundManager      : bildirim seslerini üretir/çalar. Harici ses dosyası gerekmez; sesler
                      ilk kullanımda küçük .wav dosyaları olarak %APPDATA%\\Sizouse\\sounds içine
                      üretilir. İsteyen kullanıcı her bildirim türü için kendi .wav dosyasını seçebilir.
* Tercihler (ses açık/kapalı, seviye, tür bazlı açma/kapama, özel ses) kullanıcı başınadır ve
  users.json içinde \"notify\" anahtarında saklanır.
"""
from __future__ import annotations

import array
import hashlib
import io
import math
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Callable, Optional

from .core import IS_WIN, JsonFile, data_dir

MAX_PER_USER = 100
MAX_CUSTOM_BYTES = 3 * 1024 * 1024

# tür -> (ayarlarda görünen ad, simge, renk)
KINDS: dict[str, tuple[str, str, str]] = {
    "friend_request": ("Arkadaşlık isteği", "＋", "#2f6bff"),
    "friend_accept": ("İstek kabul edildi", "✔", "#1fa855"),
    "message": ("Yeni mesaj", "✉", "#7a5cff"),
    "comment": ("Profil yorumu", "❝", "#f5a623"),
    "support": ("Destek yanıtı", "?", "#14a3b8"),
    "group_request": ("Grup katılım isteği", "👥", "#ffa63d"),
    "group_accept": ("Gruba kabul edildin", "✔", "#1fa855"),
    "group_info": ("Grup bildirimi", "#", "#58c7ff"),
    "announcement": ("Duyuru / güncelleme", "!", "#e8202e"),
}
COLLAPSE = ("message", "comment")  # aynı kişiden okunmamış olanlar tek satırda birleşir


def fmt_ago(ts: float, now: Optional[float] = None) -> str:
    """'az önce', '5 dk önce', '3 sa önce', '2 gün önce' ya da tarih."""
    d = max(0, int((now if now is not None else time.time()) - float(ts or 0)))
    if d < 60:
        return "az önce"
    if d < 3600:
        return f"{d // 60} dk önce"
    if d < 86400:
        return f"{d // 3600} sa önce"
    if d < 86400 * 30:
        return f"{d // 86400} gün önce"
    return time.strftime("%d.%m.%Y", time.localtime(ts))


def item_text(it: dict) -> str:
    """Listede gösterilecek metin (birleşen mesaj/yorumlarda sayıyı ekler)."""
    n = int(it.get("n", 1))
    text = str(it.get("text", ""))
    if n > 1 and it.get("kind") in COLLAPSE:
        word = "yeni mesaj" if it.get("kind") == "message" else "yeni yorum"
        return f"{n} {word}  ·  {text}" if text else f"{n} {word}"
    return text


# =========================================================================== bildirim deposu
class NotificationStore:
    """Kullanıcı anahtarı -> bildirim listesi. Başka bir işlem/PC dosyayı değiştirirse reload_if_changed alır."""

    def __init__(self, name: str = "notifications.json") -> None:
        self._f = JsonFile(name, {"items": {}})
        self._lock = threading.RLock()
        self._mtime = -1.0
        self.data: dict[str, list[dict]] = {}
        self._load()

    # ---- disk
    def _stamp(self) -> float:
        try:
            return self._f.path.stat().st_mtime
        except OSError:
            return 0.0

    def _load(self) -> None:
        raw = self._f.load_section("items", dict)
        self.data = {str(u): [i for i in lst if isinstance(i, dict) and "id" in i]
                     for u, lst in raw.items() if isinstance(lst, list)}
        self._mtime = self._stamp()

    def _save(self) -> None:
        self._f.save({"items": self.data})
        self._mtime = self._stamp()

    def reload_if_changed(self) -> bool:
        with self._lock:
            if self._stamp() != self._mtime:
                self._load()
                return True
        return False

    # ---- okuma
    def items(self, user: str) -> list[dict]:
        with self._lock:
            return sorted(self.data.get(user, []), key=lambda i: i.get("ts", 0), reverse=True)

    def unread_count(self, user: str) -> int:
        """Okunmamış olay sayısı (birleşen mesajlar kendi sayısı kadar sayılır)."""
        with self._lock:
            return sum(max(1, int(i.get("n", 1))) for i in self.data.get(user, []) if not i.get("read"))

    # ---- yazma
    def add(self, user: str, kind: str, title: str, text: str, who: str = "", ref: str = "") -> dict:
        with self._lock:
            lst = self.data.setdefault(user, [])
            if kind in COLLAPSE and who:
                for it in lst:
                    if it.get("kind") == kind and it.get("who") == who and not it.get("read"):
                        it["n"] = int(it.get("n", 1)) + 1
                        it["ts"] = time.time()
                        it["text"] = text
                        it["title"] = title
                        self._save()
                        return it
            it = {"id": uuid.uuid4().hex[:12], "ts": time.time(), "kind": kind, "title": title, "text": text,
                  "who": who, "ref": ref, "read": False, "n": 1}
            lst.append(it)
            del lst[:-MAX_PER_USER]
            self._save()
            return it

    def mark_read(self, user: str, ids: Optional[list[str]] = None) -> int:
        with self._lock:
            n = 0
            for it in self.data.get(user, []):
                if not it.get("read") and (ids is None or it["id"] in ids):
                    it["read"] = True
                    n += 1
            if n:
                self._save()
            return n

    def mark_read_for(self, user: str, kinds: tuple[str, ...], who: Optional[str] = None) -> int:
        """Örn. sohbeti açınca o kişinin mesaj bildirimlerini okundu yapar."""
        with self._lock:
            n = 0
            for it in self.data.get(user, []):
                if not it.get("read") and it.get("kind") in kinds and (who is None or it.get("who") == who):
                    it["read"] = True
                    n += 1
            if n:
                self._save()
            return n

    def remove(self, user: str, nid: str) -> None:
        with self._lock:
            lst = self.data.get(user, [])
            self.data[user] = [i for i in lst if i.get("id") != nid]
            self._save()

    def clear(self, user: str) -> None:
        with self._lock:
            self.data[user] = []
            self._save()


# =========================================================================== tercihler
def default_prefs() -> dict:
    return {"enabled": True, "volume": 70, "mute_busy": True,
            "kinds": {k: True for k in KINDS}, "custom": {}}


def prefs_for(users, key: Optional[str]) -> dict:
    """Kullanıcının ses tercihleri (eksikler varsayılanla tamamlanır)."""
    p = default_prefs()
    raw = (users.users.get(key or "", {}) or {}).get("notify")
    if isinstance(raw, dict):
        if isinstance(raw.get("enabled"), bool):
            p["enabled"] = raw["enabled"]
        if isinstance(raw.get("mute_busy"), bool):
            p["mute_busy"] = raw["mute_busy"]
        try:
            p["volume"] = max(0, min(100, int(raw.get("volume", p["volume"]))))
        except (TypeError, ValueError):
            pass
        if isinstance(raw.get("kinds"), dict):
            for k in KINDS:
                if isinstance(raw["kinds"].get(k), bool):
                    p["kinds"][k] = raw["kinds"][k]
        if isinstance(raw.get("custom"), dict):
            p["custom"] = {k: str(v) for k, v in raw["custom"].items() if k in KINDS and v}
    return p


def save_prefs(users, key: str, prefs: dict) -> None:
    if key in users.users:
        users.users[key]["notify"] = prefs
        users.save()


# =========================================================================== ses sistemi
RATE = 22050
# tür -> [(frekans Hz, süre sn), ...]  kısa, hoş çan melodileri
RECIPES: dict[str, list[tuple[float, float]]] = {
    "message": [(880.0, 0.09), (1318.5, 0.16)],
    "friend_request": [(659.3, 0.10), (783.99, 0.10), (987.8, 0.20)],
    "friend_accept": [(783.99, 0.09), (987.8, 0.09), (1174.7, 0.09), (1568.0, 0.24)],
    "comment": [(1046.5, 0.07), (783.99, 0.07), (1046.5, 0.15)],
    "support": [(523.25, 0.12), (659.3, 0.12), (783.99, 0.26)],
    "group_request": [(659.3, 0.10), (880.0, 0.10), (659.3, 0.16)],
    "group_accept": [(783.99, 0.09), (987.8, 0.09), (1174.7, 0.20)],
    "group_info": [(880.0, 0.08), (1046.5, 0.16)],
    "announcement": [(659.3, 0.08), (880.0, 0.08), (659.3, 0.08), (987.8, 0.22)],
}


def _gain(volume: int) -> float:
    return max(0.0, min(1.0, volume / 100.0)) ** 1.5


def synth_wav(kind: str, volume: int) -> bytes:
    """Verilen tür için .wav baytlarını üretir (16 bit, mono)."""
    notes = RECIPES.get(kind) or RECIPES["message"]
    amp = 0.85 * _gain(volume)
    pcm = array.array("h")
    gap = int(RATE * 0.02)
    for freq, dur in notes:
        n = int(RATE * dur)
        for i in range(n):
            t = i / RATE
            env = min(1.0, t / 0.006) * math.exp(-3.4 * i / n) * min(1.0, (n - i) / (RATE * 0.006))
            s = (math.sin(2 * math.pi * freq * t) + 0.35 * math.sin(4 * math.pi * freq * t)
                 + 0.12 * math.sin(6 * math.pi * freq * t)) / 1.47
            pcm.append(int(max(-1.0, min(1.0, amp * env * s)) * 32767))
        pcm.extend([0] * gap)
    pcm.extend([0] * int(RATE * 0.05))
    if sys.byteorder == "big":
        pcm.byteswap()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def validate_custom_sound(path: str) -> None:
    """Geçerli ve makul boyutta bir .wav değilse ValueError fırlatır."""
    p = Path(path)
    if not p.is_file():
        raise ValueError("Dosya bulunamadı.")
    if p.stat().st_size > MAX_CUSTOM_BYTES:
        raise ValueError("Ses dosyası çok büyük (en fazla 3 MB).")
    try:
        with wave.open(str(p), "rb") as w:
            if w.getnframes() <= 0:
                raise ValueError("Ses dosyası boş.")
            if w.getnframes() / max(1, w.getframerate()) > 15:
                raise ValueError("Ses 15 saniyeden uzun olmamalı.")
    except (wave.Error, EOFError, OSError) as e:
        raise ValueError("Yalnızca .wav (PCM) ses dosyaları seçilebilir.") from e


def scale_wav(src: Path, volume: int, dest: Path) -> bool:
    """16 bit PCM .wav dosyasının ses seviyesini ayarlayıp `dest`e yazar. Başaramazsa False."""
    try:
        with wave.open(str(src), "rb") as r:
            params = r.getparams()
            frames = r.readframes(r.getnframes())
        if params.sampwidth != 2:
            return False
        a = array.array("h")
        a.frombytes(frames)
        if sys.byteorder == "big":
            a.byteswap()
        g = _gain(volume)
        for i, v in enumerate(a):
            a[i] = max(-32768, min(32767, int(v * g)))
        if sys.byteorder == "big":
            a.byteswap()
        with wave.open(str(dest), "wb") as w:
            w.setparams(params)
            w.writeframes(a.tobytes())
        return True
    except (wave.Error, OSError, EOFError):
        return False


def _system_play(path: Path) -> bool:
    """İşletim sistemine uygun çalıcıyla dosyayı (engellemeden) çalar."""
    try:
        if IS_WIN:
            import winsound

            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return True
        cmds = (["afplay"],) if sys.platform == "darwin" else (["paplay"], ["aplay", "-q"], ["play", "-q"])
        for c in cmds:
            if shutil.which(c[0]):
                subprocess.Popen(c + [str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
    except Exception:  # noqa: BLE001
        pass
    return False


class SoundManager:
    """Bildirim seslerini hazırlar ve çalar. `player` testlerde değiştirilebilir."""

    MIN_GAP = 0.35  # aynı türden iki ses arasındaki en kısa süre (sn)

    def __init__(self, folder: Optional[Path] = None,
                 player: Optional[Callable[[Path], bool]] = None) -> None:
        self.dir = folder or (data_dir() / "sounds")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.player = player or _system_play
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self.last_played: Optional[Path] = None
        self.failed_last = False  # son çalma denemesi sistem çalıcısı yüzünden başarısız mı?

    def file_for(self, kind: str, prefs: dict) -> Path:
        """O tür için çalınacak dosya (özel ses varsa o, yoksa üretilen çan)."""
        vol = int(prefs.get("volume", 70))
        custom = (prefs.get("custom") or {}).get(kind)
        if custom and Path(custom).is_file():
            stamp = f"{custom}|{os.path.getmtime(custom)}|{os.path.getsize(custom)}"
            dest = self.dir / f"custom_{kind}_{vol}_{hashlib.md5(stamp.encode('utf-8')).hexdigest()[:8]}.wav"
            if dest.exists() or scale_wav(Path(custom), vol, dest):
                return dest
            return Path(custom)
        p = self.dir / f"{kind}_{vol}.wav"
        if not p.exists():
            p.write_bytes(synth_wav(kind, vol))
        return p

    def play(self, kind: str, prefs: dict, busy: bool = False, force: bool = False) -> bool:
        """Sesi çalar. `force` (Test düğmesi) açık/kapalı ayarlarını yok sayar. Çalındıysa True."""
        self.failed_last = False
        if kind not in KINDS:
            return False
        if not force:
            if not prefs.get("enabled", True) or not (prefs.get("kinds") or {}).get(kind, True):
                return False
            if busy and prefs.get("mute_busy", True):
                return False
        if int(prefs.get("volume", 70)) <= 0:
            return False
        now = time.time()
        with self._lock:
            if not force and now - self._last.get(kind, 0) < self.MIN_GAP:
                return False
            self._last[kind] = now
        try:
            path = self.file_for(kind, prefs)
        except OSError:
            return False
        self.last_played = path
        ok = bool(self.player(path))
        self.failed_last = not ok
        return ok
