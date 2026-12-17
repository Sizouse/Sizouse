# -*- coding: utf-8 -*-
"""Tasarım sistemi testi (sahte tkinter ile): degrade düğme, öne çıkan kaydırıcı, giriş arka planı, kütüphane başlıkları, mağaza çipleri.
Çalıştır:  python tools/test_design.py"""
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
for name in ("Frame Label Canvas Entry Checkbutton Radiobutton Listbox Toplevel Misc PhotoImage Text Scale Menu Menubutton").split(): setattr(tk, name, type(name, (W,), {}))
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

from types import SimpleNamespace
from sizouse import app as appmod, core, imaging, ui, views

ok = 0
def check(c, m):
    global ok; assert c, "BAŞARISIZ: " + m; ok += 1; print("  ✓", m)

print("Görsel üreticiler")
for kind in ("primary", "success"):
    for st in (0, 1, 2):
        im = imaging.make_button(140, 38, kind, st)
        check(im.size == (140, 38), f"düğme degradesi {kind}/{st} boyutu")
a0, a1 = imaging.make_button(140, 38, "success", 0), imaging.make_button(140, 38, "success", 1)
check(a0.getpixel((70, 19)) != a1.getpixel((70, 19)), "üzerine gelince farklı renk")
check(a0.getpixel((2, 19)) != a0.getpixel((137, 19)), "degrade soldan sağa değişir")
check(imaging.make_login_bg(300, 200).size == (300, 200), "giriş arka planı boyutu")
check(imaging.make_search_icon(16).size == (16, 16), "büyüteç simgesi")
check(imaging.make_featured("X", 600, 200).size == (600, 200), "öne çıkan afiş boyutu")
check(imaging.make_featured("X", 600, 200).getpixel((5, 100)) != imaging.make_featured("X", 600, 200).getpixel((595, 100)), "afişin solu koyu perdeli")

print("Düğme")
root = ui.tk.Frame(None)
b = ui.Btn(root, "OYNA", lambda: None, kind="success")
check(b._grad and b._img_size is None, "yeşil düğme degradeli, boyut henüz bilinmiyor")
b._on_size(SimpleNamespace(width=120, height=36))
check(b._img_size == (120, 36) and len(b._imgs) == 1, "boyut belli olunca degrade üretildi")
b._on_size(SimpleNamespace(width=120, height=36)); check(len(b._imgs) == 1, "aynı boyutta yeniden üretilmedi (döngü yok)")
b._paint(1); check(len(b._imgs) == 2 and b._state == 1, "hover görseli önbelleğe alındı")
b._paint(0); check(len(b._imgs) == 2, "hover bitince önbellek kullanıldı")
b.configure(text="DURDUR ÇOK UZUN METİN"); check(b._img_size is None, "metin değişince degrade bırakıldı (yeniden ölçülecek)")
b._on_size(SimpleNamespace(width=200, height=36)); check(b._img_size == (200, 36), "yeni boyutta yeniden üretildi")
b.set_enabled(False); check(b._img_size is None and not b._enabled, "devre dışı düğme düz renk")
b._on_size(SimpleNamespace(width=200, height=36)); check(b._img_size is None, "devre dışıyken degrade yok")
b.set_enabled(True); b.set_kind("ghost"); check(not b._grad and b.kind == "ghost", "ghost düz kalır")
b.set_kind("primary"); check(b._grad, "tekrar mavi degrade")
w = ui.Btn(root, "X", None, kind="primary", width=12); check(not w._grad, "sabit genişlikli düğme düz kalır")
i = ui.Btn(root, "X", None, kind="primary", image="img", compound="left"); check(not i._grad, "simgeli düğme düz kalır")
clicked = []
c = ui.Btn(root, "T", lambda: clicked.append(1), kind="ghost"); c._release(SimpleNamespace(x=2, y=2)); check(clicked == [1], "tıklama komutu çalışır")

print("Arama kutusu / bölüm başlığı / menü")
var = ui.tk.StringVar()
box = ui.make_search(root, var, 20, "Ara"); check(hasattr(box, "entry"), "arama kutusu entry'yi sunar"); var.set("x"); var.set("")
check(ui.section_title(root, "Son Oynananlar") is not None, "bölüm başlığı")
check(ui.menu_style()["tearoff"] == 0 and "bg" in ui.menu_style(), "menü stili")

print("Uygulama: giriş ekranı, ana sayfa, kütüphane, mağaza")
app = appmod.App()
app.lib.items = [i for i in app.lib.items if i.kind != "game"]
app.lib.save()
lv = app.login; lv.show()
lv._draw(); check(len(lv._bg_cache) == 1, "giriş arka planı çizildi ve önbelleğe alındı")
lv._draw(); check(len(lv._bg_cache) == 1, "aynı boyutta yeniden üretilmedi")
lv.v_pw.set("admin1"); lv.v_pw2.set("admin1"); lv.do_setup(); lv.v_user.set("admin"); lv.v_pw.set("admin1"); lv.do_login()
check(app.sess.is_admin, "yönetici girişi")
app.show("home"); hv = app.views["home"]
check(hv._feat == [] and hv.hero is not None, "oyun yokken marka afişi")
hv._draw_hero(); check(True, "marka afişi çizildi")
exe = Path(tempfile.mkdtemp()) / "demo.exe"; exe.write_text("x"); 
for n in range(7):
    it = app.lib.add(core.Item(kind="game", name=f"Oyun {n}", path=str(exe), category="Aksiyon" if n % 2 else "Parti", playtime=n * 600, favorite=(n == 3)))
