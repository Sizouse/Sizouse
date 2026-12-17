# -*- coding: utf-8 -*-
"""Yerel Sizouse sosyal verileri: arkadaşlar, özel mesajlar, yorumlar ve destek."""
from __future__ import annotations
import time
import uuid
from .core import JsonFile
from .groups import GroupsMixin

class SocialStore(GroupsMixin):
    def __init__(self):
        self.file = JsonFile("social.json", {"friends": {}, "messages": {}, "comments": {}, "tickets": [], "groups": [], "friend_requests": {}})
        self.data = self.file.load()
        if not isinstance(self.data, dict): self.data = {}
        for k, default in (("friends", {}), ("messages", {}), ("comments", {}), ("tickets", []), ("groups", []), ("friend_requests", {}), ("blocked", {})):
            if not isinstance(self.data.get(k), type(default)): self.data[k] = default
        self.migrate_groups()
        # Bildirim kancası: on_event(user, kind, who, ref, text) — uygulama bildirim çanını buradan besler.
        self.on_event = None

    def _emit(self, user, kind, who="", ref="", text=""):
        cb = getattr(self, "on_event", None)
        if cb:
            try: cb(user, kind, who, ref, text)
            except Exception: pass  # bildirim hatası asıl işlemi bozmasın

    def save(self): self.file.save(self.data)
    def friends(self, user): return list(self.data["friends"].get(user, []))
    def request_friend(self, sender, recipient):
        if sender == recipient:
            raise ValueError("Kendine arkadaşlık isteği gönderemezsin.")
        if self.is_blocked(sender, recipient):
            raise ValueError("Bu kullanıcı engellenmiş. Önce engeli kaldırmalısın.")
        if recipient in self.friends(sender):
            raise ValueError("Bu kullanıcı zaten arkadaşın.")
        requests = self.data["friend_requests"]
        # Avoid duplicate outgoing or incoming requests.
        if recipient in requests.get(sender, []):
            raise ValueError("Bu kullanıcıya zaten istek gönderdin.")
        if sender in requests.get(recipient, []):
            raise ValueError("Bu kullanıcıdan bekleyen bir isteğin var.")
        requests.setdefault(recipient, []).append(sender)
        self.save()
        self._emit(recipient, "friend_request", who=sender)

    def pending_requests(self, user):
        return list(self.data["friend_requests"].get(user, []))

    def accept_friend(self, user, requester):
        pending = self.data["friend_requests"].setdefault(user, [])
        if requester not in pending:
            raise ValueError("Bekleyen arkadaşlık isteği bulunamadı.")
        pending.remove(requester)
        for owner, other in ((user, requester), (requester, user)):
            arr = self.data["friends"].setdefault(owner, [])
            if other not in arr:
                arr.append(other)
        self.save()
        self._emit(requester, "friend_accept", who=user)

    def ignore_friend(self, user, requester):
        pending = self.data["friend_requests"].setdefault(user, [])
        if requester in pending:
            pending.remove(requester)
            self.save()

    # Backward compatibility for older code paths.
    def add_friend(self, user, friend):
        self.request_friend(user, friend)
    def remove_friend(self, user, friend):
        for owner, other in ((user, friend), (friend, user)):
            arr = self.data["friends"].setdefault(owner, [])
            if other in arr:
                arr.remove(other)
        self.save()

    def blocked(self, user):
        return list(self.data.setdefault("blocked", {}).get(user, []))

    def is_blocked(self, user, other):
        blocked = self.data.setdefault("blocked", {})
        return other in blocked.get(user, []) or user in blocked.get(other, [])

    def block_user(self, user, other):
        if user == other:
            raise ValueError("Kendini engelleyemezsin.")
        self.remove_friend(user, other)
        # Remove pending requests in either direction.
        req = self.data["friend_requests"]
        req.setdefault(user, [])[:] = [x for x in req.get(user, []) if x != other]
        req.setdefault(other, [])[:] = [x for x in req.get(other, []) if x != user]
        arr = self.data.setdefault("blocked", {}).setdefault(user, [])
        if other not in arr:
            arr.append(other)
        self.save()

    def unblock_user(self, user, other):
        arr = self.data.setdefault("blocked", {}).setdefault(user, [])
        if other in arr:
            arr.remove(other)
            self.save()

    def messages(self, a, b):
        key = "|".join(sorted((a,b)))
        return self.data["messages"].get(key, [])
    def clear_messages(self, a, b):
        key = "|".join(sorted((a, b)))
        self.data["messages"][key] = []
        self.save()

    def send(self, a, b, text):
        if self.is_blocked(a, b):
            raise ValueError("Engellenen kullanıcıya mesaj gönderilemez.")
        key = "|".join(sorted((a,b)))
        arr = self.data["messages"].setdefault(key, [])
        arr.append({"from":a,"to":b,"text":text[:500],"ts":time.time()})
        self.data["messages"][key] = arr[-300:]
        self.save()
        self._emit(b, "message", who=a, text=text)
    def comments(self, profile):
        arr = self.data["comments"].get(profile, [])
        changed = False
        for c in arr:  # eski kayıtlara kimlik ver
            if isinstance(c, dict) and "id" not in c:
                c["id"] = uuid.uuid4().hex[:10]
                changed = True
        if changed:
            self.save()
        return arr

    def comment(self, author, profile, text):
        text = str(text).strip()
        if not text:
            raise ValueError("Yorum boş olamaz.")
        arr = self.data["comments"].setdefault(profile, [])
        arr.append({"id": uuid.uuid4().hex[:10], "author": author, "text": text[:500], "ts": time.time()})
        self.data["comments"][profile] = arr[-200:]
        self.save()
        if profile != author:
            self._emit(profile, "comment", who=author, text=text)

    def _find_comment(self, profile, cid):
        for c in self.comments(profile):
            if c.get("id") == cid:
                return c
        return None

    def can_delete_comment(self, actor, role, profile, c) -> bool:
        """Yorumu yazan, profilin sahibi ve yönetici silebilir."""
        return bool(actor and role != "guest" and (c.get("author") == actor or profile == actor or role == "admin"))

    def can_edit_comment(self, actor, role, c) -> bool:
        """Yorumu yalnızca yazan düzenleyebilir."""
        return bool(actor and role != "guest" and c.get("author") == actor)

    def delete_comment(self, actor, role, profile, cid) -> None:
        c = self._find_comment(profile, cid)
        if c is None:
            raise ValueError("Yorum bulunamadı (başka biri silmiş olabilir).")
        if not self.can_delete_comment(actor, role, profile, c):
            raise ValueError("Bu yorumu silme yetkin yok.")
        self.data["comments"][profile] = [x for x in self.data["comments"][profile] if x.get("id") != cid]
        self.save()

    def edit_comment(self, actor, role, profile, cid, text) -> None:
        c = self._find_comment(profile, cid)
        if c is None:
            raise ValueError("Yorum bulunamadı (başka biri silmiş olabilir).")
        if not self.can_edit_comment(actor, role, c):
            raise ValueError("Yalnızca kendi yorumunu düzenleyebilirsin.")
        text = str(text).strip()
        if not text:
            raise ValueError("Yorum boş olamaz.")
        c["text"] = text[:500]
        c["edited"] = time.time()
        self.save()

    def ticket(self, user, kind, text, subject="", priority="Normal"):
        item = {"id": int(time.time() * 1000), "user": user, "kind": kind,
                "subject": str(subject)[:120], "text": text[:2000],
                "priority": priority if priority in ("Düşük", "Normal", "Yüksek", "Acil") else "Normal",
                "ts": time.time(), "status": "Yeni", "reply": ""}
        self.data["tickets"].append(item)
        self.save()
        return item

    def update_ticket(self, ticket_id, status=None, reply=None):
        allowed = ("Yeni", "İnceleniyor", "Yanıtlandı", "Çözüldü", "Kapatıldı")
        for item in self.data["tickets"]:
            if str(item.get("id")) == str(ticket_id):
                if status in allowed:
                    item["status"] = status
                new_reply = False
                if reply is not None:
                    new_reply = bool(str(reply).strip()) and str(reply)[:2000] != item.get("reply", "")
                    item["reply"] = str(reply)[:2000]
                    if item["reply"] and item["status"] == "Yeni":
                        item["status"] = "Yanıtlandı"
                self.save()
                if new_reply:
                    self._emit(item.get("user", ""), "support", ref=str(item.get("id", "")), text=item["reply"])
                return item
        return None


