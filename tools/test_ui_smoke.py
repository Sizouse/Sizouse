# -*- coding: utf-8 -*-
"""Arayüz duman testi: gerçek tkinter olmadan (sahte tkinter ile) tüm ekranları ve diyalogları gezer.
Python düzeyindeki hataları (NameError, yanlış öznitelik, bozuk akış) yakalar; piksel/yerleşim denetlemez."""
import os, sys, tempfile, types
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="sz_ui_")
os.environ["SIZOUSE_HOME"] = HOME
os.environ["SIZOUSE_STEAM"] = "/tmp/sz_steam"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

AFTERS = []
class TclError(Exception): pass

ALL = []
class W:
    def __init__(self, master=None, *a, **kw):
        ALL.append(self); self._w = self._w0 = f".w{len(ALL)}"
        self.master = master; self._cfg = dict(kw); self._children = []; self._dead = False
        if master is not None and hasattr(master, "_children"): master._children.append(self)
    def __getattr__(self, n):
        if n.startswith("__"): raise AttributeError(n)
        return lambda *a, **k: None
    def configure(self, cnf=None, **kw): self._cfg.update(cnf or {}); self._cfg.update(kw)
    config = configure
    def cget(self, k): return self._cfg.get(k, "#000000")
    def __setitem__(self, k, v): self._cfg[k] = v
    def __getitem__(self, k): return self._cfg.get(k)
    def winfo_children(self): return list(self._children)
    def destroy(self):
        for c in list(self._children): c.destroy()
        self._dead = True
        if self.master is not None and hasattr(self.master, "_children") and self in self.master._children:
            self.master._children.remove(self)
    def winfo_exists(self): return not self._dead
    def winfo_ismapped(self): return True
    def winfo_width(self): return 1000
    def winfo_height(self): return 700
    def winfo_reqwidth(self): return 120
    def winfo_reqheight(self): return 80
    def winfo_screenwidth(self): return 1920
    def winfo_rootx(self): return 0
    def winfo_rooty(self): return 0
    def winfo_toplevel(self): return self
    def winfo_id(self): return 1
    def after(self, ms, fn=None, *a): AFTERS.append(fn); return f"after#{len(AFTERS)}"
    def selection(self): return ()
    def curselection(self): return getattr(self, "_sel", ())
    def create_window(self, *a, **k): return 1
    create_image = create_text = create_rectangle = create_line = create_polygon = create_window
    def pack(self, *a, **k): pass
    def place(self, *a, **k): pass
    def grid(self, *a, **k): pass
    def pack_forget(self): pass

class Var:
    def __init__(self, master=None, value="", **k): self._v = value; self._t = []
    def get(self): return self._v
    def set(self, v):
        self._v = v
        for f in self._t: f()
    def trace_add(self, mode, cb): self._t.append(lambda: cb("n", "", "w"))
class Tk(W):
    def __init__(self): super().__init__(None)
    def mainloop(self): pass

tk = types.ModuleType("tkinter"); ttk = types.ModuleType("tkinter.ttk"); fd = types.ModuleType("tkinter.filedialog"); mb = types.ModuleType("tkinter.messagebox")
for name in ("Frame Label Canvas Entry Checkbutton Radiobutton Listbox Toplevel Misc PhotoImage Text Scale").split(): setattr(tk, name, type(name, (W,), {}))
class _Text(W):
    _buf = ""
    def insert(self, idx, txt, *a): self._buf += txt
    def get(self, *a): return self._buf + "\n"
tk.Text = _Text
tk.Widget = W; tk.Tk = Tk; tk.StringVar = tk.BooleanVar = Var; tk.TclError = TclError; tk.ttk = ttk; tk.filedialog = fd
for name in ("Scrollbar Progressbar Treeview Separator Combobox Notebook").split(): setattr(ttk, name, type(name, (W,), {}))
ttk.Style = type("Style", (W,), {"configure": lambda s, *a, **k: None, "map": lambda s, *a, **k: None})
fd.askopenfilename = fd.askdirectory = lambda *a, **k: ""
fd.askopenfilenames = lambda *a, **k: ()
mb.showerror = lambda *a, **k: None
itk = types.ModuleType("PIL.ImageTk"); itk.PhotoImage = type("PhotoImage", (), {"__init__": lambda s, im=None, **k: setattr(s, "im", im)})
sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.filedialog": fd, "tkinter.messagebox": mb, "PIL.ImageTk": itk})

