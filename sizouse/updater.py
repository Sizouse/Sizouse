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

def launch_update_helper(staged_exe: str) -> None:
    """Elevated, hidden helper safely replaces the installed EXE and restarts it.

    A normal user cannot overwrite an executable under Program Files. This
    explicitly requests UAC elevation, waits for the current process to exit,
    swaps the EXE, verifies the copied file, and rolls back on failure.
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

    def vbs_quote(value: str) -> str:
        return '"' + str(value).replace('"', '""') + '"'

    helper = Path(tempfile.gettempdir()) / f"sizouse-update-{os.getpid()}.vbs"
    log = Path(tempfile.gettempdir()) / "SizouseUpdate.log"
    expected_size = staged.stat().st_size
    script = f"""Option Explicit
Dim fso, sh, wmi, pid, target, source, backup, logPath, processes, tries
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
Set wmi = GetObject("winmgmts:\\\\.\\root\\cimv2")
pid = {os.getpid()}
target = {vbs_quote(str(current_exe))}
source = {vbs_quote(str(staged))}
backup = target & ".previous"
logPath = {vbs_quote(str(log))}
Sub WriteLog(msg)
  On Error Resume Next
  Dim ts
  Set ts = fso.OpenTextFile(logPath, 8, True)
  ts.WriteLine Now & " " & msg
  ts.Close
End Sub
WriteLog "Updater started. Target=" & target
' The current process must exit before Windows allows replacement.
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
If fso.FileExists(backup) Then fso.DeleteFile backup, True
Err.Clear
If fso.FileExists(target) Then fso.MoveFile target, backup
If Err.Number <> 0 Then
  WriteLog "ERROR: cannot move current EXE. " & Err.Description
  Err.Clear
  WScript.Quit 12
End If
fso.MoveFile source, target
If Err.Number <> 0 Then
  WriteLog "ERROR: cannot install new EXE. " & Err.Description
  Err.Clear
  If fso.FileExists(backup) Then fso.MoveFile backup, target
  WScript.Quit 13
End If
If Not fso.FileExists(target) Then
  WriteLog "ERROR: new EXE is absent after copy."
  If fso.FileExists(backup) Then fso.MoveFile backup, target
  WScript.Quit 14
End If
If fso.GetFile(target).Size <> {expected_size} Then
  WriteLog "ERROR: new EXE size verification failed."
  fso.DeleteFile target, True
  If fso.FileExists(backup) Then fso.MoveFile backup, target
  WScript.Quit 15
End If
WriteLog "New EXE installed and size verified."
sh.Run """" & target & """", 0, False
WScript.Sleep 3000
If fso.FileExists(backup) Then fso.DeleteFile backup, True
WriteLog "Update complete; new EXE launch requested."
"""
    helper.write_text(script, encoding="utf-8")

    wscript = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "wscript.exe")
    if not os.path.isfile(wscript):
        helper.unlink(missing_ok=True)
        raise RuntimeError("Windows Script Host (wscript.exe) bulunamadı.")

    # 'runas' triggers the Windows UAC consent prompt; without this the update
    # silently fails in Program Files for standard user accounts.
    result = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", wscript, f'//B //Nologo "{helper}"',
        str(current_exe.parent), 0
    )
    if result <= 32:
        helper.unlink(missing_ok=True)
        if result == 5:
            raise RuntimeError("Güncelleme için yönetici izni gerekiyor; UAC isteği reddedildi.")
        raise RuntimeError(f"Güncelleme yardımcısı başlatılamadı (Windows kodu: {result}).")
