# -*- coding: utf-8 -*-
"""Çekirdek mantık testleri (arayüz gerektirmez). Çalıştır: python tools/test_core.py"""
import http.server, json, os, shutil, sys, tempfile, threading, time
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="sz_home_")
os.environ["SIZOUSE_HOME"] = HOME
os.environ["no_proxy"] = os.environ["NO_PROXY"] = "127.0.0.1,localhost"
for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sizouse import core

ok = 0
def check(cond, msg):
    global ok
    assert cond, "BAŞARISIZ: " + msg
    ok += 1
    print("  ✓", msg)

print("Biçimlendirme")
check(core.fmt_money(1234.5) == "1.234,50 ₺", "para biçimi TR")
check(core.fmt_duration(3725) == "01:02:05", "süre biçimi")
check(core.fmt_playtime(0) == "Henüz yok" and core.fmt_playtime(3720) == "1 saat" and core.fmt_playtime(4500000) == "1.250 saat" and core.fmt_hours(1800) == "1 saatten az", "oynama süresi (yalnızca saat)")

print("Kullanıcılar")
us = core.UserStore()
check(not us.has_admin(), "başta yönetici yok")
us.create("Admin", "sifre1234", "admin")
check(us.has_admin(), "yönetici oluşturuldu")
check(us.verify("ADMIN", "sifre1234") == "admin", "doğru şifre (büyük/küçük harf duyarsız)")
check(us.verify("admin", "yanlis") is None, "yanlış şifre reddedildi")
check(us.verify_any_admin("sifre1234") and not us.verify_any_admin("x"), "verify_any_admin")
us.create("Ali", "1234", "user", 10.0)
us.set_email("ali", "ali.ornek@gmail.com")
check(us.users["ali"]["email"] == "ali.ornek@gmail.com", "geçerli kurtarma e-postası kaydedildi")
try: us.set_email("ali", "gecersiz-adres"); check(False, "geçersiz e-posta reddedilmeli")
except ValueError: check(True, "geçersiz e-posta reddedildi")
try: us.set_email("ali", ""); check(False, "boş kurtarma e-postası reddedilmeli")
except ValueError: check(True, "boş kurtarma e-postası reddedildi")
try: us.create("ali", "1234"); check(False, "aynı ad reddedilmeli")
except ValueError: check(True, "aynı kullanıcı adı reddedildi")
try: us.create("x", "12"); check(False, "kısa şifre")
except ValueError: check(True, "kısa şifre reddedildi")
try: us.delete("admin"); check(False, "son admin silinmemeli")
except ValueError: check(True, "son yönetici silinemez")
check(us.add_balance("ali", 5) == 15.0 and us.add_balance("ali", -100) == 0.0, "bakiye ekle/düş (0'ın altına inmez)")
us.add_balance("ali", 10.0)
check(json.loads((Path(HOME) / "users.json").read_text())["users"]["ali"]["hash"] != "1234", "şifre düz metin saklanmıyor")

print("Oturum / ücretlendirme")
st = core.Settings(); st.set("price_per_hour", 36.0); st.save()   # saniyede 0,01 ₺
sm = core.SessionManager(us, st)
real = time.time
fake = [real()]
core.time.time = lambda: fake[0]   # zamanı kontrol et
sm.login("ali")
for _ in range(100):
    fake[0] += 1; r = sm.tick()
check(abs(us.users["ali"]["balance"] - 9.0) < 0.01, "100 sn = 1,00 ₺ düştü (bakiye 9,00)")
check(r is None and abs(sm.remaining_seconds() - 900) < 2, "kalan süre ≈ 900 sn")
fake[0] += 10_000; r = sm.tick()          # uyku/uzun boşluk: en fazla 15 sn sayılmalı
check(abs(us.users["ali"]["balance"] - 8.85) < 0.01, "uzun boşluk 15 sn ile sınırlandı")
for _ in range(2000):
    fake[0] += 1; r = sm.tick()
    if r: break
