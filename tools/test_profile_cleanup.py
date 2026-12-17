# -*- coding: utf-8 -*-
"""v1.27.2: profil çerçevesi sistemi kaldırıldı; eski seçimler veriden temizlenir.  python tools/test_profile_cleanup.py"""
import json, os, re, sys, tempfile
from pathlib import Path

home = tempfile.mkdtemp(prefix="szprof_")
os.environ["SIZOUSE_HOME"] = home
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
ok = 0
def check(c, m):
    global ok; assert c, "BAŞARISIZ: " + m; ok += 1; print("  ✓", m)

print("Kaynak kodda çerçeve sistemi kalmadı")
src = {p.name: p.read_text("utf-8") for p in (ROOT / "sizouse").glob("*.py")}
for word in ("_open_profile_frame_menu", "_set_profile_frame", "_apply_profile_frame", "avatar_frame", "PROFİL ÇERÇEVESİ"):
    check(not any(word in t for t in src.values()), f"'{word}' hiçbir dosyada yok")
users_py = [n for n, t in src.items() if "profile_frame_style" in t]
check(users_py == ["core.py"], "profile_frame_style yalnızca core.py'deki temizlikte geçiyor")
check("PROFİL ARKA PLANINI DEĞİŞTİR" not in src["views.py"] and "profile_bg_button" in src["views.py"],
      "uzun arka plan düğmesi yok; küçük köşe düğmesi var")
m = re.search(r'profile_bg_button = Btn\(hero, "([^"]+)".*?size=(\d+), padx=(\d+), pady=(\d+)', src["views.py"], re.S)
check(m and len(m.group(1)) <= 16 and int(m.group(2)) <= 8, "düğme kısa yazılı ve küçük puntolu")
check("place(relx=1.0, rely=1.0, anchor=\"se\"" in src["views.py"], "düğme afişin sağ alt köşesine yerleşir")

print("Eski çerçeve seçimi veriden silinir")
(Path(home) / "users.json").write_text(json.dumps({"users": {
    "ali": {"name": "Ali", "salt": "s", "hash": "h", "role": "user", "profile_frame_style": "gold", "profile_background": "x.png"},
    "veli": {"name": "Veli", "salt": "s", "hash": "h", "role": "user"}}}), "utf-8")
from sizouse.core import UserStore, APP_VERSION
st = UserStore()
check("profile_frame_style" not in st.users["ali"], "kayıtlı çerçeve seçimi silindi")
check(st.users["ali"]["profile_background"] == "x.png", "profil arka planı korundu")
st.save()
check("profile_frame_style" not in (Path(home) / "users.json").read_text("utf-8"), "temizlik diske de yazıldı")
check(APP_VERSION == "1.27.2", f"sürüm 1.27.2 (şu an {APP_VERSION})")
notes = ROOT / "SURUM_NOTLARI_1.27.2.txt"
check(notes.exists() and "çerçeve" in notes.read_text("utf-8").lower(), "Yayinla.bat'ın istediği sürüm notları dosyası var")
print(f"\nTÜM PROFİL TEMİZLİĞİ TESTLERİ GEÇTİ ({ok} kontrol)")
