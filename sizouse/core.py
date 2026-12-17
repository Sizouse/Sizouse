# -*- coding: utf-8 -*-
"""Sizouse - çekirdek mantık (arayüzden bağımsız).

Kütüphane, kullanıcılar, oturum/ücretlendirme, uygulama başlatma, indirme yöneticisi,
Steam / Başlat Menüsü taraması ve kısayol (başlatma dosyası) oluşturma burada.
"""
from __future__ import annotations

import difflib
import hashlib
import html as _html
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
import webbrowser
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Callable, Optional

APP_NAME = "Sizouse"
APP_VERSION = "1.28.0"
DISCORD_URL = "https://discord.gg/UPj6PFe"
IS_WIN = sys.platform == "win32"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Sizouse/" + APP_VERSION
NO_WINDOW = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW


# --------------------------------------------------------------------------- yollar
def resource_path(rel: str) -> Path:
    """Geliştirme ortamında proje klasörü, derlenmiş EXE'de PyInstaller geçici klasörü."""
    base = getattr(sys, "_MEIPASS", None)
    root = Path(base) if base else Path(__file__).resolve().parent.parent
    return root / rel


def data_dir() -> Path:
    env = os.environ.get("SIZOUSE_HOME")
    if env:
        p = Path(env)
    elif IS_WIN:
        p = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
    else:
        p = Path.home() / ".sizouse"
    p.mkdir(parents=True, exist_ok=True)
    return p


def avatars_dir() -> Path:
    p = data_dir() / "avatars"
    p.mkdir(parents=True, exist_ok=True)
    return p


def covers_dir() -> Path:
    p = data_dir() / "covers"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _known_folder(csidl: int, fallback: Path) -> Path:
    if IS_WIN:
        try:
            import ctypes

            buf = ctypes.create_unicode_buffer(260)
            windll = getattr(ctypes, "windll")
            if windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    return fallback


def desktop_dir() -> Path:
    return _known_folder(0x10, Path.home() / "Desktop")  # CSIDL_DESKTOPDIRECTORY


def startup_dir() -> Path:
    return _known_folder(0x07, Path.home() / "Startup")  # CSIDL_STARTUP


# --------------------------------------------------------------------------- biçimlendirme
def fmt_money(v: float, cur: str = "₺") -> str:
    s = f"{v:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return f"{s} {cur}"


def fmt_duration(sec: float) -> str:
    sec = int(max(0, sec))
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def fmt_hours(sec: float) -> str:
    """Oynama süresini yalnızca SAAT olarak yazar (dakika/saniye gösterilmez). Örn: '1.250 saat'."""
    sec = int(max(0, sec or 0))
    if sec <= 0:
        return "0 saat"
    if sec < 3600:
        return "1 saatten az"
    return f"{sec // 3600:,}".replace(",", ".") + " saat"


def fmt_playtime(sec: int) -> str:
    """Toplam oynama süresi: yalnızca saat (v1.28.0'dan itibaren dakika/saniye yok)."""
    if sec <= 0:
        return "Henüz yok"
    return fmt_hours(sec)


def fmt_date(ts: float) -> str:
    return "Hiç" if not ts else time.strftime("%d.%m.%Y %H:%M", time.localtime(ts))


def fmt_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


# ---- çevrimiçi durumu
PRESENCE_COLORS = {"Çevrimiçi": "#35D07F", "Müsait Değil": "#F05B67", "Dışarda": "#FF9F1C",
                   "Gizli": "#A78BFA", "Çevrimdışı": "#7C8597"}
# Kayıtlı anahtar "Dışarda" kalır (eski kayıtlar bozulmasın); ekranda "Dışarıda" yazılır.
PRESENCE_LABELS = {"Dışarda": "Dışarıda"}
PRESENCE_ORDER = ("Çevrimiçi", "Müsait Değil", "Dışarda", "Gizli", "Çevrimdışı")


def presence_label(state: str) -> str:
    """Ekranda görünen durum adı."""
    return PRESENCE_LABELS.get(state, state)


def presence_ring(state: str) -> str:
    """Profil resminin etrafındaki halka rengi (durum rengi)."""
    return PRESENCE_COLORS.get(state, PRESENCE_COLORS["Çevrimdışı"])
PRESENCE_PICKABLE = ("Çevrimiçi", "Müsait Değil", "Dışarda", "Gizli")  # girişte hatırlanabilenler
PRESENCE_STALE_SEC = 90  # bu kadar süredir kalp atışı yoksa çevrimdışı say


def fmt_ago(ts: float, now: Optional[float] = None) -> str:
    """'az önce', '5 dakika önce', '3 saat önce', '2 gün önce', '1 ay önce', '1 yıl önce'."""
    sec = max(0, int((now or time.time()) - float(ts)))
    if sec < 60:
        return "az önce"
    if sec < 3600:
        return f"{sec // 60} dakika önce"
    if sec < 86400:
        return f"{sec // 3600} saat önce"
    days = sec // 86400
    if days < 30:
        return f"{days} gün önce"
    if days < 365:
        return f"{days // 30} ay önce"
    return f"{days // 365} yıl önce"


def presence_of(user: dict, now: Optional[float] = None) -> str:
    """Başkasının görünen durumu. Çıkış yapmış ya da uzun süredir görünmeyen kişi 'Çevrimdışı' sayılır."""
    state = user.get("presence") or "Çevrimdışı"
    if state not in PRESENCE_COLORS:
        return "Çevrimdışı"
    if state != "Çevrimdışı":
        last = float(user.get("last_seen", 0) or 0)
        if not last or (now or time.time()) - last > PRESENCE_STALE_SEC:
            return "Çevrimdışı"
    return state


def last_online_text(user: dict) -> str:
    """'Son Çevrimiçi 48 gün önce' (kayıt yoksa 'Son görülme bilgisi yok')."""
    last = float(user.get("last_seen", 0) or user.get("last_login", 0) or 0)
    return f"Son Çevrimiçi {fmt_ago(last)}" if last else "Son görülme bilgisi yok"


def safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .")
    return name[:120]


# --------------------------------------------------------------------------- JSON depolama
class JsonFile:
    def __init__(self, name: str, default):
        self.path = data_dir() / name
        self.default = default
        self._lock = threading.RLock()

    def exists(self) -> bool:
        return self.path.exists()

    def load(self):
        with self._lock:
            try:
                return json.loads(self.path.read_text("utf-8"))
            except (OSError, ValueError):
                return json.loads(json.dumps(self.default))

    def load_section(self, key: str, expect: type):
        """`key` altındaki list/dict bölümünü döndürür. Dosya beklenmedik biçimdeyse
        (eski sürüm, elle düzenleme, bozulma) .bak olarak yedeklenir ve boş değerle devam edilir."""
        if not self.path.exists():
            return expect()
        data = self.load()
        val = data.get(key) if isinstance(data, dict) else (data if expect is list and isinstance(data, list) else None)
        if isinstance(val, expect):
            return val
        try:
            shutil.copy2(self.path, self.path.with_suffix(self.path.suffix + ".bak"))
        except OSError:
            pass
        return expect()

    def save(self, data) -> None:
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
            os.replace(tmp, self.path)


# --------------------------------------------------------------------------- ayarlar
DEFAULT_SETTINGS = {
    "cafe_name": "Sizouse Internet Cafe",
    "price_per_hour": 30.0,
    "currency": "₺",
    "guest_enabled": True,
    "kiosk": False,
    "downloads_dir": "",
    "silent_install": True,
    "discord_url": DISCORD_URL,
    "chat_host": False,  # bu bilgisayar sohbet sunucusu olsun
    "chat_port": 8765,
    "chat_server": "",  # istemci olarak bağlanılacak adres, örn. http://192.168.1.20:8765
    "chat_key": "falcon",  # sunucu ile istemci aynı anahtarı kullanmalı
    "seed_games": 0,  # hazır oyun listesinin hangi sürümü eklendi
    "seed_names": [],  # hazır listeden bir kez eklenmiş oyunlar (kullanıcı silerse geri gelmez)
}


class Settings:
    def __init__(self):
        self._f = JsonFile("settings.json", DEFAULT_SETTINGS)
        loaded = self._f.load()
        self.data = {**DEFAULT_SETTINGS, **(loaded if isinstance(loaded, dict) else {})}

    def get(self, key: str):
        return self.data.get(key, DEFAULT_SETTINGS.get(key))

    def set(self, key: str, value) -> None:
        self.data[key] = value

    def save(self) -> None:
        self._f.save(self.data)

    def downloads_folder(self) -> Path:
        d = self.get("downloads_dir")
        return Path(d) if d else Path.home() / "Downloads" / APP_NAME