check(r == "out_of_balance" and us.users["ali"]["balance"] == 0.0, "bakiye bitince out_of_balance")
s = sm.logout()
check(s["role"] == "user" and s["seconds"] > 800 and s["cost"] > 8, "oturum özeti/log")
sm.login_guest()
for _ in range(60):
    fake[0] += 1; sm.tick()
sg = sm.logout()
check(sg["role"] == "guest" and abs(sg["cost"] - 0.6) < 0.01 and "guest" not in us.users, "misafir 60 sn = 0,60 ₺, bakiye yok")
sm.login("admin"); fake[0] += 5; sm.tick(); sa = sm.logout()
check(sa["cost"] == 0, "yönetici ücretsiz")
check(len(sm.history()) == 3 and sm.history()[0]["role"] == "admin", "geçmiş (en yeni önce)")

print("Ücretsiz üye (arkadaş) / giriş kayıtları")
core.time.time = lambda: fake[0]
us.create("arkadas", "1234", "user", 0, free=True)
check(us.users["arkadas"]["free"] is True and us.users["ali"].get("free") is False, "ücretsiz üye işareti")
sm.login("arkadas"); sm.note_game("Warframe"); sm.note_game("Warframe")
for _ in range(60):
    fake[0] += 1; r = sm.tick()
check(r is None and sm.is_free() and sm.balance() is None and sm.remaining_seconds() is None, "bakiyesiz ücretsiz üye kilitlenmez, ücret yok")
sf = sm.logout()
check(sf["cost"] == 0 and sf["games"] == ["Warframe"], "oturum özeti: ücret 0, oynanan oyun bir kez")
u = us.users["arkadas"]
check(u["logins"] == 1 and u["total_seconds"] >= 59 and u["last_login"] > 0, "giriş sayısı / toplam süre / son giriş kaydedildi")
check(sm.history()[0]["games"] == ["Warframe"], "geçmişte oynananlar görünür")
core.time.time = real

print("Kütüphane")
lib = core.Library()
check(lib.first_run, "ilk çalıştırma algılandı")
a = lib.add(core.Item(kind="game", name="Zeta", steam_id="730"))
b = lib.add(core.Item(kind="game", name="alfa", category="FPS"))
c = lib.add(core.Item(kind="app", name="Notepad", path="/x/notepad.exe"))
check([i.name for i in lib.of_kind("game")] == ["alfa", "Zeta"], "oyunlar ayrı ve sıralı")
check([i.name for i in lib.of_kind("app")] == ["Notepad"], "uygulamalar ayrı")
check(lib.of_kind("game", "fps")[0].name == "alfa", "arama (kategori)")
b.favorite = True; check(len(lib.of_kind("game", favorites=True)) == 1, "favoriler")
lib.save(); lib2 = core.Library()
check(len(lib2.items) == 3 and lib2.get(a.id).steam_id == "730", "diskten geri yükleme")
check(lib2.exists(steam_id="730") and lib2.exists(path="/x/notepad.exe") and not lib2.exists(steam_id="1"), "exists()")
lib2.remove(a.id); check(lib2.get(a.id) is None, "silme")

print("Steam taraması")
os.environ["SIZOUSE_STEAM"] = "/tmp/sz_steam"
sa_dir = Path("/tmp/sz_steam/steamapps"); sa_dir.mkdir(parents=True, exist_ok=True)
(sa_dir / "appmanifest_730.acf").write_text('"AppState"\n{\n\t"appid"\t\t"730"\n\t"name"\t\t"Counter-Strike 2"\n}')
(sa_dir / "appmanifest_228980.acf").write_text('"AppState"\n{\n\t"appid"\t\t"228980"\n\t"name"\t\t"Steamworks Common Redistributables"\n}')
lib_b = Path("/tmp/sz_steam_b/steamapps"); lib_b.mkdir(parents=True, exist_ok=True)
(lib_b / "appmanifest_570.acf").write_text('"AppState"\n{\n"appid"\t"570"\n"name"\t"Dota 2"\n}')
(sa_dir / "libraryfolders.vdf").write_text('"libraryfolders"\n{\n"0"\n{\n"path"\t\t"/tmp/sz_steam_b"\n}\n}')
found = core.scan_steam()
check(found == [("730", "Counter-Strike 2"), ("570", "Dota 2")], f"Steam oyunları bulundu (2. kütüphane dahil, redist hariç): {found}")

