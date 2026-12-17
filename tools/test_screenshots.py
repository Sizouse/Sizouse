# -*- coding: utf-8 -*-
"""Oyun ekran görüntüleri testleri (veri katmanı)."""
import os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["SIZOUSE_HOME"] = home
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from PIL import Image
from sizouse.core import UserStore
from sizouse.social import screenshot_add, screenshot_count, screenshot_items, screenshot_remove, SCREENSHOT_MAX

def check(c, m):
    assert c, "BAŞARISIZ: " + m
    print("  ✓", m)

users = UserStore()
users.users["ali"] = {"name": "Ali", "role": "user", "salt": "00", "hash": "00"}
src = os.path.join(home, "big.png"); Image.new("RGBA", (4000, 3000), (10, 120, 200, 255)).save(src)
dest = os.path.join(home, "screenshots", "ali", "lol")
check(screenshot_count(users.users["ali"], "lol") == 0, "başlangıçta 0 resim")
e = screenshot_add(users, "ali", "lol", src, dest)
check(os.path.isfile(e["file"]), "resim kaydedildi")
with Image.open(e["file"]) as im:
    check(im.size[0] <= 1920 and im.mode == "RGB", "büyük resim küçültüldü (RGBA → JPEG)")
screenshot_add(users, "ali", "lol", src, dest)
screenshot_add(users, "ali", "among", src, os.path.join(home, "screenshots", "ali", "among"))
check(screenshot_count(users.users["ali"], "lol") == 2 and screenshot_count(users.users["ali"], "among") == 1, "oyun başına ayrı sayılır")
check(screenshot_count(UserStore().users["ali"], "lol") == 2, "diske kaydedildi")
check(len({i["file"] for i in screenshot_items(users.users["ali"], "lol")}) == 2, "aynı anda eklenenler üst üste yazılmaz")
check(screenshot_remove(users, "ali", "lol", e["file"]) and not os.path.exists(e["file"]), "silinince dosya da gider")
check(screenshot_count(users.users["ali"], "lol") == 1 and screenshot_count(users.users["ali"], "among") == 1, "yalnızca seçilen silindi")
check(not screenshot_remove(users, "ali", "lol", "yok.jpg"), "olmayanı silme güvenli")
bad = os.path.join(home, "x.png"); open(bad, "w").write("png değil")
try: screenshot_add(users, "ali", "lol", bad, dest); check(False, "bozuk resim")
except Exception: check(True, "bozuk resim reddedildi")
check(screenshot_count(users.users["ali"], "lol") == 1, "bozuk resim listeye girmedi")
for _ in range(SCREENSHOT_MAX - 1): screenshot_add(users, "ali", "lol", src, dest)
try: screenshot_add(users, "ali", "lol", src, dest); check(False, "limit")
except ValueError: check(True, f"oyun başına en fazla {SCREENSHOT_MAX} resim")
users.users["bob"] = {"name": "Bob", "screenshots": "bozuk"}
check(screenshot_items(users.users["bob"], "lol") == [], "bozuk veri çökertmez")
users.users["eve"] = {"name": "Eve", "screenshots": {"lol": "bozuk"}}
check(screenshot_items(users.users["eve"], "lol") == [] and screenshot_count({}, "lol") == 0, "bozuk oyun listesi çökertmez")
print("TÜM EKRAN GÖRÜNTÜSÜ TESTLERİ GEÇTİ")