# --------------------------------------------------------------------------- oyun incelemeleri (Steam tarzı, herkese açık)
REVIEW_MAX_CHARS = 1000


def review_label(pos: int, neg: int) -> tuple[str, str, int]:
    """(etiket, renk, işaret) — Steam'in özet etiketleri. işaret: 1 olumlu, 0 karışık/yok, -1 olumsuz."""
    total = pos + neg
    if total <= 0:
        return "İnceleme yok", "#8f98a0", 0
    pct = pos * 100 / total
    if pct >= 95 and total >= 10:
        return "Aşırı Olumlu", "#66c0f4", 1
    if pct >= 80:
        return ("Çok Olumlu" if total >= 5 else "Olumlu"), "#66c0f4", 1
    if pct >= 70:
        return "Çoğunlukla Olumlu", "#66c0f4", 1
    if pct >= 40:
        return "Karışık", "#b9a074", 0
    if pct >= 20:
        return "Çoğunlukla Olumsuz", "#a34c25", -1
    return ("Çok Olumsuz" if total >= 5 else "Olumsuz"), "#a34c25", -1


class ReviewStore:
    """Oyun incelemeleri: her kullanıcı oyun başına tek inceleme yazar; hepsi herkese açıktır."""

    def __init__(self):
        self.file = JsonFile("reviews.json", {"reviews": {}})
        data = self.file.load()
        reviews = data.get("reviews") if isinstance(data, dict) else None
        self.data = reviews if isinstance(reviews, dict) else {}
        for gid in list(self.data):
            if not isinstance(self.data[gid], dict):
                del self.data[gid]

    def save(self) -> None:
        self.file.save({"reviews": self.data})

    def get(self, game_id: str, user: str):
        r = self.data.get(game_id, {}).get(user)
        return r if isinstance(r, dict) else None

    def set(self, game_id: str, user: str, name: str, rec: bool, text: str, seconds: int = 0) -> dict:
        text = (text or "").strip()[:REVIEW_MAX_CHARS]
        old = self.get(game_id, user)
        now = time.time()
        rev = {"rec": bool(rec), "text": text, "name": name, "seconds": int(seconds or 0),
               "ts": old["ts"] if old and old.get("ts") else now,
               "edited": now if old else 0,
               "votes": dict(old.get("votes", {})) if old and isinstance(old.get("votes"), dict) else {},
               "funny": list(old.get("funny", [])) if old and isinstance(old.get("funny"), list) else []}
        self.data.setdefault(game_id, {})[user] = rev
        self.save()
        return rev

    def delete(self, game_id: str, user: str) -> bool:
        if self.data.get(game_id, {}).pop(user, None) is None:
            return False
        if not self.data[game_id]:
            del self.data[game_id]
        self.save()
        return True

    def for_game(self, game_id: str) -> list[tuple[str, dict]]:
        items = [(k, r) for k, r in self.data.get(game_id, {}).items() if isinstance(r, dict)]
        items.sort(key=lambda kr: float(kr[1].get("ts", 0) or 0), reverse=True)
        return items

    def counts(self, game_id: str) -> tuple[int, int]:
        pos = neg = 0
        for _, r in self.for_game(game_id):
            if r.get("rec"):
                pos += 1
            else:
                neg += 1
        return pos, neg

    VOTE_KINDS = ("up", "down", "funny")

    def vote(self, game_id: str, author: str, voter: str, kind: str) -> str:
        """Bir incelemeye oy ver / oyu geri al. 'up' ve 'down' birbirini dışlar, 'funny' ayrıdır.
        Döner: 'added' | 'removed'. Kendi incelemene oy verilemez."""
        if kind not in self.VOTE_KINDS:
            raise ValueError("Geçersiz oy türü.")
        if voter == author:
            raise ValueError("Kendi incelemene oy veremezsin.")
        rv = self.get(game_id, author)
        if rv is None:
            raise ValueError("İnceleme bulunamadı.")
        votes = rv.setdefault("votes", {})
        funny = rv.setdefault("funny", [])
        if kind == "funny":
            if voter in funny:
                funny.remove(voter); res = "removed"
            else:
                funny.append(voter); res = "added"
        elif votes.get(voter) == kind:
            del votes[voter]; res = "removed"
        else:
            votes[voter] = kind; res = "added"
        self.save()
        return res

    @staticmethod
    def vote_counts(rv: dict) -> tuple[int, int, int]:
        votes = rv.get("votes") if isinstance(rv.get("votes"), dict) else {}
        funny = rv.get("funny") if isinstance(rv.get("funny"), list) else []
        return (sum(1 for v in votes.values() if v == "up"), sum(1 for v in votes.values() if v == "down"), len(funny))