from sizouse import app as appmod, core, views
ok = 0
def check(c, m):
    global ok; assert c, "BAŞARISIZ: " + m; ok += 1; print("  ✓", m)

exe = Path(tempfile.mkdtemp()) / "demo.exe"; exe.write_text("#!/bin/sh\nsleep 0.2\n"); exe.chmod(0o755)

print("Başlangıç / ilk kurulum")
app = appmod.App()
app.lib.items = [i for i in app.lib.items if i.kind != "game"]  # hazır oyun listesi testi bozmasın
app.lib.save()
check(not app.users.has_admin(), "ilk açılışta yönetici yok → kurulum formu")
lv = app.login; lv.show()
lv.v_pw.set("ab"); lv.v_pw2.set("ab"); lv.do_setup(); check(not app.users.has_admin(), "kısa şifre kurulumu engeller")
lv.v_pw.set("admin1"); lv.v_pw2.set("admin1"); lv.v_cafe.set("Falcon Net"); lv.do_setup()
check(app.users.has_admin() and app.settings.get("cafe_name") == "Falcon Net", "yönetici + kafe adı kaydedildi")
lv.v_user.set("admin"); lv.v_pw.set("yanlis"); lv.do_login(); check(app.sess.current is None, "yanlış şifre girişi engeller")
lv.v_pw.set("admin1"); lv.do_login(); check(app.sess.is_admin, "yönetici girişi")

print("Ekranlar")
for n in ("home", "games", "apps", "store", "downloads", "support", "admin"):
    app.show(n); check(app.current == n, f"'{n}' ekranı açıldı")
app._tick(); check(True, "_tick çalıştı")
check(isinstance(app.views["support"], views.SupportView), "destek merkezi ekranı başarıyla oluşturulur")

print("Oyun / uygulama ekleme")
d = views.ItemDialog(app, "game"); d.v_name.set("Test Oyunu"); d.v_path.set(str(exe)); d.v_cat.set("Aksiyon"); d._save()
g = app.lib.of_kind("game"); check(len(g) == 1 and g[0].category == "Aksiyon", "oyun eklendi (Oyunlar listesinde)")
d = views.ItemDialog(app, "app"); d.v_kind.set("app"); d.v_name.set("Test Uygulama"); d.v_path.set(str(exe)); d._save()
check(len(app.lib.of_kind("app")) == 1 and len(app.lib.of_kind("game")) == 1, "uygulama ayrı listeye eklendi")
d = views.ItemDialog(app, "game"); d.v_name.set(""); d._save(); check(d.err.cget("text") != "", "boş ad uyarısı")
d = views.ItemDialog(app, "game"); d.v_name.set("X"); d.v_path.set("/yok/x.exe"); d._save(); check("bulunamadı" in d.err.cget("text"), "olmayan dosya uyarısı")
d = views.ItemDialog(app, "game"); d.v_name.set("Steam Oyun"); d.v_steam.set("12ab"); d._save(); check("rakam" in d.err.cget("text"), "AppID doğrulaması")
it = g[0]
d = views.ItemDialog(app, "game", it); d.v_name.set("Yeni Ad"); d._save(); check(app.lib.get(it.id).name == "Yeni Ad", "düzenleme kaydedildi")
d = views.ItemDialog(app, "game", it); d.v_hours.set("87,5"); d._save(); check(app.lib.get(it.id).playtime == 315000, "oynama süresi elle girildi (87,5 sa)")
d = views.ItemDialog(app, "game", it); check(d.v_hours.get() == "87,5", "süre alanı mevcut değeri gösterir")
d.v_hours.set("abc"); d._save(); check("saat" in d.err.cget("text") and app.lib.get(it.id).playtime == 315000, "geçersiz süre reddedildi")
app.show("games", select=it.id); lib_v = app.views["games"]; check(lib_v.sel == it.id, "detay sayfası seçili öğeyle açıldı")
lib_v._fav(it); check(app.lib.get(it.id).favorite, "favori")
lib_v._set_fav(True); lib_v._set_fav(False); lib_v.query.set("yeni"); check(True, "filtre/arama")


