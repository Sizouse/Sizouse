# -*- coding: utf-8 -*-
"""Üst menü + MAĞAZA alt menüsü testi (gerçek Tk gerekir):  python tools/test_nav_submenu.py"""
import os, sys, tempfile, time
from pathlib import Path

os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="sznav_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sizouse import app as A

ok = 0
def check(c, m):
    global ok
    assert c, "BAŞARISIZ: " + m
    ok += 1; print("  ✓", m)

app = A.App(); app._assets_started = True
def pump(n=10):
    for _ in range(n): app.update(); time.sleep(0.02)
app.geometry("1250x800+0+0"); pump(10)

check([k for k, _ in A.NAV] == ["profile", "friends", "store", "community", "support", "admin"], "üst menüde Ana Sayfa ve Oyunlar yok")
check("home" not in app.nav and "games" not in app.nav, "nav çubuğunda home/games sekmesi yok")
check([t for _, t in A.STORE_DROPDOWN] == ["Ana Sayfa", "Oyunlar", "Mağaza"], "MAĞAZA alt menüsü: Ana Sayfa, Oyunlar, Mağaza")

lv = app.login
lv.v_cafe.set("Falcon"); lv.v_pw.set("1234"); lv.v_pw2.set("1234"); lv.do_setup()
lv.v_user.set("admin"); lv.v_pw.set("1234"); lv.do_login(); pump()
check(app.current == "home", "girişte Ana Sayfa açılır")
check(A.NAV_PARENT.get(app.current) == "store", "Ana Sayfa'dayken MAĞAZA sekmesi vurgulu")

# alt menüyü aç, Oyunlar'ı seç
app._dd_open("store"); pump()
check(app._dd_alive() and app._dd_menu == "store", "MAĞAZA alt menüsü açıldı")
app._dd_pick("@games"); pump()
check(app.current == "games" and not app._dd_alive(), "Oyunlar seçilince açıldı, menü kapandı")
app._dd_open("store"); app._dd_pick("@home"); pump(); check(app.current == "home", "Ana Sayfa seçilince açıldı")
app._dd_open("store"); app._dd_pick("@store"); pump(); check(app.current == "store", "Mağaza seçilince açıldı")

# profil menüsü hâlâ çalışır; menüler birbirinin yerine geçer
app._dd_open("profile"); check(app._dd_menu == "profile" and app._dd_alive(), "PROFİL alt menüsü açıldı")
app._dd_open("store"); check(app._dd_menu == "store" and app._dd_alive(), "MAĞAZA'ya geçince menü değişti")
app._dd_close(); check(not app._dd_alive(), "menü kapandı")

# misafir: profil menüsü kapalı, mağaza menüsü (Ana Sayfa/Oyunlar'a tek yol) açık
app.end_session("x"); pump()
lv.do_guest(); pump()
check(app.sess.current and app.sess.current.role == "guest", "misafir girişi")
app._dd_open("profile"); check(not app._dd_alive(), "misafire PROFİL menüsü açılmaz")
app._dd_open("store"); check(app._dd_alive(), "misafire MAĞAZA menüsü açılır")
app._dd_pick("@games"); pump(); check(app.current == "games", "misafir Oyunlar'a ulaşır")
app.destroy()
print(f"\n{ok} kontrol geçti ✔")
