# -*- coding: utf-8 -*-
"""GitHub Releases tabanlı Sizouse güncelleme denetleyicisi."""
from __future__ import annotations
import hashlib, json, os, re, subprocess, sys, tempfile, urllib.request
from pathlib import Path
from typing import Any

GITHUB_OWNER = "sizouse"
GITHUB_REPOSITORY = "Sizouse"
RELEASE_API = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPOSITORY}/releases/latest"
ASSET_NAME = "Sizouse.exe"
USER_AGENT = "Sizouse-Updater/1.0"

def _version_tuple(value: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(value))
    return tuple(int(x) for x in nums[:6]) or (0,)

def _read_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urllib.request.urlopen(req, timeout=12) as response:
        return json.loads(response.read().decode("utf-8"))

def get_latest_release_info() -> dict[str, Any] | None:
    """En son yayınlanan kararlı GitHub sürümünü sürüm farkından bağımsız döndürür."""
    release = _read_json(RELEASE_API)
    if release.get("draft") or release.get("prerelease"):
        return None
    tag = str(release.get("tag_name") or "").strip()
    remote_version = tag.lstrip("vV")
    if not remote_version:
        return None
    assets = release.get("assets") or []
    asset = next((a for a in assets if str(a.get("name", "")).lower() == ASSET_NAME.lower()), None)
    return {"version": remote_version, "tag": tag, "notes": str(release.get("body") or ""),
            "download_url": str((asset or {}).get("browser_download_url") or ""),
            "digest": str((asset or {}).get("digest") or ""),
            "html_url": str(release.get("html_url") or "")}


def check_latest_release() -> dict[str, Any] | None:
    """Yalnızca kurulu sürümden daha yeni ve indirilebilir bir sürüm varsa döndürür."""
    from .core import APP_VERSION
    release = get_latest_release_info()
    if not release or _version_tuple(release["version"]) <= _version_tuple(APP_VERSION):
        return None
    if not release.get("download_url"):
        raise RuntimeError(f"GitHub sürümünde {ASSET_NAME} dosyası bulunamadı. Derleme çıktısını bu adla Release dosyası olarak ekleyin.")
    return release


def publish_release_with_gh(tag: str, title: str, notes: str, assets: list[str]) -> str:
    """Kurucunun GitHub CLI oturumuyla Release oluşturur; token uygulamaya gömülmez."""
    import shutil
    from .core import APP_VERSION

    tag = str(tag or "").strip()
    if not re.fullmatch(r"v?\d+(?:\.\d+){1,3}", tag):
        raise ValueError("Sürüm etiketi 1.20.6 veya v1.20.6 biçiminde olmalı.")
    version = tag.lstrip("vV")
    if _version_tuple(version) <= _version_tuple(APP_VERSION):
        raise ValueError(f"Yeni sürüm, bu derlemenin sürümü olan {APP_VERSION} değerinden büyük olmalı.")
    if not title.strip():
        raise ValueError("Release başlığı boş olamaz.")
    if not notes.strip():
        raise ValueError("Kullanıcılara gösterilecek sürüm notlarını yazın.")
    paths = [str(Path(x).resolve()) for x in assets if x]
    if not paths or not any(Path(x).name.lower() == ASSET_NAME.lower() for x in paths):
        raise ValueError(f"Güncelleme için {ASSET_NAME} dosyası zorunludur.")
    missing = [x for x in paths if not Path(x).is_file()]
    if missing:
        raise FileNotFoundError("Dosya bulunamadı: " + ", ".join(missing))
    gh = shutil.which("gh")
    if not gh:
        raise RuntimeError("GitHub CLI (gh) bulunamadı. https://cli.github.com/ adresinden kurun ve terminalde 'gh auth login' çalıştırın.")

    def run(args: list[str]) -> subprocess.CompletedProcess:
        result = subprocess.run([gh, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if result.returncode:
            detail = (result.stderr or result.stdout or "Bilinmeyen GitHub CLI hatası").strip()
            raise RuntimeError(detail)
        return result

    account = run(["api", "user", "--jq", ".login"]).stdout.strip().lower()
    if account != GITHUB_OWNER:
        raise PermissionError(f"Yayınlama yalnızca GitHub kurucusu '{GITHUB_OWNER}' hesabıyla yapılabilir. Aktif GitHub hesabı: {account or 'bilinmiyor'}")
    result = run(["release", "create", tag, *paths, "--repo", f"{GITHUB_OWNER}/{GITHUB_REPOSITORY}",
                  "--title", title.strip(), "--notes", notes.strip(), "--target", "main", "--latest"])
    return result.stdout.strip() or f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPOSITORY}/releases/tag/{tag}"

def download_and_stage_update(release: dict[str, Any], progress_callback=None) -> str:
    url = str(release.get("download_url") or "")
    if not (url.startswith("https://github.com/") or url.startswith("https://objects.githubusercontent.com/")):
        raise RuntimeError("Güncelleme adresi güvenli bir GitHub HTTPS adresi değil.")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    fd, name = tempfile.mkstemp(prefix="sizouse-update-", suffix=".exe")
    os.close(fd)
    target = Path(name)
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(req, timeout=90) as response, target.open("wb") as out:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            if progress_callback:
                progress_callback(done, total)
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if progress_callback:
                    progress_callback(done, total)
        expected = str(release.get("digest") or "")
        if expected.startswith("sha256:") and digest.hexdigest().lower() != expected[7:].lower():
            raise RuntimeError("İndirilen dosyanın SHA-256 doğrulaması başarısız.")
        if target.stat().st_size < 1024 * 1024:
            raise RuntimeError("İndirilen dosya beklenenden küçük; dosya reddedildi.")
        return str(target)
    except Exception:
        target.unlink(missing_ok=True)
        raise

UPDATE_LOG = Path(tempfile.gettempdir()) / "SizouseUpdate.log"


def log_update_event(message: str) -> None:
    r"""Güncelleme sorunlarını sessizce yutmak yerine %TEMP%\SizouseUpdate.log dosyasına yazar."""
    try:
        from datetime import datetime
        with UPDATE_LOG.open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}\n")
    except OSError:
        pass


