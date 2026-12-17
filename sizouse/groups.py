# -*- coding: utf-8 -*-
"""Sizouse - grup sistemi (arayüzden bağımsız mantık).

Roller   : sahip (owner) > yönetici (admin) > moderatör (mod) > üye (member)
Yetkiler : chat (sohbette yazma) · topic (konu açma) · reply (konuya cevap) · image (resim ekleme)
           Yönetici/moderatör/sahip her zaman tüm yetkilere sahiptir. Üyelerin yetkisi grubun
           varsayılanı + kişiye özel ayarla belirlenir.
Katılım  : grup "onaylı" ise katılmak isteyen istek gönderir; yönetici/moderatör onaylar veya reddeder.
Tüm kimlikler kullanıcı ANAHTARI'dır (küçük harf kullanıcı adı).
"""
from __future__ import annotations

import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

from .core import data_dir

ROLE_RANK = {"member": 0, "mod": 1, "admin": 2, "owner": 3}
ROLE_LABEL = {"owner": "KURUCU", "admin": "YÖNETİCİ", "mod": "MODERATÖR", "member": "ÜYE"}
ROLE_COLOR = {"owner": "#ff5a5a", "admin": "#ffa63d", "mod": "#58c7ff", "member": "#8f98a0"}

PERMS = (
    ("chat", "Sohbette yazma"),
    ("topic", "Konu açma"),
    ("reply", "Konulara cevap yazma"),
    ("image", "Resim ekleme"),
)
PERM_KEYS = tuple(k for k, _ in PERMS)

NAME_MAX, DESC_MAX, TOPIC_TITLE_MAX, TEXT_MAX = 60, 300, 100, 1000
CHAT_KEEP, TOPIC_KEEP, POST_KEEP = 500, 200, 300
IMG_MAX = (1280, 960)


def group_assets_dir() -> Path:
    p = data_dir() / "group_files"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _save_image(src: str, dest: Path, max_size=IMG_MAX) -> str:
    """Resmi küçültüp JPEG olarak kaydeder, dosya yolunu döndürür."""
    from PIL import Image, ImageOps
    try:
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail(max_size, Image.Resampling.LANCZOS)
            dest.parent.mkdir(parents=True, exist_ok=True)
            im.save(dest, "JPEG", quality=86)
    except Exception as e:  # noqa: BLE001
        raise ValueError("Bu dosya bir resim olarak açılamadı.") from e
    return str(dest)


