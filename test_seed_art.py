# -*- coding: utf-8 -*-
"""Hazır oyun listesi + Steam görsel/AppID doğrulama testleri (ağ gerektirmez):  python tools/test_seed_art.py"""
import io, json, os, sys, tempfile
from pathlib import Path

os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="szseed_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from sizouse import core

ok = 0
def check(c, m):
    global ok
    assert c, "BAŞARISIZ: " + m
    ok += 1; print("  ✓", m)

# ---- liste bütünlüğü
names = [n.casefold() for n, _, _ in core.POPULAR_GAMES]
ids = [a for _, a, _ in core.POPULAR_GAMES if a]
check(len(names) == len(set(names)), "oyun adları tekrarsız")
check(len(ids) == len(set(ids)) and all(i.isdigit() for i in ids), "AppID'ler sayısal ve tekrarsız")
check(len(names) >= 70, f"{len(names)} popüler oyun hazır")
for must in ("Warframe", "EA SPORTS FC 26", "Don't Starve Together", "Counter-Strike 2"):
    check(must.casefold() in names, f"listede: {must}")

# ---- ilk kurulum: hepsi eklenir, ikinci çağrıda tekrar eklenmez
st, lib = core.Settings(), core.Library()
n = core.seed_popular_games(lib, st)
check(n == len(names) and len(lib.items) >= n, "ilk açılışta tüm oyunlar eklendi")
check(core.seed_popular_games(lib, st) == 0, "ikinci çağrıda yeniden eklenmedi")
lib.items = [i for i in lib.items if i.name != "Warframe"]  # kullanıcı sildi
st.set("seed_games", 1); core.seed_popular_games(lib, st)
check(not any(i.name == "Warframe" for i in lib.items), "silinen oyun geri gelmedi")

# ---- sürüm 1'den geçiş: eskiler silinmişse geri gelmez, yeniler eklenir
os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="szseed2_")
import importlib; importlib.reload(core)
st, lib = core.Settings(), core.Library()
for name, appid, cat in core.POPULAR_GAMES[:core.SEED_V1_COUNT]:
    if name not in ("Dota 2", "Rust"):  # kullanıcı bu ikisini silmiş
        lib.items.append(core.Item(id=name[:6], kind="game", name=name, steam_id=appid))
st.set("seed_games", 1)
added = core.seed_popular_games(lib, st)
have = {i.name for i in lib.items}
check("Dota 2" not in have and "Rust" not in have, "v1'de silinenler geri gelmedi")
check({"Warframe", "EA SPORTS FC 26", "Elden Ring"} <= have, "yeni oyunlar eklendi")
check(added == len(core.POPULAR_GAMES) - core.SEED_V1_COUNT, "yalnızca yeni oyunlar eklendi")

# ---- ad eşleştirme
for a, b, exp in (("Rainbow Six Siege", "Tom Clancy's Rainbow Six® Siege", True),
                  ("EA SPORTS FC 26", "EA SPORTS FC™ 26", True),
                  ("Call of Duty", "Call of Duty®", True),
                  ("PUBG: BATTLEGROUNDS", "PUBG: BATTLEGROUNDS", True),
                  ("Warframe", "Counter-Strike 2", False),
                  ("Peak", "Dota 2", False),
                  ("Peak", "Speakeasy Simulator", False),
                  ("Sekiro: Shadows Die Twice", "Sekiro™: Shadows Die Twice - GOTY Edition", True)):
    check(core.names_match(a, b) == exp, f"ad eşleşmesi: {a} ~ {b} = {exp}")

# ---- AppID doğrulama (Steam yanıtı sahte)
core.steam_app_name = lambda appid: {"1": "Warframe", "2": "Counter-Strike 2", "3": None}.get(appid)
core.steam_lookup = lambda name: "230410" if name == "Warframe" else None
check(core.verify_steam_id("Warframe", "1") == "1", "doğru AppID korunur")
check(core.verify_steam_id("Warframe", "2") == "230410", "yanlış AppID ada göre düzeltilir")
check(core.verify_steam_id("Peak", "2") == "", "düzeltilemeyen yanlış AppID temizlenir")
check(core.verify_steam_id("Warframe", "3") == "3", "Steam'e ulaşılamazsa AppID'ye güvenilir")
it = core.Item(name="Warframe", steam_id="230410")
check(core.is_seed_steam_id(it) and not core.is_seed_steam_id(core.Item(name="Warframe", steam_id="1")),
      "yalnızca hazır listeden gelen AppID doğrulanır")

# ---- görsel indirme: düz adres 404 -> mağaza API'sindeki karmalı adres
def png(color=(10, 20, 30)):
    b = io.BytesIO(); Image.new("RGB", (64, 64), color).save(b, "PNG"); return b.getvalue()
calls = []
def fake_fetch(url, dest, timeout=15):
    calls.append(url)
    if "HASHED" in url:
        dest.write_bytes(png()); return True
    if url.endswith("header.jpg"):
        dest.write_bytes(b"<html>404</html>" * 80); return True  # bozuk içerik: resim sayılmamalı
    return False
core.fetch_file = fake_fetch
core._assets_cache.clear()
core.steam_assets = lambda appid: {"library_hero": "https://x/HASHED/hero.jpg", "library_capsule": "https://x/HASHED/cap.jpg",
                                   "library_logo": "https://x/HASHED/logo.png"}
d = Path(tempfile.mkdtemp())
c, h = core.fetch_steam_art("3405690", d / "c.jpg", d / "h.jpg")
check(c and h and (d / "c.jpg").exists() and (d / "h.jpg").exists(), "karmalı adresten kapak + afiş indirildi")
check(core.fetch_steam_logo("3405690", d / "l.png") and (d / "l.png").exists(), "logo indirildi")
check(any("akamai" in u or "shared.cloudflare" in u for u in calls), "yedek CDN'ler denendi")
bad = d / "bad.jpg"
check(not core._fetch_image("https://x/header.jpg", bad) and not bad.exists(), "bozuk (HTML) dosya kapak olarak kaydedilmedi")
print(f"\nTÜM HAZIR OYUN / GÖRSEL TESTLERİ GEÇTİ ({ok} kontrol)")
