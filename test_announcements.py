# -*- coding: utf-8 -*-
"""Duyuru deposu ve megafon simgesi testi (arayüz gerekmez):  python tools/test_announcements.py"""
import os, sys, tempfile, time
from pathlib import Path

os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="szann_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sizouse import announcements as A, imaging, notifications as N

ok = 0
def check(c, m):
    global ok; assert c, "BAŞARISIZ: " + m; ok += 1; print("  ✓", m)

print("Duyuru deposu")
st = A.AnnouncementStore()
check(st.all() == [] and st.unseen_count("ali") == 0, "başlangıçta duyuru yok")
a = st.add("announcement", "  Bakım   var ", "Gece 03:00'te kapalı.", "Sizouse")
check(a["title"] == "Bakım var" and st.unseen_count("ali") == 1 and st.unseen_count("veli") == 1, "duyuru eklendi, herkes için görülmemiş")
u = st.add("update", "Yeni sürüm", "Hata düzeltmeleri.", "Sizouse", version="v1.20.0")
check(A.kind_label(u) == "GÜNCELLEME  v1.20.0" and A.kind_label(a) == "DUYURU", "tür etiketi (güncellemede sürüm görünür)")
check(st.all()[0]["id"] == u["id"], "yeniden eskiye sıralı")
p = st.add("announcement", "Sabit", "", "Sizouse", pinned=True)
check(st.all()[0]["id"] == p["id"], "sabitlenen duyuru en üstte")
try:
    st.add("announcement", "   ", "x", "Sizouse"); check(False, "boş başlık reddedilmeli")
except ValueError:
    check(True, "boş başlık reddedildi")
long = st.add("announcement", "x" * 300, "y" * 5000, "Sizouse")
check(len(long["title"]) == A.TITLE_MAX and len(long["body"]) == A.BODY_MAX, "başlık ve mesaj sınırlandı")
check(A.kind_color("bilinmeyen") == A.kind_color("announcement"), "bilinmeyen tür duyuru gibi çizilir")

print("Görüldü bilgisi")
check(st.mark_seen("ali", [a["id"]]) == 1 and st.unseen_count("ali") == 3 and st.unseen_count("veli") == 4, "görüldü yalnızca o kullanıcı için")
check(st.mark_seen("ali", [a["id"]]) == 0, "aynı duyuru ikinci kez sayılmaz")
check(st.mark_seen("ali") == 3 and st.unseen_count("ali") == 0, "tümü görüldü")
check(st.mark_seen("misafir", None, guest=True) == 4 and st.unseen_count("misafir", True) == 0, "misafir görüldüsü bellekte")
st2 = A.AnnouncementStore()
check(st2.unseen_count("ali") == 0 and st2.unseen_count("misafir", True) == 4, "kullanıcı görüldüsü kalıcı, misafirinki oturumluk")

print("Düzenle / sil / yeniden yükleme")
check(st2.update(u["id"], "announcement", "Düzeltildi", "yeni metin", "v9", True) and st2.get(u["id"])["title"] == "Düzeltildi", "duyuru düzenlendi")
time.sleep(0.02)
check(st.reload_if_changed() and st.get(u["id"])["pinned"] is True, "başka işlemin değişikliği reload_if_changed ile alındı")
check(not st.reload_if_changed(), "değişiklik yoksa yeniden yükleme yok")
check(st2.remove(a["id"]) and st2.get(a["id"]) is None and not st2.remove(a["id"]), "duyuru silindi")
check(a["id"] not in st2.seen.get("ali", []), "silinen duyurunun görüldü kaydı temizlendi")
f = st2._f.path; f.write_text("{bozuk", "utf-8"); time.sleep(0.02)
check(st2.reload_if_changed() and st2.all() == [], "bozuk dosya çökmeden boş liste verir")
n = A.MAX_ITEMS
st3 = A.AnnouncementStore(name="kalabalik.json")
for i in range(n + 15): st3.add("announcement", f"d{i}", "", "x")
check(len(st3.all()) == n, f"en çok {n} duyuru saklanır")

print("Bildirim türü ve ses")
check("announcement" in N.KINDS and "announcement" in N.RECIPES, "duyuru bildirim türü ve ses tarifi tanımlı")
check(len(N.synth_wav("announcement", 70)) > 1000, "duyuru sesi üretildi")

print("Megafon simgesi")
for cnt, hov in ((0, False), (3, False), (12, True)):
    im = imaging.make_megaphone(36, cnt, hov)
    check(im.size == (36, 36) and im.mode == "RGBA" and im.getbbox() is not None, f"megafon 36px (sayı={cnt}, hover={hov}) çizildi")
a0, a3 = imaging.make_megaphone(36, 0), imaging.make_megaphone(36, 3)
check(a0.tobytes() != a3.tobytes(), "rozet görünür")
print(f"\nTüm {ok} kontrol geçti.")
print("Duyuru resmi")
from PIL import Image
src = Path(os.environ["SIZOUSE_HOME"]) / "big.png"
Image.new("RGBA", (3000, 1500), (200, 40, 40, 128)).save(src)
im = st.add("announcement", "Resimli", "metin", "Sizouse", image_src=str(src))
ip = A.image_path(im)
check(ip is not None and ip.exists() and max(Image.open(ip).size) == A.IMAGE_MAX_PX, "resim küçültülüp kaydedildi (JPEG, en çok 1280 px)")
check(A.image_path(a) is None, "resimsiz duyurunun resmi yok")
bad = Path(os.environ["SIZOUSE_HOME"]) / "bad.png"; bad.write_text("resim degil")
try:
    st.add("announcement", "Bozuk", "x", "Sizouse", image_src=str(bad)); check(False, "bozuk resim reddedilmeli")
except ValueError:
    check(True, "bozuk resim reddedildi")
check(all(i["title"] != "Bozuk" for i in st.all()), "bozuk resimle duyuru eklenmedi")
old = ip
src2 = Path(os.environ["SIZOUSE_HOME"]) / "b.jpg"; Image.new("RGB", (400, 200), (10, 90, 200)).save(src2)
st.update(im["id"], "announcement", "Resimli", "metin", image_src=str(src2))
check(not old.exists() and A.image_path(st.get(im["id"])) is not None, "resim değişince eskisi silindi")
st.update(im["id"], "announcement", "Resimli", "metin")
check(A.image_path(st.get(im["id"])) is not None, "resim seçilmezse mevcut korunur")
cur = A.image_path(st.get(im["id"]))
st.update(im["id"], "announcement", "Resimli", "metin", clear_image=True)
check(A.image_path(st.get(im["id"])) is None and not cur.exists(), "resim kaldırılınca dosya da silinir")
im2 = st.add("announcement", "Resimli2", "m", "Sizouse", image_src=str(src2)); p2 = A.image_path(im2)
st.remove(im2["id"]); check(not p2.exists(), "duyuru silinince resmi de silinir")
check(A.image_path({"image": "../x.jpg"}) is None, "yol gezinmesi (../) engellendi")
st2 = A.AnnouncementStore(); check(st2.get(im["id"]) is not None, "resimli duyuru diskten geri yüklenir")