print("Katalog")
cat = core.load_catalog()
check(len(cat) >= 25 and all({"name", "kind", "mode"} <= set(e) for e in cat), f"katalog {len(cat)} girdi")
check({e["kind"] for e in cat} == {"game", "app"}, "oyun ve uygulama ayrı")
check(all(e.get("url") or e.get("steam_id") for e in cat), "her girdide url veya steam_id var")

print("İndirme yöneticisi (yerel HTTP)")
srv_dir = tempfile.mkdtemp(); Path(srv_dir, "kurulum.exe").write_bytes(os.urandom(300_000)); Path(srv_dir, "sayfa.html").write_text("<html></html>")
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=srv_dir, **k)
    def log_message(self, *a): pass
httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=httpd.serve_forever, daemon=True).start()
port = httpd.server_address[1]
st.set("downloads_dir", tempfile.mkdtemp()); dm = core.DownloadManager(st)
d = dm.start("Test", f"http://127.0.0.1:{port}/kurulum.exe", "app")
for _ in range(100):
    if not d.active: break
    time.sleep(0.1)
check(d.status == "done" and Path(d.dest).stat().st_size == 300_000 and d.total == 300_000, "dosya indirildi (boyut doğru)")
check(not list(Path(d.dest).parent.glob("*.part")), ".part dosyası kalmadı")
d2 = dm.start("Test", f"http://127.0.0.1:{port}/kurulum.exe", "app"); time.sleep(0.6)
check(d2.status == "done" and d2.dest != d.dest, "aynı ad çakışmasında yeni ad: " + Path(d2.dest).name)
d3 = dm.start("Sayfa", f"http://127.0.0.1:{port}/sayfa.html", "app"); time.sleep(0.6)
check(d3.status == "error" and "web sayfası" in d3.error, "HTML sayfası dosya olarak indirilmez")
d4 = dm.start("Yok", f"http://127.0.0.1:{port}/yok.exe", "app"); time.sleep(0.6)
check(d4.status == "error", "404 hata olarak raporlandı")
httpd.shutdown()

print("Başlatma")
tool = Path(tempfile.mkdtemp()) / "oyun.exe"; tool.write_text("#!/bin/sh\nsleep 0.3\n"); tool.chmod(0o755)
it = core.Item(id="abc123", kind="game", name="Oyun: Test/1", path=str(tool))
res = []; okk, err = core.launch_item(it, on_exit=lambda s: res.append(s))
time.sleep(0.8)
check(okk and res and res[0] >= 0, "exe başlatıldı, çıkışta süre bildirildi")
okk, err = core.launch_item(core.Item(name="x", path="/yok/yok.exe"))
check(not okk and "bulunamadı" in err, "olmayan dosya anlaşılır hata verir")
okk, err = core.launch_item(core.Item(name="x"))
check(not okk, "yolu olmayan öğe reddedilir")