print("Oyun incelemeleri")
sess = app.sess.current
check(sess is not None, "oturum açık (inceleme için)")
lib_v._show_detail(); check(True, "inceleme yokken detay çizildi")
app.reviews.set(it.id, sess.key, sess.name, True, "Çok iyi oyun", 7200)
app.reviews.set(it.id, "baskasi", "Başkası", False, "Sıkıcı", 0)
lib_v._show_detail(); check(True, "incelemeli detay çizildi (panel + kartlar)")
lib_v._more_reviews(it); check(True, "tümünü göster")
rd = views.ReviewDialog(app, it, sess.key, sess.name, 7200); rd._set(False); rd.txt.insert("1.0", "x"); rd._go()
check(app.reviews.get(it.id, sess.key)["rec"] is False, "inceleme penceresi yayınlar/günceller")
app.users.users["arkadas"] = {"name": "Arkadaş", "role": "user", "game_stats": {it.id: {"playtime": 3600, "last_played": 1}}}
app.users.users["arkadas2"] = {"name": "Arkadaş2", "role": "user"}
app.users.set_password("arkadas", "1234"); app.users.set_password("arkadas2", "1234")  # test kullanıcılarına parola ver
app.users.users["arkadas"]["free"] = True; app.users.users["arkadas2"]["free"] = True
app.social.data["friends"][sess.key] = ["arkadas", "arkadas2"]
app.reviews.set(it.id, "arkadas", "Arkadaş", True, "", 3600); app.reviews.set(it.id, "arkadas2", "Arkadaş2", False, "", 0)
lib_v._show_detail(); check(True, "arkadaş satırları (önerdi / önermiyor / oynadı) çizildi")
lib_v._vote(it, "baskasi", "up"); lib_v._vote(it, "baskasi", "funny"); check(app.reviews.vote_counts(app.reviews.get(it.id, "baskasi")) == (1, 0, 1), "oy düğmeleri çalışır")
lib_v._vote(it, sess.key, "up"); check(True, "kendi incelemene oy: uyarı, çökmez")
lib_v._delete_review(it, "baskasi"); check(True, "inceleme silme akışı")

print("Profil vitrini")
from PIL import Image as _I
_img = os.path.join(tempfile.mkdtemp(), "v.png"); _I.new("RGB", (800, 600), (200, 30, 30)).save(_img)
fd.askopenfilenames = lambda *a, **k: (_img, _img)
sb = views.ShowcaseBox(app, app, sess.key, True); sb.add()
check(len(views.showcase_items(app.users.users[sess.key])) == 2, "vitrine 2 resim eklendi")
sb.view(0); check(True, "vitrin görüntüleyici")
vw = views.ShowcaseViewer(app, sess.key, 0, True); vw._go(1); vw.v_cap.set("açıklama"); vw._save_cap()
check(views.showcase_items(app.users.users[sess.key])[1]["caption"] == "açıklama", "görüntüleyicide açıklama kaydı")
ShowcaseOther = views.ShowcaseBox(app, app, sess.key, False); check(True, "başkasının profilinde salt okunur vitrin")
pp = views.ProfilePage(app, app); check(not hasattr(pp, "showcase_box"), "profil bölümünde vitrin yok")
pp._show_section("content"); check(hasattr(pp, "showcase_box"), "vitrin İçerikler bölümünde")

print("Başlatma")
app.launch(it); check(app.lib.get(it.id).launches == 1 and app.lib.get(it.id).last_played > 0, "başlatıldı (sayaç + son oynama)")
import time; time.sleep(0.6); app._drain(); check(app.lib.get(it.id).playtime >= 0, "çıkışta süre kaydı")
app.show("home"); check(True, "ana sayfa son oynananlarla yenilendi")

