# -*- coding: utf-8 -*-
"""Resmi sayfadan kapak görseli (og:image) testi, yerel sunucuyla:  python tools/test_official_art.py"""
import io, os, sys, tempfile, threading, http.server, json
from pathlib import Path

os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="szart_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from sizouse import core

ok = 0
def check(c, m):
    global ok; assert c, "BAŞARISIZ: " + m; ok += 1; print("  ✓", m)

buf = io.BytesIO(); Image.new("RGB", (837, 469), (200, 30, 40)).save(buf, "JPEG"); IMG = buf.getvalue() * 1

PAGES = {
    "/a": '<html><head><meta property="og:image" content="/img/cover.jpg?w=1200&amp;fm=webp"></head></html>',
    "/b": "<meta content='/img/cover.jpg' name='twitter:image'>",
    "/bad": '<meta property="og:image" content="/yok.jpg">',
    "/none": "<html><head><title>x</title></head></html>",
}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/img/"): body, ct = IMG, "image/jpeg"
        elif path in PAGES: body, ct = PAGES[path].encode(), "text/html"
        elif path == "/html-as-img.jpg": body, ct = b"<html>" + b"x" * 900, "image/jpeg"
        else: self.send_error(404); return
        self.send_response(200); self.send_header("Content-Type", ct); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"

print("og:image ayrıştırma")
u = core.meta_image_urls(PAGES["/a"], base + "/a")
check(u == [base + "/img/cover.jpg?w=1200&fm=webp"], "og:image bulundu, göreli adres mutlak yapıldı, &amp; çözüldü")
check(core.meta_image_urls(PAGES["/b"], base + "/b") == [base + "/img/cover.jpg"], "twitter:image ve ters öznitelik sırası")
riot = '<meta property="og:image" content="https://cmsassets.rgpub.io/sanity/images/x/news/ab-837x469.jpg?accountingTag=TFT?w=1200&amp;fm=webp">'
check(core.meta_image_urls(riot, "https://x/") == ["https://cmsassets.rgpub.io/sanity/images/x/news/ab-837x469.jpg"], "Riot adresinde orijinal dosya (sorgusuz) seçilir")
check(core.meta_image_urls(PAGES["/none"], base) == [], "meta yoksa boş liste")

print("Katalog ve tohum")
names = [e["name"] for e in core.load_catalog()]
check("Teamfight Tactics" in names, "katalogda Teamfight Tactics var")
check(all(core.official_art_key(n) for n in ("Valorant", "League of Legends", "Teamfight Tactics", " valorant ")), "üç Riot oyunu resmi kapak listesinde")
check(core.official_art_key("Minecraft") == "", "listede olmayan oyun etkilenmez")
check(any(n == "Teamfight Tactics" for n, _, _ in core.POPULAR_GAMES) and core.SEED_VERSION == 3, "TFT hazır oyun listesinde, tohum sürümü 3")

print("İndirme")
d = Path(tempfile.mkdtemp())
core.OFFICIAL_ART["test oyunu"] = [base + "/none", base + "/bad", base + "/a"]
dest = d / "c.jpg"
check(core.fetch_official_art("Test Oyunu", dest) and Image.open(dest).size == (837, 469), "ilk sayfalar başarısız olsa da sonraki sayfadan kapak indirildi")
core.OFFICIAL_ART["test oyunu"] = [base + "/none", base + "/bad"]
dest2 = d / "c2.jpg"
check(not core.fetch_official_art("Test Oyunu", dest2) and not dest2.exists(), "görsel yoksa False döner, dosya bırakılmaz")
core.OFFICIAL_ART["test oyunu"] = [base + "/none"]
check(core.fetch_official_art("Test Oyunu", d / "c3.jpg", (base + "/b",)), "katalogdaki ek sayfa da denenir")
check(not core.fetch_official_art("Bilinmeyen", d / "c4.jpg"), "listede olmayan oyun için indirme yapılmaz")
core.OFFICIAL_ART["test oyunu"] = ["http://127.0.0.1:9/yok"]
check(not core.fetch_official_art("Test Oyunu", d / "c5.jpg"), "sunucuya ulaşılamazsa çökmeden False")
print(f"\nTüm {ok} kontrol geçti.")