# --------------------------------------------------------------------------- kütüphane
@dataclass
class Item:
    id: str = ""
    kind: str = "game"  # "game" | "app"
    name: str = ""
    path: str = ""
    args: str = ""
    steam_id: str = ""
    cover: str = ""
    hero: str = ""
    logo: str = ""  # Steam kütüphanesindeki şeffaf oyun logosu (afişin üstüne çizilir)
    profile_art: str = ""  # Steam tarzı oyun hover/profil kartı görseli
    icon: str = ""
    category: str = ""
    favorite: bool = False
    playtime: int = 0
    launches: int = 0
    last_played: float = 0.0
    added: float = 0.0

    @staticmethod
    def from_dict(d: dict) -> "Item":
        base = Item()
        out = {}
        for f in fields(Item):
            if f.name not in d:
                continue
            v, default = d[f.name], getattr(base, f.name)
            if isinstance(v, type(default)) or (isinstance(default, float) and isinstance(v, int)):
                out[f.name] = v
            else:
                try:
                    out[f.name] = type(default)(v) if v is not None else default
                except (TypeError, ValueError):
                    out[f.name] = default
        it = Item(**out)
        if it.kind not in ("game", "app"):
            it.kind = "game"
        return it


class Library:
    def __init__(self):
        self._f = JsonFile("library.json", {"items": []})
        self.first_run = not self._f.exists()
        self._lock = threading.RLock()
        raw = self._f.load_section("items", list)
        self.items: list[Item] = [Item.from_dict(d) for d in raw if isinstance(d, dict)]
        seen: set[str] = set()
        for it in self.items:  # kimliği olmayan / yinelenen kayıtları onar
            if not it.id or it.id in seen:
                it.id = uuid.uuid4().hex[:10]
            seen.add(it.id)

    def save(self) -> None:
        with self._lock:
            self._f.save({"items": [asdict(i) for i in self.items]})

    def add(self, item: Item) -> Item:
        with self._lock:
            item.id = item.id or uuid.uuid4().hex[:10]
            item.added = item.added or time.time()
            self.items.append(item)
        self.save()
        return item

    def remove(self, item_id: str) -> None:
        with self._lock:
            self.items = [i for i in self.items if i.id != item_id]
        self.save()

    def get(self, item_id: str) -> Optional[Item]:
        return next((i for i in self.items if i.id == item_id), None)

    def exists(self, steam_id: str = "", path: str = "") -> bool:
        for i in self.items:
            if steam_id and i.steam_id == steam_id:
                return True
            if path and i.path and os.path.normcase(i.path) == os.path.normcase(path):
                return True
        return False

    @staticmethod
    def _search_key(value: str) -> str:
        """Türkçe I/İ/ı karakterlerini arama sırasında eşitle."""
        import unicodedata
        value = str(value or "").casefold().replace("ı", "i")
        return "".join(ch for ch in unicodedata.normalize("NFKD", value)
                       if not unicodedata.combining(ch))

    def of_kind(self, kind: str, query: str = "", favorites: bool = False) -> list[Item]:
        q = self._search_key(query.strip())
        out = [i for i in self.items if i.kind == kind]
        if q:
            out = [i for i in out
                   if q in self._search_key(i.name) or q in self._search_key(i.category)]
        if favorites:
            out = [i for i in out if i.favorite]
        return sorted(out, key=lambda i: self._search_key(i.name))

    def recent(self, limit: int = 6) -> list[Item]:
        played = [i for i in self.items if i.last_played > 0]
        return sorted(played, key=lambda i: i.last_played, reverse=True)[:limit]

    def total_playtime(self) -> int:
        return sum(i.playtime for i in self.items)


# --------------------------------------------------------------------------- kullanıcılar
def _hash(password: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 150_000).hex()


class UserStore:
    def __init__(self):
        self._f = JsonFile("users.json", {"users": {}})
        self._lock = threading.RLock()
        raw = self._f.load_section("users", dict)
        self.users: dict[str, dict] = {
            k: u for k, u in raw.items()
            if isinstance(u, dict) and {"name", "salt", "hash"} <= set(u)
        }
        for u in self.users.values():  # kaldırılan "profil çerçevesi" özelliğinin eski seçimi
            u.pop("profile_frame_style", None)

    def save(self) -> None:
        with self._lock:
            self._f.save({"users": self.users})

    def has_admin(self) -> bool:
        return any(u.get("role") == "admin" for u in self.users.values())

    def create(self, name: str, password: str, role: str = "user", balance: float = 0.0, free: bool = False, email: str = "") -> str:
        name = name.strip()
        key = name.lower()
        if not key:
            raise ValueError("Kullanıcı adı boş olamaz.")
        if len(password) < 4:
            raise ValueError("Şifre en az 4 karakter olmalı.")
        if key in self.users:
            raise ValueError("Bu kullanıcı adı zaten var.")
        email = str(email).strip().lower()
        if email and any(str(u.get("email", "")).lower() == email for u in self.users.values()):
            raise ValueError("Bu e-posta adresi zaten kullanılıyor.")
        salt = secrets.token_hex(16)
        self.users[key] = {
            "name": name,
            "email": email,
            "salt": salt,
            "hash": _hash(password, salt),
            "role": role,
            "balance": float(balance),
            "created": time.time(),
            "free": bool(free) and role == "user",  # ücretsiz üye (arkadaş): bakiye/ücret yok
        }
        self.save()
        return key

    def verify(self, name: str, password: str) -> Optional[str]:
        """Doğruysa kullanıcı anahtarını (küçük harf ad) döndürür."""
        key = name.strip().lower()
        u = self.users.get(key)
        if not u:
            return None
        return key if secrets.compare_digest(_hash(password, u["salt"]), u["hash"]) else None

    def verify_any_admin(self, password: str) -> bool:
        return any(
            secrets.compare_digest(_hash(password, u["salt"]), u["hash"])
            for u in self.users.values()
            if u.get("role") == "admin"
        )

    def set_password(self, key: str, password: str) -> None:
        if len(password) < 4:
            raise ValueError("Şifre en az 4 karakter olmalı.")
        u = self.users[key]
        u["salt"] = secrets.token_hex(16)
        u["hash"] = _hash(password, u["salt"])
        self.save()

    def set_email(self, key: str, email: str) -> None:
        """Hesabın kurtarma e-postasını doğrulanabilir biçimde saklar."""
        email = str(email).strip().lower()
        if not email or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Şifre kurtarma için geçerli bir e-posta adresi zorunludur.")
        if email and any(
            other_key != key and str(user.get("email", "")).strip().lower() == email
            for other_key, user in self.users.items()
        ):
            raise ValueError("Bu e-posta başka bir hesaba kayıtlı.")
        if key not in self.users:
            raise ValueError("Kullanıcı bulunamadı.")
        self.users[key]["email"] = email
        self.save()

    def add_balance(self, key: str, amount: float) -> float:
        u = self.users[key]
        u["balance"] = max(0.0, float(u.get("balance", 0.0)) + amount)
        self.save()
        return u["balance"]

    # ---- profil resmi
    def avatar_file(self, key: str) -> Optional[Path]:
        u = self.users.get(key)
        if not u or not u.get("avatar"):
            return None
        p = avatars_dir() / str(u["avatar"])
        return p if p.exists() else None

    def set_avatar(self, key: str, src: str) -> None:
        """Seçilen resmi kare kırpıp 256x256 PNG olarak kaydeder."""
        from PIL import Image, ImageOps

        if key not in self.users:
            raise ValueError("Kullanıcı bulunamadı.")
        try:
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im).convert("RGBA")
                im = ImageOps.fit(im, (256, 256), Image.Resampling.LANCZOS)
        except Exception as e:  # noqa: BLE001
            raise ValueError("Bu dosya bir resim olarak açılamadı.") from e
        name = f"{safe_name(key) or 'user'}_{int(time.time() * 1000)}.png"
        old = self.avatar_file(key)
        im.save(avatars_dir() / name, "PNG")
        if old and old.name != name:
            try:
                old.unlink()
            except OSError:
                pass
        self.users[key]["avatar"] = name
        self.save()

    def clear_avatar(self, key: str) -> None:
        old = self.avatar_file(key)
        if old:
            try:
                old.unlink()
            except OSError:
                pass
        if key in self.users:
            self.users[key].pop("avatar", None)
            self.save()

    def delete(self, key: str) -> None:
        u = self.users.get(key)
        if not u:
            return
        if u.get("role") == "admin" and sum(1 for x in self.users.values() if x.get("role") == "admin") <= 1:
            raise ValueError("Son yönetici hesabı silinemez.")
        del self.users[key]
        self.save()