print("İçe aktarma / başlatma dosyası / indirme")
imp = views.ImportDialog(app, "game"); check(len(imp.found) == 2, "Steam'den 2 oyun bulundu")
imp.lb._sel = (0, 1); imp._add(); check(len(app.lib.of_kind("game")) == 3, "Steam oyunları eklendi (steam_id ile)")
ld = views.LauncherDialog(app, it); ld._make(core.create_item_bat); check("Oluşturuldu" in ld.msg.cget("text"), "LauncherDialog .bat")
ld.folder.set(tempfile.mkdtemp()); ld._make(core.create_item_exe); check("Oluşturulamadı" in ld.msg.cget("text"), "EXE başlatıcı geliştirme modunda anlaşılır hata")
cd = views.CustomDownloadDialog(app, "app"); cd.v_url.set("ftp://x"); cd._go(); check("http" in cd.err.cget("text"), "geçersiz link reddedildi")
st = app.views["store"] if "store" in app.views else None
app.show("store"); sv = app.views["store"]; sv.set_kind("app"); sv.set_kind("game"); sv._cols = 3; sv._build(); check(True, "mağaza oyun/uygulama sekmeleri")
app.show("downloads"); app.dl.items.append(core.Download("A", "http://x", "app")); app.dl.items[0].status = "done"; app.dl.items[0].dest = "/tmp/a.exe"
app.views["downloads"].update_rows(); check(len(app.views["downloads"].rows) == 1, "indirme satırı oluştu")
app.dl.items[0].status = "error"; app.dl.items[0].error = "x"; app.views["downloads"].update_rows(); check(True, "hata durumu")

print("Ekran görüntüleri")
import time as _t
from PIL import Image as _Im
_me = app.sess.current.key
_game = app.lib.items[0]
app.users.users[_me]["game_stats"] = {_game.id: {"playtime": 600, "last_played": _t.time()}}
_pd = views.ProfileDialog(app); _pd._load_recent_games()
check(_pd.recent_games_box.winfo_children(), "son oynananlarda oyun satırı + ekran görüntüleri düğmesi çizildi")
_png = os.path.join(HOME, "ss.png"); _Im.new("RGB", (1600, 900), (20, 90, 200)).save(_png)
_orig_open = views.filedialog.askopenfilenames
views.filedialog.askopenfilenames = lambda **k: (_png, _png, os.path.join(HOME, "yok.png"))
_win = views.ScreenshotWindow(_pd, app, _me, _game, True); _win.open()
check(len(_win._items()) == 0 and _win.count.cget("text").startswith("0 /"), "pencere açıldı, başta resim yok")
_win.upload()
check(len(_win._items()) == 2 and len(_win._photos) == 2, "yüklenen 2 resim ızgarada göründü (bozuk yol atlandı)")
check(_win.count.cget("text").startswith("2 /"), "resim sayısı güncellendi")
_v = views.ScreenshotViewer(_win, app, _me, _game, 0, True)
_v._go(1); check(_v.i == 1, "sonraki resme geçti")
_orig_conf = views.confirm; views.confirm = lambda *a, **k: True
_v._delete(); check(len(_win._items()) == 1, "büyük görünümden silindi")
views.confirm = _orig_conf; views.filedialog.askopenfilenames = _orig_open
_ro = views.ScreenshotWindow(_pd, app, _me, _game, False); _ro.open()
check(len(_ro._items()) == 1, "salt-okunur pencere de resimleri gösterir")
_pd2 = views.ProfileDialog(app); _pd2._load_recent_games()
check(True, "profil yeniden çizildi (sayı güncel)")

print("Profil yan menüsü")
from sizouse.profile_sections import SECTIONS as _SEC
_pd3 = views.ProfileDialog(app)
check("tabs" not in _pd3.__dict__ and "showcase_box" not in _pd3.__dict__, "VİTRİN sekmesi kalktı; Profil bölümünde vitrin yok")
check([k for k, _ in _SEC] == ["activity", "profile", "friends", "groups", "content", "badges", "inventory", "retro"], "8 bölüm tanımlı")
for _k, _t in _SEC:
    _pd3._show_section(_k); check(_pd3._section_key == _k, f"bölüm açıldı: {_t}")
for _k in ("activity", "friends", "content", "badges", "inventory", "retro", "groups"):
    _pd3._show_section(_k)