app.lib.items[-1].last_played = 1; app.lib.save()
app.show("home"); hv = app.views["home"]
check(1 < len(hv._feat) <= 5, f"öne çıkanlar seçildi ({len(hv._feat)})")
check(len({i.id for i in hv._feat}) == len(hv._feat), "öne çıkanlar tekrarsız")
check(hv._rot is not None, "otomatik dönüş zamanlandı")
hv._draw_slide(); check(hv.btn_play.cget("text") == "▶  OYNA", "OYNA düğmesi")
hv._set_slide(2, True); check(hv._fi == 2, "slayt seçildi")
hv._set_slide(-1); check(hv._fi == len(hv._feat) - 1, "geri sararak sona gider")
hv._set_slide(len(hv._feat)); check(hv._fi == 0, "sondan sonra başa döner")
hv._rotate(); check(hv._fi == 1 and hv._rot is not None, "zamanlayıcı bir sonraki slayta geçer ve yeniden kurulur")
old = hv._rot; hv.refresh(); check(hv._rot is not None, "yenilenince dönüş yeniden kuruldu")
hv.destroy(); check(hv._rot is None, "kapanınca zamanlayıcı iptal edildi")
app.views.pop("home", None); app.show("home")

app.show("games"); lib = app.views["games"]
g = app.lib.of_kind("game")
lib._fill_list(); n_rows = len(lib.rows); check(n_rows == len(g), "FAVORİLER başlığı eklense de tüm oyunlar listelenir")
lib.query.set("oyun 1"); check(len(lib.rows) == 1, "arama süzgeci başlıksız çalışır")
lib.query.set(""); lib._set_fav(True); check(len(lib.rows) == 1, "yalnız favoriler")
lib._set_fav(False)
lib.on_show(query="oyun 2"); check(lib.query.get() == "oyun 2", "dışarıdan arama sorgusu")
lib.on_show(query=""); 

app.show("store"); st = app.views["store"]
st.set_kind("game"); st._build_chips()
cats = {e["category"] for e in st.catalog if e.get("kind") == "game" and e.get("category")}
check(len(cats) >= 2, "mağazada birden çok oyun kategorisi var")
first = sorted(cats)[0]
st._set_cat(first); check(st.cat == first, "kategori seçildi")
st.set_kind("app"); check(st.cat == "", "tür değişince kategori sıfırlanır")

print("Duyuru: resim ekleme + tıklayınca detay")
from PIL import Image as _I
pic = Path(tempfile.mkdtemp()) / "d.png"; _I.new("RGB", (900, 500), (30, 120, 200)).save(pic)
from sizouse.notification_ui import AnnouncementDetail, AnnouncementPopup
dlg = views.AnnouncementDialog(app); dlg.v_title.set("Resimli duyuru"); dlg.txt.insert("1.0", "Merhaba")
views.filedialog.askopenfilename = lambda *a, **k: str(pic)
dlg._pick_image(); check(dlg._img_src == str(pic), "resim seçildi")
dlg._go(); it = app.announcements.all()[0]
check(it["title"] == "Resimli duyuru" and it.get("image"), "duyuru resimle yayınlandı")
from sizouse.announcements import image_path as _ip
check(_ip(it) is not None, "resim dosyası kayıtlı")
dlg = views.AnnouncementDialog(app, it); check(dlg._has_old, "düzenlerken mevcut resim bilinir")
dlg._drop_image(); dlg._go(); check(_ip(app.announcements.get(it["id"])) is None, "düzenlemede resim kaldırıldı")
dlg = views.AnnouncementDialog(app, app.announcements.get(it["id"])); dlg._pick_image(); dlg._go()
check(_ip(app.announcements.get(it["id"])) is not None, "düzenlemede yeni resim eklendi")
views.filedialog.askopenfilename = lambda *a, **k: ""
det = AnnouncementDetail(app, app.announcements.get(it["id"])); check(det._img is not None, "detay penceresi resmi gösterir")
det2 = AnnouncementDetail(app, app.announcements.add("update", "Sürüm", "x" * 1500, "Sizouse", "v1")); check(det2._img is None, "resimsiz duyuru detayı")
pop = AnnouncementPopup(app, app.l_user)
check(len(pop._thumbs) == 1, "popup kartında küçük resim var")
opened = []
import sizouse.notification_ui as _nu
_nu.AnnouncementDetail = lambda a, i: type("D", (), {"run": lambda s: opened.append(i["id"])})()
pop._open(app.announcements.get(it["id"])); check(opened == [it["id"]] and pop.closed, "karta tıklayınca panel kapanır, detay açılır")
app.show("admin"); adm = app.views["admin"]; adm._tab("announcements"); check(True, "yönetimde duyuru sekmesi (resim sütunu)")
app.quit_app()
print(f"\n{ok} kontrol geçti ✔")