def _vbs_quote(value: str) -> str:
    return '"' + str(value).replace('"', '""') + '"'


# NOT: Şablon ham (raw) metindir; yer tutucular @AD@ biçimindedir (f-string kaçış karmaşasından kaçınmak için).
_UPDATE_VBS = r'''Option Explicit
Dim fso, sh, wmi, pid, target, source, backup, logPath, processes, tries, moved
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
Set wmi = GetObject("winmgmts:\\.\root\cimv2")
pid = @PID@
target = @TARGET@
source = @SOURCE@
backup = target & ".previous"
logPath = @LOG@

Sub WriteLog(msg)
  On Error Resume Next
  Dim ts
  Set ts = fso.OpenTextFile(logPath, 8, True)
  ts.WriteLine Now & " " & msg
  ts.Close
End Sub

Sub Restore()
  On Error Resume Next
  If fso.FileExists(target) Then fso.DeleteFile target, True
  If fso.FileExists(backup) Then fso.MoveFile backup, target
  WriteLog "Rolled back to the previous EXE."
End Sub

WriteLog "Updater started. Target=" & target

' 1) Calisan Sizouse sureci kapanana kadar bekle.
For tries = 1 To 240
  Set processes = wmi.ExecQuery("SELECT ProcessId FROM Win32_Process WHERE ProcessId=" & pid)
  If processes.Count = 0 Then Exit For
  WScript.Sleep 500
Next
If processes.Count <> 0 Then
  WriteLog "ERROR: old process did not exit before timeout."
  WScript.Quit 10
End If
If Not fso.FileExists(source) Then
  WriteLog "ERROR: staged update file is missing."
  WScript.Quit 11
End If

On Error Resume Next

' 2) PyInstaller tek-dosya (onefile) surumunde ust surec, alt surec kapandiktan sonra da bir sure EXE'yi kilitli
'    tutar (gecici klasoru temizler). Bu yuzden EXE'yi yedege tasimayi kilit acilana kadar yeniden dene.
moved = False
For tries = 1 To 120
  Err.Clear
  If fso.FileExists(backup) Then fso.DeleteFile backup, True
  Err.Clear
  fso.MoveFile target, backup
  If Err.Number = 0 Then
    moved = True
    Exit For
  End If
  WriteLog "Waiting for the EXE to be released (try " & tries & "): " & Err.Description
  WScript.Sleep 500
Next
If Not moved Then
  WriteLog "ERROR: cannot move the current EXE after retries."
  WScript.Quit 12
End If

' 3) KOPYALA (tasima degil): yeni dosya Program Files klasorunun izinlerini devralir; boylece diger Windows
'    kullanicilari da calistirabilir. (Tasima, gecici klasordeki kisitli izinleri de getirirdi.)
Err.Clear
fso.CopyFile source, target, True
If Err.Number <> 0 Then
  WriteLog "ERROR: cannot install new EXE. " & Err.Description
  Err.Clear
  Restore
  WScript.Quit 13
End If
If Not fso.FileExists(target) Then
  WriteLog "ERROR: new EXE is absent after copy."
  Restore
  WScript.Quit 14
End If
If fso.GetFile(target).Size <> @SIZE@ Then
  WriteLog "ERROR: new EXE size verification failed."
  Restore
  WScript.Quit 15
End If
WriteLog "New EXE installed and size verified."
fso.DeleteFile source, True
Err.Clear

' 4) Yeni surumu GORUNUR pencerede ve normal (yukseltilmemis) kullanici olarak baslat.
'    explorer.exe uzerinden acmak, UAC yukseltmesini birakir; kullanici verileri dogru profilde kalir.
sh.Run "explorer.exe """ & target & """", 1, False
If Err.Number <> 0 Then
  WriteLog "explorer launch failed (" & Err.Description & "); starting directly."
  Err.Clear
  sh.Run """" & target & """", 1, False
End If
WScript.Sleep 4000
If fso.FileExists(backup) Then fso.DeleteFile backup, True
WriteLog "Update complete; new EXE launch requested."
'''