# --------------------------------------------------------------------------- oturum / ücret
class Session:
    def __init__(self, key: str, name: str, role: str):
        self.key = key
        self.name = name
        self.role = role  # admin | user | guest
        self.start = time.time()
        self.seconds = 0.0
        self.cost = 0.0
        self.games: list[str] = []  # bu oturumda başlatılan oyun/uygulamalar


class SessionManager:
    def __init__(self, users: UserStore, settings: Settings):
        self.users = users
        self.settings = settings
        self._log = JsonFile("sessions.json", {"sessions": []})
        self.current: Optional[Session] = None
        self._last = 0.0

    @property
    def is_admin(self) -> bool:
        return bool(self.current and self.current.role == "admin")

    @property
    def rate(self) -> float:
        try:
            return float(self.settings.get("price_per_hour") or 0)
        except (TypeError, ValueError):
            return 0.0

    def is_free(self) -> bool:
        s = self.current
        return bool(s and s.role == "user" and self.users.users.get(s.key, {}).get("free"))

    def login(self, key: str) -> Session:
        u = self.users.users[key]
        self.current = Session(key, u["name"], u.get("role", "user"))
        self._last = time.time()
        u["last_login"] = time.time()
        u["logins"] = int(u.get("logins", 0)) + 1
        pref = u.get("presence_pref")
        u["presence"] = pref if pref in PRESENCE_PICKABLE else "Çevrimiçi"  # girişte otomatik çevrimiçi
        u["last_seen"] = time.time()
        self.users.save()
        return self.current

    def note_game(self, name: str) -> None:
        s = self.current
        if s and name not in s.games:
            s.games.append(name)

    def login_guest(self) -> Session:
        self.current = Session("guest", "Misafir", "guest")
        self._last = time.time()
        return self.current

    def tick(self) -> Optional[str]:
        """Her saniye çağrılır. Bakiye biterse 'out_of_balance' döner."""
        s = self.current
        if not s:
            return None
        now = time.time()
        dt = min(max(now - self._last, 0.0), 15.0)
        self._last = now
        s.seconds += dt
        if s.role == "admin" or self.is_free():
            return None
        c = self.rate / 3600.0 * dt
        s.cost += c
        if s.role == "user":
            u = self.users.users.get(s.key)
            if u is None:
                return "out_of_balance"
            u["balance"] = max(0.0, float(u.get("balance", 0.0)) - c)
            if u["balance"] <= 0.0001:
                u["balance"] = 0.0
                self.users.save()
                return "out_of_balance"
        return None

    def balance(self) -> Optional[float]:
        s = self.current
        if s and s.role == "user" and not self.is_free():
            return float(self.users.users.get(s.key, {}).get("balance", 0.0))
        return None

    def remaining_seconds(self) -> Optional[float]:
        b = self.balance()
        if b is None or self.rate <= 0:
            return None
        return b / self.rate * 3600.0

    def logout(self) -> Optional[dict]:
        s = self.current
        if not s:
            return None
        summary = {
            "user": s.name,
            "role": s.role,
            "start": s.start,
            "end": time.time(),
            "seconds": int(s.seconds),
            "cost": round(s.cost, 2),
            "games": list(s.games),
        }
        u = self.users.users.get(s.key)
        if u is not None:
            u["total_seconds"] = int(u.get("total_seconds", 0)) + int(s.seconds)
            u["presence"] = "Çevrimdışı"  # oturum kapanınca otomatik çevrimdışı
            u["last_seen"] = time.time()
        sessions = self._log.load_section("sessions", list)
        sessions.append(summary)
        self._log.save({"sessions": sessions[-5000:]})
        self.users.save()
        self.current = None
        return summary

    def history(self) -> list[dict]:
        good = [h for h in self._log.load_section("sessions", list)
                if isinstance(h, dict) and {"user", "role", "start", "seconds", "cost"} <= set(h)]
        return list(reversed(good))


# --------------------------------------------------------------------------- başlatma
def _open(target: str) -> None:
    if IS_WIN:
        os.startfile(target)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


open_path = _open


def launch_item(item: Item, on_exit: Optional[Callable[[int], None]] = None) -> tuple[bool, str]:
    """Öğeyi başlatır. (başarılı_mı, hata_mesajı)"""
    try:
        if item.steam_id:
            _open(f"steam://rungameid/{item.steam_id}")
            return True, ""
        path = item.path.strip()
        if not path:
            return False, "Bu öğe için dosya yolu tanımlı değil."
        if re.match(r"^[a-z][a-z0-9+.-]*://", path, re.I):
            _open(path)
            return True, ""
        if not os.path.exists(path):
            return False, f"Dosya bulunamadı:\n{path}"
        if path.lower().endswith((".exe", ".com")):
            if IS_WIN:
                cmd: object = f'"{path}" {item.args}'.strip()
            else:
                cmd = [path] + shlex.split(item.args)
            t0 = time.time()
            try:
                proc = subprocess.Popen(cmd, cwd=os.path.dirname(path) or None)  # noqa: S603
            except OSError as e:
                if getattr(e, "winerror", 0) == 740:  # yönetici yetkisi gerekiyor
                    _open(path)
                    return True, ""
                raise
            if on_exit:
                def waiter() -> None:
                    proc.wait()
                    on_exit(int(time.time() - t0))

                threading.Thread(target=waiter, daemon=True).start()
        else:
            _open(path)
        return True, ""
    except Exception as e:  # noqa: BLE001
        return False, f"Başlatılamadı: {e}"


# --------------------------------------------------------------------------- oynama süresi takibi
def running_exes() -> list[str]:
    return [p for _, p in running_procs()]


def running_procs() -> list[tuple[int, str]]:
    """Çalışan işlemler: (pid, tam exe yolu küçük harf). Windows'ta Toolhelp, Linux'ta /proc."""
    out: list[tuple[int, str]] = []
    if IS_WIN:
        try:
            import ctypes
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)

            class PE32(ctypes.Structure):
                _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                            ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                            ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                            ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

            k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
            k32.OpenProcess.restype = wintypes.HANDLE
            snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
            if snap in (None, wintypes.HANDLE(-1).value):
                return out
            try:
                pe = PE32()
                pe.dwSize = ctypes.sizeof(PE32)
                ok = k32.Process32FirstW(snap, ctypes.byref(pe))
                buf = ctypes.create_unicode_buffer(1024)
                while ok:
                    h = k32.OpenProcess(0x1000, False, pe.th32ProcessID)  # PROCESS_QUERY_LIMITED_INFORMATION
                    name = pe.szExeFile
                    if h:
                        n = wintypes.DWORD(1024)
                        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                            name = buf.value
                        k32.CloseHandle(h)
                    out.append((int(pe.th32ProcessID), name.lower()))
                    ok = k32.Process32NextW(snap, ctypes.byref(pe))
            finally:
                k32.CloseHandle(snap)
        except Exception:  # noqa: BLE001
            pass
        return out
    try:
        for d in os.listdir("/proc"):
            if d.isdigit():
                try:
                    out.append((int(d), os.readlink(f"/proc/{d}/exe").lower()))
                except OSError:
                    pass
    except OSError:
        pass
    return out


def steam_install_dir(appid: str) -> Optional[Path]:
    """Steam oyununun kurulu klasörü (steamapps/common/<installdir>)."""
    root = steam_root()
    if not root or not appid:
        return None
    libs = [root]
    try:
        text = (root / "steamapps" / "libraryfolders.vdf").read_text("utf-8", errors="ignore")
        for m in re.findall(r'"path"\s+"([^"]+)"', text):
            p = Path(m.replace("\\\\", "\\"))
            if p not in libs:
                libs.append(p)
    except OSError:
        pass
    for lib in libs:
        acf = lib / "steamapps" / f"appmanifest_{appid}.acf"
        try:
            m = re.search(r'"installdir"\s+"([^"]+)"', acf.read_text("utf-8", errors="ignore"))
        except OSError:
            continue
        if m:
            return lib / "steamapps" / "common" / m.group(1)
    return None


def _shortcut_target(lnk: str) -> str:
    """.lnk kısayolunun hedef exe yolunu bulur (yalnızca Windows)."""
    if not IS_WIN:
        return ""
    try:
        q = lnk.replace("'", "''")
        ps = f"(New-Object -ComObject WScript.Shell).CreateShortcut('{q}').TargetPath"
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,  # noqa: S603,S607
                           timeout=15, creationflags=NO_WINDOW)
        return r.stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