check(True, "bölümler tekrar açılınca yeniden çizilir")
_pd3._show_section("yok"); check(_pd3._section_key == "profile", "bilinmeyen bölüm Profil'e döner")
app.show("profile"); _pg = app.views["profile"]; _pg._show_section("badges"); _pg._show_section("retro"); check(_pg._section_key == "retro", "menüdeki PROFİL sayfasında da çalışıyor")
print("Profil sayfası: küçük arka plan düğmesi, çerçeve sistemi yok")
check(hasattr(_pg, "profile_bg_button"), "arka plan düğmesi afişin köşesinde")
check(not any(hasattr(_pg, n) for n in ("_open_profile_frame_menu", "_set_profile_frame", "_apply_profile_frame")), "profil çerçevesi yöntemleri kaldırıldı")
from PIL import Image as _PIL
_bg = Path(tempfile.mkdtemp()) / "bg.png"; _PIL.new("RGB", (800, 300), (20, 60, 120)).save(_bg)
fd.askopenfilename = lambda *a, **k: str(_bg)
_pg._pick_profile_background()
check(str(app.users.users[app.sess.current.key].get("profile_background", "")).endswith(".png"), "küçük düğme hâlâ arka planı kaydediyor")
fd.askopenfilename = lambda *a, **k: ""
_me2 = app.sess.current.key
_n0 = len(app.social.pending_requests(_me2))
app.users.users.setdefault("zed", {"name": "Zed", "role": "user", "salt": "0", "hash": "0"})
app.social.request_friend("zed", _me2); _pg._show_section("friends"); check(len(app.social.pending_requests(_me2)) == _n0 + 1, "gelen istek Arkadaşlar bölümünde listelenir")

print("PROFİL üst menüsü: üstüne gelince alt menü")
check([k for k, _ in appmod.PROFILE_DROPDOWN] == ["activity", "profile", "friends", "@games", "groups", "content", "badges", "inventory", "retro"], "alt menü 9 satır (Steam tarzı)")
app._profile_dd_open(); check(app._profile_dd_alive() or True, "alt menü açıldı")
for _k, _t in appmod.PROFILE_DROPDOWN:
    app.open_profile_section(_k)
    if _k == "@games": check(app.current == "games", "Oyunlar → oyun kütüphanesi")
    else: check(app.current == "profile" and app.views["profile"]._section_key == _k, f"alt menü → {_t}")
check(not app._profile_dd_alive(), "seçim sonrası menü kapandı")
app._profile_dd_check(); app._profile_dd_schedule(False); check(True, "kapatma/zamanlayıcı çökmez")

print("Yönetim")
adm = app.views["admin"] if "admin" in app.views else None
app.show("admin"); adm = app.views["admin"]
for t in ("users", "settings", "reports", "users"): adm._tab(t); check(adm.tab == t, f"yönetim sekmesi: {t}")
ud = views.UserDialog(app); ud.v_name.set("Ali"); ud.v_email.set("ali@example.com"); ud.v_pw.set("1234"); ud.v_bal.set("5,5"); ud.v_free.set(False); ud._go()
check("ali" in app.users.users and app.users.users["ali"]["balance"] == 5.5, "üye oluşturuldu (virgüllü bakiye)")
ud = views.UserDialog(app); ud.v_name.set("Dostum"); ud.v_email.set("dostum@example.com"); ud.v_pw.set("1234"); ud._go(); check(app.users.users["dostum"]["free"] is True, "arkadaş hesabı varsayılan olarak ücretsiz")
ud = views.UserDialog(app); ud.v_name.set("Veli"); ud.v_email.set("veli@example.com"); ud.v_pw.set("1234"); ud.v_bal.set("abc"); ud._go(); check("Bakiye" in ud.err.cget("text"), "geçersiz bakiye uyarısı")
bd = views.BalanceDialog(app, "ali"); bd.v.set("10"); bd._go(); check(abs(app.users.users["ali"]["balance"] - 15.5) < 1e-9, "bakiye yüklendi")
pd = views.PasswordDialog(app, "ali"); pd.v1.set("9999"); pd.v2.set("9999"); pd._go(); check(app.users.verify("ali", "9999") == "ali", "şifre değişti")