# --------------------------------------------------------------------------- profil vitrini (resim galerisi)
SHOWCASE_MAX = 12
SHOWCASE_CAPTION_MAX = 120


def showcase_items(user: dict) -> list[dict]:
    items = user.get("showcase") if isinstance(user, dict) else None
    return [i for i in items if isinstance(i, dict) and i.get("file")] if isinstance(items, list) else []


def showcase_add(users, key: str, src: str, dest_dir, caption: str = "") -> dict:
    """Resmi küçültüp vitrin klasörüne kaydeder ve kullanıcının vitrin listesine ekler."""
    from pathlib import Path
    from PIL import Image
    user = users.users[key]
    items = showcase_items(user)
    if len(items) >= SHOWCASE_MAX:
        raise ValueError(f"Vitrine en fazla {SHOWCASE_MAX} resim eklenebilir.")
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = im.convert("RGB")
        im.thumbnail((1920, 1080), Image.Resampling.LANCZOS)
        name = f"{int(time.time() * 1000)}.jpg"
        im.save(dest / name, "JPEG", quality=88)
    entry = {"file": str(dest / name), "caption": caption.strip()[:SHOWCASE_CAPTION_MAX], "ts": time.time()}
    user["showcase"] = items + [entry]
    users.save()
    return entry


def showcase_remove(users, key: str, file: str) -> bool:
    user = users.users.get(key, {})
    items = showcase_items(user)
    keep = [i for i in items if i["file"] != file]
    if len(keep) == len(items):
        return False
    user["showcase"] = keep
    users.save()
    try:
        import os
        os.remove(file)
    except OSError:
        pass
    return True