print("Oynama süresi takibi")
tool2 = Path(tempfile.mkdtemp()) / "oyun2.exe"; shutil.copy(shutil.which("sleep"), tool2); tool2.chmod(0o755)
it2 = core.Item(id="trk1", kind="game", name="Takip", path=str(tool2), args="4")
core.launch_item(it2)
got = []; ended = []
okt = core.track_playtime(it2, lambda s: got.append(s), lambda: ended.append(1), interval=1.0, start_timeout=3, grace=2)
check(okt, "izleme başladı")
check(not core.track_playtime(it2, lambda s: None), "aynı öğe iki kez izlenmez")
time.sleep(2.5)
check(len(got) >= 2 and sum(got) >= 1, f"süre oyun açıkken canlı ilerliyor ({sum(got)} sn, {len(got)} adım)")
check(not ended, "oyun hâlâ açıkken bitmedi")
time.sleep(5)
check(ended == [1], "oyun kapanınca izleme bitti")
check(core.track_playtime(core.Item(id="u", name="web", path="https://example.com"), lambda s: None) is False, "web bağlantısı izlenmez")
sd = Path(tempfile.mkdtemp()); (sd / "steamapps" / "common" / "Oyunum").mkdir(parents=True)
(sd / "steamapps" / "appmanifest_99.acf").write_text('"AppState"\n{\n "appid" "99"\n "name" "Oyunum"\n "installdir" "Oyunum"\n}')
os.environ["SIZOUSE_STEAM"] = str(sd)
check(core.steam_install_dir("99") == sd / "steamapps" / "common" / "Oyunum", "Steam kurulum klasörü bulundu")
m = core.process_matcher(core.Item(id="s", name="O", steam_id="99"))
check(m is not None and m(str(sd / "steamapps" / "common" / "Oyunum" / "bin" / "game.exe").lower()) and not m("/usr/bin/x"), "Steam oyunu klasöre göre eşleşti")

print("OYNA / DURDUR")
tool3 = Path(tempfile.mkdtemp()) / "oyun3.exe"; shutil.copy(shutil.which("sleep"), tool3); tool3.chmod(0o755)
it3 = core.Item(id="trk3", kind="game", name="Durdur", path=str(tool3), args="60")
ended3 = []
core.launch_item(it3)
check(core.track_playtime(it3, lambda s: None, lambda: ended3.append(1), interval=0.5, start_timeout=3, grace=1), "izleme başladı")
check(core.is_running(it3.id), "başlar başlamaz çalışıyor görünür (düğme DURDUR)")
time.sleep(1.5)
check(core.is_running(it3.id), "oyun açıkken hâlâ çalışıyor")
n = core.stop_item(it3); time.sleep(1.2)
check(n >= 1, "DURDUR işlemi kapattı")
check(not core.is_running(it3.id) and ended3 == [1], "kapanınca çalışıyor durumu bitti (düğme OYNA)")
check(not core.stop_item(it3), "çalışmayan öğe için DURDUR zararsız")
check(not any(core.process_matcher(it3)(p) for _, p in core.running_procs()), "işlem gerçekten kapandı")

print("Başlatıcı açıkken süre sayılmaz (Riot / genel)")
import subprocess as _sp
rd = Path(tempfile.mkdtemp()); riot = rd / "RiotClientServices.exe"; lol = rd / "League of Legends.exe"
for f in (riot, lol): shutil.copy(shutil.which("sleep"), f); f.chmod(0o755)
itl = core.Item(id="lol1", kind="game", name="League of Legends", path=str(riot), args="30")
core.launch_item(itl)
ticks = []; endl = []
core.track_playtime(itl, lambda s: ticks.append(s), lambda: endl.append(1), interval=0.5, start_timeout=3, grace=1)
time.sleep(2.0)
check(core.is_running(itl.id) and sum(ticks) == 0, "Riot Client açık, oyun yok → durum açık ama süre 0")
g = _sp.Popen([str(lol), "30"]); time.sleep(2.2)
check(sum(ticks) >= 1, f"oyuna girince süre ilerledi ({sum(ticks)} sn)")
g.terminate(); g.wait(); t_after = sum(ticks); time.sleep(1.5)
check(sum(ticks) == t_after and core.is_running(itl.id), "oyun bitti, Riot Client hâlâ açık → süre durdu")
core.stop_item(itl); time.sleep(1.2)
check(not core.is_running(itl.id) and endl == [1], "DURDUR Riot Client'ı kapattı, durum bitti")

