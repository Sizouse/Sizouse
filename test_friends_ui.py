# -*- coding: utf-8 -*-
"""Arkadaşlar sekmesi, avatarlı bildirim ve istek ekranı testi (sahte tkinter):  python tools/test_friends_ui.py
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
for _n in ("Menubutton", "Menu"): setattr(tk, _n, type(_n, (W,), {}))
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


print("Hazırlık")
app = appmod.App()
lv = app.login; lv.show()
lv.v_pw.set("admin1"); lv.v_pw2.set("admin1"); lv.v_cafe.set("Falcon Net"); lv.do_setup()
lv.v_user.set("admin"); lv.v_pw.set("admin1"); lv.do_login()
me = app.sess.current.key
for k, n in (("ahmet", "Ahmet"), ("veli", "Veli"), ("ayse", "Ayşe")):
    app.users.users[k] = {"name": n, "role": "user"}
app.users.save()

print("Arkadaşlar sekmesi")
check(("friends", "ARKADAŞLAR") in appmod.NAV, "üst menüde ARKADAŞLAR sekmesi var")
check([k for k, _ in appmod.NAV].index("friends") == [k for k, _ in appmod.NAV].index("profile") + 1, "sekme PROFİL'in yanında")
app.show("friends"); v = app.views["friends"]
check(isinstance(v, views.FriendsView) and not v.guest, "sekme açıldı, FriendsView oluştu")
app.social.data["friends"][me] = ["ahmet"]; app.social.data["friends"]["ahmet"] = [me]
v._sig = None; v.refresh(); check(True, "arkadaş listesi çizildi (kendi kartı + çevrimdışı bölümü)")
check(v._signature()[0] == ("ahmet",), "imza arkadaş listesini içerir")

print("Arkadaşlık isteği profil resmiyle")
app.social.request_friend("veli", me)
check("veli" in app.social.pending_requests(me), "veli'den istek geldi")
v._sig = None; v.refresh(); check(len(v._photos) >= 3, "istek + kendi kart + arkadaş satırları avatarla çizildi")
v.select("veli"); check(v.selected == "veli", "istek satırı seçilebilir")
v.accept("veli"); check("veli" in app.social.friends(me), "istek kabul edildi, arkadaş oldu")
app.social.request_friend("ayse", me); v.ignore("ayse")
check("ayse" not in app.social.pending_requests(me), "istek yok sayıldı")

print("Mesaj / yorum")
v.select("ahmet")
v.dm_text.set("Selam"); v.send_dm()
check(app.social.messages(me, "ahmet")[-1]["text"] == "Selam", "mesaj gönderildi")
check(len(v._dm_photos) == 1, "mesajın yanında gönderenin profil resmi var")
app.social.send("ahmet", me, "Merhaba"); v._load_dm(); check(len(v._dm_photos) == 2, "gelen mesajda gönderenin resmi var")
v.comment_text.set("Güzel profil"); v.add_comment()
check(app.social.comments("ahmet")[-1]["author"] == me, "yorum eklendi")
check(len(v.comments._photos) == 1, "yorumun yanında yazanın profil resmi var")
v.search.set("ay"); v.search_users(); check(len(v._res_photos) == 1, "arama sonucu avatarla çıktı")

print("Bildirimler avatarla")
from sizouse import notification_ui as NU
app.notifs.add(me, "message", "Ahmet", "Selam", who="ahmet")
app.notifs.add(me, "comment", "Yeni yorum", "Ahmet: Selam", who="ahmet")
app.notifs.add(me, "friend_request", "Arkadaşlık isteği", "Ayşe sana istek gönderdi.", who="ayse")
app.notifs.add(me, "support", "Destek yanıtı", "cevap")
box, parts = NU.avatar_chip(app, app, {"kind": "message", "who": "ahmet"}, 40, "#000000")
check(len(parts) == 3, "gönderen varsa avatar + rozet parçaları üretilir")
box2, parts2 = NU.avatar_chip(app, app, {"kind": "support", "who": ""}, 40, "#000000")
check(len(parts2) == 1, "gönderen yoksa eski simge kutusu")
app.toggle_notifications(); check(app._notif_popup is not None, "bildirim paneli avatarlı satırlarla açıldı")
app._notif_popup.close()
t = NU.Toast(app, app); t.show(app.notifs.items(me)[0]); t.show({"id": "", "kind": "message", "title": "x", "text": "y", "n": 1}); check(True, "bildirim kutusu (toast) avatarla / avatarsız çizildi")
fw = appmod.FriendsChatWindow(app); app.social.request_friend("ayse", me); fw.open_requests(); check(True, "eski istek penceresi avatarlı satırlarla çizildi")

print("Bildirim yönlendirme")
it = [i for i in app.notifs.items(me) if i["kind"] == "friend_request"][0]
app.open_notification(it); check(app.current == "friends", "arkadaşlık isteği bildirimi ARKADAŞLAR sekmesini açar")
check(not [i for i in app.notifs.items(me) if i["kind"] == "friend_request" and not i["read"]], "sekmeyi açınca istek bildirimleri okundu oldu")
app.show("friends", select="ahmet"); check(app.views["friends"].selected == "ahmet", "select= ile arkadaş seçilir")

print("Herkese açık profil penceresi (yeni tasarım)")
import time as _t
it0 = app.lib.items[0] if app.lib.items else None
if it0:
    app.users.users["ahmet"]["game_stats"] = {it0.id: {"playtime": 3600, "last_played": _t.time()}}
app.users.users["ahmet"]["presence"] = "Çevrimiçi"; app.users.users["ahmet"]["last_seen"] = _t.time()
app.views["friends"]._open_public_friend_profile("ahmet")
w = app._public_profiles["ahmet"]; check(isinstance(w, views.PublicProfileWindow), "profil penceresi yeni sınıfla açıldı")
check(w.b_name.cget("text") == "Ahmet" and w.h_name.cget("text") == "Ahmet", "üst şerit ve büyük başlıkta ad")
check(w.b_role.cget("text") == "Üye", "rol yazısı (Üye)")
check(len(w._photos) >= 3, "küçük + büyük + kendi profil resmi yüklendi")
if it0: check(w.b_state.cget("text").startswith("● Oynuyor"), "oynuyorsa '● Oynuyor: oyun' yazar"); check(len(w._game_photos) == 1, "oyun satırında yuvarlak simge")
app.views["friends"]._open_public_friend_profile("ahmet"); check(len(app._public_profiles) == 1, "aynı kişi için tek pencere")
w.v_comment.set("Selam Ahmet"); w._placeholder = False; w._send()
check(app.social.comments("ahmet")[-1]["text"] == "Selam Ahmet", "profil penceresinden yorum gönderildi")
for i in range(12): app.social.comment(me, "ahmet", f"yorum {i}")
w.refresh(); w._go(1); check(w.list.page == 1 and w.page_lb.cget("text") == "2", "‹ ile eski yorum sayfasına geçildi")
w._go(-1); check(w.list.page == 0, "› ile yeni sayfaya dönüldü")
w._toggle_all(); check(w.list.show_all, "'Tüm yorumları görüntüle' hepsini açar")
adm = app.users.users[me]; w2 = views.PublicProfileWindow(app, me); check(w2.b_role.cget("text") == "Yönetici", "yönetici rolü yazısı")
w._close(); check("ahmet" not in app._public_profiles, "pencere kapanınca kayıt silindi")

print("\nTÜM ARKADAŞLAR SEKMESİ TESTLERİ GEÇTİ (%d kontrol)" % ok)