class GroupsMixin:
    """SocialStore'a eklenir: self.data["groups"] üzerinde çalışır, self.save() / self._emit() kullanır."""

    # ------------------------------------------------------------------ bulma / roller
    def _normalize_group(self, g: dict, resolve: Optional[Callable[[str], str]] = None) -> bool:
        """Eski/eksik grup kaydını yeni şemaya getirir. Değişiklik olduysa True döner."""
        before = repr(g)
        fix = (lambda x: resolve(x)) if resolve else (lambda x: str(x).strip().lower())

        def keys(seq) -> list:
            out: list = []
            for x in seq if isinstance(seq, list) else []:
                k = fix(str(x))
                if k and k not in out:
                    out.append(k)
            return out

        g["id"] = str(g.get("id") or uuid.uuid4().hex[:12])
        g["name"] = str(g.get("name") or "Grup")[:NAME_MAX]
        g["description"] = str(g.get("description") or "")[:DESC_MAX]
        g["owner"] = fix(str(g.get("owner") or ""))
        g["members"] = keys(g.get("members"))
        if g["owner"] and g["owner"] not in g["members"]:
            g["members"].insert(0, g["owner"])
        if not g["owner"] and g["members"]:
            g["owner"] = g["members"][0]
        g["admins"] = [k for k in keys(g.get("admins")) if k in g["members"] and k != g["owner"]]
        g["mods"] = [k for k in keys(g.get("mods")) if k in g["members"] and k != g["owner"] and k not in g["admins"]]
        g["requests"] = [k for k in keys(g.get("requests")) if k not in g["members"]]
        g["banned"] = keys(g.get("banned"))
        g["approval"] = bool(g.get("approval", False))
        g["avatar"] = str(g.get("avatar") or "")
        d = g.get("defaults") if isinstance(g.get("defaults"), dict) else {}
        g["defaults"] = {p: bool(d.get(p, True)) for p in PERM_KEYS}
        perms = g.get("perms") if isinstance(g.get("perms"), dict) else {}
        g["perms"] = {fix(str(k)): {p: bool(v[p]) for p in PERM_KEYS if p in v}
                      for k, v in perms.items() if isinstance(v, dict)}
        g["topics"] = [t for t in g.get("topics", []) if isinstance(t, dict)] if isinstance(g.get("topics"), list) else []
        g["chat"] = [m for m in g.get("chat", []) if isinstance(m, dict)] if isinstance(g.get("chat"), list) else []
        g["next_chat_id"] = max([int(g.get("next_chat_id") or 1)] + [int(m.get("id", 0)) + 1 for m in g["chat"]])
        g["created"] = float(g.get("created") or time.time())
        return repr(g) != before

    def migrate_groups(self, resolve: Optional[Callable[[str], str]] = None) -> None:
        """Uygulama açılışında: eski grupları (görünen ad listeleri) kullanıcı anahtarlarına çevirir."""
        changed = False
        for g in self.data["groups"]:
            if isinstance(g, dict):
                changed |= self._normalize_group(g, resolve)
        self.data["groups"] = [g for g in self.data["groups"] if isinstance(g, dict)]
        if changed:
            self.save()

    def all_groups(self) -> list[dict]:
        return [g for g in self.data["groups"] if isinstance(g, dict)]

    def group(self, gid) -> Optional[dict]:
        for g in self.all_groups():
            if g.get("id") == str(gid):
                if "defaults" not in g:
                    self._normalize_group(g)
                return g
        return None

    def _need(self, gid) -> dict:
        g = self.group(gid)
        if g is None:
            raise ValueError("Grup bulunamadı (silinmiş olabilir).")
        return g

    def groups_of(self, user: str) -> list[dict]:
        return [g for g in self.all_groups() if user in g.get("members", [])]

    def role_of(self, g: dict, user: str) -> str:
        """'owner' | 'admin' | 'mod' | 'member' | '' (üye değil)."""
        if user not in g.get("members", []):
            return ""
        if g.get("owner") == user:
            return "owner"
        if user in g.get("admins", []):
            return "admin"
        if user in g.get("mods", []):
            return "mod"
        return "member"

    def rank(self, g: dict, user: str) -> int:
        r = self.role_of(g, user)
        return ROLE_RANK[r] if r else -1

    def is_staff(self, g: dict, user: str) -> bool:
        """Moderatör ve üstü."""
        return self.rank(g, user) >= ROLE_RANK["mod"]

    def can(self, g: dict, user: str, perm: str) -> bool:
        if user not in g.get("members", []) or user in g.get("banned", []):
            return False
        if self.is_staff(g, user):
            return True
        own = g.get("perms", {}).get(user, {})
        if perm in own:
            return bool(own[perm])
        return bool(g.get("defaults", {}).get(perm, True))

    def staff_of(self, g: dict) -> list[str]:
        return [u for u in g.get("members", []) if self.is_staff(g, u)]

    def _require(self, g: dict, actor: str, role: str, msg: str = "Bu işlem için yetkin yok.") -> None:
        if self.rank(g, actor) < ROLE_RANK[role]:
            raise ValueError(msg)

    # ------------------------------------------------------------------ oluşturma / ayarlar
    def create_group(self, owner, name, description="", approval=False):
        owner = str(owner).strip().lower()
        name = str(name).strip()[:NAME_MAX]
        if not name:
            raise ValueError("Grup adı boş olamaz.")
        if any(g.get("name", "").casefold() == name.casefold() for g in self.all_groups()):
            raise ValueError("Bu grup zaten var.")
        g = {"id": uuid.uuid4().hex[:12], "name": name, "description": str(description)[:DESC_MAX],
             "owner": owner, "members": [owner], "approval": bool(approval), "created": time.time()}
        self._normalize_group(g)
        self.data["groups"].append(g)
        self.save()
        return g

    def update_group(self, gid, actor, name=None, description=None, approval=None) -> dict:
        g = self._need(gid)
        self._require(g, actor, "admin", "Grup ayarlarını yalnızca yönetici değiştirebilir.")
        if name is not None:
            name = str(name).strip()[:NAME_MAX]
            if not name:
                raise ValueError("Grup adı boş olamaz.")
            if any(o is not g and o.get("name", "").casefold() == name.casefold() for o in self.all_groups()):
                raise ValueError("Bu isimde başka bir grup var.")
            g["name"] = name
        if description is not None:
            g["description"] = str(description).strip()[:DESC_MAX]
        if approval is not None:
            g["approval"] = bool(approval)
            if not g["approval"] and g["requests"]:  # onay kapandı: bekleyenler otomatik girer
                for u in list(g["requests"]):
                    self._add_member(g, u)
                    self._emit(u, "group_accept", who=actor, ref=g["id"], text=g["name"])
                g["requests"] = []
        self.save()
        return g

    def set_default_perm(self, gid, actor, perm: str, value: bool) -> None:
        g = self._need(gid)
        self._require(g, actor, "admin", "Varsayılan yetkileri yalnızca yönetici değiştirebilir.")
        if perm not in PERM_KEYS:
            raise ValueError("Geçersiz yetki.")
        g["defaults"][perm] = bool(value)
        self.save()

    def delete_group(self, gid, actor) -> None:
        g = self._need(gid)
        self._require(g, actor, "owner", "Grubu yalnızca kurucusu silebilir.")
        self.data["groups"] = [x for x in self.all_groups() if x is not g]
        shutil.rmtree(group_assets_dir() / g["id"], ignore_errors=True)
        self.save()

    # ------------------------------------------------------------------ resimler
    def avatar_path(self, g: dict) -> Optional[str]:
        f = g.get("avatar")
        if not f:
            return None
        p = group_assets_dir() / g["id"] / f
        return str(p) if p.exists() else None

    def set_group_avatar(self, gid, actor, src: str) -> None:
        g = self._need(gid)
        self._require(g, actor, "admin", "Grup resmini yalnızca yönetici değiştirebilir.")
        name = f"avatar_{int(time.time() * 1000)}.jpg"
        _save_image(src, group_assets_dir() / g["id"] / name, (256, 256))
        # kare kırp
        from PIL import Image, ImageOps
        p = group_assets_dir() / g["id"] / name
        with Image.open(p) as im:
            ImageOps.fit(im.convert("RGB"), (256, 256), Image.Resampling.LANCZOS).save(p, "JPEG", quality=90)
        old = self.avatar_path(g)
        g["avatar"] = name
        if old and os.path.basename(old) != name:
            try:
                os.remove(old)
            except OSError:
                pass
        self.save()

    def clear_group_avatar(self, gid, actor) -> None:
        g = self._need(gid)
        self._require(g, actor, "admin", "Grup resmini yalnızca yönetici değiştirebilir.")
        old = self.avatar_path(g)
        g["avatar"] = ""
        if old:
            try:
                os.remove(old)
            except OSError:
                pass
        self.save()

    def _attach(self, g: dict, user: str, image_src: Optional[str]) -> str:
        if not image_src:
            return ""
        if not self.can(g, user, "image"):
            raise ValueError("Bu grupta resim ekleme yetkin yok.")
        name = f"img_{int(time.time() * 1000)}_{uuid.uuid4().hex[:4]}.jpg"
        _save_image(image_src, group_assets_dir() / g["id"] / name)
        return name

    def image_path(self, g: dict, name: str) -> Optional[str]:
        if not name:
            return None
        p = group_assets_dir() / g["id"] / name
        return str(p) if p.exists() else None

    # ------------------------------------------------------------------ katılım
    def _add_member(self, g: dict, user: str) -> None:
        if user not in g["members"]:
            g["members"].append(user)
        if user in g["requests"]:
            g["requests"].remove(user)

    def join_group(self, group_id, user) -> Optional[str]:
        """'joined' (hemen girdi) | 'requested' (onay bekliyor) | 'member' (zaten üye) | None (grup yok)."""
        g = self.group(group_id)
        if g is None:
            return None
        if user in g["banned"]:
            raise ValueError("Bu gruptan yasaklandın.")
        if user in g["members"]:
            return "member"
        if g["approval"]:
            if user not in g["requests"]:
                g["requests"].append(user)
                self.save()
                for st in self.staff_of(g):
                    self._emit(st, "group_request", who=user, ref=g["id"], text=g["name"])
            return "requested"
        self._add_member(g, user)
        self.save()
        return "joined"

    def cancel_request(self, gid, user) -> None:
        g = self._need(gid)
        if user in g["requests"]:
            g["requests"].remove(user)
            self.save()

    def approve_request(self, gid, actor, user) -> None:
        g = self._need(gid)
        self._require(g, actor, "mod", "İstekleri yalnızca yönetici/moderatör onaylayabilir.")
        if user not in g["requests"]:
            raise ValueError("Bu istek artık yok (başkası işlemiş olabilir).")
        self._add_member(g, user)
        self.save()
        self._emit(user, "group_accept", who=actor, ref=g["id"], text=g["name"])

    def reject_request(self, gid, actor, user) -> None:
        g = self._need(gid)
        self._require(g, actor, "mod", "İstekleri yalnızca yönetici/moderatör reddedebilir.")
        if user not in g["requests"]:
            raise ValueError("Bu istek artık yok (başkası işlemiş olabilir).")
        g["requests"].remove(user)
        self.save()
        self._emit(user, "group_info", who=actor, ref=g["id"], text=f"{g['name']} grubuna katılım isteğin reddedildi.")

    def leave_group(self, gid, user) -> None:
        g = self._need(gid)
        if user not in g["members"]:
            return
        if g["owner"] == user:
            others = [m for m in g["members"] if m != user]
            if others:
                raise ValueError("Kurucu olarak ayrılamazsın. Önce sahipliği başka bir üyeye devret ya da grubu sil.")
            self.delete_group(gid, user)
            return
        self._remove_member(g, user)
        self.save()

    def _remove_member(self, g: dict, user: str) -> None:
        for lst in ("members", "admins", "mods", "requests"):
            if user in g[lst]:
                g[lst].remove(user)
        g["perms"].pop(user, None)

    def _outranks(self, g: dict, actor: str, target: str) -> bool:
        return self.rank(g, actor) > self.rank(g, target)

    def kick(self, gid, actor, target, ban: bool = False) -> None:
        g = self._need(gid)
        self._require(g, actor, "mod", "Üye çıkarma yetkin yok.")
        if target not in g["members"]:
            raise ValueError("Bu kişi artık grupta değil.")
        if ban:
            self._require(g, actor, "admin", "Yasaklama yetkisi yalnızca yöneticidedir.")
        if not self._outranks(g, actor, target):
            raise ValueError("Kendinle aynı veya daha yüksek roldeki birini çıkaramazsın.")
        self._remove_member(g, target)
        if ban and target not in g["banned"]:
            g["banned"].append(target)
        self.save()
        self._emit(target, "group_info", who=actor, ref=g["id"],
                   text=f"{g['name']} grubundan {'yasaklandın' if ban else 'çıkarıldın'}.")

    def unban(self, gid, actor, target) -> None:
        g = self._need(gid)
        self._require(g, actor, "admin", "Yasağı yalnızca yönetici kaldırabilir.")
        if target in g["banned"]:
            g["banned"].remove(target)
            self.save()

    # ------------------------------------------------------------------ roller / yetkiler
    def set_role(self, gid, actor, target, role: str) -> None:
        """role: 'admin' | 'mod' | 'member'. Kurucu hepsini; yönetici yalnızca üye<->moderatör yapar."""
        g = self._need(gid)
        if role not in ("admin", "mod", "member"):
            raise ValueError("Geçersiz rol.")
        if target not in g["members"]:
            raise ValueError("Bu kişi grubun üyesi değil.")
        if target == g["owner"]:
            raise ValueError("Kurucunun rolü değiştirilemez.")
        arank = self.rank(g, actor)
        if arank < ROLE_RANK["admin"]:
            raise ValueError("Rol vermek için yönetici olmalısın.")
        if role == "admin" and arank < ROLE_RANK["owner"]:
            raise ValueError("Yönetici atamasını yalnızca kurucu yapabilir.")
        if not self._outranks(g, actor, target):
            raise ValueError("Kendinle aynı veya daha yüksek roldeki birinin rolünü değiştiremezsin.")
        for lst in ("admins", "mods"):
            if target in g[lst]:
                g[lst].remove(target)
        if role == "admin":
            g["admins"].append(target)
        elif role == "mod":
            g["mods"].append(target)
        self.save()
        self._emit(target, "group_info", who=actor, ref=g["id"],
                   text=f"{g['name']} grubunda rolün: {ROLE_LABEL[role]}.")

    def transfer_owner(self, gid, actor, target) -> None:
        g = self._need(gid)
        self._require(g, actor, "owner", "Sahipliği yalnızca kurucu devredebilir.")
        if target not in g["members"] or target == actor:
            raise ValueError("Geçerli bir üye seç.")
        for lst in ("admins", "mods"):
            if target in g[lst]:
                g[lst].remove(target)
        g["owner"] = target
        if actor not in g["admins"]:
            g["admins"].append(actor)
        self.save()
        self._emit(target, "group_info", who=actor, ref=g["id"], text=f"{g['name']} grubunun yeni kurucusu sensin.")

    def set_member_perm(self, gid, actor, target, perm: str, value: bool) -> None:
        """Yönetici: tüm yetkiler. Moderatör: yalnızca sohbet (susturma) yetkisi."""
        g = self._need(gid)
        if perm not in PERM_KEYS:
            raise ValueError("Geçersiz yetki.")
        if target not in g["members"]:
            raise ValueError("Bu kişi grubun üyesi değil.")
        if perm == "chat":
            self._require(g, actor, "mod", "Susturma yetkin yok.")
        else:
            self._require(g, actor, "admin", "Üyelere yetki vermek için yönetici olmalısın.")
        if self.is_staff(g, target):
            raise ValueError("Yönetici ve moderatörler zaten tüm yetkilere sahip.")
        if not self._outranks(g, actor, target):
            raise ValueError("Bu üyenin yetkilerini değiştiremezsin.")
        g["perms"].setdefault(target, {})[perm] = bool(value)
        self.save()

    def reset_member_perms(self, gid, actor, target) -> None:
        g = self._need(gid)
        self._require(g, actor, "admin", "Yetkileri sıfırlamak için yönetici olmalısın.")
        g["perms"].pop(target, None)
        self.save()

    # ------------------------------------------------------------------ canlı sohbet
    def chat_messages(self, gid, since: int = 0) -> list[dict]:
        g = self.group(gid)
        return [m for m in g["chat"] if int(m.get("id", 0)) > since] if g else []

    def chat_send(self, gid, user, text: str, image_src: Optional[str] = None) -> dict:
        g = self._need(gid)
        if user not in g["members"]:
            raise ValueError("Önce gruba katılmalısın.")
        if not self.can(g, user, "chat"):
            raise ValueError("Bu grupta sohbette yazma yetkin yok.")
        text = str(text or "").strip()[:TEXT_MAX]
        img = self._attach(g, user, image_src)
        if not text and not img:
            raise ValueError("Mesaj boş olamaz.")
        m = {"id": g["next_chat_id"], "user": user, "text": text, "image": img, "ts": time.time()}
        g["next_chat_id"] += 1
        g["chat"].append(m)
        g["chat"] = g["chat"][-CHAT_KEEP:]
        self.save()
        return m

    def chat_delete(self, gid, actor, mid: int) -> None:
        g = self._need(gid)
        for m in g["chat"]:
            if int(m.get("id", 0)) == int(mid):
                if m.get("user") != actor and not self.is_staff(g, actor):
                    raise ValueError("Bu mesajı silme yetkin yok.")
                g["chat"].remove(m)
                self.save()
                return
        raise ValueError("Mesaj bulunamadı.")

    # ------------------------------------------------------------------ konular
    def topics(self, gid) -> list[dict]:
        g = self.group(gid)
        if not g:
            return []
        return sorted(g["topics"], key=lambda t: (not t.get("pinned"), -float(t.get("updated", t.get("ts", 0)))))

    def topic(self, gid, tid) -> Optional[dict]:
        g = self.group(gid)
        return next((t for t in g["topics"] if t.get("id") == tid), None) if g else None

    def topic_create(self, gid, user, title: str, text: str, image_src: Optional[str] = None) -> dict:
        g = self._need(gid)
        if user not in g["members"]:
            raise ValueError("Önce gruba katılmalısın.")
        if not self.can(g, user, "topic"):
            raise ValueError("Bu grupta konu açma yetkin yok.")
        title = str(title or "").strip()[:TOPIC_TITLE_MAX]
        text = str(text or "").strip()[:TEXT_MAX * 3]
        if not title:
            raise ValueError("Konu başlığı boş olamaz.")
        img = self._attach(g, user, image_src)
        now = time.time()
        t = {"id": uuid.uuid4().hex[:10], "title": title, "author": user, "text": text, "image": img,
             "ts": now, "updated": now, "pinned": False, "locked": False, "posts": []}
        g["topics"].append(t)
        if len(g["topics"]) > TOPIC_KEEP:
            g["topics"].sort(key=lambda x: float(x.get("updated", 0)))
            g["topics"] = [x for x in g["topics"] if x.get("pinned")] + \
                          [x for x in g["topics"] if not x.get("pinned")][-TOPIC_KEEP:]
        self.save()
        return t

    def topic_reply(self, gid, user, tid, text: str, image_src: Optional[str] = None) -> dict:
        g = self._need(gid)
        t = self.topic(gid, tid)
        if t is None:
            raise ValueError("Konu bulunamadı (silinmiş olabilir).")
        if user not in g["members"]:
            raise ValueError("Önce gruba katılmalısın.")
        if t.get("locked") and not self.is_staff(g, user):
            raise ValueError("Bu konu kilitli.")
        if not self.can(g, user, "reply"):
            raise ValueError("Bu grupta cevap yazma yetkin yok.")
        text = str(text or "").strip()[:TEXT_MAX]
        img = self._attach(g, user, image_src)
        if not text and not img:
            raise ValueError("Cevap boş olamaz.")
        now = time.time()
        p = {"id": uuid.uuid4().hex[:10], "author": user, "text": text, "image": img, "ts": now}
        t["posts"].append(p)
        t["posts"] = t["posts"][-POST_KEEP:]
        t["updated"] = now
        self.save()
        if t["author"] != user:
            self._emit(t["author"], "group_info", who=user, ref=g["id"],
                       text=f"{g['name']}: \"{t['title']}\" konuna cevap yazdı.")
        return p

    def topic_delete(self, gid, actor, tid) -> None:
        g = self._need(gid)
        t = self.topic(gid, tid)
        if t is None:
            raise ValueError("Konu bulunamadı.")
        if t["author"] != actor and not self.is_staff(g, actor):
            raise ValueError("Bu konuyu silme yetkin yok.")
        g["topics"].remove(t)
        self.save()

    def post_delete(self, gid, actor, tid, pid) -> None:
        g = self._need(gid)
        t = self.topic(gid, tid)
        if t is None:
            raise ValueError("Konu bulunamadı.")
        for p in t["posts"]:
            if p.get("id") == pid:
                if p["author"] != actor and not self.is_staff(g, actor):
                    raise ValueError("Bu cevabı silme yetkin yok.")
                t["posts"].remove(p)
                self.save()
                return
        raise ValueError("Cevap bulunamadı.")

    def topic_flag(self, gid, actor, tid, pinned: Optional[bool] = None, locked: Optional[bool] = None) -> None:
        g = self._need(gid)
        self._require(g, actor, "mod", "Konuyu sabitleme/kilitleme yetkin yok.")
        t = self.topic(gid, tid)
        if t is None:
            raise ValueError("Konu bulunamadı.")
        if pinned is not None:
            t["pinned"] = bool(pinned)
        if locked is not None:
            t["locked"] = bool(locked)
        self.save()