# bilinmeyen oyun: klasöründeki başlatıcı/yardımcı sayılmaz, oyun exe'si sayılır
gd = Path(tempfile.mkdtemp()); oyun = gd / "Oyun.exe"; yard = gd / "CrashHandler.exe"
for f in (oyun, yard): shutil.copy(shutil.which("sleep"), f); f.chmod(0o755)
ito = core.Item(id="gen1", kind="game", name="Bilinmeyen Oyun", path=str(oyun))
_, pl = core.process_matchers(ito)
check(not pl(str(yard).lower()) and pl(str(oyun).lower()), "genel kural: CrashHandler sayılmaz, oyun exe'si sayılır")
itg = core.Item(id="gen2", kind="game", name="Başka", path=str(gd / "Launcher.exe"))
_, pl2 = core.process_matchers(itg)
check(pl2(str(gd / "launcher.exe").lower()), "yalnızca başlatıcı verilmişse yine de sayılır (başka seçenek yok)")

print("Başlatma dosyaları")
out = Path(tempfile.mkdtemp())
bat = core.create_item_bat(it, out)
body = bat.read_bytes().decode("utf-8")
check(bat.name == "Oyun Test1.bat" and "--launch abc123" in body and "\r\n" in body, "bat adı temizlendi + içerik: " + repr(body[-60:]))
try: core.create_item_exe(it, out); check(False, "dev modda exe başlatıcı reddedilmeli")
except OSError as e: check("derlenmiş" in str(e), "EXE başlatıcı yalnızca derlenmiş sürümde")
try: core.create_item_lnk(it, out); check(False, "lnk Linux'ta oluşmamalı")
except OSError: check(True, ".lnk yalnızca Windows'ta")
# EXE başlatıcı simülasyonu: frozen taklidi
fake_exe = out / "Sizouse.exe"; fake_exe.write_bytes(b"MZ-fake")
core.sys.frozen = True; real_exec = core.sys.executable; core.sys.executable = str(fake_exe)
p = core.create_item_exe(it, out / "alt")
check(p.exists() and p.read_bytes() == b"MZ-fake" and json.loads(p.with_suffix(".sizouse").read_text())["id"] == "abc123", "EXE başlatıcı + .sizouse yan dosyası")
core.sys.frozen = False; core.sys.executable = real_exec



print("Eski / bozuk veri dosyalarına dayanıklılık")
H2 = tempfile.mkdtemp(); os.environ["SIZOUSE_HOME"] = H2
(Path(H2) / "library.json").write_text('[{"name": "Eski Oyun", "kind": "game", "path": "C:/a.exe", "playtime": "120"}, "çöp", 5]')
(Path(H2) / "users.json").write_text('{"ali": "bozuk", "users": {"x": {"name": "x"}}}')
(Path(H2) / "settings.json").write_text('[1,2,3]')
(Path(H2) / "sessions.json").write_text('{"sessions": [{"a": 1}, "x"]}')
l = core.Library(); u = core.UserStore(); s2 = core.Settings(); sm2 = core.SessionManager(u, s2)
check(len(l.items) == 1 and l.items[0].name == "Eski Oyun" and l.items[0].playtime == 120 and l.items[0].id, "liste biçimli eski library.json okundu ve onarıldı")
check((Path(H2) / "library.json.bak").exists() is False, "geçerli liste yedeklenmedi")
check(u.users == {}, "eksik alanlı kullanıcı kaydı atlandı")
(Path(H2) / "users.json").write_text('["liste", "biçimi"]')
check(core.UserStore().users == {} and (Path(H2) / "users.json.bak").exists(), "yanlış biçimli users.json yedeklendi (.bak) ve çökmedi")
check(s2.get("price_per_hour") == 30.0, "liste biçimli settings.json yok sayıldı, varsayılanlar")
check(sm2.history() == [], "bozuk oturum kayıtları filtrelendi")
(Path(H2) / "library.json").write_text("{bozuk json")
check(core.Library().items == [] , "bozuk JSON çökertmedi")

print("Görsel bulma (yerel sahte sunucu)")
from PIL import Image
import io, urllib.parse as up
def png(c, size=(300, 450)):
    b = io.BytesIO(); Image.new("RGB", size, c).save(b, "PNG"); return b.getvalue()
