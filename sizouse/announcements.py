# -*- coding: utf-8 -*-
"""Sizouse - duyurular (megafon simgesi) ve program güncelleme haberleri.

* AnnouncementStore : herkese görünen ortak duyuru listesi (announcements.json).
  Yönetici duyuru yazar; giriş yapmış herkes (misafirler dahil) megafon simgesinden okur.
* Her kullanıcı için hangi duyuruyu gördüğü ("seen") dosyada tutulur; megafon üzerindeki kırmızı sayı
  görülmemiş duyuru sayısını gösterir. Misafirlerin görülme bilgisi yalnızca açık oturum boyunca bellekte kalır.
"""
from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path
from typing import Optional

from .core import JsonFile, data_dir

TITLE_MAX = 80
BODY_MAX = 2000
VERSION_MAX = 20
MAX_ITEMS = 200
IMAGE_MAX_PX = 1280          # kaydedilen resmin en uzun kenarı
IMAGE_MAX_BYTES = 25_000_000  # seçilen dosya en çok bu kadar olabilir


def images_dir() -> Path:
    p = data_dir() / "announcement_images"
    p.mkdir(parents=True, exist_ok=True)
    return p


def save_image(src: str) -> str:
    """Seçilen resmi küçültüp (en uzun kenar 1280 px) JPEG olarak duyuru klasörüne kaydeder; dosya adını döndürür."""
    from PIL import Image, ImageOps

    try:
        if Path(src).stat().st_size > IMAGE_MAX_BYTES:
            raise ValueError("Resim çok büyük (en çok 25 MB).")
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                flat = Image.new("RGB", im.size, (27, 40, 56))
                flat.paste(im, mask=im.getchannel("A"))
                im = flat
            else:
                im = im.convert("RGB")
            im.thumbnail((IMAGE_MAX_PX, IMAGE_MAX_PX), Image.Resampling.LANCZOS)
            name = f"{uuid.uuid4().hex[:14]}.jpg"
            im.save(images_dir() / name, "JPEG", quality=88, optimize=True)
            return name
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ValueError("Bu dosya bir resim olarak açılamadı.") from e


def image_path(it: dict) -> Optional[Path]:
    """Duyurunun resim dosyası (yoksa ya da dosya silinmişse None)."""
    name = str(it.get("image") or "")
    if not name or "/" in name or "\\" in name:
        return None
    p = images_dir() / name
    return p if p.exists() else None


def _delete_image(name: str) -> None:
    if name and "/" not in name and "\\" not in name:
        try:
            (images_dir() / name).unlink()
        except OSError:
            pass

# tür -> (görünen ad, renk)
KINDS: dict[str, tuple[str, str]] = {
    "announcement": ("DUYURU", "#e8202e"),
    "update": ("GÜNCELLEME", "#1fa855"),
}


def kind_label(it: dict) -> str:
    """Kartta görünen etiket: 'DUYURU' ya da 'GÜNCELLEME v1.20.0'."""
    name = KINDS.get(str(it.get("kind")), KINDS["announcement"])[0]
    ver = str(it.get("version") or "").strip()
    return f"{name}  {ver}" if ver and it.get("kind") == "update" else name


def kind_color(kind: str) -> str:
    return KINDS.get(str(kind), KINDS["announcement"])[1]