def showcase_caption(users, key: str, file: str, caption: str) -> None:
    for i in showcase_items(users.users.get(key, {})):
        if i["file"] == file:
            i["caption"] = caption.strip()[:SHOWCASE_CAPTION_MAX]
    users.save()


# --------------------------------------------------------------------------- oyun ekran görüntüleri
SCREENSHOT_MAX = 60  # oyun başına


def screenshot_items(user: dict, game_id: str) -> list[dict]:
    """Kullanıcının bir oyuna yüklediği ekran görüntüleri (eskiden yeniye). Bozuk veri liste döndürmez, çökertmez."""
    shots = user.get("screenshots") if isinstance(user, dict) else None
    items = shots.get(game_id) if isinstance(shots, dict) else None
    return [i for i in items if isinstance(i, dict) and i.get("file")] if isinstance(items, list) else []


def screenshot_count(user: dict, game_id: str) -> int:
    return len(screenshot_items(user, game_id))


def screenshot_add(users, key: str, game_id: str, src: str, dest_dir) -> dict:
    """Resmi küçültüp oyunun ekran görüntüsü klasörüne kaydeder ve kullanıcının listesine ekler."""
    from pathlib import Path
    from PIL import Image
    user = users.users[key]
    items = screenshot_items(user, game_id)
    if len(items) >= SCREENSHOT_MAX:
        raise ValueError(f"Bir oyuna en fazla {SCREENSHOT_MAX} ekran görüntüsü eklenebilir.")
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = im.convert("RGB")
        im.thumbnail((1920, 1080), Image.Resampling.LANCZOS)
        name = f"{int(time.time() * 1000)}_{len(items)}.jpg"
        im.save(dest / name, "JPEG", quality=88)
    entry = {"file": str(dest / name), "ts": time.time()}
    shots = user.get("screenshots") if isinstance(user.get("screenshots"), dict) else {}
    shots[game_id] = items + [entry]
    user["screenshots"] = shots
    users.save()
    return entry


def screenshot_remove(users, key: str, game_id: str, file: str) -> bool:
    user = users.users.get(key, {})
    items = screenshot_items(user, game_id)
    keep = [i for i in items if i["file"] != file]
    if len(keep) == len(items):
        return False
    user["screenshots"][game_id] = keep
    users.save()
    try:
        import os
        os.remove(file)
    except OSError:
        pass
    return True