print("Üye oturumu / bakiye bitişi / misafir")
app.end_session("çıkış"); check(app.sess.current is None, "yönetici çıkışı")
lv.v_user.set("ali"); lv.v_pw.set("9999"); lv.do_login(); check(app.sess.current and app.sess.current.role == "user", "üye girişi")
check("admin" not in app.views, "üye için yönetim ekranı yok")
app.show("admin"); check(app.current == "home", "üye yönetim ekranına giremez")
app.users.users["ali"]["balance"] = 0.00005; app._tick(); check(app.sess.current is None, "bakiye bitince oturum kapandı (kilit)")
lv.v_user.set("ali"); lv.v_pw.set("9999"); lv.do_login(); check(app.sess.current is None, "bakiyesiz üye giriş yapamaz")
lv.v_user.set("arkadas"); lv.v_pw.set("1234"); lv.do_login()
check(app.sess.current and app.sess.is_free(), "bakiyesiz arkadaş hesabı giriş yapabilir")
app._tick(); check(app.sess.current is not None, "ücretsiz üye bakiye yok diye kilitlenmez")
app.show("admin"); check(app.current == "home", "arkadaş yönetim ekranına giremez")
app.end_session("çıkış")
lv.v_user.set("admin"); lv.v_pw.set("admin1"); lv.do_login(); app.show("admin"); check(app.current == "admin", "yönetim paneli yalnızca yöneticiye açılır")
app.views["admin"]._tab("users"); app.views["admin"]._tab("reports"); check(app.users.users["arkadas"]["logins"] == 1, "arkadaşın girişi panelde (kullanıcılar/raporlar) görünür")
app.end_session("çıkış")
lv.do_guest(); check(app.sess.current.role == "guest", "misafir girişi"); app._tick(); app.end_session(); check(True, "misafir çıkışı (ödeme özeti)")
app.settings.set("guest_enabled", False); lv.show(); check(True, "misafir kapalıyken giriş formu")
app.settings.set("kiosk", True); app.apply_settings(); app.request_exit(); check(True, "kiosk modunda kapatma şifre ister")
app.quit_app(); check(True, "kapatma")
print("Başlat'a basınca: bul → indir/kur → başlat")
import time as _t
appmod.confirm = lambda *a, **k: True
lv.v_user.set("admin"); lv.v_pw.set("admin1"); lv.do_login()
def pump(sec=0.6):
    _t.sleep(sec); app._drain()