class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        path = self.path
        if path.startswith("/search"):
            term = up.unquote(path.split("term=")[1])
            items = [{"id": 570, "name": "Dota 2"}, {"id": 111, "name": "Dota Underlords"}] if "dota" in term.lower() else [{"id": 9, "name": "Tamamen Alakasiz Oyun"}]
            body = json.dumps({"items": items}).encode(); ctype = "application/json"
        elif "/570/library_600x900" in path: body, ctype = png((10, 20, 200), (600, 900)), "image/png"
        elif "/570/library_hero" in path: body, ctype = png((200, 20, 10), (1920, 620)), "image/png"
        elif path.startswith("/fav/"): body, ctype = png((0, 150, 0), (256, 256)), "image/png"
        else: self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Type", ctype); self.end_headers(); self.wfile.write(body)
fs = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=fs.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{fs.server_address[1]}"
core.STEAM_SEARCH_URL = base + "/search?term="; core.STEAM_CDN = base + "/steam"; core.FAVICON_URL = base + "/fav/"
check(core.steam_lookup("Dota 2") == "570", "adla Steam araması doğru AppID'yi buldu")
check(core.steam_lookup("dota 2") == "570", "büyük/küçük harf duyarsız")
check(core.steam_lookup("Genshin Impact") is None, "benzemeyen sonuç reddedildi (yanlış kapak yok)")
d = Path(tempfile.mkdtemp())
c, h = core.fetch_steam_art("570", d / "c.jpg", d / "h.jpg")
check(c and h and Image.open(d / "c.jpg").size == (600, 900) and Image.open(d / "h.jpg").size == (1920, 620), "dikey kapak + geniş afiş indirildi")
check(core.fetch_favicon("discord.com", d / "f.png") and Image.open(d / "f.png").size == (256, 256), "site logosu (favicon) indirildi")
check(not core.fetch_steam_art("999", d / "c2.jpg", d / "h2.jpg")[0], "olmayan AppID → başarısız (hata vermez)")
check(core.catalog_domain("Discord") == "discord.com" and core.catalog_domain("discord") == "discord.com" and core.catalog_domain("YokBoyle") == "", "katalogdan alan adı")
check(all(e.get("domain") for e in core.load_catalog()), "tüm katalog girdilerinde logo alan adı var")
fs.shutdown()

print("Görsel üretimi (Pillow)")
from sizouse import imaging
port = Image.new("RGB", (600, 900), (30, 80, 200)); pp = d / "p.png"; port.save(pp)
wide = Image.new("RGB", (1920, 620), (200, 60, 20)); wp = d / "w.png"; wide.save(wp)
b1 = imaging.make_banner("X", 1100, 270, str(pp)); b2 = imaging.make_banner("X", 1100, 270, str(pp), "", str(wp)); b3 = imaging.make_banner("X", 1100, 270)
check(b1.size == b2.size == b3.size == (1100, 270), "afiş: dikey / geniş / hiçbiri → hepsi doğru boyutta")
check(b1.getpixel((1000, 100)) != b1.getpixel((100, 100)), "dikey kapakta sağda net kapak var (bulanık zeminden farklı)")
check(b2.getpixel((500, 60))[0] > b2.getpixel((500, 60))[2], "geniş afiş kullanıldı (kırmızımsı)")
t = imaging.make_icon_tile("Z", 34, "", str(pp)); check(t.size == (34, 34), "liste karosu kapaktan üretildi")

