# -*- coding: utf-8 -*-
"""Sizouse Kurulum Sihirbazı (Windows 10/11).

SizouseKurulum.exe olarak derlenir. İçinde Sizouse.exe taşır; Program Files'a kurar,
kısayolları ve "Uygulamalar ve özellikler" kaydını oluşturur. Kurulumdan sonra
kurulum klasöründe Kaldir.exe (bu programın kopyası) bulunur ve --uninstall ile kaldırır.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP = "Sizouse"
VERSION = "1.20.4"
PUBLISHER = "Sizouse"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Sizouse"
NO_WINDOW = 0x08000000

BG, PANEL, PANEL2, LINE = "#07090f", "#0d1220", "#131b30", "#1b2742"
ACCENT, ACCENT_H, TEXT, MUTED, OK, DANGER = "#1f6bff", "#3b82ff", "#ffffff", "#8a96b0", "#2ecc71", "#ff4d5e"
FONT = "Segoe UI"


def res(rel: str) -> Path:
    base = getattr(sys, "_MEIPASS", None)
    return (Path(base) if base else Path(__file__).resolve().parent.parent / "build_payload") / rel


def ps(script: str, **env: str) -> None:
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        env={**os.environ, **env}, creationflags=NO_WINDOW, timeout=60, check=True, capture_output=True,
    )


def make_lnk(lnk: Path, target: Path, workdir: Path) -> None:
    lnk.parent.mkdir(parents=True, exist_ok=True)
    ps("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:L);$s.TargetPath=$env:T;"
       "$s.WorkingDirectory=$env:W;$s.IconLocation=$env:T;$s.Save()",
       L=str(lnk), T=str(target), W=str(workdir))


def shell_folder(name: str) -> Path:
    out = subprocess.run(["powershell", "-NoProfile", "-Command", f"[Environment]::GetFolderPath('{name}')"],
                         capture_output=True, text=True, creationflags=NO_WINDOW, timeout=20).stdout.strip()
    return Path(out)


def desktop() -> Path:
    try:
        return shell_folder("CommonDesktopDirectory")
    except Exception:  # noqa: BLE001
        return Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop"


def start_menu() -> Path:
    return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


# --------------------------------------------------------------------------- kurulum / kaldırma
def install(dest: Path, desk: bool, menu: bool, log) -> Path:
    import winreg

    dest.mkdir(parents=True, exist_ok=True)
    log("Dosyalar kopyalanıyor…")
    exe = dest / "Sizouse.exe"
    shutil.copy2(res("Sizouse.exe"), exe)
    shutil.copy2(res("sizouse.ico"), dest / "sizouse.ico")
    uninst = dest / "Kaldir.exe"
    shutil.copy2(sys.executable, uninst)
    if desk:
        log("Masaüstü kısayolu oluşturuluyor…")
        make_lnk(desktop() / "Sizouse.lnk", exe, dest)
    if menu:
        log("Başlat Menüsü kısayolu oluşturuluyor…")
        make_lnk(start_menu() / "Sizouse" / "Sizouse.lnk", exe, dest)
    log("Windows kaydı yazılıyor…")
    size_kb = int(sum(f.stat().st_size for f in dest.iterdir() if f.is_file()) / 1024)
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, REG_KEY, 0, winreg.KEY_WRITE) as k:
        for name, val in (("DisplayName", "Sizouse"), ("DisplayVersion", VERSION), ("Publisher", PUBLISHER),
                          ("InstallLocation", str(dest)), ("DisplayIcon", str(exe)),
                          ("UninstallString", f'"{uninst}" --uninstall')):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)
    log("Tamamlandı.")
    return exe


def uninstall() -> None:
    import winreg

    dest = Path(sys.executable).resolve().parent
    for p in (desktop() / "Sizouse.lnk", start_menu() / "Sizouse" / "Sizouse.lnk"):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        (start_menu() / "Sizouse").rmdir()
    except OSError:
        pass
    try:
        winreg.DeleteKey(winreg.HKEY_LOCAL_MACHINE, REG_KEY)
    except OSError:
        pass
    # çalışan Kaldir.exe kendini silemez: kısa gecikmeyle cmd silsin
    subprocess.Popen(f'cmd /c ping -n 3 127.0.0.1 >nul & rmdir /s /q "{dest}"', creationflags=NO_WINDOW, shell=True)


# --------------------------------------------------------------------------- arayüz
class Wizard(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Sizouse Kurulum")
        self.configure(bg=BG)
        self.geometry("640x460")
        self.resizable(False, False)
        try:
            self.iconbitmap(str(res("sizouse.ico")))
        except tk.TclError:
            pass
        self.logo = None
        try:
            from PIL import Image, ImageTk

            self.logo = ImageTk.PhotoImage(Image.open(res("logo_s.png")).convert("RGBA").resize((150, 150), Image.Resampling.LANCZOS))
        except Exception:  # noqa: BLE001
            pass
        self.dest = tk.StringVar(value=str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Sizouse"))
        self.v_desk, self.v_menu, self.v_run = tk.BooleanVar(value=True), tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        self.exe: Path | None = None
        self.frame = tk.Frame(self, bg=BG)
        self.frame.pack(fill="both", expand=True)
        self.page_welcome()

    def clear(self) -> None:
        for w in self.frame.winfo_children():
            w.destroy()

    def lbl(self, text: str, size: int = 10, bold: bool = False, color: str = TEXT, **kw) -> tk.Label:
        return tk.Label(self.frame, text=text, bg=BG, fg=color, font=(FONT, size, "bold" if bold else "normal"), **kw)

    def btn(self, parent, text: str, cmd, primary: bool = True) -> tk.Label:
        b = tk.Label(parent, text=text, bg=ACCENT if primary else PANEL2, fg=TEXT, font=(FONT, 10, "bold"),
                     padx=22, pady=9, cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(bg=ACCENT_H if primary else LINE))
        b.bind("<Leave>", lambda e: b.configure(bg=ACCENT if primary else PANEL2))
        return b

    def page_welcome(self) -> None:
        self.clear()
        if self.logo:
            tk.Label(self.frame, image=self.logo, bg=BG).pack(pady=(26, 6))
        self.lbl("SIZOUSE", 26, True).pack()
        self.lbl(f"Kurulum Sihirbazı  •  v{VERSION}", 10, color=MUTED).pack(pady=(0, 14))
        self.lbl("Oyun ve uygulama başlatıcınızı bu bilgisayara kuracaksınız.\nWindows 10 / 11 ile uyumludur.",
                 11, color=TEXT, justify="center").pack(pady=6)
        self.btn(self.frame, "DEVAM  ›", self.page_options).pack(pady=24)

    def page_options(self) -> None:
        self.clear()
        self.lbl("Kurulum Seçenekleri", 18, True).pack(anchor="w", padx=36, pady=(30, 14))
        self.lbl("Kurulum klasörü", 9, color=MUTED).pack(anchor="w", padx=36)
        row = tk.Frame(self.frame, bg=BG)
        row.pack(fill="x", padx=36, pady=(4, 14))
        tk.Entry(row, textvariable=self.dest, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=(FONT, 11), highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT).pack(
            side="left", fill="x", expand=True, ipady=6)
        self.btn(row, "SEÇ…", self.pick, False).pack(side="left", padx=(8, 0))
        for text, var in (("Masaüstüne kısayol oluştur", self.v_desk), ("Başlat Menüsü'ne kısayol ekle", self.v_menu),
                          ("Kurulum bitince Sizouse'u çalıştır", self.v_run)):
            tk.Checkbutton(self.frame, text=text, variable=var, bg=BG, fg=TEXT, selectcolor=PANEL2, activebackground=BG,
                           activeforeground=TEXT, font=(FONT, 10), bd=0, highlightthickness=0, cursor="hand2").pack(anchor="w", padx=32, pady=3)
        bar = tk.Frame(self.frame, bg=BG)
        bar.pack(side="bottom", fill="x", padx=36, pady=26)
        self.btn(bar, "KUR", self.page_install).pack(side="right")
        self.btn(bar, "‹  GERİ", self.page_welcome, False).pack(side="right", padx=8)

    def pick(self) -> None:
        d = filedialog.askdirectory(parent=self, title="Kurulum klasörü")
        if d:
            self.dest.set(str(Path(d) / "Sizouse") if Path(d).name.lower() != "sizouse" else d)

    def page_install(self) -> None:
        self.clear()
        self.lbl("Kuruluyor…", 18, True).pack(anchor="w", padx=36, pady=(40, 14))
        self.bar = ttk.Progressbar(self.frame, mode="indeterminate", length=560)
        self.bar.pack(padx=36)
        self.bar.start(12)
        self.status = self.lbl("Hazırlanıyor…", 10, color=MUTED)
        self.status.pack(anchor="w", padx=36, pady=12)
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        try:
            self.exe = install(Path(self.dest.get()), self.v_desk.get(), self.v_menu.get(),
                               lambda m: self.after(0, lambda: self.status.configure(text=m)))
            self.after(0, self.page_done)
        except PermissionError:
            self.after(0, lambda: self.fail("Yazma izni yok. Kurulumu yönetici olarak çalıştırın."))
        except Exception as e:  # noqa: BLE001
            self.after(0, lambda: self.fail(str(e)))

    def fail(self, msg: str) -> None:
        self.clear()
        self.lbl("Kurulum başarısız", 18, True, color=DANGER).pack(anchor="w", padx=36, pady=(40, 10))
        self.lbl(msg, 10, color=TEXT, wraplength=560, justify="left").pack(anchor="w", padx=36)
        self.btn(self.frame, "KAPAT", self.destroy).pack(pady=30)

    def page_done(self) -> None:
        self.clear()
        if self.logo:
            tk.Label(self.frame, image=self.logo, bg=BG).pack(pady=(26, 4))
        self.lbl("Kurulum tamamlandı", 20, True, color=OK).pack()
        self.lbl(f"Sizouse şu klasöre kuruldu:\n{self.dest.get()}", 10, color=MUTED, justify="center").pack(pady=12)

        def finish() -> None:
            if self.v_run.get() and self.exe:
                subprocess.Popen([str(self.exe)], cwd=str(self.exe.parent))
            self.destroy()

        self.btn(self.frame, "BİTİR", finish).pack(pady=16)


def main() -> None:
    if sys.platform != "win32":
        print("Bu kurulum programı yalnızca Windows içindir.")
        return
    if "--uninstall" in sys.argv or Path(sys.executable).stem.lower() == "kaldir":
        root = tk.Tk()
        root.withdraw()
        if messagebox.askyesno("Sizouse'u Kaldır", "Sizouse bu bilgisayardan kaldırılsın mı?\n(Kütüphane ve kullanıcı verileriniz saklanır.)"):
            uninstall()
            messagebox.showinfo("Sizouse", "Sizouse kaldırıldı.")
        return
    Wizard().mainloop()


if __name__ == "__main__":
    main()
