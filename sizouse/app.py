# -*- coding: utf-8 -*-
"""Sizouse - ana uygulama penceresi, giriş ekranı ve giriş noktası."""
from __future__ import annotations

import json
import base64
import ctypes
from ctypes import wintypes
import queue
import sys
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
import threading
import time
import re
import webbrowser
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from typing import Callable, Optional


def _load_sizouse_env() -> None:
    """Load optional local SMTP settings from the application .env file."""
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.exists():
        return
    try:
        for raw in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and key.startswith("SIZOUSE_SMTP_"):
                os.environ.setdefault(key, value)
    except OSError:
        pass


_load_sizouse_env()

from .core import (
    APP_NAME, APP_VERSION, DownloadManager, IS_WIN, Item, Library, SessionManager, Settings, UserStore,
    catalog_domain, covers_dir, data_dir, extract_icon, fetch_favicon, fetch_steam_art, fetch_steam_header, fmt_duration, fmt_money, is_running, launch_item, stop_item, track_playtime,
    apply_resolution, catalog_entry, launchable, open_path, resolve_install, run_installer,
    seed_default_apps, seed_popular_games, steam_lookup, fetch_steam_logo, is_seed_steam_id, verify_steam_id,
    fetch_official_art, load_catalog, official_art_key, _valid_image,
    PRESENCE_COLORS, PRESENCE_PICKABLE, last_online_text, presence_of, presence_label,
)
from .chat import ChatClient, remote_avatar_file
from .announcements import AnnouncementStore
from .notifications import NotificationStore, SoundManager, prefs_for
from .notification_ui import AnnouncementPopup, NotificationPopup, NotificationSettingsDialog, Toast
from .social import ReviewStore, SocialStore
from .ui import (
    ACCENT, ACCENT_D, ACCENT_H, BG, BG_DEEP, DANGER, FONT, LINE, MUTED, OK, PANEL, PANEL2, TEXT, WARN,
    HEADER, HOVER, SURFACE, Btn, Images, ask_password, confirm, dark_titlebar, install_wheel, label, make_entry, menu_style,
    msgbox, set_icon, setup_styles, tr_upper,
)
from . import imaging
from .updater import check_latest_release, download_and_stage_update, launch_update_helper, log_update_event
from PIL import Image, ImageTk
from .views import (
    AdminView, ChatView, FriendsView, SupportView, DownloadsView, HomeView, ItemDialog, LibraryView, ProfileDialog, ProfilePage, StoreView, CommunityView, View, pick_image,
)

NAV = [
    ("profile", "PROFİL"),
    ("friends", "ARKADAŞLAR"),
    ("store", "MAĞAZA"),
    ("community", "TOPLULUK"),
    ("support", "DESTEK"),
    ("admin", "YÖNETİM"),
]


# PROFİL sekmesinin üstüne gelince açılan Steam tarzı alt menü: (bölüm anahtarı, yazı). "@" ile başlayan: ana sayfa.
PROFILE_DROPDOWN = [
    ("activity", "Aktiviteler"),
    ("profile", "Profil"),
    ("friends", "Arkadaşlar"),
    ("@games", "Oyunlar"),
    ("groups", "Gruplar"),
    ("content", "İçerikler"),
    ("badges", "Rozetler"),
    ("inventory", "Envanter"),
    ("retro", "Sizouse Retrospektifi"),
]
# MAĞAZA sekmesinin alt menüsü: Ana Sayfa ve Oyunlar artık üst menüde değil, buradadır.
STORE_DROPDOWN = [
    ("@home", "Ana Sayfa"),
    ("@games", "Oyunlar"),
    ("@store", "Mağaza"),
]
DROPDOWNS = {"profile": PROFILE_DROPDOWN, "store": STORE_DROPDOWN}
# Üst menüde sekmesi olmayan sayfaların hangi sekmenin altında vurgulanacağı.
NAV_PARENT = {"home": "store", "games": "store", "apps": "store", "downloads": "store"}
DD_BG, DD_HOVER, DD_TEXT = "#202c40", "#2f4f7a", "#e5eef5"


# =========================================================================== giriş ekranı
class LoginView(tk.Frame):
    """Split-screen sign-in experience; authentication logic remains unchanged."""
    def __init__(self, app: "App"):
        super().__init__(app, bg=BG_DEEP)
        self.app = app
        self.cv = tk.Canvas(self, bg=BG_DEEP, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)

        # Two-column stage: brand/story panel + functional account panel.
        self.stage = tk.Frame(self.cv, bg="#0b1422", highlightthickness=1,
                              highlightbackground="#29435f")
        self._win = self.cv.create_window(0, 0, window=self.stage)
        self.brand = tk.Frame(self.stage, bg="#0d1b2e", width=440, height=650)
        self.brand.pack(side="left", fill="y")
        self.brand.pack_propagate(False)
        self._build_brand_panel()

        self.card_box = tk.Frame(self.stage, bg=LINE, padx=1, pady=1)
        self.card_box.pack(side="right", fill="both", expand=True)
        tk.Frame(self.card_box, bg=ACCENT, height=4).pack(fill="x")
        self.card = tk.Frame(self.card_box, bg=PANEL, padx=42, pady=28)
        self.card.pack(fill="both", expand=True)

        self._bg_cache: dict = {}
        self._bg_job: Optional[str] = None
        self.cv.bind("<Configure>", self._on_resize)
        self.v_user, self.v_pw = tk.StringVar(), tk.StringVar()
        self.v_remember = tk.BooleanVar(value=False)
        self._remember_file = data_dir() / "login_remember.json"
        self._load_remembered_login()
        self.v_cafe, self.v_pw2 = tk.StringVar(), tk.StringVar()
        self.v_email = tk.StringVar()
        self.v_reg_user, self.v_reg_email = tk.StringVar(), tk.StringVar()
        self.v_reg_pw, self.v_reg_pw2 = tk.StringVar(), tk.StringVar()
        self.v_reset_user, self.v_reset_email = tk.StringVar(), tk.StringVar()
        self.v_reset_identity = tk.StringVar()
        self.v_reset_code = tk.StringVar()
        self.v_reset_pw, self.v_reset_pw2 = tk.StringVar(), tk.StringVar()
        self.reset_lookup_mode = "email"
        self.msg: Optional[tk.Label] = None
        self.av_label: Optional[tk.Label] = None
        self.v_user.trace_add("write", lambda *a: self._update_avatar())

    def _build_brand_panel(self) -> None:
        p = self.brand
        top = tk.Frame(p, bg="#0d1b2e")
        top.pack(fill="x", padx=34, pady=(34, 16))
        tk.Label(top, image=self.app.images.logo(66), bg="#0d1b2e", bd=0).pack(side="left")
        wordmark = tk.Frame(top, bg="#0d1b2e")
        wordmark.pack(side="left", padx=14)
        tk.Label(wordmark, text="SIZOUSE", bg="#0d1b2e", fg="#f2f7ff",
                 font=(FONT, 22, "bold")).pack(anchor="w")
        tk.Label(wordmark, text="GAMING PLATFORM", bg="#0d1b2e", fg="#64b5ff",
                 font=(FONT, 8, "bold")).pack(anchor="w", pady=(2, 0))

        tk.Frame(p, bg="#24415f", height=1).pack(fill="x", padx=34, pady=(8, 28))
        tk.Label(p, text="OYUN DÜNYANIN", bg="#0d1b2e", fg="#9cb6d3",
                 font=(FONT, 12, "bold")).pack(anchor="w", padx=38)
        tk.Label(p, text="YENİ MERKEZİ.", bg="#0d1b2e", fg="#ffffff",
                 font=(FONT, 27, "bold")).pack(anchor="w", padx=38, pady=(2, 12))
        tk.Label(p, text="Oyunların, arkadaşların ve topluluğun.\nHepsi tek bir yerde.",
                 bg="#0d1b2e", fg="#a9bdd5", justify="left",
                 font=(FONT, 11)).pack(anchor="w", padx=38)

        # Decorative gaming orbit, drawn with native Canvas (no external image dependency).
        art = tk.Canvas(p, bg="#0d1b2e", height=230, highlightthickness=0)
        art.pack(fill="x", padx=24, pady=(22, 16))
        art.bind("<Configure>", self._draw_brand_art)
        self._brand_art = art

        features = tk.Frame(p, bg="#0d1b2e")
        features.pack(fill="x", padx=34, pady=(4, 0))
        for symbol, title, desc in (
            ("◈", "OYUN KÜTÜPHANESİ", "Tüm oyunların tek merkezde"),
            ("◎", "TOPLULUK", "Arkadaşlarınla bağlantıda kal"),
            ("↗", "HIZLI ERİŞİM", "Favorilerine anında ulaş"),
        ):
            row = tk.Frame(features, bg="#12243a", padx=12, pady=9,
                           highlightthickness=1, highlightbackground="#203b58")
            row.pack(fill="x", pady=4)
            tk.Label(row, text=symbol, bg="#12243a", fg="#55b6ff",
                     font=(FONT, 17, "bold"), width=2).pack(side="left")
            txt = tk.Frame(row, bg="#12243a")
            txt.pack(side="left", padx=9)
            tk.Label(txt, text=title, bg="#12243a", fg="#eaf3ff",
                     font=(FONT, 8, "bold")).pack(anchor="w")
            tk.Label(txt, text=desc, bg="#12243a", fg="#829bb8",
                     font=(FONT, 8)).pack(anchor="w", pady=(2, 0))
        tk.Label(p, text="SIZOUSE DESKTOP  •  POWERED BY FALCON",
                 bg="#0d1b2e", fg="#607c9b", font=(FONT, 8, "bold")).pack(
                     side="bottom", anchor="w", padx=38, pady=24)

    def _draw_brand_art(self, event=None) -> None:
        c = self._brand_art
        c.delete("all")
        w, h = max(c.winfo_width(), 1), max(c.winfo_height(), 1)
        c.create_oval(w//2-112, 8, w//2+112, 232, outline="#153e67", width=2)
        c.create_oval(w//2-88, 32, w//2+88, 208, outline="#1c5c91", width=1)
        c.create_oval(w//2-66, 54, w//2+66, 186, fill="#102b49",
                      outline="#2999ed", width=3)
        c.create_text(w//2, 120, text="S", fill="#f1f7ff",
                      font=(FONT, 78, "bold"))
        c.create_line(18, h-8, w-18, h-8, fill="#1c3855", width=1)
        c.create_oval(w//2-150, 95, w//2-144, 101, fill="#39aaff", outline="")
        c.create_oval(w//2+144, 145, w//2+150, 151, fill="#39aaff", outline="")

    def _on_resize(self, e=None) -> None:
        if self._bg_job:
            try:
                self.after_cancel(self._bg_job)
            except (tk.TclError, ValueError):
                pass
        self._bg_job = self.after(60, self._draw)

    def _draw(self, e=None) -> None:
        self._bg_job = None
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        if w < 50 or h < 50:
            return
        c = self.cv
        qw, qh = (w // 80 + 1) * 80, (h // 80 + 1) * 80
        key = (qw, qh)
        if key not in self._bg_cache:
            if len(self._bg_cache) > 4:
                self._bg_cache.clear()
            self._bg_cache[key] = ImageTk.PhotoImage(imaging.make_login_bg(qw, qh))
        c.delete("bg")
        c.create_image(0, 0, anchor="nw", image=self._bg_cache[key], tags="bg")
        c.tag_lower("bg")
        stage_w = min(1020, max(760, w - 64))
        stage_h = min(700, max(610, h - 56))
        c.coords(self._win, w // 2, h // 2)
        c.itemconfigure(self._win, width=stage_w, height=stage_h)

    # ---- account form (brand panel stays visible while switching login/register/reset)
    def show(self, message: str = "", color: str = DANGER) -> None:
        for w in self.card.winfo_children():
            w.destroy()
        a = self.app
        c = self.card
        label(c, "HESABINA GİRİŞ YAP", 19, True).pack(anchor="w", pady=(8, 3))
        label(c, "Sizouse deneyimine kaldığın yerden devam et.", 9,
              color=MUTED).pack(anchor="w", pady=(0, 22))
        if not a.users.has_admin():
            self._setup_form(c)
        else:
            self._login_form(c)
        self.msg = label(c, message, 10, color=color, wraplength=340, justify="center")
        self.msg.pack(pady=(10, 0))
        tk.Frame(c, bg=LINE, height=1).pack(fill="x", pady=(18, 12))
        discord = tk.Frame(c, bg=PANEL)
        discord.pack(fill="x", pady=(2, 0))
        Btn(discord, "◉  DISCORD TOPLULUĞUNA KATIL", self.open_discord,
            kind="ghost", size=9, pady=9).pack(fill="x")

    def _update_avatar(self) -> None:
        lb = self.av_label
        try:
            if lb is None or not lb.winfo_exists():
                return
        except tk.TclError:
            return
        a = self.app
        name = self.v_user.get().strip()
        key = name.lower()
        shown = a.users.users[key]["name"] if key in a.users.users else (name or "?")
        lb.configure(image=a.avatar_photo(shown, 56))

    def _login_form(self, c: tk.Frame) -> None:
        a = self.app
        self.av_label = tk.Label(c, bg=PANEL, bd=0)
        self.av_label.pack(pady=(0, 8))
        self._update_avatar()
        label(c, "Kullanıcı adı", 9, color=MUTED, anchor="w").pack(fill="x")
        e1 = make_entry(c, self.v_user, 30)
        e1.pack(fill="x", ipady=7, pady=(2, 8))
        label(c, "Şifre", 9, color=MUTED, anchor="w").pack(fill="x")
        e2 = make_entry(c, self.v_pw, 30, show="•")
        e2.pack(fill="x", ipady=7, pady=(2, 5))
        remember = tk.Checkbutton(
            c, text="Bilgilerimi Kaydet", variable=self.v_remember,
            command=self._remember_option_changed,
            bg=PANEL, fg=MUTED, activebackground=PANEL, activeforeground=TEXT,
            selectcolor="#101a26", font=(FONT, 9), anchor="w", bd=0,
            highlightthickness=0, cursor="hand2"
        )
        remember.pack(fill="x", pady=(0, 9))
        Btn(c, "GİRİŞ YAP", self.do_login, size=11, pady=10).pack(fill="x")
        Btn(c, "KAYIT OL", self.show_register, kind="ghost", size=10, pady=9).pack(fill="x", pady=(8, 0))
        Btn(c, "ŞİFREMİ UNUTTUM", self.show_forgot, kind="flat", size=9, pady=6).pack(fill="x", pady=(2, 0))
        e1.bind("<Return>", lambda ev: e2.focus_set())
        e2.bind("<Return>", lambda ev: self.do_login())
        (e2 if self.v_user.get() else e1).focus_set()

    def open_discord(self) -> None:
        webbrowser.open("https://discord.gg/UPj6PFe")

    def _clear_card(self) -> tk.Frame:
        for w in self.card.winfo_children():
            w.destroy()
        return self.card

    def show_register(self) -> None:
        c = self._clear_card()
        label(c, "SIZOUSE HESABI OLUŞTUR", 17, True).pack(pady=(8, 12))
        fields = [
            ("Kullanıcı adı", self.v_reg_user, False),
            ("E-posta adresi", self.v_reg_email, False),
            ("Şifre (en az 6 karakter)", self.v_reg_pw, True),
            ("Şifre tekrar", self.v_reg_pw2, True),
        ]
        for caption, var, secret in fields:
            label(c, caption, 9, color=MUTED, anchor="w").pack(fill="x")
            make_entry(c, var, 32, show="•" if secret else "").pack(fill="x", ipady=7, pady=(2, 8))
        Btn(c, "HESAP OLUŞTUR", self.do_register, size=11, pady=10).pack(fill="x", pady=(4, 4))
        Btn(c, "GİRİŞ EKRANINA DÖN", lambda: self.show(), kind="ghost", size=9).pack(fill="x")
        self.msg = label(c, "", 9, color=DANGER, wraplength=330, justify="center")
        self.msg.pack(pady=(8, 0))

    def do_register(self) -> None:
        name = self.v_reg_user.get().strip()
        email = self.v_reg_email.get().strip().lower()
        pw, pw2 = self.v_reg_pw.get(), self.v_reg_pw2.get()
        if not name or not email or not pw:
            return self.msg.configure(text="Tüm alanları doldur.", fg=DANGER)
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            return self.msg.configure(text="Geçerli bir e-posta adresi yaz.", fg=DANGER)
        if len(pw) < 6:
            return self.msg.configure(text="Şifre en az 6 karakter olmalı.", fg=DANGER)
        if pw != pw2:
            return self.msg.configure(text="Şifreler aynı değil.", fg=DANGER)
        try:
            # Self-registered accounts are standard paid member accounts; balance is
            # controlled by the cafe/admin billing flow, not silently made free.
            self.app.users.create(name, pw, "user", free=True, email=email)
        except ValueError as e:
            return self.msg.configure(text=str(e), fg=DANGER)
        self.v_user.set(name)
        self.v_pw.set("")
        self.show(f"Hesabın oluşturuldu. Giriş yapabilirsin: {name}", OK)

    def show_forgot(self) -> None:
        self.v_reset_user.set("")
        self.v_reset_email.set("")
        self.v_reset_pw.set("")
        self.v_reset_pw2.set("")
        c = self._clear_card()
        label(c, "ŞİFREMİ UNUTTUM", 17, True).pack(pady=(8, 5))
        label(c, "Kullanıcı adını ve kayıtlı e-posta adresini doğrula.", 9,
              color=MUTED, wraplength=320, justify="center").pack(pady=(0, 12))
        for caption, var, secret in (
            ("Kullanıcı adı", self.v_reset_user, False),
            ("Kayıtlı e-posta", self.v_reset_email, False),
            ("Yeni şifre", self.v_reset_pw, True),
            ("Yeni şifre tekrar", self.v_reset_pw2, True),
        ):
            label(c, caption, 9, color=MUTED, anchor="w").pack(fill="x")
            make_entry(c, var, 32, show="•" if secret else "").pack(fill="x", ipady=7, pady=(2, 8))
        Btn(c, "ŞİFREYİ YENİLE", self.do_reset_password, size=11, pady=10).pack(fill="x", pady=(4, 4))
        Btn(c, "GİRİŞ EKRANINA DÖN", lambda: self.show(), kind="ghost", size=9).pack(fill="x")
        self.msg = label(c, "", 9, color=DANGER, wraplength=330, justify="center")
        self.msg.pack(pady=(8, 0))

    def do_reset_password(self) -> None:
        key = self.v_reset_user.get().strip().lower()
        email = self.v_reset_email.get().strip().lower()
        pw, pw2 = self.v_reset_pw.get(), self.v_reset_pw2.get()
        user = self.app.users.users.get(key)
        if not user or not email or str(user.get("email", "")).lower() != email:
            return self.msg.configure(text="Kullanıcı adı veya kayıtlı e-posta eşleşmedi.", fg=DANGER)
        if len(pw) < 6:
            return self.msg.configure(text="Yeni şifre en az 6 karakter olmalı.", fg=DANGER)
        if pw != pw2:
            return self.msg.configure(text="Şifreler aynı değil.", fg=DANGER)
        self.app.users.set_password(key, pw)
        self.v_user.set(user.get("name", key))
        self.v_pw.set("")
        self.show("Şifren yenilendi. Yeni şifrenle giriş yapabilirsin.", OK)

    def _setup_form(self, c: tk.Frame) -> None:
        label(c, "İLK KURULUM", 12, True, color=ACCENT_H).pack(anchor="w")
        label(c, "Yönetici hesabı oluşturun. Kullanıcı adı: admin", 9, color=MUTED).pack(anchor="w", pady=(0, 8))
        self.v_cafe.set(str(self.app.settings.get("cafe_name")))
        label(c, "Kafe adı", 9, color=MUTED, anchor="w").pack(fill="x")
        make_entry(c, self.v_cafe, 30).pack(fill="x", ipady=6, pady=(2, 8))
        label(c, "Yönetici şifresi (en az 4 karakter)", 9, color=MUTED, anchor="w").pack(fill="x")
        e1 = make_entry(c, self.v_pw, 30, show="•")
        e1.pack(fill="x", ipady=6, pady=(2, 8))
        label(c, "Şifre tekrar", 9, color=MUTED, anchor="w").pack(fill="x")
        e2 = make_entry(c, self.v_pw2, 30, show="•")
        e2.pack(fill="x", ipady=6, pady=(2, 12))
        Btn(c, "KURULUMU TAMAMLA", self.do_setup, size=11, pady=10).pack(fill="x")
        e2.bind("<Return>", lambda ev: self.do_setup())
        e1.focus_set()

    # ---- eylemler
    def do_setup(self) -> None:
        a = self.app
        if self.v_pw.get() != self.v_pw2.get():
            return self.show("Şifreler aynı değil.")
        try:
            a.users.create("admin", self.v_pw.get(), "admin")
        except ValueError as e:
            return self.show(str(e))
        a.settings.set("cafe_name", self.v_cafe.get().strip() or "Sizouse Internet Cafe")
        a.settings.save()
        self.v_pw.set("")
        self.v_pw2.set("")
        self.v_user.set("admin")
        self.show("Yönetici hesabı oluşturuldu. Giriş yapabilirsiniz.", OK)

    def do_login(self) -> None:
        a = self.app
        key = a.users.verify(self.v_user.get(), self.v_pw.get())
        if key is None:
            self.v_pw.set("")
            return self.show("Kullanıcı adı veya şifre hatalı.")
        u = a.users.users[key]
        if u.get("role") == "user" and not u.get("free") and float(u.get("balance", 0)) <= 0.01:
            self.v_pw.set("")
            return self.show("Bakiyeniz yetersiz. Lütfen kasadan bakiye yükletin.", WARN)
        if self.v_remember.get():
            self._save_remembered_login(self.v_user.get().strip(), self.v_pw.get())
        else:
            self._clear_remembered_login()
        a.begin_session(a.sess.login(key))
        self.v_pw.set("")

    def _dpapi(self, raw: bytes, protect: bool) -> bytes:
        """Windows DPAPI: şifreyi yalnızca aynı Windows kullanıcısı çözebilir."""
        if os.name != "nt":
            raise OSError("Güvenli parola saklama yalnızca Windows'ta desteklenir.")
        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]
        def blob(data: bytes):
            buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
            return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))), buf
        src, src_buf = blob(raw)
        dst = DATA_BLOB()
        crypt = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        crypt.CryptProtectData.argtypes = [
            ctypes.POINTER(DATA_BLOB), wintypes.LPCWSTR, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB)
        ]
        crypt.CryptProtectData.restype = wintypes.BOOL
        crypt.CryptUnprotectData.argtypes = [
            ctypes.POINTER(DATA_BLOB), ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB)
        ]
        crypt.CryptUnprotectData.restype = wintypes.BOOL
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree.restype = ctypes.c_void_p
        if protect:
            ok = crypt.CryptProtectData(ctypes.byref(src), "Sizouse login", None, None, None, 0x1, ctypes.byref(dst))
        else:
            ok = crypt.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst))
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return ctypes.string_at(dst.pbData, dst.cbData)
        finally:
            kernel.LocalFree(ctypes.cast(dst.pbData, ctypes.c_void_p))

    def _load_remembered_login(self) -> None:
        try:
            payload = json.loads(self._remember_file.read_text(encoding="utf-8"))
            encrypted = base64.b64decode(payload["password"], validate=True)
            password = self._dpapi(encrypted, False).decode("utf-8")
            username = str(payload.get("username", "")).strip()
            if username and password:
                self.v_user.set(username)
                self.v_pw.set(password)
                self.v_remember.set(True)
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, UnicodeError):
            self._clear_remembered_login()

    def _save_remembered_login(self, username: str, password: str) -> None:
        if os.name != "nt":
            self._clear_remembered_login()
            return
        try:
            encrypted = self._dpapi(password.encode("utf-8"), True)
            self._remember_file.parent.mkdir(parents=True, exist_ok=True)
            temp = self._remember_file.with_suffix(".tmp")
            temp.write_text(json.dumps({
                "username": username,
                "password": base64.b64encode(encrypted).decode("ascii")
            }, ensure_ascii=False), encoding="utf-8")
            os.replace(temp, self._remember_file)
        except (OSError, ValueError):
            self._clear_remembered_login()
            self.show("Bilgiler kaydedilemedi. Windows güvenli depolaması kullanılamadı.", WARN)

    def _clear_remembered_login(self) -> None:
        try:
            self._remember_file.unlink(missing_ok=True)
        except OSError:
            pass

    def _remember_option_changed(self) -> None:
        if not self.v_remember.get():
            self._clear_remembered_login()

    def do_avatar(self) -> None:
        """Giriş yapmadan profil resmini değiştir: önce kullanıcı adı + şifre doğrulanır."""
        a = self.app
        key = a.users.verify(self.v_user.get(), self.v_pw.get())
        if key is None:
            self.v_pw.set("")
            return self.show("Resmi değiştirmek için önce kullanıcı adını ve şifreni yaz.", WARN)
        path = pick_image(a)
        if not path:
            return
        try:
            a.users_set_avatar(key, path)
        except ValueError as e:
            return self.show(str(e))
        name = a.users.users[key]["name"]
        self.v_pw.set("")
        self.v_user.set(name)
        self.show("✓ Profil resmin güncellendi.", OK)

    def do_guest(self) -> None:
        self.app.begin_session(self.app.sess.login_guest())