# Başlatıcı üzerinden açılan oyunlarda süre yalnızca asıl OYUN işlemi çalışırken sayılır.
# game: oyunun kendi işlemi (süre sayılır) · client: başlatıcı/istemci (sadece "açık" sayılır, süre sayılmaz)
_RIOT_CLIENT = ["riotclientservices.exe", "riotclientux.exe", "riotclientuxrender.exe", "riotclientcrashhandler.exe"]
GAME_PROCS: dict[str, dict[str, list[str]]] = {
    "league of legends": {"game": ["league of legends.exe"],
                          "client": _RIOT_CLIENT + ["leagueclient.exe", "leagueclientux.exe", "leagueclientuxrender.exe"]},
    "teamfight tactics": {"game": ["league of legends.exe"],
                          "client": _RIOT_CLIENT + ["leagueclient.exe", "leagueclientux.exe", "leagueclientuxrender.exe"]},
    "valorant": {"game": ["valorant-win64-shipping.exe"], "client": _RIOT_CLIENT + ["valorant.exe"]},
    "genshin impact": {"game": ["genshinimpact.exe", "yuanshen.exe"], "client": ["launcher.exe", "hoyoplay.exe"]},
    "minecraft": {"game": ["javaw.exe"], "client": ["minecraftlauncher.exe"]},
}
# Bilinmeyen oyunlarda bu adlara benzeyen işlemler başlatıcı/yardımcı sayılır ve süreye katılmaz.
_LAUNCHER_RE = re.compile(r"launcher|crash|helper|updater|update\.exe|setup|unins|redist|install|bootstrap|"
                          r"easyanticheat|eac_|battleye|beclient|riotclient|leagueclient|steamwebhelper|"
                          r"epicgames|ubisoftconnect|eadesktop|galaxyclient|battle\.net|^steam\.exe$", re.I)


def _game_spec(item: "Item") -> Optional[dict[str, list[str]]]:
    key = item.name.strip().casefold()
    for k, spec in GAME_PROCS.items():
        if k in key:
            return spec
    return None


def process_matchers(item: "Item") -> Optional[tuple[Callable[[str], bool], Callable[[str], bool]]]:
    """(açık_mı, oynanıyor_mu) fonksiyonları. İlki oyunun/başlatıcısının herhangi bir işlemini,
    ikincisi yalnızca süreye sayılacak asıl oyun işlemini tanır. İzlenemiyorsa None (ör. web bağlantısı)."""
    exact: set[str] = set()
    folder = ""
    if item.steam_id:
        d = steam_install_dir(item.steam_id)
        if d:
            folder = str(d).lower().rstrip("\\/")
    path = item.path.strip()
    if path and not re.match(r"^[a-z][a-z0-9+.-]*://", path, re.I):
        if path.lower().endswith(".lnk"):
            path = _shortcut_target(path) or path
        if path.lower().endswith((".exe", ".com")):
            exact.add(os.path.abspath(path).lower())
        elif not folder and os.path.isdir(path):
            folder = path.lower().rstrip("\\/")
    spec = _game_spec(item)
    if not exact and not folder and not spec:
        return None
    game = {n.lower() for n in spec["game"]} if spec else set()
    client = {n.lower() for n in spec["client"]} if spec else set()
    own = {os.path.basename(e) for e in exact}

    def base(p: str) -> str:
        return os.path.basename(p.replace("\\", "/"))

    def related(p: str) -> bool:
        if p in exact:
            return True
        return bool(folder) and (p.startswith(folder + "\\") or p.startswith(folder + "/"))

    def present(p: str) -> bool:
        return base(p) in game or base(p) in client or related(p)

    def playing(p: str) -> bool:
        b = base(p)
        if spec:  # bilinen oyun: yalnızca oyunun kendi işlemi
            return b in game
        if not related(p):
            return False
        # bilinmeyen oyun: başlatıcı/yardımcı gibi görünenleri sayma; ama oyunun kendi dosyası buysa say
        return not _LAUNCHER_RE.search(b) or b in own

    return present, playing


def process_matcher(item: "Item") -> Optional[Callable[[str], bool]]:
    m = process_matchers(item)
    return m[0] if m else None


_TRACKING: dict[str, threading.Event] = {}


def is_running(item_id: str) -> bool:
    """Öğe için izleme sürüyor mu? (OYNA / DURDUR düğmesi buna bakar)"""
    return item_id in _TRACKING


def _trackable(item: "Item") -> bool:
    if item.steam_id and steam_ready():
        return True
    p = item.path.strip()
    return bool(p) and not re.match(r"^[a-z][a-z0-9+.-]*://", p, re.I) and os.path.exists(p)


def track_playtime(item: "Item", on_tick: Callable[[int], None], on_end: Optional[Callable[[], None]] = None,
                   interval: float = 5.0, start_timeout: float = 90.0, grace: float = 8.0) -> bool:
    """Öğe açık olduğu sürece her `interval` saniyede `on_tick(saniye)` çağırır; Steam ve başlatıcılarda da çalışır.
    Başlar başlamaz `is_running` True olur (düğme hemen DURDUR'a döner); oyun kapanınca `on_end` çağrılır."""
    if item.id in _TRACKING or not _trackable(item):
        return False
    stop = threading.Event()
    _TRACKING[item.id] = stop

    def run() -> None:
        try:
            m = process_matchers(item)
            if m is None:
                return
            present, playing = m
            t_start = last_seen = last = time.time()
            seen = False
            while not stop.wait(interval):
                now = time.time()
                paths = [p for _, p in running_procs()]
                if any(present(p) for p in paths):
                    seen = True
                    last_seen = now
                    if any(playing(p) for p in paths):  # yalnızca asıl oyun açıkken süre ilerler
                        on_tick(int(round(now - last)))
                elif not seen and now - t_start > start_timeout:
                    return  # hiç açılmadı
                elif seen and now - last_seen > grace:
                    return  # kapandı
                last = now
        finally:
            _TRACKING.pop(item.id, None)
            if on_end:
                on_end()

    threading.Thread(target=run, daemon=True).start()
    return True


def stop_item(item: "Item") -> int:
    """Çalışan oyunu/uygulamayı kapatır; kapatılan işlem sayısını döndürür. İzlemeyi de bitirir."""
    killed = 0
    match = process_matcher(item)
    if match:
        me = os.getpid()
        for pid, path in running_procs():
            if pid == me or not match(path):
                continue
            try:
                if IS_WIN:
                    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,  # noqa: S603,S607
                                   timeout=15, creationflags=NO_WINDOW)
                else:
                    os.kill(pid, 15)
                killed += 1
            except Exception:  # noqa: BLE001
                pass
    ev = _TRACKING.get(item.id)
    if ev:
        ev.set()
    return killed


# --------------------------------------------------------------------------- başlatma dosyaları
def self_command() -> tuple[str, str]:
    """Sizouse'u çalıştıracak (program, argüman_öneki)."""
    if getattr(sys, "frozen", False):
        return sys.executable, ""
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    exe = str(pyw if pyw.exists() else py)
    return exe, f'"{resource_path("Sizouse.py")}"'


def _ps(script: str, **env: str) -> None:
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        env={**os.environ, **env},
        creationflags=NO_WINDOW,
        timeout=30,
        check=True,
        capture_output=True,
    )


def create_lnk(lnk: Path, target: str, args: str = "", icon: str = "", workdir: str = "") -> None:
    if not IS_WIN:
        raise OSError("Kısayol (.lnk) yalnızca Windows'ta oluşturulabilir.")
    script = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SZ_LNK);"
        "$s.TargetPath=$env:SZ_TARGET;$s.Arguments=$env:SZ_ARGS;$s.WorkingDirectory=$env:SZ_WD;"
        "if($env:SZ_ICON){$s.IconLocation=$env:SZ_ICON};$s.Save()"
    )
    lnk.parent.mkdir(parents=True, exist_ok=True)
    _ps(script, SZ_LNK=str(lnk), SZ_TARGET=target, SZ_ARGS=args, SZ_WD=workdir, SZ_ICON=icon)


def create_item_lnk(item: Item, folder: Path) -> Path:
    exe, pre = self_command()
    args = f"{pre} --launch {item.id}".strip()
    icon = item.path if item.path.lower().endswith(".exe") and os.path.exists(item.path) else exe
    lnk = folder / f"{safe_name(item.name) or 'Sizouse'}.lnk"
    create_lnk(lnk, exe, args, icon, os.path.dirname(exe))
    return lnk