print("Otomatik bulma (kurulu oyun/uygulamayı kendisi bulur)")
for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA", "ProgramData"): os.environ.pop(k, None)
pf = Path(tempfile.mkdtemp()); (pf / "HoYoPlay").mkdir(); (pf / "HoYoPlay" / "launcher.exe").write_text("x")
os.environ["ProgramFiles"] = str(pf)
r = core.resolve_install(core.Item(kind="game", name="Genshin Impact"))
check(r and r["path"].endswith("launcher.exe") and os.path.exists(r["path"]), "bilinen kurulum yeri (Genshin Impact → HoYoPlay\\launcher.exe)")
riot = Path(tempfile.mkdtemp()) / "RiotClientServices.exe"; riot.write_text("x")
core.KNOWN_LOCATIONS["league of legends"] = [(str(riot), "--launch-product=league_of_legends --launch-patchline=live")]
r = core.resolve_install(core.Item(kind="game", name="League of Legends"))
check(r and "--launch-product=league_of_legends" in r["args"], "League of Legends → Riot Client + ürün argümanı")
it = core.Item(kind="game", name="League of Legends"); core.apply_resolution(it, r)
check(it.path == str(riot) and "league_of_legends" in it.args, "apply_resolution yol + argüman yazdı")
os.environ["SIZOUSE_STEAM"] = "/tmp/sz_steam"
r = core.resolve_install(core.Item(kind="game", name="counter-strike 2"))
check(r == {"steam_id": "730"}, "Steam kütüphanesinde ada göre bulundu (büyük/küçük harf duyarsız)")
check(core.resolve_install(core.Item(kind="game", name="Dota 2")) == {"steam_id": "570"}, "Dota 2 → AppID 570")
pd = Path(tempfile.mkdtemp()); sm_dir = pd / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "OBS Studio"; sm_dir.mkdir(parents=True)
(sm_dir / "OBS Studio (64bit).lnk").write_text("x"); (sm_dir / "Uninstall OBS Studio.lnk").write_text("x")
os.environ["ProgramData"] = str(pd)
r = core.resolve_install(core.Item(kind="app", name="OBS Studio"))
check(r and r["path"].endswith("OBS Studio (64bit).lnk"), "Başlat Menüsü kısayolu bulundu (Uninstall atlandı)")
check(core.resolve_install(core.Item(kind="app", name="Hiç Yok Böyle Bir Program")) is None, "olmayan program → None")
check(core.resolve_install(core.Item(kind="app", name="OBS")) is None, "çok kısa ad (3 harf) yanlış eşleşme üretmez")
check(core.launchable(core.Item(steam_id="730")), "Steam kuruluyken steam_id'li öğe başlatılabilir")
del os.environ["SIZOUSE_STEAM"]
check(not core.launchable(core.Item(steam_id="730")) and core.resolve_install(core.Item(steam_id="730")) is None, "Steam yokken steam_id'li öğe başlatılamaz")
check(core.launchable(core.Item(path=str(riot))) and not core.launchable(core.Item(path="/yok/x.exe")) and not core.launchable(core.Item()), "launchable(): var olan yol / yok / boş")
check(core.launchable(core.Item(path="steam://rungameid/1")), "URL yolları başlatılabilir sayılır")
e = core.catalog_entry("discord"); check(e and e["mode"] == "download", "catalog_entry büyük/küçük harf duyarsız")
check(core.catalog_entry("Steam").get("silent") == "/S" and core.catalog_entry("Epic Games Launcher")["silent"].startswith("/qn"), "sessiz kurulum bayrakları kayıtlı")
check(core.catalog_entry("Genshin Impact") and core.catalog_entry("Riot Client"), "Genshin ve Riot Client katalogda")

print("Otomatik kurulum bayrağı + bitiş bildirimi")
done = []
srv2 = tempfile.mkdtemp(); Path(srv2, "k.exe").write_bytes(b"x" * 5000)
class H2(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=srv2, **k)
    def log_message(self, *a): pass
h2 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H2); threading.Thread(target=h2.serve_forever, daemon=True).start()
dm2 = core.DownloadManager(st); dm2.on_done = lambda d: done.append(d)
dd = dm2.start("K", f"http://127.0.0.1:{h2.server_address[1]}/k.exe", "app", auto_install=True, silent="/S")
for _ in range(50):
    if done: break
    time.sleep(0.1)
check(done and done[0].auto_install and done[0].silent == "/S" and done[0].status == "done", "indirme bitince on_done çağrıldı (auto_install + silent korunur)")
h2.shutdown()
print(f"\n{ok} kontrol geçti ✔")
shutil.rmtree(HOME, ignore_errors=True)