# =========================================================================== ana pencere

class FriendsChatWindow(tk.Toplevel):
    """Steam esintili bağımsız arkadaş listesi ve özel sohbet penceresi."""
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.selected = None
        self._seen_messages = set()
        self._seen_requests = set()
        self._sound_ready = False
        self._chat_windows = {}
        self._request_count = 0
        self.title("Arkadaşlar ve Sohbet")
        self.geometry("390x650")
        self.minsize(340, 500)
        self.configure(bg="#171d27")
        dark_titlebar(self)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        header = tk.Frame(self, bg="#202a38", padx=12, pady=10)
        header.pack(fill="x")
        cur = app.sess.current
        self.header = header
        self.avatar_label = tk.Label(header, image=app.avatar_photo(cur.name, 42),
                                     bg="#202a38", cursor="hand2")
        self.avatar_label.pack(side="left")
        self.avatar_label.bind("<Button-1>", lambda e: self.change_profile_photo())
        who = tk.Frame(header, bg="#202a38"); who.pack(side="left", padx=9)
        # Display the account's chosen public name, not its internal login key.
        display_name = app.users.users.get(cur.key, {}).get("name") or cur.name
        self.name_label = label(who, display_name, 11, True, bg="#202a38")
        self.name_label.pack(anchor="w")
        label(who, "Profil resmini değiştirmek için avatara tıkla", 8,
              color=MUTED, bg="#202a38").pack(anchor="w")
        self.presence_var = tk.StringVar(value=getattr(app, "presence", "Çevrimiçi"))
        self.presence_menu = tk.Menubutton(header, text="● " + presence_label(self.presence_var.get()),
                                           bg="#202a38", fg=OK, activebackground="#2a3a50",
                                           activeforeground="white", bd=0, cursor="hand2",
                                           font=(FONT, 9, "bold"))
        self.presence_menu.pack(side="right", padx=(8, 2))
        self.presence_menu.menu = tk.Menu(self.presence_menu, **menu_style())
        self.presence_menu.configure(menu=self.presence_menu.menu)
        for state, color in (("Çevrimiçi", OK), ("Müsait Değil", DANGER), ("Dışarda", WARN),
                             ("Gizli", MUTED), ("Çevrimdışı", PRESENCE_COLORS["Çevrimdışı"])):
            self.presence_menu.menu.add_command(label=presence_label(state),
                command=lambda s=state, c=color: self.set_presence(s, c))
        self.tabs = tk.Frame(self, bg="#202a38"); self.tabs.pack(fill="x")
        self.friend_tab = tk.Label(self.tabs, text="ARKADAŞLAR", bg="#202a38", fg=TEXT,
                                   padx=12, pady=10, cursor="hand2", font=(FONT, 9, "bold"))
        self.friend_tab.pack(side="left")
        self.toolbar = tk.Frame(self.tabs, bg="#202a38")
        self.toolbar.pack(side="right", padx=7)
        self.search_toggle = tk.Label(self.toolbar, text="⌕", bg="#202a38", fg="#b8c7d9",
                                      font=(FONT, 18, "bold"), cursor="hand2", padx=7)
        self.search_toggle.pack(side="left")
        self.search_toggle.bind("<Button-1>", lambda e: self.toggle_search())
        self.requests_button = tk.Label(self.toolbar, text="♟+", bg="#202a38", fg="#b8c7d9",
                                        font=(FONT, 13, "bold"), cursor="hand2", padx=7)
        self.requests_button.pack(side="left")
        self.requests_button.bind("<Button-1>", lambda e: self.open_requests())
        self.friend_tab.bind("<Button-1>", lambda e: self.show_friends())
        self.notice = tk.Label(self, text="", bg="#2456a6", fg="white", anchor="w",
                               padx=10, pady=5, font=(FONT, 8, "bold"))
        self.notice.pack(fill="x")
        self.notice.pack_forget()
        self.body = tk.Frame(self, bg="#171d27"); self.body.pack(fill="both", expand=True)
        self.show_friends()
        self._prime_message_notifications()
        self._prime_request_notifications()
        self._sound_ready = True
        self.after(1200, self._poll)

    def change_profile_photo(self):
        cur = self.app.sess.current
        if not cur or cur.role == "guest":
            return msgbox(self, "Profil resmi", "Misafir hesaplarda profil resmi değiştirilemez.")
        path = pick_image(self)
        if not path:
            return
        try:
            self.app.set_avatar(cur.key, path)
            photo = self.app.avatar_photo(cur.name, 42)
            self.avatar_label.configure(image=photo)
            self.avatar_label.image = photo
            self.app._refresh_avatar()
        except ValueError as exc:
            msgbox(self, "Profil resmi", str(exc))

    def set_presence(self, state, color):
        self.presence_var.set(state)
        self.presence_menu.configure(text="● " + presence_label(state), fg=color)
        self.app.presence = state
        cur = self.app.sess.current
        if cur and cur.role != "guest":
            u = self.app.users.users[cur.key]
            u["presence"] = state
            if state in PRESENCE_PICKABLE:
                u["presence_pref"] = state
            self.app.users.save()
        self.app._auto_away = False
        self.app._refresh_presence()

    def show_friends(self):
        self.mode = "friends"
        self.friend_tab.configure(fg=TEXT)
        for w in self.body.winfo_children():
            w.destroy()
        pad = tk.Frame(self.body, bg="#171d27", padx=5, pady=7)
        pad.pack(fill="both", expand=True)
        self.search_panel = tk.Frame(pad, bg="#171d27")
        self.search_visible = False
        self.query = tk.StringVar()
        self.search_row = tk.Frame(self.search_panel, bg="#171d27")
        self.search_row.pack(fill="x", pady=(0, 6))
        self.search_entry = make_entry(self.search_row, self.query, 24)
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=5)
        self.search_entry.bind("<Return>", lambda e: self.search_users())
        Btn(self.search_row, "ARA", self.search_users, size=8).pack(side="left", padx=(6, 0))
        self.results = tk.Frame(self.search_panel, bg="#171d27")
        self.results.pack(fill="x")
        self.listbox = tk.Frame(pad, bg="#171d27")
        self.listbox.pack(fill="both", expand=True)
        self.refresh_list()

    def toggle_search(self):
        if not hasattr(self, "search_panel"):
            return
        if self.search_visible:
            self.search_panel.pack_forget()
            self.search_visible = False
            self.query.set("")
            for w in self.results.winfo_children():
                w.destroy()
        else:
            self.search_panel.pack(fill="x", before=self.listbox)
            self.search_visible = True
            self.search_entry.focus_set()

    def open_requests(self):
        cur = self.app.sess.current
        if cur and self.app.notifs.mark_read_for(cur.key, ("friend_request",)):
            self.app.refresh_bell()
        pop = tk.Toplevel(self)
        pop.title("Arkadaşlık İstekleri")
        pop.geometry("360x420")
        pop.configure(bg="#171d27")
        dark_titlebar(pop)
        tk.Label(pop, text="GELEN ARKADAŞLIK İSTEKLERİ", bg="#171d27",
                 fg=ACCENT_H, font=(FONT, 9, "bold")).pack(anchor="w", padx=12, pady=12)
        box = tk.Frame(pop, bg="#202a38")
        box.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._fill_requests(box)

    def _fill_requests(self, box):
        for w in box.winfo_children():
            w.destroy()
        cur = self.app.sess.current
        pending = self.app.social.pending_requests(cur.key) if cur else []
        if not pending:
            tk.Label(box, text="Bekleyen istek yok.", bg="#202a38", fg=MUTED,
                     font=(FONT, 9)).pack(anchor="w", padx=10, pady=10)
            return
        for requester in pending:
            u = self.app.users.users.get(requester, {})
            name = u.get("name", requester)
            row = tk.Frame(box, bg="#202a38", padx=9, pady=8)
            row.pack(fill="x", pady=(0, 1))
            photo = self.app.avatar_photo(name, 46)  # isteği gönderenin profil resmi
            avatar = tk.Label(row, image=photo, bg="#202a38")
            avatar.image = photo
            avatar.pack(side="left", anchor="n")
            info = tk.Frame(row, bg="#202a38")
            info.pack(side="left", fill="x", expand=True, padx=(10, 0))
            tk.Label(info, text=name, bg="#202a38", fg=TEXT, font=(FONT, 10, "bold")).pack(anchor="w")
            st = presence_of(u) if u else "Çevrimdışı"
            tk.Label(info, text="Arkadaşlık isteği gönderdi  ·  " + ("Çevrimdışı" if st == "Gizli" else presence_label(st)),
                     bg="#202a38", fg=PRESENCE_COLORS.get(st, MUTED), font=(FONT, 8)).pack(anchor="w")
            actions = tk.Frame(info, bg="#202a38")
            actions.pack(fill="x", pady=(6, 0))
            Btn(actions, "KABUL ET", lambda k=requester, b=box: self._accept_and_refresh(k, b),
                kind="success", size=8, pady=3).pack(side="left")
            Btn(actions, "YOK SAY", lambda k=requester, b=box: self._ignore_and_refresh(k, b),
                kind="ghost", size=8, pady=3).pack(side="left", padx=5)

    def _accept_and_refresh(self, key, box):
        self.accept_request(key)
        self._fill_requests(box)

    def _ignore_and_refresh(self, key, box):
        self.ignore_request(key)
        self._fill_requests(box)

    def refresh_list(self):
        if getattr(self, "mode", "") != "friends" or not hasattr(self, "listbox"):
            return
        for w in self.listbox.winfo_children():
            w.destroy()
        cur = self.app.sess.current
        if not cur:
            return
        for key in self.app.social.friends(cur.key):
            user = self.app.users.users.get(key)
            if not user:
                continue
            row = tk.Frame(self.listbox, bg="#202a38", padx=8, pady=7, cursor="hand2")
            row.pack(fill="x", pady=1)
            photo = self.app.avatar_photo(user.get("name", key), 36)
            avatar = tk.Label(row, image=photo, bg="#202a38")
            avatar.image = photo
            avatar.pack(side="left")
            info = tk.Frame(row, bg="#202a38")
            info.pack(side="left", padx=9)
            label(info, user.get("name", key), 10, True, bg="#202a38").pack(anchor="w")
            st = presence_of(user)
            label(info, presence_label(st) if st != "Çevrimdışı" else "Çevrimdışı · " + last_online_text(user).replace("Son Çevrimiçi ", ""), 8,
                  color=PRESENCE_COLORS.get(st, MUTED), bg="#202a38").pack(anchor="w")
            for w in (row, avatar, info, *info.winfo_children()):
                w.bind("<Button-1>", lambda e, k=key: self.open_chat(k))
                w.bind("<Button-3>", lambda e, k=key: self.friend_context_menu(e, k))

    def friend_context_menu(self, event, key):
        menu = tk.Menu(self, **menu_style())
        menu.add_command(label="Sohbet et", command=lambda: self.open_chat(key))
        menu.add_separator()
        menu.add_command(label="Arkadaşlıktan çıkar", command=lambda: self.remove_friend(key))
        menu.add_command(label="Engelle", command=lambda: self.block_friend(key))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def remove_friend(self, key):
        user = self.app.users.users.get(key, {})
        name = user.get("name", key)
        if not confirm(self, "Arkadaşlıktan çıkar",
                       f"{name} arkadaş listesinden çıkarılsın mı?"):
            return
        self.app.social.remove_friend(self.app.sess.current.key, key)
        if self.selected == key:
            self.selected = None
        self.refresh_list()

    def block_friend(self, key):
        user = self.app.users.users.get(key, {})
        name = user.get("name", key)
        if not confirm(self, "Kullanıcıyı engelle",
                       f"{name} engellensin mi? Arkadaşlıktan çıkarılır ve mesajlaşma engellenir."):
            return
        self.app.social.block_user(self.app.sess.current.key, key)
        if self.selected == key:
            self.selected = None
        self.refresh_list()
        if self.mode == "chat":
            self.show_chat()

    def search_users(self):
        for w in self.results.winfo_children(): w.destroy()
        cur = self.app.sess.current
        q = self.query.get().strip().lower()
        matches = [(k,u) for k,u in self.app.users.users.items()
                   if q and q in k and k != cur.key][:12]
        for key, user in matches:
            row = tk.Frame(self.results, bg="#202a38", padx=6, pady=4); row.pack(fill="x", pady=2)
            label(row, user.get("name", key), 9, bg="#202a38").pack(side="left")
            Btn(row, "İSTEK GÖNDER", lambda k=key: self.add_friend(k), size=8, pady=3).pack(side="right")
        if not matches:
            label(self.results, "Kullanıcı bulunamadı.", 8, color=MUTED, bg="#171d27").pack(anchor="w")

    def add_friend(self, key):
        try:
            self.app.social.request_friend(self.app.sess.current.key, key)
            msgbox(self, "Arkadaşlık isteği", "Arkadaşlık isteği gönderildi. Karşı taraf kabul ettiğinde arkadaş listenize eklenecek.")
        except ValueError as exc:
            msgbox(self, "Arkadaşlık", str(exc))
        self.refresh_list()

    def accept_request(self, key):
        try:
            self.app.social.accept_friend(self.app.sess.current.key, key)
        except ValueError as exc:
            msgbox(self, "Arkadaşlık", str(exc)); return
        self.refresh_list()

    def ignore_request(self, key):
        self.app.social.ignore_friend(self.app.sess.current.key, key)
        self.refresh_list()

    def open_chat(self, key):
        cur = self.app.sess.current
        if cur and self.app.notifs.mark_read_for(cur.key, ("message", "friend_accept"), key):
            self.app.refresh_bell()
        self.selected = key
        win = self._chat_windows.get(key)
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.focus_force()
            return
        win = ChatConversationWindow(self, key)
        self._chat_windows[key] = win

    def show_chat(self):
        self.mode = "chat"
        self.friend_tab.configure(fg=MUTED); self.chat_tab.configure(fg=TEXT)
        for w in self.body.winfo_children(): w.destroy()
        cur = self.app.sess.current
        if not self.selected:
            friends = self.app.social.friends(cur.key) if cur else []
            self.selected = friends[0] if friends else None
        pad = tk.Frame(self.body, bg="#171d27", padx=12, pady=10); pad.pack(fill="both", expand=True)
        label(pad, "SOHBET", 10, True, color=ACCENT_H, bg="#171d27").pack(anchor="w")
        if not self.selected:
            label(pad, "Sohbet etmek için önce arkadaş ekle.", 9, color=MUTED, bg="#171d27").pack(anchor="w", pady=15)
            return
        user = self.app.users.users.get(self.selected, {})
        label(pad, user.get("name", self.selected), 11, True, bg="#171d27").pack(anchor="w", pady=(4,8))
        self.history = tk.Text(pad, bg="#202a38", fg=TEXT, bd=0, wrap="word", font=(FONT,9), state="disabled")
        self.history.pack(fill="both", expand=True)
        sendrow = tk.Frame(pad, bg="#171d27"); sendrow.pack(fill="x", pady=(8,0))
        self.message = tk.StringVar()
        self.message_entry = make_entry(sendrow, self.message, 24)
        self.message_entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.message_entry.bind("<Return>", self._send_on_enter)
        Btn(sendrow, "GÖNDER", self.send_message, size=8).pack(side="left", padx=(6,0))
        Btn(pad, "MESAJLARI TEMİZLE", self.clear_current_chat, kind="ghost", size=8).pack(anchor="e", pady=(5,0))
        self.load_messages()

    def load_messages(self):
        if not hasattr(self, "history") or not self.selected:
            return
        cur = self.app.sess.current
        self.history.configure(state="normal")
        self.history.delete("1.0", "end")
        self._chat_photos = []
        for m in self.app.social.messages(cur.key, self.selected):
            sender_key = m.get("from", "")
            sender = self.app.users.users.get(sender_key, {})
            sender_name = sender.get("name", sender_key)
            try:
                photo = self.app.avatar_photo(sender_name, 26)
                self._chat_photos.append(photo)
                self.history.image_create("end", image=photo, align="center")
                self.history.insert("end", "  ")
            except Exception:
                pass
            stamp = time.strftime("%H:%M", time.localtime(m.get("ts", time.time())))
            self.history.insert("end", f"{sender_name}  {stamp}\n", ("message_header",))

            message_text = str(m.get("text", ""))
            # Old versions saved visible backslash-n sequences instead of line breaks.
            # Normalize repeated escaping until only ordinary text/newlines remain.
            message_text = message_text.replace(chr(92) + "r" + chr(92) + "n", "\n")
            while chr(92) + "n" in message_text:
                message_text = message_text.replace(chr(92) + "n", "\n")
            while chr(92) + "r" in message_text:
                message_text = message_text.replace(chr(92) + "r", "")
            message_text = message_text.strip()
            self.history.insert("end", message_text + "\n\n", ("message_body",))

        self.history.tag_configure("message_header", foreground="#78aaff", font=(FONT, 9, "bold"))
        self.history.tag_configure("message_body", foreground=TEXT, lmargin1=38, lmargin2=38,
                                   spacing1=2, spacing3=10)
        self.history.configure(state="disabled")
        self.history.see("end")

    def clear_current_chat(self):
        if not self.selected:
            return
        if not confirm(self, "Mesajları temizle",
                       "Bu kişiyle olan sohbet geçmişini tamamen temizlemek istiyor musun?",
                       "MESAJLARI TEMİZLE", danger=True):
            return
        cur = self.app.sess.current
        self.app.social.clear_messages(cur.key, self.selected)
        self.load_messages()

    def _send_on_enter(self, event=None):
        self.send_message()
        return "break"

    def send_message(self):
        text = self.message.get().strip()
        if not text or not self.selected:
            return
        # Convert pasted literal escape sequences into real line breaks.
        text = text.replace("\\r\\n", "\n").replace("\\n", "\n").strip()
        try:
            self.app.social.send(self.app.sess.current.key, self.selected, text)
        except ValueError as exc:
            msgbox(self, "Mesaj gönderilemedi", str(exc))
            return
        self.message.set("")
        self.load_messages()
        if hasattr(self, "message_entry") and self.message_entry.winfo_exists():
            self.message_entry.focus_set()

    def _prime_message_notifications(self):
        cur = self.app.sess.current
        if not cur:
            return
        for key in self.app.social.friends(cur.key):
            for m in self.app.social.messages(cur.key, key):
                self._seen_messages.add((key, m.get("ts"), m.get("from"), m.get("text")))

    def _check_message_notifications(self):
        cur = self.app.sess.current
        if not cur:
            return
        incoming = False
        for key in self.app.social.friends(cur.key):
            for m in self.app.social.messages(cur.key, key):
                fingerprint = (key, m.get("ts"), m.get("from"), m.get("text"))
                if fingerprint not in self._seen_messages:
                    self._seen_messages.add(fingerprint)
                    if m.get("to") == cur.key and m.get("from") == key:
                        incoming = True
        # Ses artık merkezi bildirim sisteminden (App._announce) çalar.

    def _prime_request_notifications(self):
        cur = self.app.sess.current
        if cur:
            self._seen_requests = set(self.app.social.pending_requests(cur.key))
            self._update_request_badge()

    def _update_request_badge(self):
        cur = self.app.sess.current
        count = len(self.app.social.pending_requests(cur.key)) if cur else 0
        self.requests_button.configure(text=f"♟+ {count}" if count else "♟+",
                                       fg="#ffcf5a" if count else "#b8c7d9")

    def _check_friend_request_notifications(self):
        cur = self.app.sess.current
        if not cur:
            return
        pending = set(self.app.social.pending_requests(cur.key))
        new_requests = pending - self._seen_requests
        self._seen_requests = pending
        self._update_request_badge()
        if new_requests and self._sound_ready:
            names = [self.app.users.users.get(k, {}).get("name", k) for k in new_requests]
            self.notice.configure(text="Yeni arkadaşlık isteği: " + ", ".join(names))
            self.notice.pack(fill="x", after=self.tabs)
            self.after(6000, self.notice.pack_forget)

    def _poll(self):
        try:
            if not self.winfo_exists(): return
            self._check_message_notifications()
            self._check_friend_request_notifications()
            if self.mode == "friends":
                self.refresh_list()
            self.after(1200, self._poll)
        except tk.TclError: pass