def build_update_script(pid: int, target: str, source: str, log: str, expected_size: int) -> str:
    """Yükseltilmiş VBScript yardımcısının metnini üretir (ayrı fonksiyon: Windows dışında da test edilebilir)."""
    return (_UPDATE_VBS.replace("@PID@", str(int(pid))).replace("@TARGET@", _vbs_quote(target))
            .replace("@SOURCE@", _vbs_quote(source)).replace("@LOG@", _vbs_quote(log))
            .replace("@SIZE@", str(int(expected_size))))


def launch_update_helper(staged_exe: str) -> None:
    """Yükseltilmiş, gizli bir yardımcı kurulu EXE'yi güvenle değiştirir ve yeniden başlatır.

    Program Files altındaki EXE'yi normal kullanıcı değiştiremez; bu yüzden UAC yükseltmesi istenir.
    Yardımcı, çalışan süreç kapanana kadar bekler, EXE'yi yedekler (kilit açılana kadar yeniden dener),
    yenisini KOPYALAR, boyutu doğrular, hata olursa eski sürüme geri döner ve yeni sürümü görünür pencerede başlatır.
    """
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Otomatik güncelleme yalnızca kurulu EXE sürümünde kullanılabilir.")

    current_exe = Path(sys.executable).resolve()
    staged = Path(staged_exe).resolve()
    if not staged.is_file():
        raise RuntimeError("İndirilen güncelleme dosyası bulunamadı.")
    if staged.stat().st_size < 1024 * 1024:
        raise RuntimeError("İndirilen EXE dosyası eksik veya bozuk görünüyor.")

    import ctypes

    helper = Path(tempfile.gettempdir()) / f"sizouse-update-{os.getpid()}.vbs"
    script = build_update_script(os.getpid(), str(current_exe), str(staged), str(UPDATE_LOG), staged.stat().st_size)
    helper.write_text(script, encoding="utf-16")  # BOM li UTF-16: Türkçe karakterli kullanıcı yolları WSH tarafından doğru okunur
    log_update_event(f"Yardımcı başlatılıyor: {helper} (hedef: {current_exe})")

    wscript = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "wscript.exe")
    if not os.path.isfile(wscript):
        helper.unlink(missing_ok=True)
        raise RuntimeError("Windows Script Host (wscript.exe) bulunamadı.")

    # 'runas' Windows UAC onay penceresini açar; standart kullanıcı hesaplarında bu olmadan güncelleme sessizce başarısız olur.
    shell_execute = ctypes.windll.shell32.ShellExecuteW
    shell_execute.restype = ctypes.c_void_p  # HINSTANCE: 64 bit'te int'e kırpılmasın
    result = int(shell_execute(None, "runas", wscript, f'//B //Nologo "{helper}"', str(current_exe.parent), 0) or 0)
    if result <= 32:
        helper.unlink(missing_ok=True)
        log_update_event(f"ShellExecute başarısız, kod {result}")
        if result == 5:
            raise RuntimeError("Güncelleme için yönetici izni gerekiyor; UAC isteği reddedildi.")
        raise RuntimeError(f"Güncelleme yardımcısı başlatılamadı (Windows kodu: {result}).")
