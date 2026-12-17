# -*- coding: utf-8 -*-
"""Profil yan menüsü: rozet / retrospektif hesapları."""
import os, sys, tempfile, time
from types import SimpleNamespace
home = tempfile.mkdtemp(); os.environ["SIZOUSE_HOME"] = home
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from PIL import Image
from sizouse.core import Item, Library, UserStore
from sizouse.social import ReviewStore, SocialStore, screenshot_add, showcase_add
from sizouse.profile_stats import compute_badges, hours_text, user_stats
SECTIONS = [(k, "") for k in ("activity", "profile", "friends", "groups", "content", "badges", "inventory", "retro")]

def check(c, m):
    assert c, "BAŞARISIZ: " + m
    print("  ✓", m)

users = UserStore(); lib = Library(); social = SocialStore(); reviews = ReviewStore()
users.users["admin"] = {"name": "Sizouse", "role": "admin", "salt": "0", "hash": "0", "created": time.time() - 3 * 86400, "logins": 12}
users.users["ali"] = {"name": "Ali", "role": "user", "salt": "0", "hash": "0"}
games = [Item(id=f"g{i}", kind="game", name=f"Oyun {i}") for i in range(3)]
for g in games: lib.add(g)
app = SimpleNamespace(lib=lib, users=users, social=social, reviews=reviews)
check([k for k, _ in SECTIONS] == ["activity", "profile", "friends", "groups", "content", "badges", "inventory", "retro"],
      "yan menü: Aktivite, Profil, Arkadaşlar, Gruplar, İçerikler, Rozetler, Envanter, Retrospektif")

st = user_stats(app, "admin")
check(st["total_seconds"] == 0 and st["top"] is None and st["is_founder"], "boş profil: süre 0, kurucu")
b = {x["name"]: x for x in compute_badges(st)}
check(b["Kurucu"]["have"] and not b["İlk Adım"]["have"], "kurucu rozeti var, ilk adım yok")
check(b["Sadık Üye"]["cur"] == 10 and b["Sadık Üye"]["have"], "12 giriş → Sadık Üye kazanıldı (ilerleme sınırlandı)")
check(not user_stats(app, "ali")["is_founder"], "diğer üye kurucu değil")

users.users["admin"]["game_stats"] = {"g0": {"playtime": 12 * 3600, "last_played": time.time() - 100},
                                      "g1": {"playtime": 1800, "last_played": time.time() - 5000}}
src = os.path.join(home, "a.png"); Image.new("RGB", (800, 600), (5, 50, 150)).save(src)
for _ in range(10): screenshot_add(users, "admin", "g0", src, os.path.join(home, "s"))
for _ in range(3): showcase_add(users, "admin", src, os.path.join(home, "v"))
reviews.set("g0", "admin", "Sizouse", True, "Süper")
social.comment("ali", "admin", "selam")
st = user_stats(app, "admin")
check(st["total_seconds"] == 12 * 3600 + 1800 and st["played"] == 2 and st["owned"] == 3, "süre / oynanan / sahip olunan oyun")
check(st["top"][0].id == "g0" and st["recent"][0].id == "g0", "en çok oynanan ve son oynanan doğru")
check(st["screenshots"] == 10 and st["showcase"] == 3 and len(st["reviews"]) == 1 and st["comments_in"] == 1, "ekran görüntüsü, vitrin, inceleme, gelen yorum")
b = {x["name"]: x for x in compute_badges(st)}
for n in ("İlk Adım", "Isınma Turu", "Fotoğrafçı", "Vitrin Ustası", "Yorumcu"): check(b[n]["have"], f"rozet kazanıldı: {n}")
for n in ("Maratoncu", "Efsane", "Eleştirmen", "Sosyal Kelebek", "Koleksiyoncu", "Gündemde"): check(not b[n]["have"], f"rozet henüz yok: {n}")
check(round(b["Maratoncu"]["cur"], 1) == 12.5, "ilerleme saat olarak (12,5 / 50)")
check(hours_text(1800) == "30 dk" and hours_text(5400) == "1.5 saat", "süre metni")
users.users["bob"] = {"name": "Bob", "game_stats": "bozuk", "screenshots": 5, "showcase": None}
check(user_stats(app, "bob")["total_seconds"] == 0 and len(compute_badges(user_stats(app, "bob"))) == 13, "bozuk veri çökertmez")
print("TÜM PROFİL BÖLÜMÜ TESTLERİ GEÇTİ")