class ChatConversationWindow(tk.Toplevel):
    """Bağımsız sohbet penceresi; alt mesaj çubuğu daima görünür."""
    EMOJIS = ("😀 😃 😄 😁 😆 😅 😂 🤣 🥲 ☺️ 😊 😇 🙂 🙃 😉 😌 😍 🥰 😘 "
              "😗 😙 😚 😋 😛 😝 😜 🤪 🤨 🧐 🤓 😎 🥸 🤩 🥳 😏 😒 😞 😔 "
              "😟 😕 🙁 ☹️ 😣 😖 😫 😩 🥺 😢 😭 😤 😠 😡 🤬 🤯 😳 🥵 🥶 "
              "😱 😨 😰 😥 😓 🤗 🤔 🫣 🤭 🫢 🫡 🤫 🫠 😶 😐 😑 😬 🙄 😯 "
              "😦 😧 😮 😲 🥱 😴 🤤 😪 😵 🤐 🥴 🤢 🤮 🤧 😷 🤒 🤕 "
              "🤑 🤠 😈 👿 👹 👺 💀 ☠️ 👻 👽 🤖 🎃 😺 😸 😹 😻 😼 😽 "
              "🙀 😿 😾 👋 🤚 🖐️ ✋ 🖖 👌 🤌 🤏 ✌️ 🤞 🫰 🤟 🤘 🤙 "
              "👈 👉 👆 🖕 👇 ☝️ 👍 👎 ✊ 👊 🤛 🤜 👏 🙌 👐 🤲 🤝 🙏 "
              "✍️ 💅 🤳 💪 🦾 🦿 🦵 🦶 👂 🦻 👃 🧠 🫀 🫁 🦷 🦴 "
              "👀 👁️ 👅 👄 💋 ❤️ 🧡 💛 💚 💙 💜 🖤 🤍 🤎 💔 ❣️ "
              "💕 💞 💓 💗 💖 💘 💝 💟 💌 💢 💥 💫 💦 💨 🔥 ⭐ 🌟 ✨ ⚡ "
              "🎉 🎊 🎈 🎁 🏆 🥇 🥈 🥉 🎮 🕹️ ⚽ 🏀 🏈 ⚾ 🎯 🎲 🎧 🎤 🎵 🎶 "
              "🚀 💻 🖥️ ⌨️ 🖱️ 📱 🐶 🐱 🐭 🐹 🐰 🦊 🐻 🐼 🐨 🐯 🦁 🐮 "
              "🐷 🐸 🐵 🐔 🐧 🐦 🦄 🐝 🦋 🌹 🌻 🌈 ☀️ 🌙 ⭐ 🍎 🍕 🍔 🍟 🍰 ☕") .split()

    def __init__(self, friends_window, friend_key):
        super().__init__(friends_window)
        self.friends_window = friends_window
        self.app = friends_window.app
        self.friend_key = friend_key
        friend_name = self.app.users.users.get(friend_key, {}).get("name", friend_key)
        self.title(f"{friend_name} - Sohbet")
        self.geometry("620x560")
        self.minsize(460, 380)
        self.configure(bg="#111824")
        dark_titlebar(self)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        user = self.app.users.users.get(friend_key, {})
        header = tk.Frame(self, bg="#202a38", padx=12, pady=10)
        header.grid(row=0, column=0, sticky="ew")
        self._header_photo = self.app.avatar_photo(user.get("name", friend_key), 42)
        tk.Label(header, image=self._header_photo, bg="#202a38").pack(side="left")
        details = tk.Frame(header, bg="#202a38")
        details.pack(side="left", padx=10)
        label(details, user.get("name", friend_key), 11, True, bg="#202a38").pack(anchor="w")
        st = presence_of(user)
        label(details, presence_label(st) if st != "Çevrimdışı" else "Çevrimdışı · " + last_online_text(user), 8,
              color=PRESENCE_COLORS.get(st, MUTED), bg="#202a38").pack(anchor="w")

        self.history = tk.Text(self, bg="#151e2b", fg=TEXT, bd=0, wrap="word",
                               font=(FONT, 10), state="disabled", padx=16, pady=14,
                               selectbackground="#315a91", spacing1=3, height=1)
        self.history.grid(row=1, column=0, sticky="nsew", padx=10, pady=(10, 5))
        self.history.tag_configure("message_header", foreground="#78aaff",
                                   font=(FONT, 9, "bold"), spacing1=8)
        self.history.tag_configure("message_body", foreground=TEXT, lmargin1=42,
                                   lmargin2=42, spacing1=2, spacing3=8)

        # Grid'in son satırı sabit tutulur; sohbet geçmişi yalnızca orta satırı büyütür.
        composer = tk.Frame(self, bg="#202a38", padx=9, pady=9,
                            highlightthickness=1, highlightbackground="#2b3c53")
        composer.grid(row=2, column=0, sticky="ew", padx=10, pady=(4, 10))
        composer.grid_columnconfigure(0, weight=1)
        self.message = tk.StringVar()
        self.message_entry = make_entry(composer, self.message, 24)
        self.message_entry.grid(row=0, column=0, sticky="ew", ipady=8)
        self.message_entry.bind("<Return>", self._send_on_enter)
        Btn(composer, "😊", self.show_emoji_picker, kind="ghost", size=8).grid(row=0, column=1, padx=(6, 0))
        Btn(composer, "GÖNDER", self.send_message, size=8).grid(row=0, column=2, padx=(6, 0))
        self.bind("<Control-Return>", self._send_on_enter)
        self.load_messages()
        self.message_entry.focus_set()
        self.after(1300, self._poll)

    def _close(self):
        self.friends_window._chat_windows.pop(self.friend_key, None)
        self.destroy()

    def _poll(self):
        try:
            if self.winfo_exists():
                self.load_messages()
                self.after(1300, self._poll)
        except tk.TclError:
            pass

    def load_messages(self):
        if not self.winfo_exists():
            return
        cur = self.app.sess.current
        self.history.configure(state="normal")
        self.history.delete("1.0", "end")
        self._message_photos = []
        for m in self.app.social.messages(cur.key, self.friend_key):
            sender_key = m.get("from", "")
            sender = self.app.users.users.get(sender_key, {})
            sender_name = sender.get("name", sender_key)
            try:
                photo = self.app.avatar_photo(sender_name, 28)
                self._message_photos.append(photo)
                self.history.image_create("end", image=photo, align="center")
                self.history.insert("end", "  ")
            except Exception:
                pass
            stamp = time.strftime("%H:%M", time.localtime(m.get("ts", time.time())))
            self.history.insert("end", f"{sender_name}  {stamp}\n", ("message_header",))
            body = str(m.get("text", ""))
            body = body.replace("\\r\\n", "\n").replace("\\n", "\n").strip()
            self.history.insert("end", body + "\n\n", ("message_body",))
        self.history.configure(state="disabled")
        self.history.see("end")

    def _send_on_enter(self, event=None):
        self.send_message()
        return "break"

    def send_message(self):
        body = self.message.get().strip()
        if not body:
            return
        try:
            self.app.social.send(self.app.sess.current.key, self.friend_key, body)
        except ValueError as exc:
            msgbox(self, "Mesaj gönderilemedi", str(exc))
            return
        self.message.set("")
        self.load_messages()
        self.message_entry.focus_set()

    def show_emoji_picker(self):
        popup = tk.Toplevel(self)
        popup.title("Emojiler")
        popup.configure(bg="#202a38")
        popup.resizable(False, False)
        popup.transient(self)
        dark_titlebar(popup)
        popup.geometry("390x310")
        label(popup, "EMOJİ SEÇ", 10, True, color="#78aaff", bg="#202a38").pack(anchor="w", padx=10, pady=(8, 3))
        outer = tk.Frame(popup, bg="#202a38")
        outer.pack(fill="both", expand=True, padx=8, pady=8)
        canvas = tk.Canvas(outer, bg="#202a38", highlightthickness=0)
        scrollbar = tk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        grid = tk.Frame(canvas, bg="#202a38")
        grid.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=grid, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        for i, emoji in enumerate(self.EMOJIS):
            b = tk.Button(grid, text=emoji, font=("Segoe UI Emoji", 16), width=3,
                          bd=0, bg="#202a38", fg="white", activebackground="#31517c",
                          command=lambda e=emoji, p=popup: self._insert_emoji(e, p))
            b.grid(row=i // 8, column=i % 8, padx=2, pady=2)

    def _insert_emoji(self, emoji, popup):
        self.message_entry.insert("insert", emoji)
        self.message_entry.focus_set()
        popup.destroy()


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME}")
        self.configure(bg=BG)
        self.geometry("1280x800")
        self.minsize(1100, 680)
        set_icon(self)
        setup_styles(self)
        install_wheel(self)

        self.data_path = data_dir()
        self.lib = Library()
        self.settings = Settings()
        self.users = UserStore()
        self.social = SocialStore()
        self.social.migrate_groups(self._user_key)  # eski gruplardaki görünen adları kullanıcı anahtarına çevir
        # bildirimler (çan) ve sesler
        self.notifs = NotificationStore()
        self.sounds = SoundManager()
        self.social.on_event = self._social_event
        self._notif_seen: set = set()
        self._notif_count = -1
        self._notif_popup = None
        self._notif_popup_closed_at = 0.0
        # duyurular (megafon): herkese görünür
        self.announcements = AnnouncementStore()
        self._ann_popup = None
        self._ann_popup_closed_at = 0.0
        self._ann_count = -1
        self._ann_known: set = set()
        self._toast = None
        self._public_profiles: dict = {}
        self.reviews = ReviewStore()
        self.presence = "Çevrimiçi"
        self._auto_away = False
        self.sess = SessionManager(self.users, self.settings)
        self.dl = DownloadManager(self.settings)
        self.dl.on_done = lambda d: self.post(lambda: self._download_done(d))
        self.images = Images()
        self.q: queue.Queue[Callable[[], None]] = queue.Queue()
        self.chat = ChatClient(self.settings, self.post)
        self.chat.on_unread = self._on_unread
        self._guest_tag = ""
        self.views: dict[str, View] = {}
        self.current: Optional[str] = None
        self._warned: set[int] = set()
        self._last_save = time.time()
        self._notify_job: Optional[str] = None
        self._tried: set[str] = set()
        self._looked: set[str] = set()
        self._watching: set[str] = set()
        self._assets_started = False

        self.shell = tk.Frame(self, bg=BG)
        self._build_shell()
        self.login = LoginView(self)

        if self.lib.first_run:
            seed_default_apps(self.lib)
        seed_popular_games(self.lib, self.settings)

        self.protocol("WM_DELETE_WINDOW", self.request_exit)
        self.bind("<F11>", lambda e: self._toggle_fullscreen())
        self.apply_settings()
        self.apply_chat()
        self.show_login()
        self.after(150, lambda: dark_titlebar(self))
        self.after(1000, self._tick)
        self.after(150, self._drain)
        self.after(500, self._poll_downloads)
        self.after(1200, self._poll_notifications)
        self.after(5000, self._check_for_updates)

    # ---- yardımcılar
    @property
    def cur(self) -> str:
        return str(self.settings.get("currency"))

    def _check_for_updates(self) -> None:
        """Açılışta ve altı saatte bir GitHub Releases sürümünü kontrol et."""
        if getattr(self, "_update_check_running", False):
            return
        self._update_check_running = True

        def worker() -> None:
            release = None
            try:
                release = check_latest_release()
            except Exception as exc:
                # İnternet/GitHub erişimi yoksa uygulamanın açılması engellenmez; ama nedeni günlüğe yazılır.
                log_update_event(f"Sürüm kontrolü başarısız: {exc!r}")
            self.post(lambda r=release: self._finish_update_check(r))

        threading.Thread(target=worker, name="SizouseUpdateCheck", daemon=True).start()

    def _finish_update_check(self, release: Optional[dict]) -> None:
        self._update_check_running = False
        if release:
            version = str(release.get("version") or "")
            if version:
                self._available_update = release
                self._update_notice_version = version
                self._set_update_button_visible(True)
        else:
            self._available_update = None
            self._set_update_button_visible(False)
        # Uygulama açık kaldığı sürece yeni sürümleri de fark et.
        self.after(6 * 60 * 60 * 1000, self._check_for_updates)

    def _set_update_button_visible(self, visible: bool) -> None:
        button = getattr(self, "update_btn", None)
        if not button:
            return
        try:
            if visible:
                if not button.winfo_manager():
                    button.pack(side="right", padx=(6, 0), before=self.mega_btn)
            else:
                button.pack_forget()
        except tk.TclError:
            pass

    def _open_update_notice(self, event=None) -> None:
        release = getattr(self, "_available_update", None)
        if release:
            self._show_update_notice(release)

    def _show_update_notice(self, release: dict) -> None:
        """Kullanıcıya uygulama içinde, kapatılabilir bir güncelleme bildirimi göster."""
        if getattr(self, "_update_popup", None) is not None:
            try:
                if self._update_popup.winfo_exists():
                    return
            except tk.TclError:
                pass

        version = str(release.get("version", "Yeni sürüm"))
        notes = str(release.get("notes", "")).strip()
        popup = tk.Toplevel(self)
        self._update_popup = popup
        popup.title("Sizouse Güncellemesi")
        popup.configure(bg=PANEL)
        popup.resizable(False, False)
        popup.transient(self)
        popup.attributes("-topmost", True)
        width, height = 430, 270 if notes else 220
        x = max(20, self.winfo_screenwidth() - width - 28)
        y = max(20, self.winfo_screenheight() - height - 75)
        popup.geometry(f"{width}x{height}+{x}+{y}")
        popup.protocol("WM_DELETE_WINDOW", popup.destroy)

        outer = tk.Frame(popup, bg=PANEL, padx=20, pady=16,
                         highlightthickness=1, highlightbackground=ACCENT)
        outer.pack(fill="both", expand=True)
        tk.Label(outer, text="🔔  SIZOUSE GÜNCELLEMESİ", bg=PANEL, fg=ACCENT_H,
                 font=(FONT, 11, "bold")).pack(anchor="w")
        tk.Label(outer, text="Yeni bir sürüm hazır!", bg=PANEL, fg=TEXT,
                 font=(FONT, 16, "bold")).pack(anchor="w", pady=(12, 3))
        tk.Label(outer, text=f"Mevcut sürüm: {APP_VERSION}     Yeni sürüm: {version}",
                 bg=PANEL, fg=MUTED, font=(FONT, 9)).pack(anchor="w")
        if notes:
            preview = notes[:420] + ("…" if len(notes) > 420 else "")
            tk.Label(outer, text=preview, bg=PANEL, fg=TEXT, font=(FONT, 9),
                     justify="left", anchor="w", wraplength=385).pack(anchor="w", pady=(10, 4))
        tk.Label(outer, text="Güncellemeyi şimdi yüklemek ister misiniz?", bg=PANEL,
                 fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(8, 12))
        buttons = tk.Frame(outer, bg=PANEL)
        buttons.pack(fill="x", side="bottom")

        def later() -> None:
            try:
                popup.destroy()
            except tk.TclError:
                pass

        def update_now() -> None:
            later()
            self._start_update_download(release)

        tk.Button(buttons, text="Daha sonra", command=later, bg=PANEL2, fg=TEXT,
                  activebackground=LINE, activeforeground=TEXT, relief="flat", padx=14, pady=8,
                  cursor="hand2").pack(side="right")
        tk.Button(buttons, text="Şimdi güncelle", command=update_now, bg=ACCENT, fg="white",
                  activebackground=ACCENT_H, activeforeground="white", relief="flat", padx=16,
                  pady=8, cursor="hand2", font=(FONT, 9, "bold")).pack(side="right", padx=(0, 8))

    def _start_update_download(self, release: dict) -> None:
        from tkinter import messagebox
        if not getattr(sys, "frozen", False):
            messagebox.showinfo(
                "Sizouse Güncellemesi",
                "Otomatik kurulum yalnızca Derle.bat ile oluşturulan EXE sürümünde çalışır.",
                parent=self,
            )
            return

        # Yeni nesil neon güncelleme penceresi
        popup = tk.Toplevel(self)
        popup.title("Sizouse Güncellemesi")
        popup.configure(bg="#050b1b")
        popup.resizable(False, False)
        popup.transient(self)
        popup.grab_set()
        popup.protocol("WM_DELETE_WINDOW", lambda: None)
        popup.attributes("-topmost", True)

        width, height = 510, 258
        x = max(20, (popup.winfo_screenwidth() - width) // 2)
        y = max(20, (popup.winfo_screenheight() - height) // 2)
        popup.geometry(f"{width}x{height}+{x}+{y}")

        shell = tk.Frame(
            popup, bg="#0b1430", padx=22, pady=19,
            highlightthickness=1, highlightbackground="#287bff"
        )
        shell.pack(fill="both", expand=True, padx=1, pady=1)

        top = tk.Frame(shell, bg="#0b1430")
        top.pack(fill="x")
        icon = tk.Canvas(top, width=58, height=58, bg="#0b1430", highlightthickness=0)
        icon.pack(side="left", padx=(0, 14))
        icon.create_oval(3, 3, 55, 55, outline="#315cff", width=4)
        icon.create_line(29, 14, 29, 37, fill="#ffffff", width=3, arrow="last")
        icon.create_line(18, 36, 40, 36, fill="#ffffff", width=3)

        heading = tk.Frame(top, bg="#0b1430")
        heading.pack(side="left", fill="x", expand=True)
        tk.Label(
            heading, text=f"Sizouse v{release.get('version', '')} indiriliyor",
            bg="#0b1430", fg="#f4f7ff", font=(FONT, 14, "bold")
        ).pack(anchor="w", pady=(5, 3))
        tk.Label(
            heading, text="Güncelleme hazırlanıyor, lütfen bekleyin",
            bg="#0b1430", fg="#aab9dc", font=(FONT, 9)
        ).pack(anchor="w")

        close_btn = tk.Label(
            top, text="×", bg="#0b1430", fg="#aab9dc",
            font=(FONT, 18), cursor="hand2"
        )
        close_btn.pack(side="right", anchor="n")
        close_btn.bind("<Button-1>", lambda _e: None)  # İndirme sürerken pencere kapatılmaz.

        progress_canvas = tk.Canvas(
            shell, height=20, bg="#0b1430", highlightthickness=0
        )
        progress_canvas.pack(fill="x", pady=(22, 10))

        percent_var = tk.StringVar(value="%0")
        detail_var = tk.StringVar(value="İndirme başlatılıyor…")
        eta_var = tk.StringVar(value="Kalan süre hesaplanıyor…")
        speed_var = tk.StringVar(value="Hız ölçülüyor…")

        info = tk.Frame(shell, bg="#0b1430")
        info.pack(fill="x")
        tk.Label(
            info, textvariable=percent_var, bg="#0b1430", fg="#dce8ff",
            font=(FONT, 10, "bold")
        ).pack(side="left")
        tk.Label(
            info, textvariable=detail_var, bg="#0b1430", fg="#aab9dc",
            font=(FONT, 9)
        ).pack(side="right")

        bottom = tk.Frame(shell, bg="#0b1430")
        bottom.pack(fill="x", pady=(13, 0))
        tk.Label(
            bottom, textvariable=eta_var, bg="#0b1430", fg="#ffffff",
            font=(FONT, 10, "bold")
        ).pack(side="left")
        tk.Label(
            bottom, textvariable=speed_var, bg="#0b1430", fg="#8fa8df",
            font=(FONT, 9)
        ).pack(side="right")

        self._update_progress_popup = popup
        started_at = time.perf_counter()
        last_sample_at = started_at
        last_sample_done = 0
        smooth_speed = 0.0
        animation_phase = 0
        current_percent = 0.0

        def rounded_bar(canvas, x1, y1, x2, y2, color, tag):
            radius = max(1, (y2 - y1) // 2)
            canvas.create_oval(x1, y1, x1 + radius * 2, y2, fill=color, outline=color, tags=tag)
            canvas.create_oval(x2 - radius * 2, y1, x2, y2, fill=color, outline=color, tags=tag)
            canvas.create_rectangle(x1 + radius, y1, x2 - radius, y2,
                                    fill=color, outline=color, tags=tag)

        def draw_progress(percent: float, phase: int = 0) -> None:
            progress_canvas.delete("all")
            canvas_width = max(1, progress_canvas.winfo_width())
            bar_y1, bar_y2 = 3, 17
            rounded_bar(progress_canvas, 1, bar_y1, canvas_width - 1, bar_y2, "#1a2852", "track")
            fill_width = int((canvas_width - 2) * max(0.0, min(100.0, percent)) / 100.0)
            if fill_width > 0:
                rounded_bar(progress_canvas, 1, bar_y1, max(15, fill_width), bar_y2, "#287dff", "fill")
                # İlerleme ucunda hareket eden parlak vurgu
                glow_x = max(9, min(canvas_width - 10, fill_width - 4 + (phase % 9)))
                progress_canvas.create_oval(
                    glow_x - 8, 0, glow_x + 8, 20,
                    fill="#8d70ff", outline="", stipple="gray50"
                )

        def animate():
            nonlocal animation_phase
            try:
                if not popup.winfo_exists():
                    return
                animation_phase = (animation_phase + 1) % 36
                # İndirme çemberi ve ilerleme ucunda sürekli hareket eden neon parıltı
                icon.delete("orbit")
                icon.create_arc(5, 5, 53, 53, start=animation_phase * 10,
                                extent=245, style="arc", outline="#55c8ff",
                                width=3, tags="orbit")
                icon.create_oval(24 + 17 * __import__("math").cos(animation_phase * 0.1745) - 3,
                                 24 + 17 * __import__("math").sin(animation_phase * 0.1745) - 3,
                                 24 + 17 * __import__("math").cos(animation_phase * 0.1745) + 3,
                                 24 + 17 * __import__("math").sin(animation_phase * 0.1745) + 3,
                                 fill="#a78bfa", outline="", tags="orbit")
                draw_progress(current_percent, animation_phase)
                popup.after(65, animate)
            except tk.TclError:
                return

        def report(done: int, total: int) -> None:
            nonlocal last_sample_at, last_sample_done, smooth_speed, current_percent
            now = time.perf_counter()
            elapsed = max(0.001, now - last_sample_at)
            instant_speed = max(0.0, (done - last_sample_done) / elapsed)
            if instant_speed > 0:
                smooth_speed = instant_speed if smooth_speed <= 0 else (smooth_speed * 0.65 + instant_speed * 0.35)
            last_sample_at = now
            last_sample_done = done

            percent = (done / total * 100) if total > 0 else 0.0
            current_percent = percent
            mb_done = done / (1024 * 1024)
            mb_total = total / (1024 * 1024) if total > 0 else 0.0
            remaining = max(0, total - done) if total > 0 else 0
            if total > 0 and remaining == 0:
                eta_text = "İndirme tamamlandı"
            elif smooth_speed > 0 and total > 0:
                seconds_left = remaining / smooth_speed
                if seconds_left < 10:
                    eta_text = f"Tahmini kalan süre: {max(1, int(seconds_left + 0.5))} sn"
                elif seconds_left < 60:
                    eta_text = f"Tahmini kalan süre: {int(seconds_left + 0.5)} sn"
                elif seconds_left < 3600:
                    minutes = int(seconds_left // 60)
                    seconds = int(seconds_left % 60)
                    eta_text = f"Tahmini kalan süre: {minutes} dk {seconds} sn"
                else:
                    hours = int(seconds_left // 3600)
                    minutes = int((seconds_left % 3600) // 60)
                    eta_text = f"Tahmini kalan süre: {hours} sa {minutes} dk"
            else:
                eta_text = "Kalan süre hesaplanıyor…"

            speed_text = f"{smooth_speed / (1024 * 1024):.2f} MB/sn" if smooth_speed > 0 else "Hız ölçülüyor…"

            def paint():
                try:
                    if not popup.winfo_exists():
                        return
                    percent_var.set(f"%{percent:.0f}")
                    detail_var.set(
                        f"{mb_done:.1f} / {mb_total:.1f} MB" if total > 0
                        else f"{mb_done:.1f} MB indirildi"
                    )
                    eta_var.set(eta_text)
                    speed_var.set(speed_text)
                    draw_progress(percent)
                except tk.TclError:
                    pass
            self.post(paint)

        animate()

        def worker() -> None:
            try:
                staged = download_and_stage_update(release, progress_callback=report)
                self.post(lambda p=staged: self._finish_update_download(popup, p))
            except Exception as exc:
                self.post(lambda e=str(exc): self._update_download_failed(popup, e))

        threading.Thread(target=worker, name="SizouseUpdateDownload", daemon=True).start()

    def _update_download_failed(self, popup, error: str) -> None:
        from tkinter import messagebox
        try:
            popup.destroy()
        except tk.TclError:
            pass
        messagebox.showerror("Güncelleme başarısız",
                             f"Güncelleme indirilemedi veya doğrulanamadı.\n\n{error}", parent=self)

    def _finish_update_download(self, popup, staged_path: str) -> None:
        try:
            popup.destroy()
        except tk.TclError:
            pass
        from tkinter import messagebox
        if messagebox.askyesno("İndirme tamamlandı",
                               "Güncelleme indirildi ve doğrulandı. Şimdi kurulup Sizouse yeniden başlatılsın mı?",
                               parent=self):
            self._finish_update_install(staged_path)
        else:
            self.notify("Güncelleme indirildi. Kurulum daha sonra yapılabilir.", "info")

    def _finish_update_install(self, staged_path: str) -> None:
        from tkinter import messagebox
        try:
            # Kurulum yardımcısı başlatıldıktan sonra bilgilendirme penceresi
            # gösterme; uygulamayı doğrudan kapat ki güncelleme sessiz ilerlesin.
            launch_update_helper(staged_path)
            self.destroy()
        except Exception as exc:
            log_update_event(f"Güncelleme başlatılamadı: {exc!r}")
            messagebox.showerror("Güncelleme başlatılamadı",
                                 f"{exc}\n\nAyrıntılar: %TEMP%\\SizouseUpdate.log", parent=self)

    def post(self, fn: Callable[[], None]) -> None:
        """Arka plan iş parçacığından ana iş parçacığında çalıştırmak için."""
        self.q.put(fn)

    def _drain(self) -> None:
        try:
            while True:
                self.q.get_nowait()()
        except queue.Empty:
            pass
        except Exception:  # noqa: BLE001
            pass
        self.after(150, self._drain)

    def notify(self, text: str, kind: str = "info") -> None:
        color = {"info": "#9fc0ff", "ok": OK, "warn": WARN, "error": DANGER}.get(kind, "#9fc0ff")
        self.status_msg.configure(text=text, fg=color)
        if self._notify_job:
            self.after_cancel(self._notify_job)
        self._notify_job = self.after(7000, lambda: self.status_msg.configure(text=""))

    def apply_settings(self) -> None:
        kiosk = bool(self.settings.get("kiosk"))
        try:
            self.attributes("-fullscreen", kiosk)
        except tk.TclError:
            pass
        self.status_cafe.configure(text=str(self.settings.get("cafe_name")))

    def _toggle_fullscreen(self) -> None:
        if self.sess.is_admin:
            self.attributes("-fullscreen", not bool(self.attributes("-fullscreen")))

    # ---- üst menü + durum çubuğu
    def _build_shell(self) -> None:
        top = tk.Frame(self.shell, bg=BG_DEEP, height=60)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Frame(self.shell, bg=ACCENT_D, height=2).pack(fill="x")  # Steam başlığı altındaki mavi çizgi
        brand = tk.Frame(top, bg=BG_DEEP)
        brand.pack(side="left", padx=(14, 12))
        self.brand_logo = tk.Label(brand, image=self.images.badge(40), bg=BG_DEEP, bd=0)
        self.brand_logo.pack(side="left")
        label(brand, "SIZOUSE", 15, True, bg=BG_DEEP).pack(side="left", padx=(10, 0))
        self.nav: dict[str, tuple[tk.Frame, tk.Label, tk.Frame]] = {}
        navf = tk.Frame(top, bg=BG_DEEP)
        navf.pack(side="left", fill="y")
        for key, text in NAV:
            f = tk.Frame(navf, bg=BG_DEEP, cursor="hand2")
            lb = tk.Label(f, text=text, fg=MUTED, bg=BG_DEEP,
                          font=(FONT, 10, "bold"), padx=11, cursor="hand2")
            lb.pack(expand=True, fill="both", pady=(14, 0))
            bar = tk.Frame(f, bg=BG_DEEP, height=3)
            bar.pack(fill="x", side="bottom")
            for wd in (f, lb):
                wd.bind("<Button-1>", lambda e, k=key: self.show(k))
                wd.bind("<Enter>", lambda e, k=key: self._nav_hover(k, True))
                wd.bind("<Leave>", lambda e, k=key: self._nav_hover(k, False))
            f.pack(side="left", fill="y")
            self.nav[key] = (f, lb, bar)
            if key in DROPDOWNS:  # üstüne gelince alt menü açılır
                for wd in (f, lb):
                    wd.bind("<Enter>", lambda e, m=key: self._dd_schedule(m, True), add="+")
                    wd.bind("<Leave>", lambda e, m=key: self._dd_schedule(m, False), add="+")

        right = tk.Frame(top, bg=BG_DEEP)
        right.pack(side="right", padx=10)
        Btn(right, "ÇIKIŞ", self.logout, kind="danger", size=9, pady=6, padx=10).pack(side="right", padx=(6, 0))
        Btn(right, "KİLİTLE", self.lock, kind="ghost", size=9, pady=6, padx=10).pack(side="right")
        info = tk.Frame(right, bg=BG_DEEP)
        info.pack(side="right", padx=(6, 14))
        av_box = tk.Frame(right, bg=BG_DEEP)
        av_box.pack(side="right", padx=(10, 0))
        # Durum çerçevesi: renk kullanıcının durumuna göre değişir (Çevrimiçi/Dışarıda/...).
        self.l_avatar = tk.Label(av_box, bg=BG_DEEP, bd=0, cursor="hand2",
                                 highlightthickness=2, highlightbackground=PRESENCE_COLORS["Çevrimiçi"],
                                 highlightcolor=PRESENCE_COLORS["Çevrimiçi"])
        self.l_avatar.pack()
        self.l_presence = tk.Label(av_box, text="", bg=BG_DEEP, fg=PRESENCE_COLORS["Çevrimiçi"],
                                   font=(FONT, 7, "bold"), cursor="hand2", pady=0)
        self.l_presence.pack()
        self.l_avatar.bind("<Button-1>", lambda e: self.open_profile())
        self.l_presence.bind("<Button-1>", self._top_presence_menu)
        # bildirim çanı: profil resminin soluna (okunmamış sayısı kırmızı rozetle)
        self.bell_btn = tk.Label(right, image=self.images.bell(36, 0), bg=BG_DEEP, bd=0, cursor="hand2")
        self.bell_btn.pack(side="right", padx=(6, 0))
        self.bell_btn.bind("<Button-1>", lambda e: self.toggle_notifications())
        self.bell_btn.bind("<Enter>", lambda e: self._bell_hover(True))
        self.bell_btn.bind("<Leave>", lambda e: self._bell_hover(False))
        # duyuru megafonu: bildirim çanının soluna (herkese görünür, misafirlere de)
        self.mega_btn = tk.Label(right, image=self.images.megaphone(36, 0), bg=BG_DEEP, bd=0, cursor="hand2")
        self.mega_btn.pack(side="right", padx=(6, 0))
        self.mega_btn.bind("<Button-1>", lambda e: self.toggle_announcements())
        self.mega_btn.bind("<Enter>", lambda e: self._mega_hover(True))
        self.mega_btn.bind("<Leave>", lambda e: self._mega_hover(False))
        # Yeni sürüm bulunduğunda PNG indirme simgesini göster.
        # Eski, Canvas ile çizilen yeşil daire simgesi tamamen kaldırıldı.
        update_icon_path = Path(__file__).resolve().parent / "assets" / "update_download.png"
        update_icon = Image.open(update_icon_path).convert("RGBA").resize((34, 34), Image.Resampling.LANCZOS)
        self._update_icon_image = ImageTk.PhotoImage(update_icon)
        self.update_btn = tk.Label(right, image=self._update_icon_image, bg=BG_DEEP,
                                   bd=0, cursor="hand2")
        self.update_btn.bind("<Button-1>", self._open_update_notice)
        self.update_btn.pack_forget()
        self.l_user = label(info, "", 10, True, bg=BG_DEEP)
        self.l_user.pack(anchor="e")
        self.l_user.configure(cursor="hand2")
        # Kullanıcı adının üzerine gelince açılan eski Profil / Bildirim ve Ses Ayarları
        # menüsü kaldırıldı. Hesap adına tıklama mevcut profil sayfasını açmaya devam eder.
        self.profile_menu = None
        self.l_user.bind("<Enter>", self._profile_hover_enter)
        self.l_user.bind("<Leave>", self._profile_hover_leave)
        self.l_user.bind("<Button-1>", lambda e: self.open_profile())
        row = tk.Frame(info, bg=BG_DEEP)
        row.pack(anchor="e")
        self.l_time = label(row, "00:00:00", 10, color="#9fc0ff", bg=BG_DEEP)
        self.l_time.pack(side="left")
        self.l_bal = label(row, "", 10, True, color=OK, bg=BG_DEEP)
        self.l_bal.pack(side="left", padx=(12, 0))

        self.content = tk.Frame(self.shell, bg=BG)
        self.content.pack(fill="both", expand=True)

        status = tk.Frame(self.shell, bg=BG_DEEP, height=26)
        status.pack(fill="x", side="bottom")
        status.pack_propagate(False)
        self.status_cafe = label(status, "", 9, color=MUTED, bg=BG_DEEP)
        self.status_cafe.pack(side="left", padx=14)
        label(status, f"v{APP_VERSION}", 9, color=MUTED, bg=BG_DEEP).pack(side="right", padx=14)
        self.status_dl = label(status, "", 9, color=ACCENT_H, bg=BG_DEEP)
        self.status_dl.pack(side="right", padx=14)
        self.friends_launcher = tk.Label(status, text="＋  ARKADAŞLAR VE SOHBET",
                                         fg=ACCENT_H, bg="#2a465e", padx=14, cursor="hand2",
                                         font=(FONT, 9, "bold"))
        self.friends_launcher.pack(side="right", padx=(0, 10), pady=2)
        self.friends_launcher.bind("<Button-1>", lambda e: self.open_friends_chat())
        self.friends_launcher.bind("<Enter>", lambda e: self.friends_launcher.configure(bg="#3a6486", fg="#ffffff"))
        self.friends_launcher.bind("<Leave>", lambda e: self.friends_launcher.configure(bg="#2a465e", fg=ACCENT_H))
        self.status_msg = label(status, "", 9, color="#9fc0ff", bg=BG_DEEP)
        self.status_msg.pack(side="left", padx=14)

    # ---- bildirimler (çan), ekran içi kutu ve sesler
    def _user_key(self, ref: str) -> str:
        r = str(ref or "").strip()
        if r in self.users.users:
            return r
        f = r.casefold()
        return next((k for k, u in self.users.users.items()
                     if str(k).casefold() == f or str(u.get("name", "")).strip().casefold() == f), r)

    def open_group(self, gid: str = "") -> None:
        """Profil > Gruplar bölümünü açar; grup kimliği verilmişse grup penceresini de açar."""
        self.show("profile")
        page = self.views.get("profile")
        if page is None:
            return
        page._show_section("groups")
        if gid and self.social.group(gid):
            from .group_ui import GroupWindow
            GroupWindow.open_for(self, gid)

    def _social_event(self, user: str, kind: str, who: str = "", ref: str = "", text: str = "") -> None:
        """SocialStore'dan gelen olayı (istek, mesaj, yorum, destek yanıtı) bildirime çevirir."""
        target = self._user_key(user)
        if target not in self.users.users:
            return
        wk = self._user_key(who) if who else ""
        name = self.users.users.get(wk, {}).get("name") or who or "Biri"
        text = " ".join(str(text or "").split())
        preview = text if len(text) <= 70 else text[:67] + "…"
        if kind == "friend_request":
            title, body = "Arkadaşlık isteği", f"{name} sana arkadaşlık isteği gönderdi."
        elif kind == "friend_accept":
            title, body = "İstek kabul edildi", f"{name} arkadaşlık isteğini kabul etti."
        elif kind == "message":
            title, body = name, preview
        elif kind == "comment":
            title, body = "Yeni yorum", f"{name}: {preview}"
        elif kind == "support":
            title, body = "Destek yanıtı", preview or "Destek talebine yanıt verildi."
        elif kind == "group_request":
            title, body = "Grup katılım isteği", f"{name}, \"{preview}\" grubuna katılmak istiyor."
        elif kind == "group_accept":
            title, body = "Gruba kabul edildin", f"\"{preview}\" grubuna katılımın onaylandı."
        elif kind == "group_info":
            title, body = "Grup bildirimi", preview
        else:
            return
        self.notifs.add(target, kind, title, body, who=wk, ref=str(ref))

    def refresh_bell(self, force: bool = False) -> None:
        s = self.sess.current
        n = self.notifs.unread_count(s.key) if s and s.role != "guest" else 0
        if force or n != self._notif_count:
            self._notif_count = n
            self.bell_btn.configure(image=self.images.bell(36, n, False))

    def _bell_hover(self, on: bool) -> None:
        self.bell_btn.configure(image=self.images.bell(36, max(0, self._notif_count), on))

    def _set_bell_visible(self, on: bool) -> None:
        """Megafon ve bildirim simgeleri üst menüde sürekli görünür."""
        try:
            # Her iki ikon da tüm hesap türlerinde görünür; yalnızca güncelleme
            # indirme simgesi yeni sürüm bulunduğunda ayrıca gösterilir.
            if not self.bell_btn.winfo_manager():
                self.bell_btn.pack(side="right", padx=(6, 0))
            if not self.mega_btn.winfo_manager():
                self.mega_btn.pack(side="right", padx=(6, 0))
        except (tk.TclError, AttributeError):
            pass

    # ---- duyurular (megafon)
    def _ann_user(self) -> tuple[str, bool]:
        s = self.sess.current
        return (s.key if s else "guest"), bool(not s or s.role == "guest")

    def refresh_megaphone(self, force: bool = False) -> None:
        user, guest = self._ann_user()
        n = self.announcements.unseen_count(user, guest)
        if force or n != self._ann_count:
            self._ann_count = n
            self.mega_btn.configure(image=self.images.megaphone(36, n, False))

    def _mega_hover(self, on: bool) -> None:
        self.mega_btn.configure(image=self.images.megaphone(36, max(0, self._ann_count), on))

    def toggle_announcements(self) -> None:
        pop = self._ann_popup
        if pop is not None:
            try:
                pop.close()
                return
            except tk.TclError:
                self._ann_popup = None
        if time.time() - self._ann_popup_closed_at < 0.3:  # megafona basmak paneli zaten kapattı
            return
        self.announcements.reload_if_changed()
        self._ann_popup = AnnouncementPopup(self, self.mega_btn)

    def _prime_announcements(self) -> int:
        """Oturum açılınca: mevcut duyuruları 'bilinen' say, rozeti kur. Görülmemiş duyuru sayısını döndürür."""
        self.announcements.reload_if_changed()
        self._ann_known = {i["id"] for i in self.announcements.all()}
        self._ann_count = -1
        self.refresh_megaphone(force=True)
        return max(0, self._ann_count)

    def _ann_login_toast(self, n: int) -> None:
        if n > 0:
            self._show_toast({"id": "", "kind": "announcement", "title": "Yeni duyuru",
                              "text": f"{n} yeni duyuru ya da güncelleme haberi var.", "n": 1})
            self._play_sound("announcement")

    def _poll_announcements(self) -> None:
        s = self.sess.current
        if not s:
            return
        self.announcements.reload_if_changed()
        user, guest = self._ann_user()
        fresh = [i for i in self.announcements.all() if i["id"] not in self._ann_known]
        self._ann_known |= {i["id"] for i in fresh}
        mine = [i for i in fresh if i.get("author") == s.name]  # yazarın kendi duyurusu için kutu açma
        if mine:
            self.announcements.mark_seen(user, [i["id"] for i in mine], guest)
        show = [i for i in fresh if i not in mine and i["id"] in {u["id"] for u in self.announcements.unseen(user, guest)}]
        self.refresh_megaphone()
        pop = self._ann_popup
        if pop is not None and fresh:
            try:
                pop._build()
            except tk.TclError:
                self._ann_popup = None
        elif show:
            top = show[0]
            self._show_toast({"id": "", "kind": "announcement", "title": str(top.get("title", "Yeni duyuru")),
                              "text": str(top.get("body", "")) or "Yeni duyuru yayınlandı.", "n": 1})
            self._play_sound("announcement")

    def toggle_notifications(self) -> None:
        s = self.sess.current
        if not s or s.role == "guest":
            return
        pop = self._notif_popup
        if pop is not None:
            try:
                pop.close()
                return
            except tk.TclError:
                self._notif_popup = None
        if time.time() - self._notif_popup_closed_at < 0.3:  # çana basmak paneli zaten kapattı
            return
        self.notifs.reload_if_changed()
        self._notif_popup = NotificationPopup(self, self.bell_btn)

    def _chat_focused(self, who: str) -> bool:
        """O arkadaşla sohbet penceresi şu an açık ve odakta mı?"""
        fw = getattr(self, "_friends_chat_window", None)
        try:
            cw = fw._chat_windows.get(who) if fw is not None and fw.winfo_exists() else None
            if cw is not None and cw.winfo_exists():
                f = cw.focus_displayof()
                return f is not None and f.winfo_toplevel() is cw
        except (tk.TclError, AttributeError):
            pass
        return False

    def _show_toast(self, it: dict) -> None:
        try:
            if self._toast is None:
                self._toast = Toast(self, self.shell)
            self._toast.show(it)
        except tk.TclError:
            pass

    def _play_sound(self, kind: str) -> None:
        s = self.sess.current
        if not s or s.role == "guest":
            return
        prefs = prefs_for(self.users, s.key)
        played = self.sounds.play(kind, prefs, busy=(self.presence == "Müsait Değil"))
        if not played and self.sounds.failed_last:  # sistem çalıcısı yoksa Tk zil sesine düş
            try:
                self.bell()
            except tk.TclError:
                pass

    def _announce(self, fresh: list) -> None:
        """Yeni gelen bildirimler için kutu + ses (en fazla iki farklı tür, 0,5 sn arayla)."""
        fresh = sorted(fresh, key=lambda i: i.get("ts", 0), reverse=True)
        s = self.sess.current
        visible = [i for i in fresh if not (i.get("kind") == "message" and self._chat_focused(i.get("who", "")))]
        for i in fresh:  # açık ve odaktaki sohbetin mesajı zaten görülüyor → okundu say
            if i not in visible and s:
                self.notifs.mark_read(s.key, [i["id"]])
        if visible:
            self._show_toast(visible[0])
        kinds: list[str] = []
        for i in fresh:
            if i["kind"] not in kinds:
                kinds.append(i["kind"])
        for n, kind in enumerate(kinds[:2]):
            if n == 0:
                self._play_sound(kind)
            else:
                self.after(500, lambda k=kind: self._play_sound(k))
        self.refresh_bell()

    def _prime_notifications(self) -> None:
        """Oturum açılınca: mevcut bildirimleri 'görülmüş' say; okunmamış varsa tek kutu + ses ver."""
        s = self.sess.current
        self._notif_seen = set()
        self._notif_count = -1
        ann = self._prime_announcements()
        if not s or s.role == "guest":
            self._set_bell_visible(False)
            self._ann_login_toast(ann)
            return
        self._set_bell_visible(True)
        self.notifs.reload_if_changed()
        items = self.notifs.items(s.key)
        self._notif_seen = {(i["id"], int(i.get("n", 1))) for i in items}
        self.refresh_bell(force=True)
        unread = [i for i in items if not i.get("read")]
        if unread:
            total = self.notifs.unread_count(s.key)
            self._show_toast({"id": "", "kind": unread[0]["kind"], "title": "Bildirimlerin var",
                              "text": f"{total} okunmamış bildirimin var.", "n": 1})
            self._play_sound(unread[0]["kind"])
        else:
            self._ann_login_toast(ann)

    def _poll_notifications(self) -> None:
        try:
            self._poll_announcements()
        except Exception:  # noqa: BLE001
            pass
        try:
            s = self.sess.current
            if s and s.role != "guest":
                self.notifs.reload_if_changed()
                fresh = []
                for it in self.notifs.items(s.key):
                    k = (it["id"], int(it.get("n", 1)))
                    if k not in self._notif_seen:
                        self._notif_seen.add(k)
                        if not it.get("read"):
                            fresh.append(it)
                self.refresh_bell()
                if fresh:
                    self._announce(fresh)
                    pop = self._notif_popup
                    if pop is not None:
                        try:
                            pop._build()
                        except tk.TclError:
                            self._notif_popup = None
        except Exception:  # noqa: BLE001
            pass
        finally:
            self.after(1200, self._poll_notifications)

    def open_notification(self, it: dict) -> None:
        """Bildirime tıklanınca okundu yapar ve ilgili yere götürür."""
        s = self.sess.current
        if not s:
            return
        if it.get("kind") == "announcement":  # duyuru kutusuna tıklandı → megafon panelini aç
            self.toggle_announcements()
            return
        if not it.get("id"):  # oturum açılış özeti → paneli aç
            self.toggle_notifications()
            return
        self.notifs.mark_read(s.key, [it["id"]])
        self.refresh_bell()
        kind, who = it.get("kind"), it.get("who", "")
        try:
            if kind == "friend_request":
                self.show("friends")
            elif kind == "friend_accept":
                self.show("friends", select=who)
            elif kind == "message":
                self.open_friends_chat()
                if who in self.social.friends(s.key):
                    self._friends_chat_window.open_chat(who)
            elif kind == "comment":
                self.show("profile")
            elif kind == "support":
                self.show("support")
            elif kind in ("group_request", "group_accept", "group_info"):
                self.open_group(it.get("ref", ""))
        except Exception as exc:  # noqa: BLE001
            self.notify(f"Bildirim açılamadı: {exc}", "warn")

    # ---- profil resmi / arkadaşlık
    def avatar_photo(self, name: str, size: int):
        # Resolve canonical account keys as well as editable display nicknames.
        # The founder account key is "admin", but its visible nickname may be "Sizouse".
        shown = str(name or "").strip()
        folded = shown.casefold()
        key = next((k for k, u in self.users.users.items()
                    if str(k).casefold() == folded
                    or str(u.get("name", "")).strip().casefold() == folded), None)
        p = self.users.avatar_file(key) if key is not None else None
        if p is None:
            for candidate in ([str(key)] if key is not None else []) + [shown]:
                remote = remote_avatar_file(candidate)
                if remote.exists():
                    p = remote
                    break
        return self.images.avatar(shown, str(p) if p else None, size)

    def users_set_avatar(self, key: str, path: str) -> None:
        self.users.set_avatar(key, path)
        name = self.users.users[key]["name"]
        self.images.forget_avatar(name)
        s = self.sess.current
        if s and s.key == key:
            self.chat.sync_avatar_async(self.users.avatar_file(key))
            self._refresh_avatar()

    def set_avatar(self, key: str, path: str) -> None:
        self.users_set_avatar(key, path)

    def clear_avatar(self, key: str) -> None:
        name = self.users.users.get(key, {}).get("name", key)
        self.users.clear_avatar(key)
        self.images.forget_avatar(name)
        self.chat.sync_avatar_async(clear=True)
        self._refresh_avatar()

    def open_friends_chat(self) -> None:
        if not self.sess.current:
            return
        if getattr(self, "_friends_chat_window", None) is not None:
            try:
                if self._friends_chat_window.winfo_exists():
                    self._friends_chat_window.lift()
                    self._friends_chat_window.refresh_list()
                    return
            except tk.TclError:
                pass
        self._friends_chat_window = FriendsChatWindow(self)

    def _refresh_avatar(self) -> None:
        s = self.sess.current
        if s:
            self.l_avatar.configure(image=self.avatar_photo(s.name, 34))
        self._refresh_top_presence()

    def _refresh_top_presence(self) -> None:
        """Üst bardaki profil resminin çerçevesini ve altındaki durum yazısını günceller."""
        state = getattr(self, "presence", "Çevrimiçi")
        color = PRESENCE_COLORS.get(state, MUTED)
        try:
            if self.sess.current is None:
                self.l_presence.configure(text="")
                return
            self.l_avatar.configure(highlightbackground=color, highlightcolor=color)
            self.l_presence.configure(text="• " + presence_label(state), fg=color)
        except (tk.TclError, AttributeError):
            pass

    def _top_presence_menu(self, event=None) -> None:
        """Durum yazısına tıklayınca durum seçimi: Çevrimiçi, Müsait Değil, Dışarıda, Gizli, Çevrimdışı."""
        if not self.sess.current or self.sess.current.role == "guest":
            return
        menu = tk.Menu(self, **menu_style())
        for state in ("Çevrimiçi", "Müsait Değil", "Dışarda", "Gizli", "Çevrimdışı"):
            menu.add_command(label="●  " + presence_label(state), foreground=PRESENCE_COLORS[state],
                             command=lambda s=state: self.choose_presence(s))
        try:
            menu.tk_popup(event.x_root if event else self.winfo_pointerx(),
                          event.y_root if event else self.winfo_pointery())
        finally:
            menu.grab_release()

    def choose_presence(self, state: str) -> None:
        """Durumu her yerde (üst bar, profil, arkadaş penceresi) tek noktadan değiştirir ve kaydeder."""
        self.presence = state
        self._auto_away = False
        cur = self.sess.current
        if cur and cur.role != "guest":
            ud = self.users.users[cur.key]
            ud["presence"] = state
            if state in PRESENCE_PICKABLE:
                ud["presence_pref"] = state
            self.users.save()
        self._refresh_presence()
        self.notify(f"Durumun: {presence_label(state)}", "ok")

    def _profile_hover_enter(self, event=None) -> None:
        s = self.sess.current
        if not s:
            return
        account_name = self.users.users.get(s.key, {}).get("name") or s.name
        is_founder = bool(s.role == "admin" and s.key == "admin")
        self.l_user.configure(text=f"{account_name}  ◆ KURUCU  ▾" if is_founder else f"{account_name}  ▾",
                              fg="#ff4545" if is_founder else "#9fc0ff")
        # Show a visible profile dropdown immediately below the account name.
        if self.profile_menu is not None:
            try:
                self.update_idletasks()
                self.profile_menu.tk_popup(
                    self.l_user.winfo_rootx(),
                    self.l_user.winfo_rooty() + self.l_user.winfo_height()
                )
            finally:
                try:
                    self.profile_menu.grab_release()
                except tk.TclError:
                    pass

    def _profile_hover_leave(self, event=None) -> None:
        # Keep the normal username visible; the profile menu closes on selection
        # or when the user clicks elsewhere.
        self._update_session_labels()

    def open_profile(self, tab: int = 0) -> None:
        """Navigate to the integrated Profile tab."""
        if not self.sess.current:
            self.notify("Profil için önce oturum açmalısın.", "warn")
            return
        self.show("profile")


    def cycle_presence(self) -> None:
        states = [("Çevrimiçi", OK), ("Müsait Değil", DANGER), ("Dışarda", WARN), ("Gizli", MUTED),
                  ("Çevrimdışı", PRESENCE_COLORS["Çevrimdışı"])]
        names = [x[0] for x in states]
        self.presence = names[(names.index(self.presence) + 1) % len(names)] if self.presence in names else names[0]
        self._auto_away = False
        if self.sess.current and self.sess.current.role != "guest":
            ud = self.users.users[self.sess.current.key]
            ud["presence"] = self.presence
            if self.presence in PRESENCE_PICKABLE:
                ud["presence_pref"] = self.presence
            self.users.save()
        color = dict(states)[self.presence]
        self._refresh_presence()
        self.notify(f"Durumun: {presence_label(self.presence)}", "ok")


    def _refresh_presence(self) -> None:
        self._refresh_top_presence()
        page = self.views.get("profile")  # profil sayfasındaki çerçeve + durum yazısı hemen güncellensin
        if page is not None and hasattr(page, "sync_presence"):
            page.sync_presence()
        # Status is shown beside the user's name in the friends window.
        win = getattr(self, "_friends_chat_window", None)
        if win is not None and hasattr(win, "winfo_exists"):
            try:
                if win.winfo_exists():
                    state = getattr(self, "presence", "Çevrimiçi")
                    color = PRESENCE_COLORS.get(state, MUTED)
                    win.presence_var.set(state)
                    win.presence_menu.configure(text="● " + presence_label(state), fg=color)
            except tk.TclError:
                pass

    def apply_chat(self) -> str:
        err = self.chat.apply_settings()
        if err:
            self.notify(err, "warn")
        cur = self.sess.current
        if cur and cur.role != "guest":
            self.chat.sync_avatar_async(self.users.avatar_file(cur.key))
        return err

    def chat_name(self, session) -> str:
        if session.role == "guest":
            if not self._guest_tag:
                import random

                self._guest_tag = f"{random.randint(1000, 9999)}"
            return f"Misafir-{self._guest_tag}"
        return session.name

    def _on_unread(self, n: int) -> None:
        if "chat" in self.nav:
            self.nav["chat"][1].configure(text=f"SOHBET ({n})" if n else "SOHBET")

    # ---- PROFİL ve MAĞAZA sekmeleri: üstüne gelince açılan alt menü
    _dd = None
    _dd_job = None
    _dd_menu = "profile"

    def _dd_schedule(self, menu: str, entering: bool) -> None:
        if self._dd_job is not None:
            try:
                self.after_cancel(self._dd_job)
            except (tk.TclError, ValueError):
                pass
        if entering:
            self._dd_job = self.after(140, lambda m=menu: self._dd_open(m))
        else:
            self._dd_job = self.after(260, self._dd_check)

    def _dd_alive(self) -> bool:
        try:
            return self._dd is not None and bool(self._dd.winfo_exists())
        except tk.TclError:
            return False

    def _dd_open(self, menu: str = "profile") -> None:
        self._dd_job = None
        s = self.sess.current
        if not s or menu not in DROPDOWNS or menu not in self.nav:
            return
        if menu == "profile" and s.role == "guest":  # profil menüsü misafire kapalı; mağaza menüsü açık
            return
        if self._dd_alive():
            if self._dd_menu == menu:
                return
            self._dd_close()
        self._dd_menu = menu
        f = self.nav[menu][0]
        pop = tk.Toplevel(self)
        self._dd = pop
        pop.overrideredirect(True)
        pop.configure(bg=ACCENT_D)
        try:
            pop.attributes("-topmost", True)
        except tk.TclError:
            pass
        body = tk.Frame(pop, bg=DD_BG, padx=0, pady=6)
        body.pack(padx=1, pady=1)
        for key, text in DROPDOWNS[menu]:
            lb = tk.Label(body, text=text, bg=DD_BG, fg=DD_TEXT, font=(FONT, 10), anchor="w",
                          padx=18, pady=7, width=22, cursor="hand2")
            lb.pack(fill="x")
            lb.bind("<Enter>", lambda e, w=lb: w.configure(bg=DD_HOVER))
            lb.bind("<Leave>", lambda e, w=lb: w.configure(bg=DD_BG))
            lb.bind("<Button-1>", lambda e, k=key: self._dd_pick(k))
        for wd in (pop, body):
            wd.bind("<Enter>", lambda e, m=menu: self._dd_schedule(m, True), add="+")
            wd.bind("<Leave>", lambda e, m=menu: self._dd_schedule(m, False), add="+")
        pop.geometry(f"+{f.winfo_rootx()}+{f.winfo_rooty() + f.winfo_height()}")

    def _dd_check(self) -> None:
        self._dd_job = None
        if not self._dd_alive():
            return
        try:
            px, py = self.winfo_pointerxy()

            def inside(w) -> bool:
                return (w.winfo_rootx() <= px < w.winfo_rootx() + w.winfo_width()
                        and w.winfo_rooty() <= py < w.winfo_rooty() + w.winfo_height())
            if inside(self._dd) or inside(self.nav[self._dd_menu][0]):
                return
        except tk.TclError:
            pass
        self._dd_close()

    def _dd_close(self) -> None:
        if self._dd_alive():
            try:
                self._dd.destroy()
            except tk.TclError:
                pass
        self._dd = None

    def _dd_pick(self, key: str) -> None:
        """Alt menüden seçim: '@ad' bir sayfayı açar, diğerleri Profil sayfasındaki bölümdür."""
        if key.startswith("@"):
            self._dd_close()
            if not self.sess.current:
                return self.notify("Önce oturum açmalısın.", "warn")
            return self.show(key[1:])
        self.open_profile_section(key)

    # eski adlar (testler ve diğer kodlar için)
    def _profile_dd_schedule(self, entering: bool) -> None:
        self._dd_schedule("profile", entering)

    def _profile_dd_open(self) -> None:
        self._dd_open("profile")

    _profile_dd_check = _dd_check
    _profile_dd_alive = _dd_alive
    _profile_dd_close = _dd_close

    def open_profile_section(self, key: str) -> None:
        """Alt menüden seçilen bölüme git (Profil sayfası içindeki bölüm ya da Oyunlar)."""
        self._profile_dd_close()
        if not self.sess.current:
            return self.notify("Profil için önce oturum açmalısın.", "warn")
        if key == "@games":
            return self.show("games")
        self.show("profile")
        page = self.views.get("profile")
        if page is not None:
            page._show_section(key)

    def _nav_hover(self, key: str, on: bool) -> None:
        if key != NAV_PARENT.get(self.current, self.current):
            self.nav[key][1].configure(fg="#ffffff" if on else MUTED)
            self.nav[key][2].configure(bg=HOVER if on else BG_DEEP)

    def _paint_nav(self) -> None:
        cur = NAV_PARENT.get(self.current, self.current)  # Ana Sayfa / Oyunlar → MAĞAZA sekmesi vurgulu
        for k, (f, lb, bar) in self.nav.items():
            sel = k == cur
            lb.configure(fg="#ffffff" if sel else MUTED)
            bar.configure(bg=ACCENT if sel else BG_DEEP)

    def _update_nav_visibility(self) -> None:
        for k, (f, lb, bar) in self.nav.items():
            if k == "admin":
                if self.sess.is_admin:
                    f.pack(side="left", fill="y")
                else:
                    f.pack_forget()

    # ---- görünümler
    def _make_view(self, name: str) -> View:
        c = self.content
        if name == "home":
            return HomeView(self, c)
        if name == "games":
            return LibraryView(self, c, "game")
        if name == "profile":
            return ProfilePage(self, c)
        if name == "apps":
            return LibraryView(self, c, "app")
        if name == "store":
            return StoreView(self, c)
        if name == "community":
            return CommunityView(self, c)
        if name == "downloads":
            return DownloadsView(self, c)
        if name == "friends":
            return FriendsView(self, c)
        if name == "support":
            return SupportView(self, c)
        return AdminView(self, c)

    def show(self, name: str, **kw) -> None:
        if name == "admin" and not self.sess.is_admin:
            name = "home"
        if self.current and self.current in self.views:
            self.views[self.current].pack_forget()
        if name not in self.views:
            try:
                self.views[name] = self._make_view(name)
            except Exception as exc:
                self.notify(f"{name.upper()} sayfası açılamadı: {exc}", "warn")
                return
        self._profile_dd_close()
        self.current = name
        v = self.views[name]
        v.pack(fill="both", expand=True)
        self._paint_nav()
        cur = self.sess.current
        if cur and cur.role != "guest" and name in ("profile", "support", "friends"):  # sayfayı açınca ilgili bildirimler okundu olur
            kinds = {"profile": ("comment",), "support": ("support",), "friends": ("friend_request", "friend_accept")}[name]
            if self.notifs.mark_read_for(cur.key, kinds):
                self.refresh_bell()
        try:
            v.on_show(**kw)
        except Exception as exc:
            self.notify(f"Sayfa yenilenemedi: {exc}", "warn")

    def refresh_views(self) -> None:
        for name, v in self.views.items():
            if name == self.current:
                v.refresh()
            elif name in ("home", "games", "apps"):
                v.refresh() if v.winfo_ismapped() else None

    def open_item(self, it: Item) -> None:
        self.show("games" if it.kind == "game" else "apps", select=it.id)

    # ---- oturum akışı
    def show_login(self, message: str = "", color: str = DANGER) -> None:
        self.shell.pack_forget()
        self.login.pack(fill="both", expand=True)
        self.login.show(message, color)

    def begin_session(self, session) -> None:
        self.login.pack_forget()
        self.shell.pack(fill="both", expand=True)
        self._warned.clear()
        self._update_nav_visibility()
        for v in self.views.values():
            v.destroy()
        self.views.clear()
        self.current = None
        self._update_session_labels()
        self._refresh_avatar()
        ud = self.users.users.get(session.key) if session.role != "guest" else None
        self.presence = (ud or {}).get("presence") or "Çevrimiçi"
        self._auto_away = False
        self.chat.start(self.chat_name(session), session.role)
        self.chat.sync_avatar_async(self.users.avatar_file(session.key) if session.role != "guest" else None)
        self.show("home")
        self.notify(f"Hoş geldin, {session.name}!", "ok")
        self._prime_notifications()
        if not self._assets_started:
            self._assets_started = True
            self.after(800, self.ensure_all_assets)

    def end_session(self, message: str = "", color: str = DANGER) -> None:
        if self._notif_popup is not None:
            try:
                self._notif_popup.close()
            except tk.TclError:
                pass
        if self._ann_popup is not None:
            try:
                self._ann_popup.close()
            except tk.TclError:
                pass
        if self._toast is not None:
            self._toast.hide()
        self._notif_seen = set()
        self.chat.stop()
        self._guest_tag = ""
        self._on_unread(0)
        summary = self.sess.logout()  # kullanıcıyı otomatik Çevrimdışı yapar
        self._auto_away = False
        self.presence = "Çevrimdışı"
        self._refresh_presence()
        self.show_login(message, color)
        if summary and summary["role"] == "guest":
            msgbox(self, "Oturum Sona Erdi",
                   f"Süre: {fmt_duration(summary['seconds'])}\nÖdenecek tutar: {fmt_money(summary['cost'], self.cur)}\n\nLütfen kasada ödeme yapın.",
                   "ok")

    def logout(self) -> None:
        if confirm(self, "Çıkış", "Oturumu kapatmak istiyor musun?", "ÇIKIŞ YAP"):
            self.end_session("Oturum kapatıldı.", MUTED)

    def lock(self) -> None:
        self.end_session("Oturum kilitlendi.", MUTED)

    def _update_session_labels(self) -> None:
        s = self.sess.current
        if not s:
            return
        role = {"admin": "Yönetici", "user": "Üye", "guest": "Misafir"}[s.role]
        account_name = self.users.users.get(s.key, {}).get("name") or s.name
        is_founder = bool(s.role == "admin" and s.key == "admin")
        self.l_user.configure(text=f"{account_name}  ◆ KURUCU" if is_founder else account_name,
                              fg="#ff4545" if is_founder else TEXT)
        self.l_time.configure(text=fmt_duration(s.seconds))
        if self.sess.is_free():
            self.l_bal.configure(text="Ücretsiz", fg=OK)
        elif s.role == "user":
            b = self.sess.balance() or 0.0
            self.l_bal.configure(text=fmt_money(b, self.cur), fg=OK if b > 1 else WARN)
        elif s.role == "guest":
            self.l_bal.configure(text=fmt_money(s.cost, self.cur), fg=WARN)
        else:
            self.l_bal.configure(text="")

    def _update_auto_presence(self) -> None:
        """Windows idle detection: after 5 minutes without input, show Dışarda."""
        cur = self.sess.current
        if not cur or cur.role == "guest" or self.presence == "Gizli":
            return
        try:
            import ctypes
            from ctypes import wintypes
            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
            info = LASTINPUTINFO()
            info.cbSize = ctypes.sizeof(LASTINPUTINFO)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
                return
            idle_ms = (ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF
            if idle_ms >= 5 * 60 * 1000 and self.presence == "Çevrimiçi":
                self.presence = "Dışarda"
                self._auto_away = True
                self.users.users[cur.key]["presence"] = self.presence
                self.users.save()
                self._refresh_presence()
            elif idle_ms < 60 * 1000 and self._auto_away:
                self.presence = "Çevrimiçi"
                self._auto_away = False
                self.users.users[cur.key]["presence"] = self.presence
                self.users.save()
                self._refresh_presence()
        except Exception:
            # Unsupported platforms simply keep the manually selected status.
            return

    def _tick(self) -> None:
        try:
            if self.sess.current:
                self._update_auto_presence()
                cu = self.users.users.get(self.sess.current.key) if self.sess.current.role != "guest" else None
                if cu is not None and cu.get("presence") != "Çevrimdışı":
                    cu["last_seen"] = time.time()  # "hâlâ buradayım" işareti (15 sn'de bir diske yazılır)
                res = self.sess.tick()
                self._update_session_labels()
                if res == "out_of_balance":
                    self.end_session("Bakiyeniz bitti. Lütfen kasadan bakiye yükletin.", WARN)
                else:
                    rem = self.sess.remaining_seconds()
                    if rem is not None:
                        for mark in (300, 60):
                            if rem <= mark and mark not in self._warned:
                                self._warned.add(mark)
                                self.notify(f"Dikkat! Kalan süre yaklaşık {mark // 60} dakika.", "warn")
            if time.time() - self._last_save > 15:
                self._last_save = time.time()
                self.users.save()
        finally:
            self.after(1000, self._tick)

    def _poll_downloads(self) -> None:
        n = self.dl.active_count()
        self.status_dl.configure(text=f"↓ {n} aktif indirme" if n else "")
        if self.current == "downloads" and "downloads" in self.views:
            self.views["downloads"].refresh()
        self.after(500, self._poll_downloads)

    # ---- başlatma ve arka plan işleri
    def launch(self, it: Item) -> None:
        if not self.sess.current:
            return

        if not launchable(it):
            self._resolve_then_launch(it)
            return

        ok, err = launch_item(it)
        if not ok:
            return msgbox(self, "Başlatılamadı", err, "error")
        self._track_playtime(it)
        self.sess.note_game(it.name)
        it.launches += 1
        it.last_played = time.time()
        current = self.sess.current
        if current and current.role != "guest":
            user = self.users.users.get(current.key, {})
            stats = user.setdefault("game_stats", {})
            stat = stats.setdefault(it.id, {"playtime": 0, "last_played": 0})
            stat["last_played"] = time.time()
            self.users.save()
        self.lib.save()
        self.notify(f"{it.name} başlatılıyor…", "ok")
        self.refresh_views()

    def toggle(self, it: Item) -> None:
        """OYNA / DURDUR: çalışıyorsa kapatır, değilse başlatır."""
        if not is_running(it.id):
            self.launch(it)
            return

        def work() -> None:
            n = stop_item(it)
            self.post(lambda: (self.notify(f"{it.name} kapatıldı." if n else f"{it.name} durduruldu.", "ok"),
                               self.refresh_views()))

        threading.Thread(target=work, daemon=True).start()

    def _track_playtime(self, it: Item) -> None:
        """Track shared library totals and independent per-account playtime."""
        session = self.sess.current
        user_key = session.key if session and session.role != "guest" else None
        state = {"save": time.time(), "ui": time.time()}

        def tick(sec: int) -> None:
            elapsed = max(0, int(sec))
            it.playtime += elapsed
            if user_key:
                user = self.users.users.get(user_key, {})
                stats = user.setdefault("game_stats", {})
                stat = stats.setdefault(it.id, {"playtime": 0, "last_played": time.time()})
                stat["playtime"] = int(stat.get("playtime", 0) or 0) + elapsed
                stat["last_played"] = time.time()
            now = time.time()
            if now - state["save"] >= 30:
                state["save"] = now
                self.lib.save()
                if user_key:
                    self.users.save()
            if now - state["ui"] >= 30:
                state["ui"] = now
                self.post(self.refresh_views)

        def end() -> None:
            self.lib.save()
            if user_key:
                self.users.save()
            self.post(self.refresh_views)

        track_playtime(it, tick, end)

    def ensure_assets(self, it: Item, force: bool = False) -> None:
        """Tek öğenin simge / kapak resmini arka planda hazırlar."""
        threading.Thread(target=self._assets_worker, args=([it], force), daemon=True).start()

    def ensure_all_assets(self) -> None:
        """Görseli olmayan tüm öğeler için (oturum başına bir kez) arka planda görsel arar."""
        def work() -> None:
            for it in self.lib.items:  # yolu/Steam kimliği olmayanları bilgisayarda kendisi bulsun
                if not launchable(it) and not it.path:
                    try:
                        r = resolve_install(it)
                        if r:
                            apply_resolution(it, r)
                    except Exception:  # noqa: BLE001
                        pass
            self.lib.save()
            todo = [i for i in self.lib.items if i.id not in self._tried
                    and (not (i.cover or i.icon) or (i.steam_id and i.kind == "game" and not (i.logo and i.hero))
                         or (i.kind == "game" and not i.cover and official_art_key(i.name)))]
            if todo:
                self._assets_worker(todo, False)
            else:
                self.post(self.refresh_views)

        threading.Thread(target=work, daemon=True).start()

    def _assets_worker(self, items: list[Item], force: bool) -> None:
        for it in items:
            if force:
                self._tried.discard(it.id)
            try:
                self._fetch_assets(it)
            except Exception:  # noqa: BLE001
                pass
            self._tried.add(it.id)
        self.lib.save()
        self.post(self.refresh_views)

    def _fetch_assets(self, it: Item) -> None:
        cd = covers_dir()
        if not it.steam_id and it.kind == "game" and not it.cover and not it.path:
            found = steam_lookup(it.name)  # adıyla Steam'de ara (yalnızca görsel için; başlatmayı değiştirmez)
            appid = found or ""
        else:
            appid = it.steam_id
        if appid and it.steam_id and not it.cover and is_seed_steam_id(it):
            # Hazır listedeki AppID'nin gerçekten bu oyuna ait olduğunu Steam'e sorarak doğrula:
            # yanlışsa düzelt (yanlış oyunun resmi / başlatması olmasın).
            fixed = verify_steam_id(it.name, it.steam_id)
            if fixed != it.steam_id:
                it.steam_id = fixed
                appid = fixed
        if appid and not it.cover:
            ok_c, ok_h = fetch_steam_art(appid, cd / f"steam_{appid}.jpg", cd / f"hero_{appid}.jpg")
            if ok_c:
                it.cover = str(cd / f"steam_{appid}.jpg")
            if ok_h:
                it.hero = str(cd / f"hero_{appid}.jpg")
        elif appid and it.cover and not it.hero and it.kind == "game":  # eski kayıtlarda eksik geniş afişi tamamla
            if fetch_steam_art(appid, cd / f"steam_{appid}.jpg.tmp", cd / f"hero_{appid}.jpg")[1]:
                it.hero = str(cd / f"hero_{appid}.jpg")
            try:
                (cd / f"steam_{appid}.jpg.tmp").unlink()
            except OSError:
                pass
        if appid and it.kind == "game" and not it.logo and it.steam_id:
            if fetch_steam_logo(appid, cd / f"logo_{appid}.png"):
                it.logo = str(cd / f"logo_{appid}.png")
        # Steam profil kartı görseli: özel kullanıcı görseli varsa koru;
        # yoksa her Steam oyunu için resmi Steam header görselini indir.
        # Steam'de olmayan oyunlar (Valorant, League of Legends, TFT...): resmi sitedeki orijinal kapak/afiş
        if it.kind == "game" and not it.cover and official_art_key(it.name):
            art = cd / f"official_{re.sub(r'[^a-z0-9]+', '_', it.name.strip().casefold())}.jpg"
            page = next((str(e.get("url") or "") for e in load_catalog()
                         if str(e.get("name", "")).casefold() == it.name.strip().casefold()), "")
            if (art.is_file() and _valid_image(art)) or fetch_official_art(it.name, art, (page,)):
                it.cover = str(art)
                if not it.hero:
                    it.hero = str(art)
        if it.kind == "game" and not it.profile_art:
            if "counter-strike 2" in it.name.casefold():
                bundled = Path(__file__).parent / "assets" / "cs2_profile_card.png"
                if bundled.is_file():
                    it.profile_art = str(bundled)
            elif appid:
                art_dir = Path(self.data_path) / "game_profile_art"
                art_dir.mkdir(parents=True, exist_ok=True)
                art_dest = art_dir / f"steam_{appid}_header.jpg"
                if art_dest.is_file() or fetch_steam_header(str(appid), art_dest):
                    it.profile_art = str(art_dest)
        if not it.icon and not it.cover and it.path:
            dest = cd / f"icon_{it.id}.png"
            if extract_icon(it.path, dest):
                it.icon = str(dest)
        if not it.icon and not it.cover:
            dom = catalog_domain(it.name)  # katalogda tanıdığımız bir uygulamaysa sitesinin logosu
            if dom and fetch_favicon(dom, cd / f"icon_{it.id}.png"):
                it.icon = str(cd / f"icon_{it.id}.png")
        self.images.forget(it.id)

    # ---- otomatik bul / indir / kur / başlat
    def _resolve_then_launch(self, it: Item) -> None:
        self.notify(f"{it.name} aranıyor…")

        def work() -> None:
            r = resolve_install(it)
            self.post(lambda: self._after_resolve(it, r))

        threading.Thread(target=work, daemon=True).start()

    def _after_resolve(self, it: Item, r: Optional[dict]) -> None:
        if r:
            apply_resolution(it, r)
            self.lib.save()
            self.images.forget(it.id)
            self.ensure_assets(it)
            if launchable(it):
                self.launch(it)
                return
        self._offer_install(it)

    def _offer_install(self, it: Item) -> None:
        entry = catalog_entry(it.name)
        appid = it.steam_id or (str(entry.get("steam_id", "")) if entry and entry.get("mode") == "steam" else "")
        if appid:  # Steam oyunu ama Steam kurulu değil
            it.steam_id = appid
            self.lib.save()
            st = catalog_entry("Steam")
            if st and confirm(self, "Steam gerekli",
                              f"“{it.name}” Steam üzerinden çalışır ama Steam bu bilgisayarda bulunamadı.\n"
                              "Steam'i indirip kurayım mı? Kurulum bitince oyunu otomatik başlatırım.", "İNDİR VE KUR"):
                self._install_entry(st, it, launch=True)
            return
        if entry and entry.get("mode") == "download":
            if confirm(self, "Kurulu değil", f"“{it.name}” bilgisayarda bulunamadı.\nİndirip kurayım mı? Kurulum bitince otomatik başlatırım.",
                       "İNDİR VE KUR"):
                self._install_entry(entry, it, launch=True)
            return
        if entry:  # yalnızca resmi sayfa var
            if confirm(self, "Kurulu değil", f"“{it.name}” bilgisayarda bulunamadı.\nResmî indirme sayfasını açayım mı? "
                       "Kurulumu bitirdiğinde otomatik başlatırım.", "SAYFAYI AÇ"):
                self._install_entry(entry, it, launch=True)
            return
        if it.kind == "game" and it.id not in self._looked:  # katalogda yok: Steam'de var mı?
            self._looked.add(it.id)
            self.notify(f"“{it.name}” Steam'de aranıyor…")

            def work() -> None:
                found = steam_lookup(it.name)
                self.post(lambda: self._after_lookup(it, found))

            threading.Thread(target=work, daemon=True).start()
            return
        self._manual_pick(it)

    def _after_lookup(self, it: Item, appid: Optional[str]) -> None:
        if appid:
            it.steam_id = appid
            self.lib.save()
            self.ensure_assets(it)
            self.launch(it)
        else:
            self._manual_pick(it)

    def _manual_pick(self, it: Item) -> None:
        if confirm(self, "Bulunamadı", f"“{it.name}” bilgisayarda otomatik bulunamadı.\nDosyasını kendin seçmek ister misin?", "SEÇ"):
            if ItemDialog(self, it.kind, it).run():
                self.refresh_views()

    def _install_entry(self, entry: dict, it: Optional[Item], launch: bool) -> None:
        mode = entry.get("mode", "page")
        if mode == "download":
            silent = str(entry.get("silent", "")) if self.settings.get("silent_install") else ""
            self.dl.start(entry["name"], entry["url"], entry.get("kind", "app"), auto_install=True, silent=silent)
            self.notify(f"{entry['name']} indiriliyor; bitince otomatik kurulacak…", "ok")
        elif mode == "steam":
            open_path(f"steam://install/{entry['steam_id']}")
            self.notify(f"{entry['name']} için Steam kurulum penceresi açıldı.", "ok")
        else:
            webbrowser.open(entry["url"])
            self.notify(f"{entry['name']} sayfası açıldı. Kurulum bitince otomatik tanıyacağım.", "ok")
        if it is not None:
            self._watch_install(it, launch)

    def _download_done(self, d) -> None:
        if not d.auto_install or d.status != "done":
            return
        try:
            run_installer(d.dest, d.silent)
            self.notify(f"{d.name} kurulumu başlatıldı…", "ok")
        except Exception as e:  # noqa: BLE001
            msgbox(self, "Kurulum başlatılamadı", f"{e}\n\nİndirilen dosya: {d.dest}", "error")

    def _watch_install(self, it: Item, launch: bool, tries: int = 0) -> None:
        """Kurulum bitene kadar (en çok ~20 dk) 5 saniyede bir kontrol eder; bulunca bağlar ve isteniyorsa başlatır."""
        if tries == 0:
            if it.id in self._watching:
                return
            self._watching.add(it.id)
        if tries >= 240 or not self.sess.current:
            self._watching.discard(it.id)
            if self.sess.current:
                self.notify(f"{it.name} kurulumu tamamlanmadı. Kurulum bittiyse tekrar Başlat'a basın.", "warn")
            return

        def work() -> None:
            r = resolve_install(it)
            self.post(lambda: self._watch_result(it, r, launch, tries))

        threading.Thread(target=work, daemon=True).start()

    def _watch_result(self, it: Item, r: Optional[dict], launch: bool, tries: int) -> None:
        if r is None:  # henüz kurulmadı: 5 sn sonra tekrar bak
            self.after(5000, lambda: self._watch_install(it, launch, tries + 1))
            return
        self._watching.discard(it.id)
        apply_resolution(it, r)
        self.lib.save()
        self.images.forget(it.id)
        self.ensure_assets(it)
        self.refresh_views()
        if launch and launchable(it) and self.sess.current:
            self.notify(f"{it.name} kuruldu, başlatılıyor…", "ok")
            self.launch(it)
        else:
            self.notify(f"{it.name} kuruldu ve kütüphaneye bağlandı.", "ok")

    def store_install(self, entry: dict) -> None:
        """Mağazadaki bir kartın düğmesi: kütüphaneye ekle + bul/kur."""
        kind = entry.get("kind", "app")
        it = next((i for i in self.lib.items if i.kind == kind and i.name.casefold() == entry["name"].casefold()), None)
        if it is None:
            it = self.lib.add(Item(kind=kind, name=entry["name"], category=entry.get("category", ""),
                                   steam_id=str(entry.get("steam_id", ""))))
            self.ensure_assets(it)
            self.refresh_views()
        if entry.get("mode") == "steam":
            self.launch(it)  # Steam, oyun kurulu değilse kurulum penceresini kendisi açar
            return
        r = resolve_install(it)
        if r:  # zaten kurulu
            apply_resolution(it, r)
            self.lib.save()
            self.refresh_views()
            self.notify(f"{it.name} zaten kurulu; kütüphaneye bağlandı.", "ok")
            return
        self._install_entry(entry, it, launch=False)

    # ---- çıkış
    def request_exit(self) -> None:
        s = self.sess.current
        if s and s.role == "admin" or not self.settings.get("kiosk"):
            if confirm(self, "Sizouse'u Kapat", "Programı kapatmak istediğinize emin misiniz?", "KAPAT", danger=True):
                self.quit_app()
            return
        pw = ask_password(self, "Yönetici Şifresi", "Programı kapatmak için yönetici şifresini girin.")
        if pw and self.users.verify_any_admin(pw):
            self.quit_app()
        elif pw is not None:
            msgbox(self, "Hata", "Şifre hatalı.", "error")

    def quit_app(self) -> None:
        try:
            if self.sess.current:
                self.sess.logout()
            self.users.save()
            self.lib.save()
        finally:
            self.destroy()


# =========================================================================== giriş noktası
def _single_instance() -> bool:
    if not IS_WIN:
        return True
    try:
        import ctypes

        windll = getattr(ctypes, "windll")
        windll.kernel32.CreateMutexW(None, False, "Local\\SizouseLauncherMutex")
        return windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS
    except Exception:  # noqa: BLE001
        return True


def run_launch_only(item_id: str) -> bool:
    """Arayüz açmadan tek bir öğeyi başlatır (--launch / EXE başlatıcı)."""
    lib = Library()
    it = lib.get(item_id)
    root = tk.Tk()
    root.withdraw()
    try:
        if it is None:
            msgbox_simple("Sizouse", "Bu başlatıcının bağlı olduğu oyun/uygulama kütüphanede bulunamadı.")
            return False
        ok, err = launch_item(it)
        if not ok:
            msgbox_simple("Sizouse", err)
            return False
        it.launches += 1
        it.last_played = time.time()
        lib.save()
        return True
    finally:
        root.destroy()


def msgbox_simple(title: str, text: str) -> None:
    from tkinter import messagebox

    messagebox.showerror(title, text)


def main(argv: Optional[list[str]] = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    target: Optional[str] = None
    if "--launch" in argv:
        i = argv.index("--launch")
        target = argv[i + 1] if len(argv) > i + 1 else None
    elif getattr(sys, "frozen", False):
        side = Path(sys.executable).with_suffix(".sizouse")
        if side.exists():
            try:
                target = json.loads(side.read_text("utf-8")).get("id")
            except (OSError, ValueError):
                target = None
    if target:
        sys.exit(0 if run_launch_only(target) else 1)
    if not _single_instance():
        return
    App().mainloop()