def create_item_bat(item: Item, folder: Path) -> Path:
    exe, pre = self_command()
    folder.mkdir(parents=True, exist_ok=True)
    bat = folder / f"{safe_name(item.name) or 'Sizouse'}.bat"
    body = f'@echo off\r\nchcp 65001 >nul\r\nstart "" "{exe}" {pre} --launch {item.id}\r\n'.replace("  ", " ")
    bat.write_bytes(body.encode("utf-8"))
    return bat


def create_item_exe(item: Item, folder: Path) -> Path:
    """Sizouse.exe'nin adı değiştirilmiş bir kopyasını + yanına .sizouse dosyası yazar.
    Bu EXE çalıştırılınca arayüz açmadan doğrudan ilgili oyunu/uygulamayı başlatır."""
    if not getattr(sys, "frozen", False):
        raise OSError("EXE başlatıcı yalnızca derlenmiş Sizouse.exe ile oluşturulabilir.")
    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / f"{safe_name(item.name) or 'Sizouse'}.exe"
    shutil.copy2(sys.executable, dst)
    dst.with_suffix(".sizouse").write_text(json.dumps({"id": item.id, "name": item.name}, ensure_ascii=False), "utf-8")
    return dst


def set_startup(enabled: bool) -> None:
    lnk = startup_dir() / "Sizouse.lnk"
    if enabled:
        exe, pre = self_command()
        create_lnk(lnk, exe, pre, exe, os.path.dirname(exe))
    elif lnk.exists():
        lnk.unlink()


def startup_enabled() -> bool:
    return (startup_dir() / "Sizouse.lnk").exists()


# --------------------------------------------------------------------------- simge / kapak
def extract_icon(src: str, dest: Path) -> bool:
    """Windows'ta dosyanın simgesini PNG olarak kaydeder."""
    if not IS_WIN or not src or not os.path.exists(src):
        return False
    script = (
        "Add-Type -AssemblyName System.Drawing;"
        "$i=[System.Drawing.Icon]::ExtractAssociatedIcon($env:SZ_SRC);"
        "if($i){$i.ToBitmap().Save($env:SZ_DST,[System.Drawing.Imaging.ImageFormat]::Png)}"
    )
    try:
        _ps(script, SZ_SRC=src, SZ_DST=str(dest))
        ok = dest.exists() and dest.stat().st_size > 0
        if not ok:
            log_asset(f"simge çıkarılamadı (dosya oluşmadı): {src}")
        return ok
    except Exception as e:  # noqa: BLE001
        err = getattr(e, "stderr", b"") or b""
        log_asset(f"simge çıkarılamadı: {src}: {e} {err[-200:] if isinstance(err, bytes) else err}")
        return False


def fetch_file(url: str, dest: Path, timeout: int = 15) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(8 * 1024 * 1024)
        if len(data) < 500:
            return False
        dest.write_bytes(data)
        return True
    except Exception:  # noqa: BLE001
        return False


STEAM_CDN = "https://cdn.cloudflare.steamstatic.com/steam/apps"
STEAM_SEARCH_URL = "https://store.steampowered.com/api/storesearch/?cc=TR&l=english&term="
FAVICON_URL = "https://t2.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&size=256&url=https://"