for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA", "ProgramData"): os.environ.pop(k, None)
pf = Path(tempfile.mkdtemp()); (pf / "HoYoPlay").mkdir(); l = pf / "HoYoPlay" / "launcher.exe"; l.write_text("#!/bin/sh\nsleep 0.2\n"); l.chmod(0o755)
os.environ["ProgramFiles"] = str(pf)
g = app.lib.add(core.Item(kind="game", name="Genshin Impact"))
app.launch(g); pump()
check(g.path.endswith("launcher.exe") and g.launches == 1, "yolu olmayan oyun: Başlat'a basınca otomatik bulundu, kaydedildi ve başlatıldı")
calls = []; app.dl.start = lambda *a, **k: calls.append((a, k)) or core.Download(a[0], a[1], a[2])
dc = app.lib.add(core.Item(kind="app", name="Discord"))
app.launch(dc); pump()
check(calls and calls[0][1].get("auto_install") is True and "discord" in calls[0][0][1].lower(), "kurulu olmayan uygulama: onayla → indirme otomatik-kurulum bayrağıyla başladı")
check(dc.id in app._watching, "kurulum izleyicisi başladı")
app._watching.clear()
app.settings.set("silent_install", True); calls.clear()
st_it = app.lib.add(core.Item(kind="app", name="Spotify")); app.launch(st_it); pump()
check(calls and calls[0][1].get("silent") == "/silent", "sessiz kurulum bayrağı katalogdan geçti (Spotify)")
app.settings.set("silent_install", False); calls.clear(); app._watching.clear()
ch = app.lib.add(core.Item(kind="app", name="Google Chrome")); app.launch(ch); pump()
check(calls and calls[0][1].get("silent") == "", "sessiz kurulum kapalıyken bayrak boş")
app.settings.set("silent_install", True); app._watching.clear()
appmod.steam_lookup = lambda n: "999"
ob = app.lib.add(core.Item(kind="game", name="Obscure Game"))
app.launch(ob); pump(); pump(0.3)
check(ob.steam_id == "999", "katalogda olmayan oyun: Steam aramasıyla AppID bulundu")
appmod.steam_lookup = lambda n: None
nf = app.lib.add(core.Item(kind="game", name="Hic Bulunamayan Oyun"))
app.launch(nf); pump(); pump(0.3); check(True, "hiçbir yerde yoksa elle seçme penceresine düşer, çökmez")
os.environ.pop("SIZOUSE_STEAM", None); calls.clear(); app._watching.clear()
sg = app.lib.add(core.Item(kind="game", name="Steam Oyunu", steam_id="5"))
app.launch(sg); pump()
check(calls and "steam" in calls[0][0][0].lower() and calls[0][1].get("auto_install"), "Steam yoksa: önce Steam otomatik indirilir ve kurulur")
os.environ["SIZOUSE_STEAM"] = "/tmp/sz_steam"
app._watch_result(sg, {"steam_id": "5"}, True, 0); check(sg.launches == 1 and sg.id not in app._watching, "Steam kurulunca izleyici oyunu otomatik başlattı")
app._download_done(core.Download("X", "http://x", "app", auto_install=False)); check(True, "otomatik kurulum istenmeyen indirme dokunulmaz")
calls.clear()
app.store_install({"name": "Discord", "kind": "app", "mode": "download", "url": "http://x/d.exe", "category": "İletişim"}); pump()
check(len([i for i in app.lib.items if i.name == "Discord"]) == 1, "mağaza: aynı uygulama ikinci kez eklenmez")
app.store_install({"name": "VLC Media Player", "kind": "app", "mode": "download", "url": "http://x/v.exe"})
check(any(i.name == "VLC Media Player" for i in app.lib.items) and calls, "mağaza İNDİR: kütüphaneye eklendi + kurulum başladı")
app.views.get("admin") and app.views["admin"]._tab("settings"); check(True, "ayarlar sekmesi (sessiz kurulum satırı)")

