# -*- coding: utf-8 -*-
"""Otomatik güncelleme testleri (ağ gerekmez):  python tools/test_updater.py"""
import hashlib, os, re, sys, tempfile, types
from pathlib import Path

os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="szup_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sizouse import updater as U
from sizouse.core import APP_VERSION

ok = 0
def check(c, m):
    global ok
    assert c, "BAŞARISIZ: " + m
    ok += 1; print("  ✓", m)

def raises(fn, exc=Exception, contains=""):
    try: fn()
    except exc as e: return contains in str(e)
    return False

# ---- sürüm karşılaştırma
vt = U._version_tuple
check(vt("v1.27.1") > vt("1.27.0") > vt("1.9.9"), "sürüm sıralaması (1.27.1 > 1.27.0 > 1.9.9)")
check(vt("1.10.0") > vt("1.9.0"), "1.10 > 1.9 (sayısal karşılaştırma)")

# ---- GitHub yanıtı
def rel(tag="v9.0.0", assets=None, **kw):
    d = {"tag_name": tag, "body": "notlar", "html_url": "https://github.com/x/y",
         "assets": [{"name": "Sizouse.exe", "browser_download_url": "https://github.com/x/y/releases/download/v9/Sizouse.exe",
                     "digest": "sha256:ab"}] if assets is None else assets}
    d.update(kw); return d

U._read_json = lambda url: rel()
info = U.get_latest_release_info()
check(info and info["version"] == "9.0.0" and info["download_url"].endswith("Sizouse.exe"), "son sürüm bilgisi okunur")
check(U.check_latest_release()["version"] == "9.0.0", "daha yeni sürüm bulunur")
U._read_json = lambda url: rel(tag="v" + APP_VERSION)
check(U.check_latest_release() is None, "aynı sürümde güncelleme çıkmaz")
U._read_json = lambda url: rel(tag="v0.0.1")
check(U.check_latest_release() is None, "eski sürümde güncelleme çıkmaz")
U._read_json = lambda url: rel(draft=True)
check(U.get_latest_release_info() is None, "taslak sürüm yok sayılır")
U._read_json = lambda url: rel(prerelease=True)
check(U.get_latest_release_info() is None, "ön sürüm yok sayılır")
U._read_json = lambda url: rel(assets=[])
check(raises(U.check_latest_release, RuntimeError, "Sizouse.exe"), "Sizouse.exe eki yoksa açıklayıcı hata")

# ---- indirme + SHA-256
class FakeResp:
    def __init__(self, data): self.data, self.pos = data, 0; self.headers = {"Content-Length": str(len(data))}
    def read(self, n=-1):
        c = self.data[self.pos:self.pos + n]; self.pos += len(c); return c
    def __enter__(self): return self
    def __exit__(self, *a): return False

BIG = os.urandom(1_300_000)
def serve(data):
    U.urllib.request.urlopen = lambda req, timeout=0: FakeResp(data)

def release(digest, url="https://github.com/Sizouse/Sizouse/releases/download/v9/Sizouse.exe"):
    return {"download_url": url, "digest": digest}

serve(BIG)
good = "sha256:" + hashlib.sha256(BIG).hexdigest()
calls = []
p = U.download_and_stage_update(release(good), progress_callback=lambda d, t: calls.append((d, t)))
check(Path(p).stat().st_size == len(BIG) and calls and calls[-1][0] == len(BIG), "doğru dosya indirilir, ilerleme bildirilir")
os.unlink(p)
before = set(Path(tempfile.gettempdir()).glob("sizouse-update-*.exe"))
check(raises(lambda: U.download_and_stage_update(release("sha256:" + "0" * 64)), RuntimeError, "SHA-256"), "yanlış SHA-256 reddedilir")
check(set(Path(tempfile.gettempdir()).glob("sizouse-update-*.exe")) == before, "reddedilen geçici dosya silinir")
serve(b"x" * 5000)
check(raises(lambda: U.download_and_stage_update(release("")), RuntimeError, "küçük"), "çok küçük dosya reddedilir")
serve(BIG)
check(raises(lambda: U.download_and_stage_update(release(good, "https://evil.example.com/Sizouse.exe")), RuntimeError, "güvenli"),
      "GitHub dışı adres reddedilir")
check(not raises(lambda: os.unlink(U.download_and_stage_update(release(good, "https://github.com/Sizouse/Sizouse/releases/download/v9/Sizouse.exe")))),
      "github.com adresi kabul edilir")