def log_asset(msg: str) -> None:
    try:
        with open(data_dir() / "assets.log", "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def fetch_steam_art(appid: str, cover_dest: Path, hero_dest: Path) -> tuple[bool, bool]:
    """Steam'den dikey kapak (600x900) ve geniş afiş (hero) indirir; yoksa header.jpg'e düşer."""
    cover = (fetch_steam_file(appid, "library_600x900.jpg", "library_capsule", cover_dest)
             or fetch_steam_file(appid, "header.jpg", "header", cover_dest))
    hero = (fetch_steam_file(appid, "library_hero.jpg", "library_hero", hero_dest)
            or fetch_steam_file(appid, "header.jpg", "header", hero_dest))
    return cover, hero


def fetch_steam_header(appid: str, dest: Path) -> bool:
    return fetch_file(f"{STEAM_CDN}/{appid}/header.jpg", dest)


# ---- Steam görselleri: birden çok CDN + (yeni oyunlardaki) karma adlı dosyalar için mağaza API'si
STEAM_CDNS = (
    "https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps",
    "https://cdn.akamai.steamstatic.com/steam/apps",
    "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps",
)
STEAM_ASSET_BASE = "https://shared.akamai.steamstatic.com/store_item_assets/"
STEAM_ITEMS_API = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1?input_json="
STEAM_DETAILS_URL = "https://store.steampowered.com/api/appdetails?filters=basic&l=english&appids="
_assets_cache: dict[str, dict] = {}


def _valid_image(path: Path) -> bool:
    try:
        from PIL import Image
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:  # noqa: BLE001
        return False


def _fetch_image(url: str, dest: Path) -> bool:
    """İndirir ve gerçekten resim olduğunu doğrular (HTML hata sayfası kapak diye kaydedilmesin)."""
    if not fetch_file(url, dest):
        return False
    if _valid_image(dest):
        return True
    try:
        dest.unlink()
    except OSError:
        pass
    return False


def steam_assets(appid: str) -> dict:
    """Mağaza API'sinden oyunun resim dosya adlarını okur: {'library_hero': 'https://...', ...}. Hata olursa {}."""
    if appid in _assets_cache:
        return _assets_cache[appid]
    out: dict = {}
    try:
        q = json.dumps({"ids": [{"appid": int(appid)}], "context": {"language": "english", "country_code": "TR", "steam_realm": 1},
                        "data_request": {"include_assets": True}})
        req = urllib.request.Request(STEAM_ITEMS_API + urllib.parse.quote(q), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8"))
        items = (data.get("response") or {}).get("store_items") or []
        assets = (items[0].get("assets") or {}) if items and isinstance(items[0], dict) else {}
        fmt = str(assets.get("asset_url_format") or "")
        if fmt:
            for key, fname in assets.items():
                if key != "asset_url_format" and isinstance(fname, str) and fname:
                    out[key] = STEAM_ASSET_BASE + fmt.replace("${FILENAME}", fname)
    except Exception as e:  # noqa: BLE001
        log_asset(f"steam görsel listesi alınamadı: {appid}: {e}")
    _assets_cache[appid] = out
    return out


def fetch_steam_file(appid: str, plain_name: str, api_key: str, dest: Path) -> bool:
    """Önce bilinen adla tüm CDN'lerde, olmazsa mağaza API'sinin verdiği (karmalı) adresle dener."""
    for base in (STEAM_CDN,) + tuple(b for b in STEAM_CDNS if b != STEAM_CDN):  # asıl CDN önce, sonra yedekler
        if _fetch_image(f"{base}/{appid}/{plain_name}", dest):
            return True
    url = steam_assets(appid).get(api_key)
    return bool(url) and _fetch_image(url, dest)


def fetch_steam_logo(appid: str, dest: Path) -> bool:
    return fetch_steam_file(appid, "logo.png", "library_logo", dest) or \
        fetch_steam_file(appid, "library_logo.png", "library_logo", dest)


def _norm_name(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s)).casefold()
    return " ".join("".join(c if c.isalnum() else " " for c in s if not unicodedata.combining(c)
                            and c not in "™®©").split())


def steam_app_name(appid: str) -> Optional[str]:
    """AppID'nin Steam'deki oyun adı; ulaşılamazsa / bulunamazsa None."""
    try:
        req = urllib.request.Request(STEAM_DETAILS_URL + str(appid), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8"))
        node = data.get(str(appid)) if isinstance(data, dict) else None
        if isinstance(node, dict) and node.get("success") and isinstance(node.get("data"), dict):
            return str(node["data"].get("name") or "") or None
    except Exception as e:  # noqa: BLE001
        log_asset(f"steam oyun adı alınamadı: {appid}: {e}")
    return None


def names_match(a: str, b: str) -> bool:
    import difflib
    x, y = _norm_name(a), _norm_name(b)
    if not x or not y:
        return False
    return (x == y or f" {x} " in f" {y} " or f" {y} " in f" {x} "  # kelime sınırıyla ("peak" ≠ "speakeasy")
            or difflib.SequenceMatcher(None, x, y).ratio() >= 0.75)


def verify_steam_id(name: str, appid: str) -> str:
    """Hazır listedeki AppID gerçekten bu oyuna mı ait? Yanlışsa ada göre Steam'de arar; bulunamazsa ''
    (yanlış oyunun resmi/başlatması olmasın). Steam'e ulaşılamıyorsa AppID'ye güvenir."""
    real = steam_app_name(appid)
    if real is None or names_match(name, real):
        return appid
    log_asset(f"AppID uyuşmuyor: '{name}' için {appid} -> '{real}'; adla aranıyor")
    return steam_lookup(name) or ""


# ---- Steam'de olmayan oyunlar (Riot vb.) için resmi sitedeki kapak/afiş görseli
# oyun adı (küçük harf) -> resmi sayfalar; sayfanın og:image / twitter:image görseli kapak olarak indirilir.
OFFICIAL_ART: dict[str, list[str]] = {
    "valorant": ["https://playvalorant.com/tr-tr/", "https://playvalorant.com/en-us/",
                 "https://playvalorant.com/tr-tr/download/"],
    "league of legends": ["https://www.leagueoflegends.com/tr-tr/", "https://www.leagueoflegends.com/en-us/",
                          "https://www.leagueoflegends.com/tr-tr/download/"],
    "teamfight tactics": ["https://teamfighttactics.leagueoflegends.com/tr-tr/download/",
                          "https://teamfighttactics.leagueoflegends.com/tr-tr/",
                          "https://teamfighttactics.leagueoflegends.com/en-us/"],
}
_META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.I)
_META_KEY_RE = re.compile(r"""(?:property|name)\s*=\s*["'](og:image(?::url|:secure_url)?|twitter:image(?::src)?)["']""", re.I)
_META_VAL_RE = re.compile(r"""content\s*=\s*["']([^"']+)["']""", re.I)


def official_art_key(name: str) -> str:
    key = name.strip().casefold()
    return key if key in OFFICIAL_ART else ""


def meta_image_urls(page_html: str, base: str) -> list[str]:
    """HTML içindeki og:image / twitter:image adreslerini (mutlak, tekrarsız) sırayla döndürür."""
    out: list[str] = []
    for tag in _META_TAG_RE.findall(page_html):
        k, v = _META_KEY_RE.search(tag), _META_VAL_RE.search(tag)
        if not (k and v):
            continue
        u = urllib.parse.urljoin(base, _html.unescape(v.group(1)).strip())
        if "cmsassets.rgpub.io" in u:  # Riot: sorgu parametreleri (webp/kırpma) olmadan orijinal dosya
            u = u.split("?")[0]
        if u.startswith("http") and u not in out:
            out.append(u)
    return out


def _fetch_text(url: str, limit: int = 2 * 1024 * 1024) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.7"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read(limit).decode("utf-8", "replace")


def fetch_official_art(name: str, dest: Path, extra_pages: tuple = ()) -> bool:
    """Oyunun resmi sayfasındaki kapak görselini indirir (gerçekten resim olduğu doğrulanır)."""
    key = official_art_key(name)
    if not key:
        return False
    pages = list(OFFICIAL_ART[key]) + [u for u in extra_pages if u and u not in OFFICIAL_ART[key]]
    for page in pages:
        try:
            imgs = meta_image_urls(_fetch_text(page), page)
        except Exception as e:  # noqa: BLE001
            log_asset(f"resmi sayfa okunamadı: {page}: {e}")
            continue
        for img in imgs:
            if _fetch_image(img, dest):
                log_asset(f"resmi kapak indirildi: {name} <- {img}")
                return True
    log_asset(f"resmi kapak bulunamadı: {name}")
    return False


def fetch_favicon(domain: str, dest: Path) -> bool:
    return bool(domain) and fetch_file(FAVICON_URL + domain, dest)


def steam_lookup(name: str) -> Optional[str]:
    """Oyun adına göre Steam mağazasında arar; yeterince benzer bir sonuç varsa AppID döndürür."""
    import difflib

    try:
        req = urllib.request.Request(STEAM_SEARCH_URL + urllib.parse.quote(name), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        log_asset(f"steam arama başarısız: {name}: {e}")
        return None
    best, best_r = None, 0.0
    for it in (data.get("items", []) if isinstance(data, dict) else []):
        if not isinstance(it, dict) or "id" not in it:
            continue
        ratio = difflib.SequenceMatcher(None, str(it.get("name", "")).casefold(), name.casefold()).ratio()
        if ratio > best_r:
            best, best_r = it, ratio
    return str(best["id"]) if best and best_r >= 0.8 else None


def catalog_domain(name: str) -> str:
    key = name.strip().casefold()
    for e in load_catalog():
        if str(e.get("name", "")).casefold() == key:
            return str(e.get("domain") or "")
    return ""


# --------------------------------------------------------------------------- Steam / Başlat Menüsü
def steam_root() -> Optional[Path]:
    env = os.environ.get("SIZOUSE_STEAM")
    if env:
        return Path(env)
    if IS_WIN:
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                v, _ = winreg.QueryValueEx(k, "SteamPath")
                if v and Path(v).exists():
                    return Path(v)
        except OSError:
            pass
        for c in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
            if Path(c).exists():
                return Path(c)
        return None
    p = Path.home() / ".steam" / "steam"
    return p if p.exists() else None


def scan_steam() -> list[tuple[str, str]]:
    """[(appid, oyun_adı)] — kurulu Steam oyunları."""
    root = steam_root()
    if not root:
        return []
    libs = [root]
    vdf = root / "steamapps" / "libraryfolders.vdf"
    try:
        text = vdf.read_text("utf-8", errors="ignore")
        for m in re.findall(r'"path"\s+"([^"]+)"', text):
            p = Path(m.replace("\\\\", "\\"))
            if p not in libs:
                libs.append(p)
    except OSError:
        pass
    found: dict[str, str] = {}
    for lib in libs:
        for acf in (lib / "steamapps").glob("appmanifest_*.acf"):
            try:
                t = acf.read_text("utf-8", errors="ignore")
            except OSError:
                continue
            a = re.search(r'"appid"\s+"(\d+)"', t)
            n = re.search(r'"name"\s+"([^"]+)"', t)
            if a and n and a.group(1) != "228980" and not n.group(1).startswith("Steamworks"):
                found[a.group(1)] = n.group(1)
    return sorted(found.items(), key=lambda kv: kv[1].casefold())


def scan_start_menu() -> list[tuple[str, str]]:
    """[(ad, .lnk_yolu)] — Başlat Menüsü kısayolları."""
    roots = []
    for env in ("ProgramData", "APPDATA"):
        v = os.environ.get(env)
        if v:
            roots.append(Path(v) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    skip = ("uninstall", "kaldır", "kaldir", "readme", "help", "yardım", "license", "lisans", "documentation", "manual")
    found: dict[str, str] = {}
    for r in roots:
        if not r.exists():
            continue
        for lnk in r.rglob("*.lnk"):
            name = lnk.stem
            if any(s in name.lower() for s in skip):
                continue
            found.setdefault(name, str(lnk))
    return sorted(found.items(), key=lambda kv: kv[0].casefold())


# --------------------------------------------------------------------------- otomatik bulma
_RIOT = r"C:\Riot Games\Riot Client\RiotClientServices.exe"
_PF, _PF86, _LAD, _AD = "%ProgramFiles%", "%ProgramFiles(x86)%", "%LOCALAPPDATA%", "%APPDATA%"
KNOWN_LOCATIONS: dict[str, list[tuple[str, str]]] = {
    "league of legends": [(_RIOT, "--launch-product=league_of_legends --launch-patchline=live")],
    "teamfight tactics": [(_RIOT, "--launch-product=league_of_legends --launch-patchline=live")],  # TFT, LoL istemcisinden açılır
    "valorant": [(_RIOT, "--launch-product=valorant --launch-patchline=live")],
    "riot client": [(_RIOT, "")],
    "genshin impact": [(_PF + r"\HoYoPlay\launcher.exe", ""), (_PF + r"\Genshin Impact\launcher.exe", ""),
                       (r"C:\Program Files\HoYoPlay\launcher.exe", "")],
    "steam": [(_PF86 + r"\Steam\steam.exe", ""), (_PF + r"\Steam\steam.exe", "")],
    "epic games launcher": [(_PF86 + r"\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe", ""),
                            (_PF86 + r"\Epic Games\Launcher\Portal\Binaries\Win32\EpicGamesLauncher.exe", "")],
    "battle.net": [(_PF86 + r"\Battle.net\Battle.net Launcher.exe", "")],
    "ubisoft connect": [(_PF86 + r"\Ubisoft\Ubisoft Game Launcher\UbisoftConnect.exe", "")],
    "ea app": [(_PF + r"\Electronic Arts\EA Desktop\EA Desktop\EADesktop.exe", "")],
    "gog galaxy": [(_PF86 + r"\GOG Galaxy\GalaxyClient.exe", "")],
    "minecraft": [(_PF86 + r"\Minecraft Launcher\MinecraftLauncher.exe", "")],
    "discord": [(_LAD + r"\Discord\Update.exe", "--processStart Discord.exe")],
    "spotify": [(_AD + r"\Spotify\Spotify.exe", "")],
    "telegram": [(_AD + r"\Telegram Desktop\Telegram.exe", "")],
    "google chrome": [(_PF + r"\Google\Chrome\Application\chrome.exe", ""), (_PF86 + r"\Google\Chrome\Application\chrome.exe", "")],
    "mozilla firefox": [(_PF + r"\Mozilla Firefox\firefox.exe", "")],
    "visual studio code": [(_LAD + r"\Programs\Microsoft VS Code\Code.exe", ""), (_PF + r"\Microsoft VS Code\Code.exe", "")],
    "obs studio": [(_PF + r"\obs-studio\bin\64bit\obs64.exe", "")],
    "vlc media player": [(_PF + r"\VideoLAN\VLC\vlc.exe", "")],
    "7-zip": [(_PF + r"\7-Zip\7zFM.exe", "")],
    "notepad++": [(_PF + r"\Notepad++\notepad++.exe", "")],
    "winrar": [(_PF + r"\WinRAR\WinRAR.exe", "")],
    "zoom": [(_AD + r"\Zoom\bin\Zoom.exe", "")],
}


def _expand(p: str) -> str:
    p = re.sub(r"%([^%]+)%", lambda m: os.environ.get(m.group(1), m.group(0)), p)
    return p.replace("\\", os.sep) if os.sep != "\\" else p


def _name_score(a: str, b: str) -> float:
    a, b = a.strip().casefold(), b.strip().casefold()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if min(len(a), len(b)) >= 4 and (a in b or b in a):
        return 0.9
    return difflib.SequenceMatcher(None, a, b).ratio()


def steam_ready() -> bool:
    return steam_root() is not None


def launchable(it: "Item") -> bool:
    """Öğe şu an başlatılabilir mi? (Steam kuruluysa Steam oyunu, ya da var olan bir dosya yolu)"""
    if it.steam_id and steam_ready():
        return True
    p = it.path.strip()
    return bool(p) and (bool(re.match(r"^[a-z][a-z0-9+.-]*://", p, re.I)) or os.path.exists(p))


def resolve_install(it: "Item") -> Optional[dict]:
    """Bilgisayarda kurulu olan oyun/uygulamayı kendisi bulur.
    Sıra: Steam oyunu → bilinen kurulum yerleri → Steam kütüphanesi (ada göre) → Başlat Menüsü."""
    if it.steam_id:
        return {"steam_id": it.steam_id} if steam_ready() else None
    key = it.name.strip().casefold()
    for path, args in KNOWN_LOCATIONS.get(key, []):
        p = _expand(path)
        if os.path.exists(p):
            return {"path": p, "args": args}
    if it.kind == "game":
        best = max(((_name_score(name, it.name), appid) for appid, name in scan_steam()), default=(0.0, ""))
        if best[0] >= 0.9:
            return {"steam_id": best[1]}
    best_lnk = max(((_name_score(name, it.name), lnk) for name, lnk in scan_start_menu()), default=(0.0, ""))
    if best_lnk[0] >= 0.85:
        return {"path": best_lnk[1]}
    return None


def apply_resolution(it: "Item", r: dict) -> None:
    if r.get("steam_id"):
        it.steam_id = str(r["steam_id"])
    if r.get("path"):
        if it.path != r["path"]:
            it.icon = ""
        it.path = r["path"]
        if not it.args and r.get("args"):
            it.args = r["args"]


def run_installer(path: str, silent: str = "") -> None:
    """İndirilen kurulum dosyasını çalıştırır. `silent` doluysa sessiz kurulum bayraklarıyla (UAC onayı gerekebilir)."""
    ext = Path(path).suffix.lower()
    if not IS_WIN or ext not in (".exe", ".msi"):
        open_path(path)
        return
    import ctypes

    shell = getattr(ctypes, "windll").shell32
    if ext == ".msi":
        rc = shell.ShellExecuteW(None, "runas", "msiexec.exe", f'/i "{path}" {silent or ""}'.strip(), None, 1)
    else:
        rc = shell.ShellExecuteW(None, "open", path, silent or None, None, 1)
    if rc <= 32:
        raise OSError(f"Kurulum başlatılamadı (kod {rc}).")


def catalog_entry(name: str) -> Optional[dict]:
    key = name.strip().casefold()
    for e in load_catalog():
        if str(e.get("name", "")).casefold() == key:
            return e
    return None


# --------------------------------------------------------------------------- mağaza kataloğu
def load_catalog() -> list[dict]:
    out: list[dict] = []
    for p in (resource_path("sizouse/catalog.json"), data_dir() / "catalog_user.json"):
        try:
            out += json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            pass
    return out


def catalog_action(entry: dict, downloader: "DownloadManager") -> str:
    """Katalog girdisi için eylemi çalıştırır; kullanıcıya gösterilecek kısa mesajı döndürür."""
    mode = entry.get("mode", "page")
    if mode == "download":
        downloader.start(entry["name"], entry["url"], entry.get("kind", "app"))
        return f"{entry['name']} indiriliyor…"
    if mode == "steam":
        _open(f"steam://install/{entry['steam_id']}")
        return f"{entry['name']} için Steam kurulum penceresi açıldı (Steam açık ve giriş yapılmış olmalı)."
    webbrowser.open(entry["url"])
    return f"{entry['name']} sayfası tarayıcıda açıldı."


# --------------------------------------------------------------------------- indirme yöneticisi
class _Cancelled(Exception):
    pass


class Download:
    def __init__(self, name: str, url: str, kind: str, auto_install: bool = False, silent: str = ""):
        self.auto_install = auto_install  # indirme bitince kurulumu otomatik başlat
        self.silent = silent  # sessiz kurulum bayrakları (boşsa normal kurulum penceresi)
        self.id = uuid.uuid4().hex[:8]
        self.name = name
        self.url = url
        self.kind = kind
        self.dest = ""
        self.total = 0
        self.done = 0
        self.speed = 0.0
        self.status = "queued"  # queued downloading done error cancelled
        self.error = ""
        self.cancel = False

    @property
    def active(self) -> bool:
        return self.status in ("queued", "downloading")

    @property
    def percent(self) -> float:
        return (self.done * 100.0 / self.total) if self.total else 0.0


def _unique(p: Path) -> Path:
    if not p.exists():
        return p
    i = 1
    while True:
        q = p.with_name(f"{p.stem} ({i}){p.suffix}")
        if not q.exists():
            return q
        i += 1


class DownloadManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.items: list[Download] = []
        self.on_done: Optional[Callable[["Download"], None]] = None

    def start(self, name: str, url: str, kind: str = "app", auto_install: bool = False, silent: str = "") -> Download:
        d = Download(name, url.strip(), kind, auto_install, silent)
        self.items.append(d)
        threading.Thread(target=self._run, args=(d,), daemon=True).start()
        return d

    def cancel(self, d: Download) -> None:
        d.cancel = True

    def remove(self, d: Download) -> None:
        if not d.active and d in self.items:
            self.items.remove(d)

    def active_count(self) -> int:
        return sum(1 for d in self.items if d.active)

    def _run(self, d: Download) -> None:
        part: Optional[Path] = None
        d.status = "downloading"
        try:
            req = urllib.request.Request(d.url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                ctype = (r.headers.get("Content-Type") or "").lower()
                if "text/html" in ctype:
                    raise ValueError("Bu bağlantı bir dosya değil, web sayfası. Doğrudan indirme linki girin.")
                d.total = int(r.headers.get("Content-Length") or 0)
                fname = r.headers.get_filename() or Path(urllib.parse.unquote(urllib.parse.urlparse(r.geturl()).path)).name
                fname = safe_name(fname) or (safe_name(d.name) + ".exe")
                if "." not in fname:
                    fname += ".exe"
                folder = self.settings.downloads_folder()
                folder.mkdir(parents=True, exist_ok=True)
                dest = _unique(folder / fname)
                part = dest.with_name(dest.name + ".part")
                d.dest = str(dest)
                last_t, last_b = time.time(), 0
                with open(part, "wb") as f:
                    while True:
                        if d.cancel:
                            raise _Cancelled()
                        chunk = r.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        d.done += len(chunk)
                        now = time.time()
                        if now - last_t >= 0.5:
                            d.speed = (d.done - last_b) / (now - last_t)
                            last_t, last_b = now, d.done
                os.replace(part, dest)
            d.speed = 0.0
            d.status = "done"
            if self.on_done:
                try:
                    self.on_done(d)
                except Exception:  # noqa: BLE001
                    pass
        except _Cancelled:
            d.status = "cancelled"
            if part and part.exists():
                part.unlink(missing_ok=True)
        except Exception as e:  # noqa: BLE001
            d.status = "error"
            d.error = str(e)
            if part and part.exists():
                part.unlink(missing_ok=True)


def reveal_in_explorer(path: str) -> None:
    if IS_WIN:
        subprocess.Popen(["explorer", "/select,", path])
    else:
        _open(str(Path(path).parent))


def seed_default_apps(lib: Library) -> None:
    """İlk açılışta Windows'un kendi araçlarını Uygulamalar'a ekler (varsa)."""
    if not IS_WIN:
        return
    win = os.environ.get("SystemRoot", r"C:\Windows")
    seeds = [
        ("Not Defteri", os.path.join(win, "System32", "notepad.exe"), "Araçlar"),
        ("Hesap Makinesi", os.path.join(win, "System32", "calc.exe"), "Araçlar"),
        ("Paint", os.path.join(win, "System32", "mspaint.exe"), "Araçlar"),
        ("Dosya Gezgini", os.path.join(win, "explorer.exe"), "Araçlar"),
    ]
    for name, path, cat in seeds:
        if os.path.exists(path):
            lib.add(Item(kind="app", name=name, path=path, category=cat))


# --------------------------------------------------------------------------- hazır oyun listesi
SEED_VERSION = 3
SEED_V1_COUNT = 25  # sürüm 1'de eklenen ilk 25 oyun (sürüm 2'ye geçişte tekrar eklenmesin)
# (ad, Steam kimliği, tür). Steam kimliği boşsa oyun resmi başlatıcıdan çalışır (katalogdaki kayıtla eşleşir).
# Kimlikler ilk görsel indirmede Steam'e sorularak doğrulanır; yanlışsa otomatik düzeltilir (verify_steam_id).
POPULAR_GAMES: list[tuple[str, str, str]] = [
    ("Counter-Strike 2", "730", "Nişancı"),
    ("Dota 2", "570", "MOBA"),
    ("Apex Legends", "1172470", "Battle Royale"),
    ("PUBG: BATTLEGROUNDS", "578080", "Battle Royale"),
    ("Marvel Rivals", "2767030", "Takım Nişancı"),
    ("Overwatch 2", "2357570", "Takım Nişancı"),
    ("Rainbow Six Siege", "359550", "Taktik Nişancı"),
    ("Delta Force", "2507950", "Taktik Nişancı"),
    ("Naraka: Bladepoint", "1203220", "Battle Royale"),
    ("Rust", "252490", "Hayatta Kalma"),
    ("Grand Theft Auto V", "271590", "Aksiyon"),
    ("Left 4 Dead 2", "550", "Co-op Nişancı"),
    ("Dead by Daylight", "381210", "Korku"),
    ("Lethal Company", "1966720", "Co-op Korku"),
    ("Palworld", "1623730", "Hayatta Kalma"),
    ("Among Us", "945360", "Parti"),
    ("Brawlhalla", "291550", "Dövüş"),
    ("Valorant", "", "Taktik Nişancı"),
    ("League of Legends", "", "MOBA"),
    ("Fortnite", "", "Battle Royale"),
    ("Roblox", "", "Sandbox"),
    ("Minecraft", "", "Sandbox"),
    ("Rocket League", "", "Spor"),
    ("Honkai: Star Rail", "", "RPG"),
    ("Wuthering Waves", "", "Aksiyon RPG"),
    # ---- sürüm 2
    ("Warframe", "230410", "Aksiyon"),
    ("EA SPORTS FC 26", "3405690", "Spor"),
    ("Don't Starve Together", "322330", "Hayatta Kalma"),
    ("Team Fortress 2", "440", "Takım Nişancı"),
    ("Call of Duty", "1938090", "Nişancı"),
    ("Battlefield 6", "2807960", "Nişancı"),
    ("ARC Raiders", "1808500", "Co-op Nişancı"),
    ("Helldivers 2", "553850", "Co-op Nişancı"),
    ("Garry's Mod", "4000", "Sandbox"),
    ("Path of Exile 2", "2694490", "Aksiyon RPG"),
    ("Destiny 2", "1085660", "Nişancı RPG"),
    ("Cyberpunk 2077", "1091500", "Aksiyon RPG"),
    ("Elden Ring", "1245620", "Aksiyon RPG"),
    ("Baldur's Gate 3", "1086940", "RPG"),
    ("Red Dead Redemption 2", "1174180", "Aksiyon"),
    ("The Witcher 3: Wild Hunt", "292030", "RPG"),
    ("Hogwarts Legacy", "990080", "Aksiyon RPG"),
    ("Black Myth: Wukong", "2358720", "Aksiyon RPG"),
    ("Monster Hunter Wilds", "2246340", "Aksiyon RPG"),
    ("God of War", "1593500", "Aksiyon"),
    ("Sekiro: Shadows Die Twice", "814380", "Aksiyon"),
    ("Resident Evil 4", "2050650", "Korku"),
    ("Phasmophobia", "739630", "Co-op Korku"),
    ("R.E.P.O.", "3241660", "Co-op Korku"),
    ("Schedule I", "3164500", "Simülasyon"),
    ("Peak", "3527290", "Co-op"),
    ("Split Fiction", "2001120", "Co-op"),
    ("Fall Guys", "1097150", "Parti"),
    ("Stardew Valley", "413150", "Simülasyon"),
    ("Terraria", "105600", "Sandbox"),
    ("Hollow Knight", "367520", "Macera"),
    ("Valheim", "892970", "Hayatta Kalma"),
    ("Sons of the Forest", "1326470", "Hayatta Kalma"),
    ("Project Zomboid", "108600", "Hayatta Kalma"),
    ("ARK: Survival Evolved", "346110", "Hayatta Kalma"),
    ("DayZ", "221100", "Hayatta Kalma"),
    ("Subnautica", "264710", "Hayatta Kalma"),
    ("Ready or Not", "1144200", "Taktik Nişancı"),
    ("Squad", "393380", "Taktik Nişancı"),
    ("Hell Let Loose", "686810", "Taktik Nişancı"),
    ("Sea of Thieves", "1172620", "Macera"),
    ("Forza Horizon 5", "1551360", "Yarış"),
    ("Euro Truck Simulator 2", "227300", "Simülasyon"),
    ("eFootball", "1665460", "Spor"),
    ("Tekken 8", "1778820", "Dövüş"),
    ("Street Fighter 6", "1364780", "Dövüş"),
    ("Mortal Kombat 1", "1971870", "Dövüş"),
    ("Lost Ark", "1599340", "MMORPG"),
    ("Path of Exile", "238960", "Aksiyon RPG"),
    ("Genshin Impact", "", "Aksiyon RPG"),
    # ---- sürüm 3
    ("Teamfight Tactics", "", "Otomatik Savaş"),
]
_SEED_APPIDS = {n.casefold(): a for n, a, _ in POPULAR_GAMES if a}


def is_seed_steam_id(it: "Item") -> bool:
    """Bu öğenin Steam kimliği hazır listeden mi geldi? (Doğrulama yalnızca bunlar için yapılır.)"""
    return bool(it.steam_id) and _SEED_APPIDS.get(it.name.strip().casefold()) == it.steam_id


def seed_popular_games(lib: Library, settings: Settings) -> int:
    """Hazır popüler oyunları kütüphaneye ekler (her oyun yalnızca bir kez).
    Kullanıcının sildiği oyun bir daha geri gelmez. Eklenen sayıyı döndürür."""
    if int(settings.get("seed_games") or 0) >= SEED_VERSION:
        return 0
    seen = {str(n).casefold() for n in (settings.get("seed_names") or []) if isinstance(n, str)}
    if int(settings.get("seed_games") or 0) >= 1:  # eski sürümde eklenenler (silinmiş olabilir) geri gelmesin
        seen |= {n.casefold() for n, _, _ in POPULAR_GAMES[:SEED_V1_COUNT]}
    have = {i.name.strip().casefold() for i in lib.items if i.kind == "game"}
    steam_have = {i.steam_id for i in lib.items if i.steam_id}
    added = 0
    for name, appid, cat in POPULAR_GAMES:
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        if key in have or (appid and appid in steam_have):
            continue
        lib.items.append(Item(id=uuid.uuid4().hex[:10], kind="game", name=name, steam_id=appid,
                              category=cat, added=time.time()))
        added += 1
    if added:
        lib.save()
    settings.set("seed_names", sorted(seen))
    settings.set("seed_games", SEED_VERSION)
    settings.save()
    return added
