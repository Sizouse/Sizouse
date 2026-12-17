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
VERSION = "1.22.1"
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
    """Premium Sizouse setup wizard — custom dark UI, clear steps and progress."""

    W, H = 1080, 700
    SIDE = "#0b1425"
    BG = "#101a2c"
    PANEL = "#17243a"
    PANEL_ALT = "#1b2c46"
    BORDER = "#2a3d5c"
    TEXT = "#f5f8ff"
    MUTED = "#9aacc7"
    DIM = "#7185a4"
    BLUE = "#3987ff"
    BLUE_HOVER = "#5a9aff"
    GREEN = "#35d39a"
    RED = "#ff667a"
    FONT = "Segoe UI"

    def __init__(self) -> None:
        super().__init__()
        self.title("Sizouse — Kurulum")
        self.configure(bg=self.BG)
        self.geometry(f"{self.W}x{self.H}")
        self.resizable(False, False)
        self._center()
        self.minsize(self.W, self.H)

        try:
            self.iconbitmap(str(res("sizouse.ico")))
        except Exception:
            pass

        self.logo = None
        try:
            from PIL import Image, ImageTk
            logo_path = res("logo_s.png")
            self.logo = ImageTk.PhotoImage(
                Image.open(logo_path).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
            )
        except Exception:
            pass

        self.dest = tk.StringVar(
            value=str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Sizouse")
        )
        self.v_desk = tk.BooleanVar(value=True)
        self.v_menu = tk.BooleanVar(value=True)
        self.v_run = tk.BooleanVar(value=True)
        self.exe: Path | None = None
        self.page = "welcome"
        self._progress_value = 0

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Sizouse.Horizontal.TProgressbar",
            troughcolor="#263752", background=self.BLUE, bordercolor="#263752",
            lightcolor=self.BLUE, darkcolor=self.BLUE, thickness=10
        )

        self.root = tk.Frame(self, bg=self.BG)
        self.root.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(self.root, bg=self.SIDE, width=276)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self.main = tk.Frame(self.root, bg=self.BG)
        self.main.pack(side="left", fill="both", expand=True)

        self._sidebar()
        self.page_welcome()

    def _center(self) -> None:
        self.update_idletasks()
        x = max(0, (self.winfo_screenwidth() - self.W) // 2)
        y = max(0, (self.winfo_screenheight() - self.H) // 2)
        self.geometry(f"{self.W}x{self.H}+{x}+{y}")

    def _sidebar(self) -> None:
        brand = tk.Frame(self.sidebar, bg=self.SIDE)
        brand.pack(fill="x", padx=25, pady=(30, 25))
        if self.logo:
            tk.Label(brand, image=self.logo, bg=self.SIDE).pack(anchor="w", pady=(0, 14))
        tk.Label(brand, text="SIZOUSE", bg=self.SIDE, fg=self.TEXT,
                 font=(self.FONT, 20, "bold")).pack(anchor="w")
        tk.Label(brand, text="YOUR GAMING SPACE", bg=self.SIDE, fg="#83a0c9",
                 font=(self.FONT, 8, "bold")).pack(anchor="w", pady=(3, 0))
        tk.Frame(self.sidebar, bg="#253650", height=1).pack(fill="x", padx=24, pady=(0, 25))

        tk.Label(self.sidebar, text="KURULUM", bg=self.SIDE, fg="#7187a8",
                 font=(self.FONT, 8, "bold")).pack(anchor="w", padx=27, pady=(0, 14))

        self.steps = {}
        entries = [
            ("welcome", "01", "Hoş geldin", "Başlangıç"),
            ("options", "02", "Tercihlerin", "Kurulum ayarları"),
            ("install", "03", "Yükleniyor", "Dosyalar aktarılıyor"),
            ("done", "04", "Hazır!", "Kurulum tamamlandı"),
        ]
        for key, number, title, subtitle in entries:
            row = tk.Frame(self.sidebar, bg=self.SIDE)
            row.pack(fill="x", padx=19, pady=6)
            bubble = tk.Label(row, text=number, bg="#1c2b43", fg="#9eb2d0",
                              font=(self.FONT, 9, "bold"), width=4, height=2)
            bubble.pack(side="left")
            labels = tk.Frame(row, bg=self.SIDE)
            labels.pack(side="left", padx=11)
            name = tk.Label(labels, text=title, bg=self.SIDE, fg="#b7c5d9",
                            font=(self.FONT, 9, "bold"))
            name.pack(anchor="w")
            sub = tk.Label(labels, text=subtitle, bg=self.SIDE, fg="#6f84a4",
                           font=(self.FONT, 7))
            sub.pack(anchor="w", pady=(2, 0))
            self.steps[key] = (bubble, name, sub)

        bottom = tk.Frame(self.sidebar, bg=self.SIDE)
        bottom.pack(side="bottom", fill="x", padx=25, pady=24)
        tk.Frame(bottom, bg="#253650", height=1).pack(fill="x", pady=(0, 15))
        tk.Label(bottom, text="WINDOWS 10 / 11", bg=self.SIDE, fg="#8da3c4",
                 font=(self.FONT, 8, "bold")).pack(anchor="w")
        tk.Label(bottom, text=f"Sizouse Installer  •  v{VERSION}", bg=self.SIDE,
                 fg="#667d9e", font=(self.FONT, 8)).pack(anchor="w", pady=(5, 0))
        tk.Label(bottom, text="© Sizouse", bg=self.SIDE, fg="#536987",
                 font=(self.FONT, 8)).pack(anchor="w", pady=(15, 0))

    def _step(self, active: str) -> None:
        order = ["welcome", "options", "install", "done"]
        for key, (bubble, name, sub) in self.steps.items():
            idx = order.index(key)
            active_idx = order.index(active)
            if key == active:
                bubble.configure(bg=self.BLUE, fg="#ffffff")
                name.configure(fg=self.TEXT)
                sub.configure(fg="#8fb8ff")
            elif idx < active_idx:
                bubble.configure(bg="#164735", fg=self.GREEN)
                name.configure(fg="#b6d8ca")
                sub.configure(fg="#6d9b89")
            else:
                bubble.configure(bg="#1c2b43", fg="#7890b2")
                name.configure(fg="#8295b1")
                sub.configure(fg="#5d7393")

    def _clear(self) -> None:
        for child in self.main.winfo_children():
            child.destroy()

    def _topline(self, eyebrow: str, title: str, description: str = "") -> None:
        tk.Label(self.main, text=eyebrow.upper(), bg=self.BG, fg="#76aaff",
                 font=(self.FONT, 8, "bold")).pack(anchor="w", padx=42, pady=(35, 8))
        tk.Label(self.main, text=title, bg=self.BG, fg=self.TEXT,
                 font=(self.FONT, 23, "bold")).pack(anchor="w", padx=42)
        if description:
            tk.Label(self.main, text=description, bg=self.BG, fg=self.MUTED,
                     font=(self.FONT, 9), wraplength=600, justify="left").pack(
                         anchor="w", padx=42, pady=(8, 0)
                     )

    def _card(self, parent, bg=None):
        return tk.Frame(parent, bg=bg or self.PANEL, highlightthickness=1,
                        highlightbackground=self.BORDER)

    def _button(self, parent, label: str, command, primary=True, compact=False):
        normal = self.BLUE if primary else "#243650"
        hover = self.BLUE_HOVER if primary else "#304765"
        btn = tk.Label(
            parent, text=label, bg=normal, fg="#ffffff",
            font=(self.FONT, 9, "bold"), padx=(17 if compact else 22),
            pady=(9 if compact else 12), cursor="hand2"
        )
        btn.bind("<Button-1>", lambda _e: command())
        btn.bind("<Enter>", lambda _e: btn.configure(bg=hover))
        btn.bind("<Leave>", lambda _e: btn.configure(bg=normal))
        return btn

    def _footer(self, primary_text: str, primary_command, back_command=None) -> None:
        footer = tk.Frame(self.main, bg=self.BG)
        footer.pack(side="bottom", fill="x", padx=42, pady=27)
        tk.Label(footer, text="Güvenli kurulum • Windows uyumlu", bg=self.BG,
                 fg="#627895", font=(self.FONT, 8)).pack(side="left", pady=10)
        self._button(footer, primary_text, primary_command).pack(side="right")
        if back_command:
            self._button(footer, "← GERİ", back_command, False).pack(side="right", padx=(0, 10))

    def page_welcome(self) -> None:
        """A completely redesigned, visual-first welcome / cover page."""
        self.page = "welcome"
        self._step("welcome")
        self._clear()

        # Editorial header: restrained typography and clear hierarchy.
        header = tk.Frame(self.main, bg=self.BG)
        header.pack(fill="x", padx=38, pady=(28, 16))
        tk.Label(header, text="SIZOUSE  /  DESKTOP EXPERIENCE", bg=self.BG,
                 fg="#78aaff", font=(self.FONT, 8, "bold")).pack(anchor="w")
        tk.Label(header, text="Her şey oyun alanında başlar.", bg=self.BG,
                 fg=self.TEXT, font=(self.FONT, 22, "bold")).pack(anchor="w", pady=(7, 3))
        tk.Label(header, text="Oyunların, uygulamaların ve arkadaşların. Hepsi tek bir merkezde.",
                 bg=self.BG, fg=self.MUTED, font=(self.FONT, 9)).pack(anchor="w")

        # Large custom-drawn cover artwork. No external network assets required.
        art = tk.Canvas(self.main, height=310, bg="#0b1425", bd=0,
                        highlightthickness=1, highlightbackground="#2a4164")
        art.pack(fill="x", padx=38)
        art.update_idletasks()
        w = max(560, art.winfo_width())
        h = 310
        # Deep navy horizontal gradient.
        c1, c2 = (10, 22, 43), (20, 49, 88)
        for x in range(w):
            t = x / max(1, w - 1)
            col = tuple(int(c1[i] * (1-t) + c2[i] * t) for i in range(3))
            art.create_line(x, 0, x, h, fill="#%02x%02x%02x" % col)
        # Ambient rings and diagonal light streaks.
        art.create_oval(w-310, -130, w+95, 275, outline="#1b4c85", width=2)
        art.create_oval(w-270, -92, w+48, 242, outline="#245b98", width=2)
        art.create_oval(w-230, -52, w+2, 202, outline="#3474b5", width=1)
        for i in range(6):
            x = w - 280 + i * 48
            art.create_line(x, 0, x-125, h, fill="#18365b", width=1)

        # Premium top accent and subtle ambient highlight.
        art.create_rectangle(0, 0, w, 4, fill="#38a6ff", outline="")
        art.create_oval(w-360, -175, w+150, 335, outline="#15385f", width=1)
        art.create_line(0, h-1, w, h-1, fill="#315b88", width=1)

        # Copy block on the left.
        art.create_text(30, 35, anchor="nw", text="OYUN DENEYİMİNİ\nYENİDEN KEŞFET",
                        fill="#f4f8ff", font=(self.FONT, 21, "bold"))
        art.create_text(32, 112, anchor="nw",
                        text="Kütüphaneni düzenle.\nTopluluğunla buluş.\nTek tıkla oyununa geç.",
                        fill="#b3c6e1", font=(self.FONT, 10))
        # Branded glowing S tile.
        tile_x, tile_y = w-178, 43
        art.create_oval(tile_x-22, tile_y-22, tile_x+138, tile_y+138,
                        outline="#2766a8", width=2)
        art.create_oval(tile_x-9, tile_y-9, tile_x+125, tile_y+125,
                        outline="#3b8cff", width=2)
        art.create_rectangle(tile_x+10, tile_y+10, tile_x+106, tile_y+106,
                           fill="#142d50", outline="#69aaff", width=2)
        if self.logo:
            art.create_image(tile_x+58, tile_y+58, image=self.logo)
        else:
            art.create_text(tile_x+58, tile_y+58, text="S", fill="#ffffff",
                            font=(self.FONT, 48, "bold"))
        art.create_text(tile_x+58, tile_y+132, text="SIZOUSE", fill="#dceaff",
                        font=(self.FONT, 9, "bold"))

        # Small floating product UI cards give the artwork a distinctive desktop feel.
        card_y = 207
        card_x = 29
        for title, sub, width in [
            ("OYUN KÜTÜPHANESİ", "Tüm oyunların bir arada", 166),
            ("ARKADAŞLAR", "Ekibin hep yanında", 150),
            ("HIZLI BAŞLAT", "Bir tıkla devam et", 143),
        ]:
            art.create_rectangle(card_x, card_y, card_x+width, card_y+53,
                                 fill="#142944", outline="#31577f", width=1)
            art.create_rectangle(card_x+10, card_y+11, card_x+34, card_y+35,
                                 fill="#24558c", outline="")
            art.create_text(card_x+45, card_y+13, anchor="nw", text=title,
                            fill="#e9f2ff", font=(self.FONT, 7, "bold"))
            art.create_text(card_x+45, card_y+29, anchor="nw", text=sub,
                            fill="#91aaca", font=(self.FONT, 7))
            card_x += width + 9

        # Benefit row below the artwork.
        benefits = tk.Frame(self.main, bg=self.BG)
        benefits.pack(fill="x", padx=38, pady=(15, 0))
        for symbol, title, desc in [
            ("01", "TEK MERKEZ", "Oyun ve uygulamalar"),
            ("02", "SOSYAL ALAN", "Arkadaşlarınla bağlantı"),
            ("03", "KOLAY ERİŞİM", "Hızlı ve pratik kullanım"),
        ]:
            item = tk.Frame(benefits, bg="#142239", highlightthickness=1,
                            highlightbackground="#263c5a")
            item.pack(side="left", fill="both", expand=True, padx=(0, 8))
            row = tk.Frame(item, bg="#142239")
            row.pack(fill="x", padx=11, pady=10)
            tk.Label(row, text=symbol, bg="#203d64", fg="#9bc4ff",
                     font=(self.FONT, 8, "bold"), padx=7, pady=6).pack(side="left")
            labels = tk.Frame(row, bg="#142239")
            labels.pack(side="left", padx=8)
            tk.Label(labels, text=title, bg="#142239", fg="#edf4ff",
                     font=(self.FONT, 8, "bold")).pack(anchor="w")
            tk.Label(labels, text=desc, bg="#142239", fg="#8ea4c2",
                     font=(self.FONT, 7)).pack(anchor="w", pady=(3, 0))

        self._footer("KEŞFETMEYE BAŞLA  →", self.page_options)

    def page_options(self) -> None:
        self.page = "options"
        self._step("options")
        self._clear()
        self._topline("ADIM 02 / 04", "Kurulum tercihlerini seç.",
                      "Sizouse'un nereye kurulacağını ve hangi kısayolların oluşturulacağını belirle.")
        path_card = self._card(self.main)
        path_card.pack(fill="x", padx=42, pady=(25, 15))
        tk.Label(path_card, text="KURULUM KONUMU", bg=self.PANEL, fg="#91a8c8",
                 font=(self.FONT, 8, "bold")).pack(anchor="w", padx=18, pady=(15, 8))
        path_row = tk.Frame(path_card, bg=self.PANEL)
        path_row.pack(fill="x", padx=18, pady=(0, 17))
        entry = tk.Entry(path_row, textvariable=self.dest, bg="#0d1728", fg=self.TEXT,
                         insertbackground=self.TEXT, relief="flat", font=(self.FONT, 9),
                         highlightthickness=1, highlightbackground=self.BORDER,
                         highlightcolor=self.BLUE)
        entry.pack(side="left", fill="x", expand=True, ipady=10)
        self._button(path_row, "GÖZ AT", self.pick, False, True).pack(side="left", padx=(10, 0))

        tk.Label(self.main, text="KISAYOL VE BAŞLANGIÇ", bg=self.BG, fg="#7187a8",
                 font=(self.FONT, 8, "bold")).pack(anchor="w", padx=42, pady=(6, 10))
        choices = tk.Frame(self.main, bg=self.BG)
        choices.pack(fill="x", padx=42)
        for var, title, desc, icon in [
            (self.v_desk, "Masaüstü kısayolu", "Masaüstünden tek tıkla aç.", "▣"),
            (self.v_menu, "Başlat Menüsü", "Windows uygulama listesine ekle.", "⊞"),
            (self.v_run, "Kurulumdan sonra başlat", "Kurulum bittiğinde Sizouse'u aç.", "▶"),
        ]:
            card = self._card(choices)
            card.pack(fill="x", pady=4)
            row = tk.Frame(card, bg=self.PANEL)
            row.pack(fill="x", padx=13, pady=9)
            tk.Label(row, text=icon, bg=self.PANEL, fg="#7fb0ff",
                     font=(self.FONT, 15, "bold"), width=3).pack(side="left")
            labels = tk.Frame(row, bg=self.PANEL)
            labels.pack(side="left", fill="x", expand=True)
            tk.Label(labels, text=title, bg=self.PANEL, fg=self.TEXT,
                     font=(self.FONT, 9, "bold")).pack(anchor="w")
            tk.Label(labels, text=desc, bg=self.PANEL, fg=self.MUTED,
                     font=(self.FONT, 7)).pack(anchor="w", pady=(3, 0))
            cb = tk.Checkbutton(row, variable=var, bg=self.PANEL, fg=self.TEXT,
                                selectcolor="#0d1728", activebackground=self.PANEL,
                                activeforeground=self.TEXT, bd=0, highlightthickness=0,
                                cursor="hand2")
            cb.pack(side="right", padx=7)
        self._footer("ŞİMDİ YÜKLE  →", self.page_install, self.page_welcome)

    def pick(self) -> None:
        directory = filedialog.askdirectory(parent=self, title="Sizouse kurulum klasörünü seç")
        if directory:
            chosen = Path(directory)
            self.dest.set(str(chosen / "Sizouse") if chosen.name.lower() != "sizouse" else str(chosen))

    def page_install(self) -> None:
        self.page = "install"
        self._step("install")
        self._clear()
        self._topline("ADIM 03 / 04", "Sizouse yükleniyor.",
                      "Kurulum devam ederken pencereyi açık bırak. İşlem tamamlandığında haber vereceğiz.")
        card = self._card(self.main)
        card.pack(fill="x", padx=42, pady=(32, 0))
        body = tk.Frame(card, bg=self.PANEL)
        body.pack(fill="x", padx=20, pady=22)
        self.install_icon = tk.Label(body, text="↻", bg=self.PANEL, fg="#83b5ff",
                                     font=(self.FONT, 26, "bold"))
        self.install_icon.pack(side="left", padx=(0, 17))
        labels = tk.Frame(body, bg=self.PANEL)
        labels.pack(side="left", fill="x", expand=True)
        tk.Label(labels, text="Kurulum işlemi", bg=self.PANEL, fg=self.TEXT,
                 font=(self.FONT, 11, "bold")).pack(anchor="w")
        self.status = tk.Label(labels, text="Kurulum hazırlanıyor…", bg=self.PANEL,
                               fg=self.MUTED, font=(self.FONT, 8))
        self.status.pack(anchor="w", pady=(5, 0))
        self.percent = tk.Label(body, text="0%", bg=self.PANEL, fg="#9dc2ff",
                                 font=(self.FONT, 11, "bold"))
        self.percent.pack(side="right", padx=8)

        self.bar = ttk.Progressbar(self.main, mode="determinate", maximum=100,
                                   style="Sizouse.Horizontal.TProgressbar")
        self.bar.pack(fill="x", padx=42, pady=(19, 8))
        self.progress_hint = tk.Label(self.main, text="Dosyalar hazırlanıyor",
                                      bg=self.BG, fg=self.DIM, font=(self.FONT, 8))
        self.progress_hint.pack(anchor="w", padx=42)
        self._progress_value = 5
        self._set_progress(5, "Kurulum başlatılıyor…")
        threading.Thread(target=self._work, daemon=True).start()

    def _set_progress(self, value: int, message: str) -> None:
        self._progress_value = max(self._progress_value, min(100, value))
        if hasattr(self, "bar") and self.bar.winfo_exists():
            self.bar["value"] = self._progress_value
            self.percent.configure(text=f"{self._progress_value}%")
            self.status.configure(text=message)
            self.progress_hint.configure(text=message)

    def _log_progress(self, message: str) -> None:
        msg = str(message)
        low = msg.casefold()
        if "dosyalar kopyalan" in low:
            value = 25
        elif "masaüstü" in low:
            value = 55
        elif "başlat menüsü" in low:
            value = 70
        elif "windows kaydı" in low:
            value = 88
        elif "tamamlandı" in low:
            value = 100
        else:
            value = min(20 + self._progress_value, 90)
        self.after(0, lambda v=value, m=msg: self._set_progress(v, m)
                   if self.winfo_exists() and self.page == "install" else None)

    def _work(self) -> None:
        try:
            self.exe = install(Path(self.dest.get()), self.v_desk.get(),
                               self.v_menu.get(), self._log_progress)
            self.after(0, self.page_done)
        except PermissionError:
            self.after(0, lambda: self.fail(
                "Kurulum klasörüne erişim izni alınamadı. Kurulumu yönetici olarak yeniden başlat."
            ))
        except Exception as error:
            self.after(0, lambda e=error: self.fail(str(e)))

    def fail(self, message: str) -> None:
        self.page = "error"
        self._clear()
        self._topline("KURULUM TAMAMLANAMADI", "Bir sorun oluştu.",
                      "Kurulum sırasında beklenmeyen bir durum oluştu. Aşağıdaki hata açıklamasını kontrol et.")
        card = self._card(self.main)
        card.pack(fill="x", padx=42, pady=(28, 0))
        row = tk.Frame(card, bg=self.PANEL)
        row.pack(fill="x", padx=18, pady=19)
        tk.Label(row, text="!", bg=self.PANEL, fg=self.RED,
                 font=(self.FONT, 24, "bold")).pack(side="left", padx=(0, 15))
        tk.Label(row, text=message, bg=self.PANEL, fg=self.TEXT,
                 font=(self.FONT, 9), wraplength=550, justify="left").pack(
                     side="left", fill="x", expand=True
                 )
        self._footer("KAPAT", self.destroy)

    def page_done(self) -> None:
        self.page = "done"
        self._step("done")
        self._clear()
        self._topline("ADIM 04 / 04", "Kurulum tamamlandı!",
                      "Sizouse bilgisayarına başarıyla yüklendi. Hazırsan oyun dünyana geçebilirsin.")
        card = self._card(self.main)
        card.pack(fill="x", padx=42, pady=(28, 0))
        row = tk.Frame(card, bg=self.PANEL)
        row.pack(fill="x", padx=20, pady=22)
        tk.Label(row, text="✓", bg=self.PANEL, fg=self.GREEN,
                 font=(self.FONT, 30, "bold")).pack(side="left", padx=(0, 17))
        labels = tk.Frame(row, bg=self.PANEL)
        labels.pack(side="left", fill="x", expand=True)
        tk.Label(labels, text="Sizouse kullanıma hazır.", bg=self.PANEL,
                 fg=self.TEXT, font=(self.FONT, 11, "bold")).pack(anchor="w")
        tk.Label(labels, text=f"Kurulum konumu: {self.dest.get()}",
                 bg=self.PANEL, fg=self.MUTED, font=(self.FONT, 8),
                 wraplength=540, justify="left").pack(anchor="w", pady=(6, 0))
        self._footer("SIZOUSE'U BAŞLAT  →", self.finish)

    def finish(self) -> None:
        if self.v_run.get() and self.exe:
            try:
                subprocess.Popen([str(self.exe)], cwd=str(self.exe.parent))
            except OSError as error:
                messagebox.showerror("Sizouse başlatılamadı", str(error), parent=self)
                return
        self.destroy()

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