# ---- yükseltilmiş yardımcı betik
tgt = r'C:\Program Files\Sizouse\Sizouse.exe'
src = r'C:\Users\Şükrü Çağlar\AppData\Local\Temp\sizouse-update-ab"c.exe'
vbs = U.build_update_script(4242, tgt, src, r"C:\Temp\SizouseUpdate.log", 23192078)
check(not re.search(r"@[A-Z]+@", vbs), "betikte doldurulmamış yer tutucu kalmadı")
check("pid = 4242" in vbs and "23192078" in vbs, "PID ve beklenen boyut yazıldı")
check('"C:\\Users\\Şükrü Çağlar' in vbs and 'ab""c.exe' in vbs, "Türkçe karakterli ve tırnaklı yol doğru kaçırıldı")
lines = [l.strip() for l in vbs.splitlines()]
def count(pat): return sum(1 for l in lines if re.match(pat, l))
check(count(r"If .* Then$") == count(r"End If$"), "If / End If dengeli")
check(count(r"For .* To ") == count(r"Next$"), "For / Next dengeli")
check(count(r"Sub \w+") == count(r"End Sub$"), "Sub / End Sub dengeli")
check("fso.CopyFile source, target, True" in vbs, "yeni EXE kopyalanır (taşınmaz: izinler Program Files'tan gelir)")
check("fso.MoveFile source" not in vbs, "kaynak dosya taşınmaz")
check(vbs.count("For tries = 1 To 120") == 1 and "Waiting for the EXE to be released" in vbs, "kilit açılana kadar yeniden deneme var (onefile yarışı)")
check(", 1, False" in vbs and ", 0, False" not in vbs, "yeni sürüm GÖRÜNÜR pencerede başlatılır (eskiden gizliydi)")
check('sh.Run "explorer.exe ' in vbs, "yeni sürüm yükseltmesiz (explorer ile) başlatılır")
check("Restore" in vbs and "WScript.Quit 13" in vbs and "WScript.Quit 15" in vbs, "hatada eski sürüme geri dönülür")
check("Option Explicit" in vbs and all(v in vbs.split("Dim ")[1].split("\n")[0] for v in
      ("fso", "sh", "wmi", "pid", "target", "source", "backup", "logPath", "processes", "tries", "moved")), "tüm değişkenler Dim ile bildirildi")

# ---- launch_update_helper (Windows'u taklit ederek)
check(raises(lambda: U.launch_update_helper("x"), RuntimeError, "EXE sürümünde"), "kaynak koddan çalışırken açıklayıcı hata")
import ctypes
fake_exe = Path(tempfile.mkdtemp()) / "Sizouse.exe"; fake_exe.write_bytes(b"MZ" + b"0" * 10)
staged = Path(tempfile.mkdtemp()) / "new.exe"; staged.write_bytes(os.urandom(1_200_000))
wsh = Path(tempfile.mkdtemp()) / "System32"; wsh.mkdir(); (wsh / "wscript.exe").write_bytes(b"x")
os.environ["WINDIR"] = str(wsh.parent)
sys.frozen = True; sys.executable = str(fake_exe)
seen = {}
def fake_shell(h, verb, exe, args, cwd, show):
    seen.update(verb=verb, exe=exe, args=args, cwd=cwd, show=show); return seen.get("ret", 42)
fake_shell_obj = types.SimpleNamespace(ShellExecuteW=fake_shell)
ctypes.windll = types.SimpleNamespace(shell32=fake_shell_obj)
fake_shell.restype = None
class _F:  # fonksiyon nesnesine restype atanabilsin
    def __init__(self, fn): self.fn = fn; self.restype = None
    def __call__(self, *a): return self.fn(*a)
fake_shell_obj.ShellExecuteW = _F(fake_shell)
U.launch_update_helper(str(staged))
check(seen["verb"] == "runas" and seen["show"] == 0 and seen["args"].startswith("//B //Nologo"), "UAC yükseltmesiyle gizli wscript başlatılır")
helper = Path(re.search(r'"(.*\.vbs)"', seen["args"]).group(1))
raw = helper.read_bytes()
check(raw[:2] == b"\xff\xfe", "betik BOM'lu UTF-16 yazıldı (Türkçe kullanıcı yolu güvenli)")
check(str(fake_exe) in raw.decode("utf-16"), "betik doğru hedef EXE yolunu içerir")
seen["ret"] = 5
check(raises(lambda: U.launch_update_helper(str(staged)), RuntimeError, "UAC"), "UAC reddedilirse açıklayıcı hata")
seen["ret"] = 2
check(raises(lambda: U.launch_update_helper(str(staged)), RuntimeError, "Windows kodu: 2"), "başlatma hatası kod ile bildirilir")
del sys.frozen
print(f"\n{ok} kontrol geçti ✔")
