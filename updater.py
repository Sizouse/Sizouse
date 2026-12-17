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

def check_latest_release() -> dict[str, Any] | None:
    from .core import APP_VERSION
    release = _read_json(RELEASE_API)
    if release.get("draft") or release.get("prerelease"):
        return None
    tag = str(release.get("tag_name") or "").strip()
    remote_version = tag.lstrip("vV")
    if not remote_version or _version_tuple(remote_version) <= _version_tuple(APP_VERSION):
        return None
    assets = release.get("assets") or []
    asset = next((a for a in assets if str(a.get("name", "")).lower() == ASSET_NAME.lower()), None)
    if not asset or not asset.get("browser_download_url"):
        raise RuntimeError(f"GitHub sürümünde {ASSET_NAME} dosyası bulunamadı. Derleme çıktısını bu adla Release dosyası olarak ekleyin.")
    return {"version": remote_version, "tag": tag, "notes": str(release.get("body") or ""),
            "download_url": str(asset["browser_download_url"]), "digest": str(asset.get("digest") or "")}

def download_and_stage_update(release: dict[str, Any]) -> str:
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
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk: break
                out.write(chunk); digest.update(chunk)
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
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Otomatik güncelleme yalnızca kurulu EXE sürümünde kullanılabilir.")
    current_exe = Path(sys.executable).resolve()
    staged = Path(staged_exe).resolve()
    if not staged.is_file(): raise RuntimeError("İndirilen güncelleme dosyası bulunamadı.")
    script = r'''
param([string]$Source, [string]$Target, [int]$ParentPid)
$ErrorActionPreference = "Stop"
try {
    Wait-Process -Id $ParentPid -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 700
    if (!(Test-Path -LiteralPath $Source)) { throw "İndirilen dosya bulunamadı." }
    $backup = "$Target.previous"
    if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Force }
    if (Test-Path -LiteralPath $Target) { Move-Item -LiteralPath $Target -Destination $backup -Force }
    try {
        Move-Item -LiteralPath $Source -Destination $Target -Force
        Start-Process -FilePath $Target -WorkingDirectory (Split-Path -Parent $Target)
        Start-Sleep -Seconds 3
        if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Force }
    } catch {
        if (Test-Path -LiteralPath $Target) { Remove-Item -LiteralPath $Target -Force }
        if (Test-Path -LiteralPath $backup) { Move-Item -LiteralPath $backup -Destination $Target -Force }
        throw
    }
} catch {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show("Sizouse güncellemesi tamamlanamadı:`n$($_.Exception.Message)", "Sizouse Güncellemesi", "OK", "Error") | Out-Null
}
'''
    helper = Path(tempfile.gettempdir()) / f"sizouse-update-{os.getpid()}.ps1"
    helper.write_text(script, encoding="utf-8-sig")
    args = f'-NoProfile -ExecutionPolicy Bypass -File "{helper}" -Source "{staged}" -Target "{current_exe}" -ParentPid {os.getpid()}'
    subprocess.Popen(["powershell.exe", "-NoProfile", "-Command",
        f'Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList \'{args}\''],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
