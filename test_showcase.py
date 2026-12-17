# -*- coding: utf-8 -*-
"""Profil vitrini testleri."""
import os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["SIZOUSE_HOME"] = home
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from PIL import Image
from sizouse.core import UserStore
from sizouse.social import showcase_add, showcase_remove, showcase_caption, showcase_items, SHOWCASE_MAX

def check(c, m):
    assert c, "BAŞARISIZ: " + m
    print("  ✓", m)

users = UserStore()
users.users["ali"] = {"name": "Ali", "role": "user", "salt": "00", "hash": "00"}
src = os.path.join(home, "big.png"); Image.new("RGBA", (4000, 3000), (10, 120, 200, 255)).save(src)
dest = os.path.join(home, "showcase", "ali")
e = showcase_add(users, "ali", src, dest, "  Zafer anı  ")
check(os.path.isfile(e["file"]) and e["caption"] == "Zafer anı", "resim eklendi, açıklama kırpıldı")
with Image.open(e["file"]) as im:
    check(im.size[0] <= 1920 and im.mode == "RGB", "büyük resim küçültüldü (RGBA → JPEG)")
check(len(showcase_items(users.users["ali"])) == 1, "listede 1 resim")
check(len(showcase_items(UserStore().users["ali"])) == 1, "diske kaydedildi (herkes görür)")
showcase_caption(users, "ali", e["file"], "Yeni açıklama")
check(showcase_items(users.users["ali"])[0]["caption"] == "Yeni açıklama", "açıklama düzenlendi")
for _ in range(SHOWCASE_MAX - 1):
    showcase_add(users, "ali", src, dest)
try: showcase_add(users, "ali", src, dest); check(False, "limit")
except ValueError: check(True, f"en fazla {SHOWCASE_MAX} resim")
check(showcase_remove(users, "ali", e["file"]) and not os.path.exists(e["file"]), "silinince dosya da gider")
check(not showcase_remove(users, "ali", "yok.jpg"), "olmayanı silme güvenli")
bad = os.path.join(home, "x.png"); open(bad, "w").write("png değil")
try: showcase_add(users, "ali", bad, dest); check(False, "bozuk resim")
except Exception: check(True, "bozuk resim reddedildi")
users.users["bob"] = {"name": "Bob", "showcase": "bozuk"}
check(showcase_items(users.users["bob"]) == [], "bozuk veri çökertmez")
print("TÜM VİTRİN TESTLERİ GEÇTİ")