class AnnouncementStore:
    """Duyuru listesi + kullanıcı başına 'görüldü' bilgisi. Başka PC/işlem dosyayı değiştirirse reload_if_changed alır."""

    def __init__(self, name: str = "announcements.json") -> None:
        self._f = JsonFile(name, {"items": [], "seen": {}})
        self._lock = threading.RLock()
        self._mtime = -1.0
        self.items: list[dict] = []
        self.seen: dict[str, list[str]] = {}
        self._mem_seen: dict[str, set] = {}  # misafirler: yalnızca bellekte
        self._load()

    # ---- disk
    def _stamp(self) -> float:
        try:
            return self._f.path.stat().st_mtime
        except OSError:
            return 0.0

    def _load(self) -> None:
        raw = self._f.load() if self._f.exists() else {}
        items = raw.get("items") if isinstance(raw, dict) else None
        seen = raw.get("seen") if isinstance(raw, dict) else None
        self.items = [i for i in (items if isinstance(items, list) else [])
                      if isinstance(i, dict) and i.get("id") and i.get("title")]
        self.seen = {str(k): [str(x) for x in v] for k, v in (seen.items() if isinstance(seen, dict) else [])
                     if isinstance(v, list)}
        self._mtime = self._stamp()

    def _save(self) -> None:
        ids = {i["id"] for i in self.items}
        self.seen = {u: [x for x in lst if x in ids] for u, lst in self.seen.items()}  # silinenleri temizle
        self._f.save({"items": self.items, "seen": self.seen})
        self._mtime = self._stamp()

    def reload_if_changed(self) -> bool:
        with self._lock:
            if self._stamp() != self._mtime:
                self._load()
                return True
        return False

    # ---- okuma
    def all(self) -> list[dict]:
        """Sabitlenenler üstte, sonra yeniden eskiye."""
        with self._lock:
            return sorted(self.items, key=lambda i: (bool(i.get("pinned")), float(i.get("ts", 0))), reverse=True)

    def get(self, aid: str) -> Optional[dict]:
        with self._lock:
            return next((i for i in self.items if i["id"] == aid), None)

    def _seen_set(self, user: str, guest: bool) -> set:
        if guest:
            return self._mem_seen.setdefault(user, set())
        return set(self.seen.get(user, []))

    def unseen(self, user: str, guest: bool = False) -> list[dict]:
        with self._lock:
            seen = self._seen_set(user, guest)
            return [i for i in self.all() if i["id"] not in seen]

    def unseen_count(self, user: str, guest: bool = False) -> int:
        return len(self.unseen(user, guest))

    # ---- yazma
    def add(self, kind: str, title: str, body: str, author: str, version: str = "", pinned: bool = False,
            image_src: str = "") -> dict:
        title = " ".join(str(title or "").split())[:TITLE_MAX]
        body = str(body or "").strip()[:BODY_MAX]
        if not title:
            raise ValueError("Başlık boş olamaz.")
        image = save_image(image_src) if image_src else ""
        with self._lock:
            it = {
                "id": uuid.uuid4().hex[:12],
                "kind": kind if kind in KINDS else "announcement",
                "title": title,
                "body": body,
                "version": str(version or "").strip()[:VERSION_MAX],
                "author": author,
                "ts": time.time(),
                "pinned": bool(pinned),
                "image": image,
            }
            self.items.append(it)
            if len(self.items) > MAX_ITEMS:  # en eski sabitlenmemişleri at
                extra = len(self.items) - MAX_ITEMS
                old = sorted((i for i in self.items if not i.get("pinned")), key=lambda i: i.get("ts", 0))[:extra]
                for i in old:
                    _delete_image(str(i.get("image") or ""))
                self.items = [i for i in self.items if i not in old]
            self._save()
            return it

    def update(self, aid: str, kind: str, title: str, body: str, version: str = "", pinned: bool = False,
               image_src: str = "", clear_image: bool = False) -> bool:
        title = " ".join(str(title or "").split())[:TITLE_MAX]
        if not title:
            raise ValueError("Başlık boş olamaz.")
        new_image = save_image(image_src) if image_src else ""
        with self._lock:
            it = self.get(aid)
            if not it:
                _delete_image(new_image)
                return False
            if new_image or clear_image:
                _delete_image(str(it.get("image") or ""))
                it["image"] = new_image
            it.update(kind=kind if kind in KINDS else "announcement", title=title,
                      body=str(body or "").strip()[:BODY_MAX], version=str(version or "").strip()[:VERSION_MAX],
                      pinned=bool(pinned), edited=time.time())
            self._save()
            return True

    def remove(self, aid: str) -> bool:
        with self._lock:
            n = len(self.items)
            for i in self.items:
                if i["id"] == aid:
                    _delete_image(str(i.get("image") or ""))
            self.items = [i for i in self.items if i["id"] != aid]
            if len(self.items) != n:
                self._save()
                return True
        return False

    def clear_all(self) -> None:
        """Tüm duyuruları ve onlara ait görselleri temizler (yalnızca yönetim arayüzünden çağrılır)."""
        with self._lock:
            for item in self.items:
                _delete_image(str(item.get("image") or ""))
            self.items = []
            self.seen = {}
            self._mem_seen = {}
            self._save()

    def mark_seen(self, user: str, ids: Optional[list[str]] = None, guest: bool = False) -> int:
        """Verilen (ya da tüm) duyuruları kullanıcı için görüldü yapar. Yeni işaretlenen sayısını döndürür."""
        with self._lock:
            ids = [i["id"] for i in self.items] if ids is None else [x for x in ids if self.get(x)]
            if guest:
                s = self._mem_seen.setdefault(user, set())
                new = [x for x in ids if x not in s]
                s.update(new)
                return len(new)
            cur = self.seen.get(user, [])
            new = [x for x in ids if x not in cur]
            if new:
                self.seen[user] = cur + new
                self._save()
            return len(new)