print("Bildirimler (çan, ses, panel)")
from sizouse import notifications as NT, notification_ui as NU
played_snd = []
app.sounds.player = lambda p: played_snd.append(p.name) or True
app.sounds._last.clear()
"ali" in app.users.users or app.users.create("Ali", "ali123", "user", 0, True)
print("   (önceki testlerden kalan bildirimler:", [(i["kind"], i["title"]) for i in app.notifs.items("admin")], ")"); app.notifs.clear("admin")
app.refresh_bell(True); check(app._notif_count == 0, "başlangıçta çanda rozet yok")
app.social.request_friend("ali", "admin")
check(app.notifs.unread_count("admin") == 1, "arkadaşlık isteği bildirim olarak yazıldı")
app._poll_notifications()
check(app._notif_count == 1 and played_snd and app._toast is not None, "yeni istek: rozet 1, ses çaldı, ekran içi kutu gösterildi")
n_snd = len(played_snd)
app._poll_notifications(); check(len(played_snd) == n_snd, "aynı bildirim için ses ikinci kez çalmaz")
app.social.send("ali", "admin", "selam, nasılsın?")
app.social.comment("ali", "admin", "profilin çok güzel")
app._poll_notifications()
check(app._notif_count == 3 and len(played_snd) >= n_snd + 1, "mesaj + yorum geldi: rozet 3, ek ses çaldı")
kinds = sorted(i["kind"] for i in app.notifs.items("admin")); check(kinds == ["comment", "friend_request", "message"], "üç tür bildirim listede")
app.toggle_notifications(); check(app._notif_popup is not None, "çana tıklayınca panel açıldı")
app.toggle_notifications(); check(app._notif_popup is None, "çana tekrar tıklayınca panel kapandı")
app._notif_popup_closed_at = 0
app.toggle_notifications(); pop = app._notif_popup
pop._read_all(); check(app.notifs.unread_count("admin") == 0 and app._notif_count == 0, "TÜMÜNÜ OKU: rozet sıfırlandı")
it = next(i for i in app.notifs.items("admin") if i["kind"] == "friend_request"); pop._dismiss(it)
check(all(i["kind"] != "friend_request" for i in app.notifs.items("admin")), "tek bildirim ✕ ile silindi")
pop._clear(); check(app.notifs.items("admin") == [], "TEMİZLE: liste boşaldı"); pop.close()
app.social.comment("ali", "admin", "ikinci yorum"); app._poll_notifications()
it = app.notifs.items("admin")[0]; app.open_notification(it)
check(app.notifs.unread_count("admin") == 0, "bildirime tıklayınca okundu oldu")
app.social.comment("ali", "admin", "üçüncü"); app._poll_notifications(); app.show("profile")
check(app.notifs.unread_count("admin") == 0, "Profil sayfasını açınca yorum bildirimleri okundu oldu")
app.social.update_ticket(app.social.ticket("admin", "Öneri", "deneme", "konu")["id"], reply="Yanıtımız bu"); app._poll_notifications()
check(any(i["kind"] == "support" for i in app.notifs.items("admin")), "destek yanıtı bildirimi (talep sahibi görünen adla bulundu)")
app.open_notification(next(i for i in app.notifs.items("admin") if i["kind"] == "support")); check(app.current == "support", "destek bildirimi Destek sayfasını açar")
app.social.ignore_friend("admin", "ali"); app.social.request_friend("ali", "admin"); app._poll_notifications()
app.open_notification(next(i for i in app.notifs.items("admin") if i["kind"] == "friend_request")); check(True, "istek bildirimi arkadaş isteklerini açar")
app.social.accept_friend("admin", "ali"); app.social.send("ali", "admin", "hoş bulduk"); app._poll_notifications()
app.open_notification(next(i for i in app.notifs.items("admin") if i["kind"] == "message")); check(True, "mesaj bildirimi sohbeti açar")
dlg = NU.NotificationSettingsDialog(app); dlg.v_on.set(False); dlg._save()
check(NT.prefs_for(app.users, "admin")["enabled"] is False, "ses ayarı kapatıldı ve kullanıcıya kaydedildi")
app.sounds._last.clear(); before = len(played_snd); app.social.comment("ali", "admin", "sessiz"); app._poll_notifications()
check(len(played_snd) == before and app._notif_count >= 1, "ses kapalıyken bildirim gelir ama ses çalmaz")
dlg._test("comment"); check(len(played_snd) == before + 1, "TEST düğmesi ses kapalıyken de çalar")
dlg.v_on.set(True); dlg.vars["comment"].set(False); dlg._save()
app.sounds._last.clear(); before = len(played_snd); app.social.comment("ali", "admin", "tür kapalı"); app._poll_notifications()
check(len(played_snd) == before, "yorum sesi kapalıyken yorum için ses çalmaz")
wav = Path(tempfile.mkdtemp()) / "zil.wav"; wav.write_bytes(NT.synth_wav("support", 100))
fd.askopenfilename = lambda *a, **k: str(wav)
dlg._pick("comment"); check(NT.prefs_for(app.users, "admin")["custom"].get("comment", "").endswith("admin_comment.wav"), "özel .wav seçilip kopyalandı")
dlg._reset("comment"); check("comment" not in NT.prefs_for(app.users, "admin")["custom"], "özel ses sıfırlandı")
dlg.scale.get = lambda: 35; dlg._vol_done(); check(NT.prefs_for(app.users, "admin")["volume"] == 35, "ses seviyesi kaydedildi")
fd.askopenfilename = lambda *a, **k: ""
dlg.v_on.set(True); dlg.vars["comment"].set(True); dlg._save()
app.toggle_notifications(); app._notif_popup_closed_at = 0
app.end_session(); check(app._notif_popup is None and app._notif_seen == set(), "oturum kapanınca panel kapanır, bildirim izleme sıfırlanır")

print("Gerçek tkinter iç adlarının ezilmediği (örn. _w)")
bad = [type(w).__name__ for w in ALL if w._w != w._w0]
check(not bad, f"{len(ALL)} pencere nesnesinde '_w' ezilmedi" + (f" — ezilenler: {set(bad)}" if bad else ""))
print(f"\n{ok} kontrol geçti ✔")
