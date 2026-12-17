# -*- coding: utf-8 -*-
"""Sizouse - ekranlar ve diyaloglar."""
from __future__ import annotations

import os
import shutil
import threading
import time
import tkinter as tk
import re
import webbrowser
from PIL import ImageTk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk
from typing import TYPE_CHECKING, Optional

from .social import (REVIEW_MAX_CHARS, SCREENSHOT_MAX, SHOWCASE_CAPTION_MAX, SHOWCASE_MAX, review_label,
                     screenshot_add, screenshot_count, screenshot_items, screenshot_remove, showcase_add,
                     showcase_caption, showcase_items, showcase_remove)
from . import imaging
from .announcements import BODY_MAX, KINDS as ANN_KINDS, TITLE_MAX, VERSION_MAX, image_path, kind_label
from .notification_ui import AnnouncementDetail
from .core import (
    fmt_ago,
    Item, covers_dir, create_item_bat, create_item_exe, create_item_lnk, create_lnk, desktop_dir,
    catalog_action, fetch_favicon, fetch_steam_header, fmt_date, fmt_duration, fmt_money, fmt_playtime, fmt_size, load_catalog,
    open_path, reveal_in_explorer, safe_name, scan_start_menu, scan_steam, self_command,
    set_startup, startup_enabled, IS_WIN, APP_VERSION, is_running,
    PRESENCE_COLORS, PRESENCE_PICKABLE, last_online_text, presence_of, presence_label,
)
from .ui import (
    ACCENT, ACCENT_D, ACCENT_H, BG, CARD, DANGER, FONT, HEADER, HOVER, LINE, MUTED, OK, PANEL, PANEL2, SURFACE,
    SURFACE_HI, TEXT, WARN,
    Btn, Dialog, ScrollFrame, confirm, label, make_check, make_entry, make_radio, make_search, menu_style, msgbox,
    section_title, title_label, tr_upper, dark_titlebar,
)

from .chat import test_server

if TYPE_CHECKING:
    from .app import App


# =========================================================================== temel
class View(tk.Frame):
    def __init__(self, app: "App", master):
        super().__init__(master, bg=BG)
        self.app = app

    def _is_founder(self) -> bool:
        session = getattr(self.app.sess, "current", None)
        key = str(getattr(session, "key", "") or "").strip().casefold()
        # Keep the same founder account identity used by the profile header.
        return bool(session and session.role == "admin" and key in {"admin", "sizouse"})

    def on_show(self, **kw) -> None:
        self.refresh()

    def refresh(self) -> None:
        pass


def stat_tile(master, title: str, value: str, color: str = ACCENT_H) -> tk.Frame:
    """Steam tarzı bilgi kutusu: koyu yüzey, üstte ince renkli şerit."""
    f = tk.Frame(master, bg=SURFACE, highlightthickness=1, highlightbackground="#243447")
    tk.Frame(f, bg=color, height=2).pack(fill="x")
    inner = tk.Frame(f, bg=SURFACE, padx=18, pady=11)
    inner.pack(fill="both", expand=True)
    label(inner, tr_upper(title), 8, True, color=MUTED).pack(anchor="w")
    label(inner, value, 16, True, color=color).pack(anchor="w", pady=(2, 0))
    return f


def _split_path(p: str) -> tuple[str, str]:
    """(klasör, dosya adı) — Windows yollarını her platformda doğru böler."""
    import ntpath
    return ntpath.split(p) if "\\" in p or (len(p) > 1 and p[1] == ":") else os.path.split(p)


def _value_box(master, title: str, icon: str, badge: tuple[str, str] = ("", MUTED)) -> tk.Frame:
    """Başlıklı, çerçeveli bir bilgi kutusu; içeriği dönen çerçeveye eklenir."""
    box = tk.Frame(master, bg=PANEL)
    head = tk.Frame(box, bg=PANEL)
    head.pack(fill="x", pady=(0, 6))
    label(head, icon, 10, color=ACCENT_H).pack(side="left", padx=(0, 6))
    label(head, title, 9, True, color=MUTED).pack(side="left")
    if badge[0]:
        label(head, badge[0], 9, True, color=badge[1]).pack(side="right")
    inner = tk.Frame(box, bg=PANEL2, highlightthickness=1, highlightbackground=LINE, padx=14, pady=10)
    inner.pack(fill="x")
    box.inner = inner  # type: ignore[attr-defined]
    return box


def _mono(master, text: str, color: str = TEXT, size: int = 10, wrap: int = 600, bold: bool = False) -> tk.Label:
    return tk.Label(master, text=text, fg=color, bg=master.cget("bg"), font=("Consolas", size, "bold" if bold else "normal"),
                    wraplength=wrap, justify="left", anchor="w")


class ItemCard(tk.Frame):
    """Steam kütüphanesi kapsülü: üzerine gelince çerçeve parlar, zemin açılır."""

    def __init__(self, master, app: "App", item: Item, command, w: int = 170, h: int = 236):
        super().__init__(master, bg=CARD, highlightthickness=1, highlightbackground="#243447", cursor="hand2")
        img = app.images.cover(item, w, h)
        pic = tk.Label(self, image=img, bg=CARD, bd=0)
        pic.pack()
        name = tk.Label(self, text=item.name, fg="#ffffff", bg=CARD, font=(FONT, 10, "bold"), anchor="w",
                        justify="left", wraplength=w - 16)
        name.pack(fill="x", padx=8, pady=(8, 0))
        sub = tk.Label(self, text=item.category or fmt_playtime(item.playtime), fg=MUTED, bg=CARD,
                       font=(FONT, 9), anchor="w")
        sub.pack(fill="x", padx=8, pady=(0, 8))
        self._parts = (pic, name, sub)
        for wd in (self, pic, name, sub):
            wd.bind("<Button-1>", lambda e: command())
            wd.bind("<Enter>", lambda e: self._hover(True))
            wd.bind("<Leave>", lambda e: self._hover(False))

    def _hover(self, on: bool) -> None:
        bg = SURFACE_HI if on else CARD
        self.configure(highlightbackground=ACCENT_H if on else "#243447", bg=bg)
        for wd in self._parts:
            try:
                wd.configure(bg=bg)
            except tk.TclError:
                pass


# =========================================================================== ana sayfa (Steam mağazası düzeni)
class HomeView(View):
    HERO_H = 320
    SIDE_W = 270
    ROTATE_MS = 7000

    def __init__(self, app: "App", master):
        super().__init__(app, master)
        self.sf = ScrollFrame(self)
        self.sf.pack(fill="both", expand=True)
        self.hero: Optional[tk.Canvas] = None
        self.hero_btns: list[Btn] = []
        self._feat: list[Item] = []
        self._fi = 0
        self._rot: Optional[str] = None
        self._side_rows: list[tuple] = []

    def destroy(self) -> None:
        self._cancel_rotation()
        super().destroy()

    # ---- yaşam döngüsü
    def refresh(self) -> None:
        a = self.app
        inner = self.sf.inner
        self._cancel_rotation()
        self.hero, self._side_rows, self.hero_btns = None, [], []
        for w in inner.winfo_children():
            w.destroy()
        pad = tk.Frame(inner, bg=BG)
        pad.pack(fill="x", padx=32, pady=22)

        games = a.lib.of_kind("game")
        self._feat = self._featured(games)
        self._fi = min(self._fi, max(0, len(self._feat) - 1))
        if self._feat:
            self._build_carousel(pad)
        else:
            self._build_brand_hero(pad)

        s = a.sess.current
        row = tk.Frame(pad, bg=BG)
        row.pack(fill="x", pady=(18, 0))
        tiles = [
            stat_tile(row, "OYUN", str(len(games))),
            stat_tile(row, "TOPLAM OYNAMA SÜRESİ", fmt_playtime(a.lib.total_playtime())),
        ]
        if s and s.role == "user":
            tiles.append(stat_tile(row, "BAKİYE", fmt_money(a.sess.balance() or 0, a.cur), OK))
        elif s and s.role == "guest":
            tiles.append(stat_tile(row, "MİSAFİR ÜCRETİ", fmt_money(s.cost, a.cur), WARN))
        for t in tiles:
            t.pack(side="left", padx=(0, 14))

        if not games:
            self._empty(pad)
            return
        per = self._per_row()
        recent = [i for i in a.lib.recent(per) if i.kind == "game"]
        favs = [i for i in games if i.favorite][:per]
        top = sorted([g for g in games if g.playtime > 0], key=lambda g: -g.playtime)[:per]
        newest = sorted(games, key=lambda g: -g.added)[:per]
        if recent:
            self._shelf(pad, "Son Oynananlar", recent)
        if favs:
            self._shelf(pad, "Favorilerin", favs)
        if top:
            self._shelf(pad, "En Çok Oynananlar", top)
        self._shelf(pad, "Yeni Eklenenler", newest, "TÜMÜNÜ GÖR", lambda: a.show("games"))

    def _per_row(self) -> int:
        try:
            w = self.winfo_width()
        except tk.TclError:
            w = 0
        return 6 if w < 400 else max(4, min(9, (w - 90) // 184))

    def _featured(self, games: list[Item]) -> list[Item]:
        out: list[Item] = []
        seen: set[str] = set()

        def add(items) -> None:
            for it in items:
                if it.id not in seen and len(out) < 5:
                    seen.add(it.id)
                    out.append(it)

        add([i for i in self.app.lib.recent(3) if i.kind == "game"])
        add([i for i in games if i.favorite])
        add(sorted(games, key=lambda g: -g.playtime))
        add([g for g in games if g.cover or g.hero])
        add(games)
        return out

    # ---- öne çıkan kaydırıcı
    def _build_carousel(self, pad: tk.Frame) -> None:
        a = self.app
        row = tk.Frame(pad, bg=BG)
        row.pack(fill="x")
        side = tk.Frame(row, bg=SURFACE, width=self.SIDE_W, highlightthickness=1, highlightbackground="#243447")
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        self.hero = tk.Canvas(row, height=self.HERO_H, bg=BG, highlightthickness=0, cursor="hand2")
        self.hero.pack(side="left", fill="both", expand=True)
        label(side, "ÖNE ÇIKANLAR", 9, True, color=ACCENT_H, bg=SURFACE).pack(anchor="w", padx=14, pady=(12, 6))
        for i, it in enumerate(self._feat):
            r = tk.Frame(side, bg=SURFACE, cursor="hand2")
            r.pack(fill="x")
            bar = tk.Frame(r, bg=SURFACE, width=3)
            bar.pack(side="left", fill="y")
            pic = tk.Label(r, image=a.images.tile(it, 44), bg=SURFACE, bd=0)
            pic.pack(side="left", padx=(10, 10), pady=7)
            txt = tk.Frame(r, bg=SURFACE)
            txt.pack(side="left", fill="x", expand=True)
            nm = tk.Label(txt, text=it.name, fg="#ffffff", bg=SURFACE, font=(FONT, 10, "bold"), anchor="w")
            nm.pack(fill="x")
            sub = tk.Label(txt, text=it.category or fmt_playtime(it.playtime), fg=MUTED, bg=SURFACE,
                           font=(FONT, 9), anchor="w")
            sub.pack(fill="x")
            parts = [r, pic, txt, nm, sub]
            for wd in parts:
                wd.bind("<Button-1>", lambda e, i=i: self._set_slide(i, True))
            self._side_rows.append((bar, parts))
        self.btn_play = Btn(self.hero, "▶  OYNA", self._play_current, kind="success", size=12, padx=26, pady=9)
        self.btn_info = Btn(self.hero, "DETAYLAR", self._open_current, kind="ghost", size=11, padx=20, pady=9)
        self.hero_btns = [self.btn_play, self.btn_info]
        self.hero.bind("<Configure>", lambda e: self._draw_slide())
        self.hero.bind("<Button-1>", lambda e: None)
        self._paint_side()
        self._schedule_rotation()

    def _cur(self) -> Optional[Item]:
        return self._feat[self._fi] if self._feat and 0 <= self._fi < len(self._feat) else None

    def _play_current(self) -> None:
        it = self._cur()
        if it is not None:
            self.app.toggle(it)
            self.after(400, self._draw_slide)

    def _open_current(self) -> None:
        it = self._cur()
        if it is not None:
            self.app.open_item(it)

    def _draw_slide(self) -> None:
        cv, it = self.hero, self._cur()
        if cv is None or it is None:
            return
        try:
            if not cv.winfo_exists():
                return
        except tk.TclError:
            return
        w, h = cv.winfo_width(), self.HERO_H
        if w < 200:
            return
        a = self.app
        cv.delete("all")
        cv.create_image(0, 0, anchor="nw", image=a.images.featured(it, w, h))
        logo = a.images.game_logo(it, min(420, w // 2), 110)
        if logo is not None:
            cv.create_image(36, 118, anchor="w", image=logo)
            sub_y = 196
        else:
            cv.create_text(38, 102, anchor="w", text=it.name, fill="#000000", font=(FONT, 30, "bold"), width=w - 120)
            cv.create_text(36, 100, anchor="w", text=it.name, fill="#ffffff", font=(FONT, 30, "bold"), width=w - 120)
            sub_y = 152
        bits = ["Oyun"]
        if it.category:
            bits.append(it.category)
        bits.append(f"Toplam {fmt_playtime(it.playtime)}" if it.playtime else "Henüz oynanmadı")
        cv.create_text(37, sub_y, anchor="w", text="  •  ".join(bits), fill=ACCENT_H, font=(FONT, 11))
        running = is_running(it.id)
        txt = "■  DURDUR" if running else "▶  OYNA"
        if self.btn_play.cget("text") != txt:
            self.btn_play.configure(text=txt)
        self.btn_play.set_kind("danger" if running else "success")
        cv.create_window(36, h - 54, anchor="w", window=self.btn_play)
        self.btn_play.update_idletasks()
        cv.create_window(36 + self.btn_play.winfo_reqwidth() + 12, h - 54, anchor="w", window=self.btn_info)
        n = len(self._feat)
        if n > 1:
            for sym, x, tag in (("‹", 14, "prev"), ("›", w - 14, "next")):
                cv.create_text(x, h // 2 - 10, text=sym, fill="#ffffff", font=(FONT, 34), tags=tag)
            cv.tag_bind("prev", "<Button-1>", lambda e: self._set_slide((self._fi - 1) % n, True))
            cv.tag_bind("next", "<Button-1>", lambda e: self._set_slide((self._fi + 1) % n, True))
            for i in range(n):
                x = w - 24 - (n - 1 - i) * 16
                tag = f"dot{i}"
                cv.create_oval(x - 5, h - 26, x + 5, h - 16, fill=ACCENT_H if i == self._fi else "#3d4f63",
                               outline="", tags=tag)
                cv.tag_bind(tag, "<Button-1>", lambda e, i=i: self._set_slide(i, True))

    def _paint_side(self) -> None:
        for i, (bar, parts) in enumerate(self._side_rows):
            sel = i == self._fi
            bg = SURFACE_HI if sel else SURFACE
            for wd in parts:
                try:
                    wd.configure(bg=bg)
                except tk.TclError:
                    pass
            bar.configure(bg=ACCENT_H if sel else SURFACE)

    def _set_slide(self, i: int, user: bool = False) -> None:
        if not self._feat:
            return
        self._fi = i % len(self._feat)
        self._draw_slide()
        self._paint_side()
        if user:
            self._schedule_rotation()

    def _schedule_rotation(self) -> None:
        self._cancel_rotation()
        if len(self._feat) > 1:
            self._rot = self.after(self.ROTATE_MS, self._rotate)

    def _cancel_rotation(self) -> None:
        if self._rot:
            try:
                self.after_cancel(self._rot)
            except (tk.TclError, ValueError):
                pass
            self._rot = None

    def _rotate(self) -> None:
        self._rot = None
        try:
            if not self.winfo_exists():
                return
            if self.winfo_ismapped() and len(self._feat) > 1:
                self._set_slide(self._fi + 1)
        except tk.TclError:
            return
        self._schedule_rotation()

    # ---- kütüphane boşken marka afişi
    def _build_brand_hero(self, pad: tk.Frame) -> None:
        a = self.app
        self.hero = tk.Canvas(pad, height=230, bg=BG, highlightthickness=0)
        self.hero.pack(fill="x")
        self.hero_btns = [
            Btn(self.hero, "OYUNLARA GİT", lambda: a.show("games"), kind="success", size=11, padx=22, pady=10),
            Btn(self.hero, "MAĞAZA", lambda: a.show("store"), kind="ghost", size=11, padx=22, pady=10),
        ]
        self.hero.bind("<Configure>", lambda e: self._draw_hero())

    def _draw_hero(self) -> None:
        cv = self.hero
        if cv is None or not cv.winfo_exists():
            return
        w, h = cv.winfo_width(), 230
        if w < 100:
            return
        a = self.app
        cv.delete("all")
        cv.create_image(0, 0, anchor="nw", image=a.images.hero(w, h))
        cv.create_image(44, h // 2, anchor="w", image=a.images.badge(168))
        name = a.sess.current.name if a.sess.current else ""
        cv.create_text(250, 62, anchor="w", text=tr_upper(f"Hoş geldin, {name}"), fill="#ffffff", font=(FONT, 26, "bold"))
        cv.create_text(252, 102, anchor="w", text=str(a.settings.get("cafe_name")), fill=ACCENT_H, font=(FONT, 12))
        x = 252
        for b in self.hero_btns:
            cv.create_window(x, 160, anchor="w", window=b)
            b.update_idletasks()
            x += b.winfo_reqwidth() + 12

    # ---- raflar
    def _shelf(self, parent, title: str, items: list[Item], action_text: str = "", action=None) -> None:
        head = section_title(parent, title)
        head.pack(fill="x", pady=(26, 10))
        if action_text:
            Btn(head, action_text, action, kind="ghost", size=8, padx=10, pady=3).pack(side="right", padx=(12, 0))
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x")
        for it in items:
            ItemCard(row, self.app, it, lambda it=it: self.app.open_item(it)).pack(side="left", padx=(0, 14))

    def _empty(self, parent) -> None:
        a = self.app
        f = tk.Frame(parent, bg=SURFACE, highlightthickness=1, highlightbackground="#243447", padx=30, pady=26)
        f.pack(fill="x", pady=24)
        label(f, "Kütüphane boş", 15, True).pack(anchor="w")
        label(f, "Steam oyunlarını içe aktarabilir, bir .exe ekleyebilir ya da mağazadan indirebilirsin.", 10,
              color=MUTED).pack(anchor="w", pady=(4, 14))
        r = tk.Frame(f, bg=SURFACE)
        r.pack(anchor="w")
        Btn(r, "OYUN EKLE", lambda: a.show("games", add=True), kind="success").pack(side="left", padx=(0, 8))
        Btn(r, "MAĞAZAYA GİT", lambda: a.show("store"), kind="ghost").pack(side="left")


# =========================================================================== kütüphane (oyunlar / uygulamalar)
class LibraryView(View):
    def __init__(self, app: "App", master, kind: str):
        super().__init__(app, master)
        self.kind = kind
        self.sel: Optional[str] = None
        self.fav_only = False
        self.query = tk.StringVar()
        self.rows: dict[str, list[tk.Widget]] = {}
        self._bars: dict[str, tk.Frame] = {}
        self._rw = 0
        self._job: Optional[str] = None
        self._review_limit = 8
        word = "OYUN" if kind == "game" else "UYGULAMA"

        left = tk.Frame(self, bg=PANEL, width=300)
        left.pack(side="left", fill="y")
        head = tk.Frame(left, bg=PANEL)
        head.pack(fill="x", padx=14, pady=(14, 8))
        hrow = tk.Frame(head, bg=PANEL)
        hrow.pack(fill="x")
        label(hrow, "OYUN KÜTÜPHANESİ" if kind == "game" else "UYGULAMALAR", 11, True, color=MUTED).pack(side="left")
        self.count = label(hrow, "", 9, color=MUTED)
        self.count.pack(side="right")
        make_search(head, self.query, 28, "Oyun ara" if kind == "game" else "Uygulama ara").pack(fill="x", pady=(8, 8))
        frow = tk.Frame(head, bg=PANEL)
        frow.pack(fill="x")
        self.btn_all = Btn(frow, "TÜMÜ", lambda: self._set_fav(False), size=9, padx=12, pady=4)
        self.btn_all.pack(side="left")
        self.btn_fav = Btn(frow, "★ FAVORİLER", lambda: self._set_fav(True), kind="ghost", size=9, padx=12, pady=4)
        self.btn_fav.pack(side="left", padx=6)
        Btn(frow, "+ EKLE", self.add, kind="success", size=9, padx=12, pady=4).pack(side="left")
        self.listsf = ScrollFrame(left, bg=PANEL)
        self.listsf.pack(fill="both", expand=True)
        foot = tk.Frame(left, bg=PANEL)
        foot.pack(fill="x", padx=14, pady=12)
        Btn(foot, "İÇE AKTAR  (Steam / Başlat Menüsü)", self.import_, kind="ghost", size=9).pack(fill="x")

        self.right = tk.Frame(self, bg=BG)
        self.right.pack(side="left", fill="both", expand=True)
        self.right.bind("<Configure>", self._on_resize)
        self.query.trace_add("write", lambda *a: self._fill_list())

    # ---- yaşam döngüsü
    def on_show(self, select: Optional[str] = None, add: bool = False, query: Optional[str] = None, **kw) -> None:
        if select:
            self.sel = select
            self.fav_only = False
            self.query.set("")
        elif query is not None:
            self.fav_only = False
            self.query.set(query)
        self.refresh()
        if add:
            self.after(50, self.add)

    def refresh(self) -> None:
        items = self.app.lib.of_kind(self.kind)
        if (self.sel is None or self.app.lib.get(self.sel) is None) and items:
            self.sel = items[0].id
        if not items:
            self.sel = None
        self._style_filter()
        self._fill_list()
        self._show_detail()

    def _style_filter(self) -> None:
        self.btn_all.set_kind("ghost" if self.fav_only else "primary")
        self.btn_fav.set_kind("primary" if self.fav_only else "ghost")

    def _set_fav(self, v: bool) -> None:
        self.fav_only = v
        self._style_filter()
        self._fill_list()

    # ---- sol liste
    def _fill_list(self) -> None:
        for w in self.listsf.inner.winfo_children():
            w.destroy()
        self.rows.clear()
        self._bars.clear()
        items = self.app.lib.of_kind(self.kind, self.query.get(), self.fav_only)
        if self.query.get().strip() and items and not any(i.id == self.sel for i in items):
            self.sel = items[0].id
            self._show_detail()
        self.count.configure(text=f"{len(items)} öğe")
        favs = [i for i in items if i.favorite]
        if favs and not self.fav_only and not self.query.get().strip() and len(favs) < len(items):
            self._list_header(f"★  FAVORİLER ({len(favs)})")
            for it in favs:
                self._add_row(it)
            rest = [i for i in items if not i.favorite]
            self._list_header(f"{'OYUNLAR' if self.kind == 'game' else 'UYGULAMALAR'} ({len(rest)})")
            for it in rest:
                self._add_row(it)
        else:
            for it in items:
                self._add_row(it)
        if not items:
            label(self.listsf.inner, "Sonuç yok", 10, color=MUTED, bg=PANEL).pack(pady=30)

    def _list_header(self, text: str) -> None:
        """Steam kütüphanesindeki gibi küçük, soluk bölüm başlığı."""
        h = tk.Frame(self.listsf.inner, bg=PANEL)
        h.pack(fill="x", pady=(7, 1))
        tk.Label(h, text=text, fg=MUTED, bg=PANEL, font=(FONT, 8, "bold")).pack(side="left", padx=(12, 8))
        tk.Frame(h, bg=LINE, height=1).pack(side="left", fill="x", expand=True, padx=(0, 12))

    def _add_row(self, it: Item) -> None:
        row = tk.Frame(self.listsf.inner, bg=PANEL, cursor="hand2")
        row.pack(fill="x")
        bar = tk.Frame(row, bg=PANEL, width=3)
        bar.pack(side="left", fill="y")
        icon = tk.Label(row, image=self.app.images.tile(it, 26), bg=PANEL, bd=0)
        icon.pack(side="left", padx=(7, 8), pady=2)
        txt = tk.Frame(row, bg=PANEL)
        txt.pack(side="left", fill="x", expand=True)
        nm = tk.Label(txt, text=("★ " if it.favorite else "") + it.name, fg=TEXT, bg=PANEL,
                      font=(FONT, 9, "bold"), anchor="w")
        nm.pack(fill="x")
        sub = tk.Label(txt, text=it.category or fmt_playtime(it.playtime), fg=MUTED, bg=PANEL,
                       font=(FONT, 8), anchor="w")
        sub.pack(fill="x")
        widgets = [row, icon, txt, nm, sub]
        self.rows[it.id] = widgets
        self._bars[it.id] = bar
        for wd in widgets:
            wd.bind("<Button-1>", lambda e, i=it.id: self.select(i))
            wd.bind("<Double-Button-1>", lambda e, i=it: self.app.toggle(i))
            wd.bind("<Enter>", lambda e, i=it.id: self._paint_row(i, hover=True))
            wd.bind("<Leave>", lambda e, i=it.id: self._paint_row(i))
        self._paint_row(it.id)

    def _paint_row(self, item_id: str, hover: bool = False) -> None:
        if item_id not in self.rows:
            return
        sel = item_id == self.sel
        color = HOVER if sel else (SURFACE_HI if hover else PANEL)
        for wd in self.rows[item_id]:
            try:
                wd.configure(bg=color)
            except tk.TclError:
                pass
        self._bars[item_id].configure(bg=ACCENT_H if sel else color)

    def select(self, item_id: str) -> None:
        prev = self.sel
        self.sel = item_id
        self._review_limit = 8
        if prev:
            self._paint_row(prev)
        self._paint_row(item_id)
        self._show_detail()

    # ---- sağ detay
    def _on_resize(self, e) -> None:
        if abs(e.width - self._rw) > 60 and self.sel and self.winfo_ismapped():
            self._rw = e.width
            if self._job:
                self.after_cancel(self._job)
            self._job = self.after(120, self._show_detail)

    def _show_detail(self) -> None:
        self._job = None
        for w in self.right.winfo_children():
            w.destroy()
        it = self.app.lib.get(self.sel) if self.sel else None
        if it is None or it.kind != self.kind:
            self._empty()
            return
        a = self.app
        sf = ScrollFrame(self.right)
        sf.pack(fill="both", expand=True)
        body = sf.inner
        rw = max(650, min(1800, self.right.winfo_width() - 24))
        bh = 270
        cv = tk.Canvas(body, width=rw, height=bh, bg=BG, highlightthickness=0)
        cv.pack(anchor="w")
        cv.create_image(0, 0, anchor="nw", image=a.images.banner(it, rw, bh))
        logo = a.images.game_logo(it, min(460, rw // 2), 120)
        if logo is not None:  # Steam gibi: afişin üstünde oyunun özgün logosu
            cv.create_image(36, bh - 50, anchor="sw", image=logo)
        else:
            cv.create_text(37, bh - 62, anchor="w", text=it.name, fill="#000000", font=(FONT, 30, "bold"))
            cv.create_text(36, bh - 63, anchor="w", text=it.name, fill=TEXT, font=(FONT, 30, "bold"))
        kind_txt = "Oyun" if it.kind == "game" else "Uygulama"
        sub = kind_txt + (f"  •  {it.category}" if it.category else "") + ("  •  Steam" if it.steam_id else "")
        cv.create_text(37, bh - 28, anchor="w", text=sub, fill="#9fc0ff", font=(FONT, 11))

        wrap = tk.Frame(body, bg=BG)
        wrap.pack(fill="x", padx=36, pady=(6, 0))
        act = tk.Frame(wrap, bg=BG)
        act.pack(fill="x", pady=(8, 18))
        if is_running(it.id):
            Btn(act, "■   DURDUR", lambda: a.toggle(it), kind="danger", size=14, padx=46, pady=12).pack(side="left", padx=(0, 12))
        else:
            Btn(act, "▶   OYNA" if it.kind == "game" else "▶   BAŞLAT", lambda: a.toggle(it),
                kind="success", size=14, padx=46, pady=12).pack(side="left", padx=(0, 12))
        Btn(act, "★  Favoriden Çıkar" if it.favorite else "☆  Favori", lambda: self._fav(it),
            kind="ghost", pady=11).pack(side="left", padx=(0, 8))
        Btn(act, "Başlatma Dosyası Oluştur", lambda: LauncherDialog(a, it).run(), kind="ghost", pady=11).pack(side="left", padx=(0, 8))
        Btn(act, "Düzenle", lambda: self._edit(it), kind="ghost", pady=11).pack(side="left", padx=(0, 8))
        Btn(act, "Kaldır", lambda: self._delete(it), kind="danger", pady=11).pack(side="left")

        # Steam benzeri oyun bilgisi şeridi
        stats = tk.Frame(wrap, bg=BG)
        stats.pack(fill="x", pady=(0, 14))
        stat_tile(stats, "TOPLAM OYNAMA SÜRESİ", fmt_playtime(it.playtime)).pack(side="left", padx=(0, 12))
        last_played = fmt_ago(it.last_played) if it.last_played else "Henüz oynanmadı"
        stat_tile(stats, "SON OYNAMA", last_played, ACCENT_H).pack(side="left", padx=(0, 12))
        self._friend_game_ownership(stats, it)
        self._review_section(wrap, it)

    # ------------------------------------------------------------------ Steam tarzı oyun incelemeleri (herkese açık)
    @staticmethod
    def _hours_text(seconds) -> str:
        sec = int(seconds or 0)
        if sec < 60:
            return "Henüz oynamadı"
        h = sec / 3600
        txt = f"{int(h):,}".replace(",", ".") if h >= 100 else f"{h:.1f}".replace(".", ",")
        return f"{txt} saat oynadı"

    def _user_seconds(self, key: str, it: Item) -> int:
        user = self.app.users.users.get(key, {})
        stats = user.get("game_stats", {}) if isinstance(user, dict) else {}
        stat = stats.get(it.id) if isinstance(stats, dict) else None
        return int(stat.get("playtime", 0) or 0) if isinstance(stat, dict) else 0

    def _avatar_grid(self, parent: tk.Frame, keys: list[str], bg: str) -> None:
        grid = tk.Frame(parent, bg=bg)
        grid.pack(anchor="w", padx=(26, 0), pady=(8, 0))
        shown = keys[:12]
        for i, key in enumerate(shown):
            user = self.app.users.users.get(key, {})
            photo = self.app.avatar_photo(user.get("name", key), 38)
            color = PRESENCE_COLORS.get(presence_of(user), "#6a6a6a")
            av = tk.Label(grid, image=photo, bg=bg, bd=0, highlightthickness=2, highlightbackground=color)
            av.image = photo
            av.grid(row=i // 6, column=i % 6, padx=(0, 5), pady=(0, 5))
        if len(keys) > 12:
            label(grid, f"+{len(keys) - 12}", 10, True, color=MUTED, bg=bg).grid(row=1, column=5)

    def _review_section(self, wrap: tk.Frame, it: Item) -> None:
        a = self.app
        session = a.sess.current
        pos, neg = a.reviews.counts(it.id)
        lab, col, sign = review_label(pos, neg)
        cols = tk.Frame(wrap, bg=BG)
        cols.pack(fill="x", pady=(4, 24))

        # ---- sağ: "Bu oyun ilginizi çekiyor mu?" paneli
        panel = tk.Frame(cols, bg="#16202d", highlightthickness=1, highlightbackground=LINE, padx=18, pady=14)
        panel.pack(side="right", anchor="n", padx=(18, 0))
        label(panel, "Bu oyun ilginizi çekiyor mu?", 14, color="#e5eef5", bg="#16202d").pack(anchor="w", pady=(0, 8))
        PB = "#16202d"

        def row(icon: str, icon_color: str, parts: list, keys: Optional[list] = None) -> None:
            tk.Frame(panel, bg="#243447", height=1).pack(fill="x", pady=(2, 0))
            r = tk.Frame(panel, bg=PB)
            r.pack(fill="x", pady=(8, 8))
            line = tk.Frame(r, bg=PB)
            line.pack(anchor="w")
            label(line, icon, 12, True, color=icon_color, bg=PB, width=2, anchor="w").pack(side="left")
            for txt, c, bold in parts:
                label(line, txt, 10, bold, color=c, bg=PB).pack(side="left")
            if keys:
                self._avatar_grid(r, keys, PB)

        sec = int(it.playtime or 0)
        row("ℹ", MUTED, [(f"Toplam {fmt_playtime(sec)} oynandı" if sec >= 60 else "Henüz oynanmadı", "#c7d5e0", False)])
        ic, icol = {1: ("✓", "#5ba32b"), 0: ("ℹ", MUTED), -1: ("✗", "#d94126")}[sign]
        row(ic, icol, [("İncelemeler: ", "#c7d5e0", False), (lab, col, True)]
            + ([(f"  ({pos + neg})", MUTED, False)] if pos + neg else []))
        top = sorted([g for g in a.lib.items if g.kind == "game" and (g.playtime or 0) > 0],
                     key=lambda g: g.playtime, reverse=True)[:3]
        if any(g.id == it.id for g in top):
            row("✓", "#5ba32b", [("En çok oynananlarda", "#c7d5e0", False)])

        friends = a.social.friends(session.key) if session and session.role != "guest" else []
        rec = [k for k in friends if (a.reviews.get(it.id, k) or {}).get("rec") is True]
        norec = [k for k in friends if (a.reviews.get(it.id, k) or {}).get("rec") is False]
        played = [k for k in friends if self._user_seconds(k, it) > 0 or a.reviews.get(it.id, k)]
        if rec:
            row("✓", "#5ba32b", [(f"{len(rec)} arkadaşınız tarafından önerildi", "#c7d5e0", False)], rec)
        if norec:
            row("✗", "#d94126", [(f"{len(norec)} arkadaş bu oyunu önermiyor", "#c7d5e0", False)], norec)
        if played:
            row("ℹ", MUTED, [(f"{len(played)} arkadaşınız", ACCENT_H, False), (" bu oyunu oynadı:", "#c7d5e0", False)], played)

        # ---- sol: özet + inceleme listesi
        left = tk.Frame(cols, bg=BG)
        left.pack(side="left", fill="both", expand=True, anchor="n")
        head = tk.Frame(left, bg=BG)
        head.pack(fill="x")
        label(head, "İNCELEMELER", 10, True, color=MUTED).pack(side="left")
        if session and session.role != "guest":
            mine = a.reviews.get(it.id, session.key)
            Btn(head, "✎  İncelemeni Düzenle" if mine else "✎  İnceleme Yaz",
                lambda: self._write_review(it), kind="primary", size=9, pady=6).pack(side="right")
        summ = tk.Frame(left, bg=BG)
        summ.pack(fill="x", pady=(6, 4))
        label(summ, ("👍 " if sign > 0 else "👎 " if sign < 0 else "") + lab, 17, True, color=col).pack(side="left")
        if pos + neg:
            label(summ, f"   {pos + neg} inceleme  ·  %{round(pos * 100 / (pos + neg))} olumlu", 10, color=MUTED).pack(side="left")
        if pos + neg:
            bar = tk.Frame(left, bg="#a34c25", height=5)
            bar.pack(fill="x", pady=(0, 10))
            bar.pack_propagate(False)
            tk.Frame(bar, bg="#66c0f4").place(relx=0, rely=0, relwidth=pos / (pos + neg), relheight=1)
        else:
            label(left, "Bu oyun için henüz inceleme yazılmadı." + ("" if session and session.role != "guest"
                  else " İnceleme yazmak için hesabınla giriş yap."), 10, color=MUTED).pack(anchor="w", pady=(4, 0))
        reviews = a.reviews.for_game(it.id)
        limit = self._review_limit
        for key, rv in reviews[:limit]:
            self._review_card(left, it, key, rv)
        if len(reviews) > limit:
            Btn(left, f"Tümünü göster ({len(reviews)})", lambda: self._more_reviews(it), kind="ghost", size=9, pady=6).pack(anchor="w", pady=(4, 0))

    def _more_reviews(self, it: Item) -> None:
        self._review_limit = 10**6
        self._show_detail()

    def _review_card(self, parent: tk.Frame, it: Item, key: str, rv: dict) -> None:
        a = self.app
        s = a.sess.current
        good = bool(rv.get("rec"))
        card = tk.Frame(parent, bg="#16202d", highlightthickness=1, highlightbackground="#243447")
        card.pack(fill="x", pady=(0, 8))
        who = tk.Frame(card, bg="#1b2a3b", padx=14, pady=12)
        who.pack(side="left", fill="y")
        user = a.users.users.get(key, {})
        nick = user.get("name") or rv.get("name") or key
        photo = a.avatar_photo(nick, 44)
        av = tk.Label(who, image=photo, bg="#1b2a3b", bd=0)
        av.image = photo
        av.pack(anchor="w")
        label(who, nick, 10, True, color=ACCENT_H, bg="#1b2a3b").pack(anchor="w", pady=(6, 0))
        secs = self._user_seconds(key, it) or int(rv.get("seconds", 0) or 0)
        label(who, self._hours_text(secs), 8, color=MUTED, bg="#1b2a3b").pack(anchor="w")
        body = tk.Frame(card, bg="#16202d", padx=14, pady=10)
        body.pack(side="left", fill="both", expand=True)
        top = tk.Frame(body, bg="#16202d")
        top.pack(fill="x")
        label(top, "👍" if good else "👎", 15, True, color="#ffffff", bg="#2f89bc" if good else "#a34c25",
              padx=6, pady=2).pack(side="left")
        tk.Frame(top, bg="#16202d", width=10).pack(side="left")
        tt = tk.Frame(top, bg="#16202d")
        tt.pack(side="left")
        label(tt, "Önerilir" if good else "Önerilmez", 12, True, color="#e5eef5", bg="#16202d").pack(anchor="w")
        stamp = fmt_ago(rv.get("ts", 0)) + (f"  ·  düzenlendi {fmt_ago(rv['edited'])}" if rv.get("edited") else "")
        label(tt, f"YAYINLANMA: {fmt_date(rv.get('ts', 0))}  ({stamp})", 8, color=MUTED, bg="#16202d").pack(anchor="w")
        text = str(rv.get("text", "")).strip()
        if text:
            label(body, text, 10, color="#c7d5e0", bg="#16202d", wraplength=430, justify="left").pack(anchor="w", pady=(8, 0))
        up, down, fun = a.reviews.vote_counts(rv)
        mine = (rv.get("votes") or {}).get(s.key) if s else None
        i_fun = bool(s and s.key in (rv.get("funny") or []))
        vr = tk.Frame(body, bg="#16202d")
        vr.pack(anchor="w", pady=(10, 0))
        label(vr, "Bu inceleme yararlı mıydı?", 9, color=MUTED, bg="#16202d").pack(side="left", padx=(0, 8))
        for kind, icon, txt, n, on in (("up", "👍", "Evet", up, mine == "up"), ("down", "👎", "Hayır", down, mine == "down"),
                                       ("funny", "😂", "Komik", fun, i_fun)):
            Btn(vr, f"{icon} {txt}" + (f"  {n}" if n else ""), lambda k=kind: self._vote(it, key, k),
                kind="primary" if on else "ghost", size=8, pady=3, padx=9).pack(side="left", padx=(0, 5))
        if s and (s.key == key or s.role == "admin"):
            acts = tk.Frame(body, bg="#16202d")
            acts.pack(anchor="w", pady=(8, 0))
            if s.key == key:
                Btn(acts, "Düzenle", lambda: self._write_review(it), kind="ghost", size=8, pady=3, padx=10).pack(side="left", padx=(0, 6))
            Btn(acts, "Sil", lambda: self._delete_review(it, key), kind="danger", size=8, pady=3, padx=10).pack(side="left")

    def _vote(self, it: Item, author: str, kind: str) -> None:
        s = self.app.sess.current
        if not s or s.role == "guest":
            return self.app.notify("Oy vermek için hesabınla giriş yapmalısın.", "warn")
        try:
            self.app.reviews.vote(it.id, author, s.key, kind)
        except ValueError as exc:
            return self.app.notify(str(exc), "warn")
        self._show_detail()

    def _write_review(self, it: Item) -> None:
        s = self.app.sess.current
        if not s or s.role == "guest":
            return self.app.notify("İnceleme yazmak için hesabınla giriş yapmalısın.", "warn")
        if ReviewDialog(self.app, it, s.key, s.name, self._user_seconds(s.key, it) or int(it.playtime or 0)).run():
            self._show_detail()

    def _delete_review(self, it: Item, key: str) -> None:
        if confirm(self.app, "İncelemeyi sil", "Bu inceleme herkese açık listeden kaldırılsın mı?"):
            self.app.reviews.delete(it.id, key)
            self._show_detail()

    def _steam_link(self, it: Item, target: str) -> None:
        """Seçili oyunun resmi Steam sayfalarına gider; Steam dışı oyunlarda AppID ister."""
        if not it.steam_id:
            self.app.notify("Steam bağlantıları için bu oyuna Steam AppID eklemelisin.", "warn")
            return
        appid = re.sub(r"\D", "", str(it.steam_id))
        if not appid:
            self.app.notify("Geçerli bir Steam AppID bulunamadı.", "error")
            return
        urls = {
            "store": f"https://store.steampowered.com/app/{appid}/",
            "community": f"https://steamcommunity.com/app/{appid}/",
            "discussions": f"https://steamcommunity.com/app/{appid}/discussions/",
            "guides": f"https://steamcommunity.com/app/{appid}/guides/",
            "workshop": f"https://steamcommunity.com/app/{appid}/workshop/",
            "market": f"https://steamcommunity.com/market/search/?appid=753&category_753_Game[]={appid}",
        }
        url = urls.get(target)
        if url:
            webbrowser.open(url)

    def _friend_game_ownership(self, wrap: tk.Frame, it: Item) -> None:
        """Giriş yapan kullanıcının arkadaşlarında bu oyunun bulunma ve oynama bilgisini gösterir."""
        session = self.app.sess.current
        if not session or session.role == "guest":
            return
        friends = self.app.social.friends(session.key)
        matches = []
        for key in friends:
            user = self.app.users.users.get(key, {})
            stats = user.get("game_stats", {}) if isinstance(user, dict) else {}
            stat = stats.get(it.id) if isinstance(stats, dict) else None
            if isinstance(stat, dict):
                matches.append((key, user, stat))

        tile = tk.Frame(wrap, bg=PANEL, highlightthickness=1, highlightbackground=LINE, padx=18, pady=12)
        tile.pack(side="left", padx=(0, 12))
        label(tile, "ARKADAŞLARINDA BU OYUN", 9, color=MUTED, bg=PANEL).pack(anchor="w")
        if not matches:
            label(tile, "Kimse oynamadı", 12, True, color=MUTED, bg=PANEL).pack(anchor="w", pady=(2, 0))
            return
        row = tk.Frame(tile, bg=PANEL)
        row.pack(anchor="w", pady=(3, 0))
        label(row, f"{len(matches)} arkadaş", 12, True, color=ACCENT_H, bg=PANEL).pack(side="left", padx=(0, 10))
        for key, user, stat in matches[:5]:
            photo = self.app.avatar_photo(user.get("name", key), 24)
            av = tk.Label(row, image=photo, bg=PANEL, bd=0, cursor="hand2")
            av.image = photo
            av.pack(side="left", padx=(0, 4))
            av.bind("<Enter>", lambda e, k=key, w=av, g=it.name, st=stat: self._show_game_friend_hover(k, w, g, st))
            av.bind("<Leave>", self._hide_game_friend_hover)
        if len(matches) > 5:
            label(row, f"+{len(matches) - 5}", 9, True, color=MUTED, bg=PANEL).pack(side="left")

    def _hide_game_friend_hover(self, event=None):
        pending = getattr(self, "_game_friend_hover_after", None)
        if pending:
            try: self.after_cancel(pending)
            except tk.TclError: pass
            self._game_friend_hover_after = None
        if getattr(self, "_game_friend_hover_tip", None):
            self._schedule_game_friend_hover_poll(100)

    def _schedule_game_friend_hover_poll(self, delay=140):
        old = getattr(self, "_game_friend_hover_poll", None)
        if old:
            try: self.after_cancel(old)
            except tk.TclError: pass
        self._game_friend_hover_poll = self.after(delay, self._close_game_friend_hover_outside)

    def _close_game_friend_hover_outside(self):
        self._game_friend_hover_poll = None
        tip = getattr(self, "_game_friend_hover_tip", None)
        anchor = getattr(self, "_game_friend_hover_anchor", None)
        if not tip:
            return
        try:
            px, py = self.winfo_pointerxy()
            def inside(w):
                if not w or not w.winfo_exists(): return False
                x, y = w.winfo_rootx(), w.winfo_rooty()
                return x <= px <= x + w.winfo_width() and y <= py <= y + w.winfo_height()
            if inside(tip) or inside(anchor):
                self._schedule_game_friend_hover_poll(140)
                return
        except tk.TclError:
            pass
        self._destroy_game_friend_hover()

    def _destroy_game_friend_hover(self):
        for attr in ("_game_friend_hover_after", "_game_friend_hover_poll"):
            pending = getattr(self, attr, None)
            if pending:
                try: self.after_cancel(pending)
                except tk.TclError: pass
            setattr(self, attr, None)
        tip = getattr(self, "_game_friend_hover_tip", None)
        if tip:
            try: tip.destroy()
            except tk.TclError: pass
        self._game_friend_hover_tip = None
        self._game_friend_hover_anchor = None

    def _show_game_friend_hover(self, key, anchor, game_name, stat):
        pending = getattr(self, "_game_friend_hover_after", None)
        if pending:
            try: self.after_cancel(pending)
            except tk.TclError: pass
        self._destroy_game_friend_hover()
        self._game_friend_hover_anchor = anchor
        self._game_friend_hover_after = self.after(
            380, lambda: self._create_game_friend_hover(key, anchor, game_name, stat))

    def _create_game_friend_hover(self, key, anchor, game_name, stat):
        user = self.app.users.users.get(key, {})
        if not user or not anchor.winfo_exists(): return
        self._game_friend_hover_after = None
        tip = tk.Toplevel(self.winfo_toplevel())
        self._game_friend_hover_tip = tip
        tip.overrideredirect(True)
        tip.configure(bg="#090D16")
        tip.attributes("-topmost", True)
        width, height = 370, 420
        sx, sy = anchor.winfo_rootx(), anchor.winfo_rooty()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = sx + anchor.winfo_width() + 10
        if x + width > sw: x = sx - width - 10
        x = max(0, min(x, sw - width))
        y = max(0, min(sy - 26, sh - height))
        tip.geometry(f"{width}x{height}+{int(x)}+{int(y)}")
        canvas = tk.Canvas(tip, width=width, height=height, bg="#111927", bd=0,
                           highlightthickness=1, highlightbackground="#2465C8")
        canvas.pack(fill="both", expand=True)
        bg_path = user.get("profile_background")
        if bg_path and os.path.isfile(bg_path):
            try:
                from PIL import Image, ImageTk, ImageOps
                with Image.open(bg_path) as im:
                    im = ImageOps.fit(im.convert("RGB"), (width, height))
                photo = ImageTk.PhotoImage(im)
                canvas.create_image(0, 0, image=photo, anchor="nw")
                tip._game_hover_bg = photo
                canvas.create_rectangle(0, 0, width, height, fill="#080D18", stipple="gray50", outline="")
            except Exception: pass
        av = self.app.avatar_photo(user.get("name", key), 74)
        tip._game_hover_avatar = av
        canvas.create_image(14, 14, image=av, anchor="nw")
        canvas.create_text(102, 27, text=user.get("name", key), anchor="w",
                           fill="#FFFFFF", font=(FONT, 14, "bold"))
        state = presence_of(user)
        status = presence_label(state) if state != "Çevrimdışı" else last_online_text(user)
        canvas.create_text(102, 54, text=status, anchor="w",
                           fill=PRESENCE_COLORS.get(state, "#B8C4D8"), font=(FONT, 9))
        level = user.get("level", user.get("seviye", 1))
        try: level = max(1, int(level))
        except (TypeError, ValueError): level = 1
        rank = str(user.get("rank", "Üye"))
        canvas.create_text(18, 108, text=f"{rank}", anchor="w", fill="#F0D5FF",
                           font=(FONT, 10, "bold"))
        canvas.create_text(18, 133, text=f"{level}  ·  SIZOUSE SEVİYESİ", anchor="w",
                           fill="#D7DCE8", font=(FONT, 9))
        canvas.create_line(14, 153, width - 14, 153, fill="#263B5B")
        canvas.create_text(16, 168, text=game_name, anchor="w", fill="#8FC7FF",
                           font=(FONT, 9, "bold"))
        # Profil kartında oyun görseli gösterilmez; kart sade tutulur.
        art_bottom = 180
        total = int(stat.get("playtime", 0) or 0)
        recent = stat.get("recent_playtime", stat.get("recent_seconds", None))
        recent_text = fmt_playtime(int(recent or 0)) if recent is not None else "Veri yok"
        canvas.create_text(16, art_bottom + 12, text=f"Bu sıralar  {recent_text} oynadı", anchor="w",
                           fill="#D7E8FF", font=(FONT, 9))
        canvas.create_text(204, art_bottom + 12, text=f"Toplam  {fmt_playtime(total)}", anchor="w",
                           fill="#D7E8FF", font=(FONT, 9, "bold"))
        for w in (tip, canvas):
            w.bind("<Enter>", self._cancel_game_friend_hover_close)
            w.bind("<Leave>", self._hide_game_friend_hover)
        self._schedule_game_friend_hover_poll(160)

    def _cancel_game_friend_hover_close(self, event=None):
        pending = getattr(self, "_game_friend_hover_after", None)
        if pending:
            try: self.after_cancel(pending)
            except tk.TclError: pass
        self._game_friend_hover_after = None

    def _details(self, wrap: tk.Frame, it: Item, rw: int) -> None:
        """DETAYLAR: dosya yolu, argümanlar, Steam AppID ve kapak resmi — okunaklı kutular halinde."""
        panel = tk.Frame(wrap, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        panel.pack(fill="x", pady=(0, 30))
        tk.Frame(panel, bg=ACCENT, width=4).pack(side="left", fill="y")
        body = tk.Frame(panel, bg=PANEL, padx=22, pady=18)
        body.pack(side="left", fill="both", expand=True)
        label(body, "DETAYLAR", 11, True).pack(anchor="w", pady=(0, 14))
        wl = max(320, rw - 190)

        # --- dosya yolu
        path = it.path.strip()
        is_url = "://" in path
        exists = bool(path) and not is_url and os.path.exists(path)
        if path and is_url:
            badge = ("● Bağlantı", ACCENT_H)
        elif path:
            badge = ("● Dosya bulundu", OK) if exists else ("● Dosya bulunamadı", DANGER)
        elif it.steam_id:
            badge = ("● Steam", ACCENT_H)
        else:
            badge = ("● Otomatik", WARN)
        box = _value_box(body, "DOSYA YOLU", "▣", badge)
        box.pack(fill="x", pady=(0, 14))
        row = tk.Frame(box.inner, bg=PANEL2)
        row.pack(fill="x")
        txt = tk.Frame(row, bg=PANEL2)
        txt.pack(side="left", fill="x", expand=True)
        if path and not is_url:
            folder, name = _split_path(path)
            _mono(txt, name, size=12, bold=True, wrap=wl).pack(anchor="w")
            if folder:
                _mono(txt, folder, color=MUTED, size=9, wrap=wl).pack(anchor="w", pady=(2, 0))
            if exists:
                Btn(row, "Klasörü Aç", lambda: reveal_in_explorer(path), kind="ghost", size=9, padx=12, pady=6).pack(side="right", padx=(12, 0))
        elif path:
            _mono(txt, path, size=10, wrap=wl).pack(anchor="w")
        elif it.steam_id:
            label(txt, "Steam üzerinden başlatılır", 10, color=TEXT).pack(anchor="w")
        else:
            label(txt, "Otomatik — OYNA'ya basınca bilgisayarda bulunur", 10, color=MUTED).pack(anchor="w")

        # --- argümanlar (her bayrak ayrı satırda)
        box = _value_box(body, "ARGÜMANLAR", "›_")
        box.pack(fill="x", pady=(0, 14))
        args = it.args.strip()
        if args:
            import shlex
            try:
                parts = shlex.split(args, posix=False)
            except ValueError:
                parts = args.split()
            for part in parts:
                if "=" in part and part.startswith("-"):
                    k, v = part.split("=", 1)
                    line = tk.Frame(box.inner, bg=PANEL2)
                    line.pack(anchor="w", pady=1)
                    _mono(line, k + "=", color=ACCENT_H, wrap=wl).pack(side="left")
                    _mono(line, v, wrap=wl).pack(side="left")
                else:
                    _mono(box.inner, part, color=ACCENT_H if part.startswith("-") else TEXT, wrap=wl).pack(anchor="w", pady=1)
        else:
            label(box.inner, "Argüman yok", 10, color=MUTED).pack(anchor="w")

        # --- Steam AppID + kapak resmi yan yana
        low = tk.Frame(body, bg=PANEL)
        low.pack(fill="x")
        low.columnconfigure(1, weight=1)
        box = _value_box(low, "STEAM APPID", "◈")
        box.grid(row=0, column=0, sticky="nw", padx=(0, 14))
        if it.steam_id:
            _mono(box.inner, it.steam_id, color=ACCENT_H, size=12, bold=True).pack(anchor="w")
        else:
            label(box.inner, "—", 11, color=MUTED).pack(anchor="w")
        box.inner.configure(width=150)

        cover = it.cover.strip()
        cexists = bool(cover) and os.path.exists(cover)
        box = _value_box(low, "KAPAK RESMİ", "▨", ("● Özel", OK) if cexists else (("● Dosya yok", DANGER) if cover else ("● Otomatik", MUTED)))
        box.grid(row=0, column=1, sticky="nsew")
        if cover:
            folder, name = _split_path(cover)
            _mono(box.inner, name, size=10, bold=True, wrap=max(260, wl - 190)).pack(anchor="w")
            if folder:
                _mono(box.inner, folder, color=MUTED, size=9, wrap=max(260, wl - 190)).pack(anchor="w", pady=(2, 0))
        else:
            label(box.inner, "Otomatik — internetten bulunur", 10, color=MUTED).pack(anchor="w")

    def _empty(self) -> None:
        a = self.app
        f = tk.Frame(self.right, bg=BG)
        f.place(relx=0.5, rely=0.42, anchor="center")
        tk.Label(f, image=a.images.badge(150), bg=BG, bd=0).pack()
        game = self.kind == "game"
        label(f, "Henüz oyun eklenmemiş" if game else "Henüz uygulama eklenmemiş", 16, True).pack(pady=(14, 4))
        label(f, "Soldan ekleyebilir, içe aktarabilir ya da mağazadan indirebilirsin.", 10, color=MUTED).pack()
        r = tk.Frame(f, bg=BG)
        r.pack(pady=18)
        Btn(r, "+  EKLE", self.add).pack(side="left", padx=4)
        Btn(r, "İÇE AKTAR", self.import_, kind="ghost").pack(side="left", padx=4)
        Btn(r, "MAĞAZA", lambda: a.show("store"), kind="ghost").pack(side="left", padx=4)

    # ---- eylemler
    def add(self) -> None:
        it = ItemDialog(self.app, self.kind).run()
        if it:
            self.sel = it.id
            self.app.refresh_views()

    def import_(self) -> None:
        if ImportDialog(self.app, self.kind).run():
            self.app.refresh_views()

    def _edit(self, it: Item) -> None:
        if ItemDialog(self.app, self.kind, it).run():
            self.app.refresh_views()

    def _find_art(self, it: Item) -> None:
        self.app.notify(f"“{it.name}” için görsel aranıyor…")
        self.app.ensure_assets(it, force=True)

    def _fav(self, it: Item) -> None:
        it.favorite = not it.favorite
        self.app.lib.save()
        self.app.refresh_views()

    def _delete(self, it: Item) -> None:
        if confirm(self.app, "Kaldır", f"“{it.name}” kütüphaneden kaldırılsın mı?\n(Bilgisayardaki dosyalar silinmez.)",
                   "KALDIR", danger=True):
            self.app.lib.remove(it.id)
            self.app.images.forget(it.id)
            self.sel = None
            self.app.refresh_views()


# =========================================================================== mağaza
class StoreView(View):
    CARD_W = 270

    def __init__(self, app: "App", master):
        super().__init__(app, master)
        self.kind = "game"
        self.query = tk.StringVar()
        self.catalog = load_catalog()
        self._cols = 0
        self._lbls: dict[str, tk.Label] = {}
        self._fetching: set[str] = set()
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=32, pady=(22, 10))
        label(top, "MAĞAZA", 20, True).pack(side="left", padx=(0, 22))
        self.b_game = Btn(top, "OYUNLAR", lambda: self.set_kind("game"))
        self.b_game.pack(side="left", padx=(0, 6))
        self.b_app = Btn(top, "UYGULAMALAR", lambda: self.set_kind("app"), kind="ghost")
        self.b_app.pack(side="left")
        Btn(top, "+  ÖZEL LİNKLE İNDİR", self.custom, kind="ghost").pack(side="right")
        make_search(top, self.query, 24, "Mağazada ara").pack(side="right", padx=12)
        self.cat = ""
        self.chips = tk.Frame(self, bg=BG)
        self.chips.pack(fill="x", padx=32, pady=(0, 12))
        self.sf = ScrollFrame(self)
        self.sf.pack(fill="both", expand=True, padx=(32, 0))
        self.sf.canvas.bind("<Configure>", self._on_conf, add="+")
        self.query.trace_add("write", lambda *a: self._build())

    def on_show(self, **kw) -> None:
        self._cols = 0
        self.refresh()

    def refresh(self) -> None:
        self.b_game.set_kind("primary" if self.kind == "game" else "ghost")
        self.b_app.set_kind("primary" if self.kind == "app" else "ghost")
        self._build_chips()
        self._build()

    def set_kind(self, k: str) -> None:
        if k != self.kind:
            self.cat = ""
        self.kind = k
        self.refresh()
        self.sf.to_top()

    def _set_cat(self, c: str) -> None:
        self.cat = c
        self._build()
        self.sf.to_top()

    def _build_chips(self) -> None:
        """Steam'deki etiket çubuğu gibi: türdeki kategoriler (en çok olandan başlayarak) tek tıkla süzgeç."""
        for w in self.chips.winfo_children():
            w.destroy()
        counts: dict[str, int] = {}
        for e in self.catalog:
            if e.get("kind") == self.kind and e.get("category"):
                counts[e["category"]] = counts.get(e["category"], 0) + 1
        cats = [c for c, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))][:9]
        if len(cats) < 2:
            return
        Btn(self.chips, "TÜMÜ", lambda: self._set_cat(""), kind="primary" if not self.cat else "ghost",
            size=8, padx=10, pady=3).pack(side="left", padx=(0, 6))
        for c in cats:
            Btn(self.chips, c.upper(), lambda c=c: self._set_cat(c), kind="primary" if self.cat == c else "ghost",
                size=8, padx=10, pady=3).pack(side="left", padx=(0, 6))

    def _on_conf(self, e) -> None:
        cols = max(1, (e.width - 20) // (self.CARD_W + 18))
        if cols != self._cols:
            self._cols = cols
            self._build()

    def _build(self) -> None:
        for w in self.sf.inner.winfo_children():
            w.destroy()
        self._lbls.clear()
        q = self.query.get().strip().casefold()
        entries = [e for e in self.catalog if e.get("kind") == self.kind
                   and (not self.cat or e.get("category") == self.cat)
                   and (not q or q in e["name"].casefold() or q in e.get("category", "").casefold())]
        cols = max(1, self._cols or 3)
        for i, e in enumerate(entries):
            card = self._card(self.sf.inner, e)
            card.grid(row=i // cols, column=i % cols, padx=(0, 18), pady=(0, 18), sticky="n")
        if not entries:
            label(self.sf.inner, "Sonuç bulunamadı.", 11, color=MUTED).grid(padx=10, pady=30)

    def _card(self, parent, e: dict) -> tk.Frame:
        f = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground="#243447")
        f.bind("<Enter>", lambda ev: f.configure(highlightbackground=ACCENT_H))
        f.bind("<Leave>", lambda ev: f.configure(highlightbackground="#243447"))
        key = e.get("steam_id") or safe_name(e["name"])
        w, h = self.CARD_W, 126
        pic = tk.Label(f, image=self.app.images.store(key, e["name"], w, h), bg=CARD, bd=0)
        pic.pack()
        self._lbls[key] = pic
        if key not in self._fetching and not self.app.images.has_store_art(key):
            self._fetching.add(key)
            threading.Thread(target=self._fetch, args=(e, key), daemon=True).start()
        label(f, e["name"], 11, True, bg=CARD, anchor="w").pack(fill="x", padx=12, pady=(10, 0))
        label(f, e.get("category", ""), 9, color=ACCENT_H, bg=CARD, anchor="w").pack(fill="x", padx=12)
        label(f, e.get("desc", ""), 9, color=MUTED, bg=CARD, anchor="w", justify="left",
              wraplength=w - 26, height=3).pack(fill="x", padx=12, pady=(4, 0))
        txt = {"download": "İNDİR", "steam": "STEAM'DEN KUR"}.get(e.get("mode", "page"), "SİTEYİ AÇ")
        Btn(f, txt, lambda e=e: self._act(e), kind="primary" if e.get("mode") == "steam" else "success",
            size=9, pady=6).pack(fill="x", padx=12, pady=12)
        return f

    def _fetch(self, e: dict, key: str) -> None:
        ok = False
        if e.get("steam_id"):
            ok = fetch_steam_header(str(e["steam_id"]), covers_dir() / f"store_{key}.jpg")
        if not ok and e.get("domain"):
            ok = fetch_favicon(str(e["domain"]), covers_dir() / f"fav_{key}.png")
        if ok:
            self.app.post(lambda: self._set_cover(key, e["name"]))

    def _set_cover(self, key: str, name: str) -> None:
        lbl = self._lbls.get(key)
        if lbl is None:
            return
        try:
            img = self.app.images.store(key, name, self.CARD_W, 126)
            lbl.configure(image=img)
        except tk.TclError:
            pass

    def _act(self, e: dict) -> None:
        try:
            self.app.store_install(e)
        except Exception as ex:  # noqa: BLE001
            return msgbox(self.app, "Hata", str(ex), "error")
        if e.get("mode") == "download" and self.app.dl.active_count():
            self.app.show("downloads")

    def custom(self) -> None:
        if CustomDownloadDialog(self.app, self.kind).run():
            self.app.show("downloads")


# =========================================================================== indirmeler
class DownloadRow(tk.Frame):
    def __init__(self, master, app: "App", d):
        super().__init__(master, bg=PANEL, highlightthickness=1, highlightbackground=LINE, padx=18, pady=14)
        self.app, self.d = app, d
        self._state = ""
        top = tk.Frame(self, bg=PANEL)
        top.pack(fill="x")
        label(top, d.name, 12, True).pack(side="left")
        self.kind_lbl = label(top, "OYUN" if d.kind == "game" else "UYGULAMA", 9, color=ACCENT_H)
        self.kind_lbl.pack(side="left", padx=10)
        self.stat = label(top, "", 10, color=MUTED)
        self.stat.pack(side="right")
        self.bar = ttk.Progressbar(self, style="Sz.Horizontal.TProgressbar", mode="determinate", maximum=100)
        self.bar.pack(fill="x", pady=10)
        self.info = label(self, "", 9, color=MUTED, anchor="w")
        self.info.pack(fill="x")
        self.btns = tk.Frame(self, bg=PANEL)
        self.btns.pack(anchor="e", pady=(8, 0))

    def _set_buttons(self, state: str) -> None:
        for w in self.btns.winfo_children():
            w.destroy()
        d, a = self.d, self.app
        if state == "active":
            Btn(self.btns, "İPTAL", lambda: a.dl.cancel(d), kind="danger", size=9, pady=5).pack(side="left")
        elif state == "done":
            Btn(self.btns, "KUR / ÇALIŞTIR", lambda: self._run(), size=9, pady=5).pack(side="left", padx=(0, 6))
            Btn(self.btns, "KLASÖRDE GÖSTER", lambda: reveal_in_explorer(d.dest), kind="ghost", size=9, pady=5).pack(side="left", padx=(0, 6))
            Btn(self.btns, "KALDIR", lambda: a.dl.remove(d), kind="ghost", size=9, pady=5).pack(side="left")
        else:
            Btn(self.btns, "KALDIR", lambda: a.dl.remove(d), kind="ghost", size=9, pady=5).pack(side="left")

    def _run(self) -> None:
        try:
            open_path(self.d.dest)
            self.app.notify("Kurulum başlatıldı. Bittikten sonra Kütüphane'ye ekleyebilirsin.")
        except Exception as e:  # noqa: BLE001
            msgbox(self.app, "Hata", str(e), "error")

    def update_row(self) -> None:
        d = self.d
        state = "active" if d.active else ("done" if d.status == "done" else "end")
        if state != self._state:
            self._state = state
            self._set_buttons(state)
        if d.status == "done":
            self.bar.configure(mode="determinate")
            self.bar["value"] = 100
            self.stat.configure(text="Tamamlandı", fg=OK)
            self.info.configure(text=d.dest, fg=MUTED)
        elif d.status == "error":
            self.stat.configure(text="Hata", fg=DANGER)
            self.info.configure(text=d.error, fg=DANGER)
        elif d.status == "cancelled":
            self.stat.configure(text="İptal edildi", fg=WARN)
            self.info.configure(text="", fg=MUTED)
        else:
            if d.total:
                self.bar.configure(mode="determinate")
                self.bar["value"] = d.percent
                self.stat.configure(text=f"%{d.percent:.0f}", fg=TEXT)
                self.info.configure(text=f"{fmt_size(d.done)} / {fmt_size(d.total)}   •   {fmt_size(d.speed)}/sn", fg=MUTED)
            else:
                self.bar.configure(mode="indeterminate")
                self.bar.step(4)
                self.stat.configure(text="İndiriliyor…", fg=TEXT)
                self.info.configure(text=f"{fmt_size(d.done)}   •   {fmt_size(d.speed)}/sn", fg=MUTED)


class DownloadsView(View):
    def __init__(self, app: "App", master):
        super().__init__(app, master)
        self.rows: dict[str, DownloadRow] = {}
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=32, pady=(22, 10))
        label(top, "İNDİRMELER", 20, True).pack(side="left")
        Btn(top, "İNDİRME KLASÖRÜNÜ AÇ", self._open_folder, kind="ghost").pack(side="right")
        Btn(top, "TAMAMLANANLARI TEMİZLE", self._clear, kind="ghost").pack(side="right", padx=8)
        self.sf = ScrollFrame(self)
        self.sf.pack(fill="both", expand=True)
        self.empty = label(self.sf.inner, "Henüz indirme yok. Mağazadan bir uygulama ya da oyun indirebilirsin.", 11, color=MUTED)

    def on_show(self, **kw) -> None:
        self.update_rows()

    def refresh(self) -> None:
        self.update_rows()

    def _open_folder(self) -> None:
        f = self.app.settings.downloads_folder()
        f.mkdir(parents=True, exist_ok=True)
        open_path(str(f))

    def _clear(self) -> None:
        for d in list(self.app.dl.items):
            if not d.active:
                self.app.dl.items.remove(d)
        self.update_rows()

    def update_rows(self) -> None:
        items = self.app.dl.items
        ids = {d.id for d in items}
        for i in list(self.rows):
            if i not in ids:
                self.rows.pop(i).destroy()
        for d in items:
            if d.id not in self.rows:
                r = DownloadRow(self.sf.inner, self.app, d)
                r.pack(fill="x", padx=32, pady=6)
                self.rows[d.id] = r
        for r in self.rows.values():
            r.update_row()
        if items:
            self.empty.pack_forget()
        elif not self.empty.winfo_ismapped():
            self.empty.pack(pady=40)


# =========================================================================== yönetim
class AdminView(View):
    def __init__(self, app: "App", master):
        super().__init__(app, master)
        self.tab = "users"
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=32, pady=(22, 8))
        label(top, "YÖNETİM PANELİ", 20, True).pack(side="left", padx=(0, 22))
        self.tabs = {}
        tab_items = [("users", "KULLANICILAR"), ("settings", "AYARLAR"), ("reports", "RAPORLAR"),
                     ("support", "DESTEK TALEPLERİ"), ("announcements", "DUYURULAR")]
        if self._is_founder():
            tab_items.append(("updates", "GÜNCELLEME MERKEZİ"))
        for key, text in tab_items:
            b = Btn(top, text, lambda k=key: self._tab(k), kind="ghost")
            b.pack(side="left", padx=(0, 6))
            self.tabs[key] = b
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=32, pady=(8, 24))

    def on_show(self, **kw) -> None:
        if kw.get("tab") in self.tabs:
            self.tab = kw["tab"]
        self._tab(self.tab)

    def refresh(self) -> None:
        if self.winfo_ismapped():
            self._tab(self.tab)

    def _tab(self, key: str) -> None:
        self.tab = key
        for k, b in self.tabs.items():
            b.set_kind("primary" if k == key else "ghost")
        for w in self.body.winfo_children():
            w.destroy()
        handlers = {"users": self._users, "settings": self._settings, "reports": self._reports,
                    "support": self._support, "announcements": self._announcements, "updates": self._updates}
        if key == "updates" and not self._is_founder():
            key = self.tab = "users"
        handlers[key]()

    def _tree(self, parent, cols: list[tuple[str, str, int]]) -> ttk.Treeview:
        box = tk.Frame(parent, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True)
        tv = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for cid, text, w in cols:
            tv.heading(cid, text=text)
            tv.column(cid, width=w, anchor="w")
        sb = ttk.Scrollbar(box, orient="vertical", command=tv.yview, style="Sz.Vertical.TScrollbar")
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        return tv

    # ---- kullanıcılar
    def _users(self) -> None:
        a = self.app
        bar = tk.Frame(self.body, bg=BG)
        bar.pack(fill="x", pady=(0, 10))
        tv = self._tree(self.body, [("u", "KULLANICI", 150), ("e", "KAYITLI E-POSTA", 210),
                                    ("r", "ROL", 90), ("b", "BAKİYE", 100), ("l", "SON GİRİŞ", 140),
                                    ("n", "GİRİŞ", 50), ("t", "TOPLAM SÜRE", 100), ("c", "OLUŞTURULMA", 140)])
        online = a.sess.current.key if a.sess.current else None
        for key, u in sorted(a.users.users.items()):
            sec = int(u.get("total_seconds", 0))
            if key == online and a.sess.current:
                sec += int(a.sess.current.seconds)
            m = sec // 60
            dur = f"{m // 60} sa {m % 60} dk" if m >= 60 else f"{m} dk"
            if u.get("role") == "admin":
                bal, role = "—", "Yönetici"
            elif u.get("free"):
                bal, role = "Ücretsiz", "Üye"
            else:
                bal, role = fmt_money(float(u.get("balance", 0)), a.cur), "Üye"
            tv.insert("", "end", iid=key, values=(
                ("● " if key == online else "") + u["name"], str(u.get("email", "") or "E-posta kayıtlı değil"), role, bal,
                "Şu an çevrimiçi" if key == online else fmt_date(u.get("last_login", 0)),
                str(int(u.get("logins", 0))), dur, fmt_date(u.get("created", 0))))

        def current() -> Optional[str]:
            s = tv.selection()
            return s[0] if s else None

        def new() -> None:
            if UserDialog(a).run():
                self._tab("users")

        def topup() -> None:
            k = current()
            if not k:
                return msgbox(a, "Bilgi", "Önce listeden bir kullanıcı seçin.")
            if BalanceDialog(a, k).run():
                self._tab("users")

        def passwd() -> None:
            k = current()
            if not k:
                return msgbox(a, "Bilgi", "Önce listeden bir kullanıcı seçin.")
            if PasswordDialog(a, k).run():
                msgbox(a, "Tamam", "Şifre değiştirildi.", "ok")

        def edit_email() -> None:
            k = current()
            if not k:
                return msgbox(a, "Bilgi", "Önce listeden bir kullanıcı seçin.")
            if EmailDialog(a, k).run():
                self._tab("users")
                msgbox(a, "Tamam", "Kayıtlı e-posta güncellendi. Bu kullanıcı artık Şifremi Unuttum ile kod alabilir.", "ok")

        def delete() -> None:
            k = current()
            if not k:
                return msgbox(a, "Bilgi", "Önce listeden bir kullanıcı seçin.")
            if confirm(a, "Kullanıcıyı Sil", f"“{a.users.users[k]['name']}” silinsin mi?", "SİL", danger=True):
                try:
                    a.users.delete(k)
                except ValueError as e:
                    return msgbox(a, "Hata", str(e), "error")
                self._tab("users")

        Btn(bar, "+  YENİ KULLANICI", new).pack(side="left", padx=(0, 8))
        Btn(bar, "BAKİYE YÜKLE", topup, kind="success").pack(side="left", padx=(0, 8))
        Btn(bar, "ŞİFRE DEĞİŞTİR", passwd, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(bar, "E-POSTA DÜZENLE", edit_email, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(bar, "SİL", delete, kind="danger").pack(side="left")

    # ---- duyurular (megafon): herkese görünen duyuru ve program güncelleme haberleri
    def _announcements(self) -> None:
        a = self.app
        store = a.announcements
        store.reload_if_changed()
        bar = tk.Frame(self.body, bg=BG)
        bar.pack(fill="x", pady=(0, 10))
        tv = self._tree(self.body, [("k", "TÜR", 150), ("t", "BAŞLIK", 300), ("i", "RESİM", 60), ("p", "SABİT", 60),
                                    ("a", "YAZAN", 110), ("d", "TARİH", 140)])
        for it in store.all():
            tv.insert("", "end", iid=it["id"], values=(
                kind_label(it), it.get("title", ""), "🖼" if image_path(it) else "", "★" if it.get("pinned") else "",
                it.get("author", ""), fmt_date(it.get("ts", 0))))

        def current() -> Optional[str]:
            sel = tv.selection()
            return sel[0] if sel else None

        def new() -> None:
            if AnnouncementDialog(a).run():
                self._tab("announcements")

        def edit() -> None:
            k = current()
            if not k or not store.get(k):
                return msgbox(a, "Bilgi", "Önce listeden bir duyuru seçin.")
            if AnnouncementDialog(a, store.get(k)).run():
                self._tab("announcements")

        def view() -> None:
            k = current()
            if not k or not store.get(k):
                return msgbox(a, "Bilgi", "Önce listeden bir duyuru seçin.")
            if AnnouncementDetail(a, store.get(k)).run():  # içinden "DÜZENLE" seçildiyse liste yenilenir
                self._tab("announcements")

        def delete() -> None:
            k = current()
            it = store.get(k) if k else None
            if not it:
                return msgbox(a, "Bilgi", "Önce listeden bir duyuru seçin.")
            if confirm(a, "Duyuruyu Sil", f"“{it['title']}” herkes için silinsin mi?", "SİL", danger=True):
                store.remove(k)
                a.refresh_megaphone()
                self._tab("announcements")

        Btn(bar, "+  YENİ DUYURU", new).pack(side="left", padx=(0, 8))
        Btn(bar, "AÇ", view, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(bar, "DÜZENLE", edit, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(bar, "SİL", delete, kind="danger").pack(side="left")
        label(bar, "Duyurular tüm kullanıcılara (misafirler dahil) üst çubuktaki megafondan görünür. Açmak için çift tıkla.", 9,
              color=MUTED).pack(side="left", padx=(16, 0))
        tv.bind("<Double-1>", lambda e: view())

    def _updates(self) -> None:
        """Kurucuya özel GitHub Releases yayınlama ve sürüm kontrolü ekranı."""
        import threading
        import webbrowser
        from .updater import get_latest_release_info, publish_release_with_gh
        from .core import APP_VERSION

        a = self.app
        if not self._is_founder():
            return msgbox(a, "Yetki yok", "Güncelleme yayınlama yalnızca sizouse kurucu hesabına açıktır.", "error")

        head = tk.Frame(self.body, bg=BG)
        head.pack(fill="x", pady=(0, 12))
        label(head, "GÜNCELLEME MERKEZİ", 17, True).pack(side="left")
        label(head, f"Kurulu uygulama sürümü: v{APP_VERSION}", 9, color=MUTED).pack(side="right")

        status = tk.StringVar(value="GitHub Releases bağlantısını kontrol etmek için düğmeye basın.")
        card = tk.Frame(self.body, bg=PANEL, padx=16, pady=14, highlightthickness=1, highlightbackground=LINE)
        card.pack(fill="x", pady=(0, 12))
        label(card, "YAYIN DURUMU", 10, True).pack(anchor="w")
        label(card, "En son kararlı GitHub sürümünü görüntüleyin. Kullanıcılar uygulama içinden yeni sürüm bildirimi alır.",
              9, color=MUTED).pack(anchor="w", pady=(4, 8))
        status_label = tk.Label(card, textvariable=status, bg=PANEL, fg=MUTED, font=(FONT, 9), anchor="w", justify="left", wraplength=850)
        status_label.pack(fill="x")

        fields = tk.Frame(self.body, bg=PANEL, padx=16, pady=14, highlightthickness=1, highlightbackground=LINE)
        fields.pack(fill="both", expand=True)
        label(fields, "YENİ SÜRÜM YAYINLA", 11, True).pack(anchor="w")
        label(fields, "Yayınlama yetkisi: yalnızca yerel sizouse kurucu hesabı + GitHub CLI'da doğrulanmış sizouse hesabı.",
              9, color=OK).pack(anchor="w", pady=(4, 12))

        row = tk.Frame(fields, bg=PANEL)
        row.pack(fill="x", pady=(0, 8))
        label(row, "Sürüm etiketi", 9, color=MUTED).pack(side="left")
        version_var = tk.StringVar(value="1.21.0")
        version_entry = tk.Entry(row, textvariable=version_var, bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                                 relief="flat", font=(FONT, 10), width=18)
        version_entry.pack(side="left", padx=(12, 0), ipady=7)
        label(row, "Örnek: 1.20.6 (kurulu sürümden büyük olmalı)", 8, color=MUTED).pack(side="left", padx=10)

        label(fields, "Release başlığı", 9, color=MUTED).pack(anchor="w", pady=(4, 4))
        title_var = tk.StringVar(value="Sizouse 1.21.0")
        title_entry = tk.Entry(fields, textvariable=title_var, bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                               relief="flat", font=(FONT, 10))
        title_entry.pack(fill="x", ipady=7, pady=(0, 8))

        label(fields, "Sürüm notları (kullanıcılara gösterilir)", 9, color=MUTED).pack(anchor="w", pady=(2, 4))
        notes = tk.Text(fields, height=5, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat",
                        font=(FONT, 9), wrap="word", padx=9, pady=8)
        notes.pack(fill="x", pady=(0, 10))
        notes.insert("1.0", "Yeni özellikler\nHata düzeltmeleri\nPerformans iyileştirmeleri")

        selected_assets: list[str] = []
        assets_label = tk.StringVar(value="Henüz dosya seçilmedi. Sizouse.exe zorunludur; kurulum dosyası isteğe bağlıdır.")
        def choose_assets() -> None:
            paths = filedialog.askopenfilenames(parent=a, title="Release dosyalarını seçin",
                filetypes=[("Windows uygulamaları", "*.exe"), ("Tüm dosyalar", "*.*")])
            if paths:
                selected_assets[:] = list(paths)
                assets_label.set("Seçilen: " + ", ".join(Path(x).name for x in selected_assets))
        asset_row = tk.Frame(fields, bg=PANEL)
        asset_row.pack(fill="x", pady=(0, 10))
        Btn(asset_row, "EXE DOSYALARINI SEÇ", choose_assets, kind="ghost").pack(side="left")
        label(asset_row, "Sizouse.exe zorunlu · SizouseKurulum.exe isteğe bağlı", 8, color=MUTED).pack(side="left", padx=10)
        tk.Label(fields, textvariable=assets_label, bg=PANEL, fg=MUTED, font=(FONT, 8), anchor="w").pack(anchor="w", pady=(0, 10))

        actions = tk.Frame(fields, bg=PANEL)
        actions.pack(fill="x")
        busy = {"value": False}
        def check_release() -> None:
            status.set("GitHub'daki son sürüm sorgulanıyor…")
            status_label.configure(fg=MUTED)
            def worker():
                try:
                    info = get_latest_release_info()
                    if not info:
                        result = "GitHub'da kararlı Release bulunamadı."
                    else:
                        result = f"GitHub'daki son sürüm: {info['tag']}\n{info.get('html_url','')}\nGüncelleme dosyası: {'Mevcut' if info.get('download_url') else 'Eksik (Sizouse.exe yüklenmemiş)'}"
                    a.post(lambda r=result: (status.set(r), status_label.configure(fg=OK)))
                except Exception as exc:
                    a.post(lambda e=str(exc): (status.set("GitHub kontrolü başarısız: " + e), status_label.configure(fg=DANGER)))
            threading.Thread(target=worker, name="SizouseReleaseStatus", daemon=True).start()

        def publish() -> None:
            if busy["value"]:
                return
            tag = version_var.get().strip()
            title = title_var.get().strip()
            body = notes.get("1.0", "end").strip()
            if not selected_assets:
                return msgbox(a, "Dosya gerekli", "Önce derlediğiniz dist\\Sizouse.exe dosyasını seçin.", "warn")
            if not confirm(a, "Sürümü yayınla", f"{tag} sürümü GitHub Releases üzerinde herkese açık yayınlanacak. Devam edilsin mi?", "YAYINLA"):
                return
            busy["value"] = True
            publish_btn.set_enabled(False)
            status.set("GitHub hesabı doğrulanıyor ve Release yayınlanıyor…")
            def worker():
                try:
                    url = publish_release_with_gh(tag, title, body, selected_assets[:])
                    a.post(lambda u=url: (status.set("✓ Yayın başarılı: " + u), status_label.configure(fg=OK),
                                          publish_btn.set_enabled(True), busy.update(value=False)))
                except Exception as exc:
                    a.post(lambda e=str(exc): (status.set("Yayınlama başarısız: " + e), status_label.configure(fg=DANGER),
                                               publish_btn.set_enabled(True), busy.update(value=False)))
            threading.Thread(target=worker, name="SizouseReleasePublish", daemon=True).start()

        Btn(actions, "GITHUB SÜRÜMÜNÜ KONTROL ET", check_release, kind="ghost").pack(side="left", padx=(0, 8))
        publish_btn = Btn(actions, "YENİ SÜRÜMÜ YAYINLA", publish, kind="success")
        publish_btn.pack(side="left", padx=(0, 8))
        Btn(actions, "GITHUB RELEASES SAYFASI", lambda: webbrowser.open("https://github.com/sizouse/Sizouse/releases"), kind="ghost").pack(side="left")

        label(self.body, "Güvenlik: GitHub erişim anahtarı EXE içine yazılmaz. Yayınlama, bilgisayardaki GitHub CLI oturumu üzerinden yapılır (gh auth login).",
              8, color=MUTED).pack(anchor="w", pady=(10, 0))

    def _support(self) -> None:
        a = self.app
        rows = list(reversed(a.social.data.get("tickets", [])))
        tv = self._tree(self.body, [("date", "TARİH", 145), ("user", "KULLANICI", 120),
            ("kind", "TÜR", 120), ("priority", "ÖNCELİK", 90), ("status", "DURUM", 105),
            ("subject", "KONU", 220)])
        for item in rows:
            tv.insert("", "end", iid=str(item.get("id")), values=(
                fmt_date(item.get("ts", 0)), item.get("user", ""), item.get("kind", ""),
                item.get("priority", "Normal"), item.get("status", "Yeni"),
                item.get("subject", item.get("text", "")[:60])))
        controls = tk.Frame(self.body, bg=BG)
        controls.pack(fill="x", pady=(10, 0))
        selected = tk.StringVar()
        status = tk.StringVar(value="İnceleniyor")
        reply = tk.StringVar()
        def choose(event=None):
            sel = tv.selection()
            if not sel: return
            selected.set(sel[0])
            item = next((x for x in a.social.data.get("tickets", []) if str(x.get("id")) == sel[0]), None)
            if item:
                detail.configure(state="normal")
                detail.delete("1.0", "end")
                detail.insert("end", f"{item.get('subject','')}\nKullanıcı: {item.get('user','')}\nTür: {item.get('kind','')} | Öncelik: {item.get('priority','Normal')}\n\n{item.get('text','')}\n\nMevcut yanıt: {item.get('reply','')}")
                detail.configure(state="disabled")
                status.set(item.get("status", "Yeni"))
        tv.bind("<<TreeviewSelect>>", choose)
        detail = tk.Text(self.body, height=6, bg=PANEL, fg=TEXT, bd=0, wrap="word",
                         font=(FONT, 9), padx=10, pady=8)
        detail.pack(fill="x", pady=(8, 6))
        detail.configure(state="disabled")
        label(controls, "Durum", 9, color=MUTED).pack(side="left")
        ttk.Combobox(controls, textvariable=status,
            values=("Yeni", "İnceleniyor", "Yanıtlandı", "Çözüldü", "Kapatıldı"),
            state="readonly", width=16).pack(side="left", padx=6)
        label(controls, "Yanıt", 9, color=MUTED).pack(side="left", padx=(10, 4))
        make_entry(controls, reply, 48).pack(side="left", ipady=4)
        def save_reply():
            if not selected.get():
                return msgbox(a, "Bilgi", "Önce bir destek talebi seç.")
            item = a.social.update_ticket(selected.get(), status.get(), reply.get().strip() or None)
            if not item:
                return msgbox(a, "Hata", "Destek talebi bulunamadı.", "error")
            self._tab("support")
            msgbox(a, "Tamam", "Destek talebi güncellendi.", "ok")
        Btn(controls, "DURUMU / YANITI KAYDET", save_reply, size=9).pack(side="left", padx=8)
        label(self.body, f"Toplam {len(rows)} destek bildirimi. Seçili talebe durum ve yanıt ekleyebilirsin.",
              9, color=MUTED).pack(anchor="w", pady=8)

    # ---- ayarlar
    def _settings(self) -> None:
        a = self.app
        s = a.settings
        sf = ScrollFrame(self.body)
        sf.pack(fill="both", expand=True)
        box = tk.Frame(sf.inner, bg=PANEL, highlightthickness=1, highlightbackground=LINE, padx=26, pady=22)
        box.pack(fill="x", anchor="n")
        v_name = tk.StringVar(value=str(s.get("cafe_name")))
        v_price = tk.StringVar(value=str(s.get("price_per_hour")))
        v_cur = tk.StringVar(value=str(s.get("currency")))
        v_dl = tk.StringVar(value=str(s.downloads_folder()))
        v_guest = tk.BooleanVar(value=bool(s.get("guest_enabled")))
        v_kiosk = tk.BooleanVar(value=bool(s.get("kiosk")))
        v_start = tk.BooleanVar(value=startup_enabled() if IS_WIN else False)
        v_silent = tk.BooleanVar(value=bool(s.get("silent_install")))
        v_chost = tk.BooleanVar(value=bool(s.get("chat_host")))
        v_cport = tk.StringVar(value=str(s.get("chat_port")))
        v_csrv = tk.StringVar(value=str(s.get("chat_server")))
        v_ckey = tk.StringVar(value=str(s.get("chat_key")))

        def row(r: int, text: str, widget_fn) -> None:
            label(box, text, 10, color=MUTED, anchor="w", width=22).grid(row=r, column=0, sticky="w", pady=7)
            widget_fn().grid(row=r, column=1, sticky="w", pady=7)

        row(0, "Kafe adı", lambda: make_entry(box, v_name, 40))
        row(1, "Saatlik ücret", lambda: make_entry(box, v_price, 12))
        row(2, "Para birimi", lambda: make_entry(box, v_cur, 6))

        def dl_row() -> tk.Frame:
            f = tk.Frame(box, bg=PANEL)
            make_entry(f, v_dl, 40).pack(side="left", ipady=1)

            def pick() -> None:
                d = filedialog.askdirectory(parent=a, title="İndirme klasörü")
                if d:
                    v_dl.set(d)

            Btn(f, "SEÇ…", pick, kind="ghost", size=9, pady=4).pack(side="left", padx=6)
            return f

        row(3, "İndirme klasörü", dl_row)
        row(4, "Misafir girişi", lambda: make_check(box, "Üyeliksiz misafir girişine izin ver (süre kadar ücretlendirilir)", v_guest))
        row(5, "Kiosk (tam ekran) modu", lambda: make_check(box, "Tam ekran çalış; kapatmak için yönetici şifresi iste", v_kiosk))
        row(6, "Sessiz kurulum", lambda: make_check(box, "Otomatik kurulumlarda destekleyen programları pencere göstermeden kur", v_silent))
        if IS_WIN:
            row(7, "Windows ile başlat", lambda: make_check(box, "Bilgisayar açılınca Sizouse otomatik başlasın", v_start))

        tk.Frame(box, bg=LINE, height=1).grid(row=8, column=0, columnspan=2, sticky="ew", pady=(10, 4))
        row(10, "Canlı sohbet sunucusu", lambda: make_check(box, "Bu bilgisayar sohbet sunucusu olsun (arkadaşlar buraya bağlanır)", v_chost))

        def srv_row() -> tk.Frame:
            f = tk.Frame(box, bg=PANEL)
            make_entry(f, v_csrv, 28).pack(side="left", ipady=1)
            label(f, "Port", 9, color=MUTED, bg=PANEL).pack(side="left", padx=(10, 4))
            make_entry(f, v_cport, 6).pack(side="left", ipady=1)
            return f

        row(11, "Sohbet sunucu adresi", srv_row)
        row(12, "Sohbet anahtarı", lambda: make_entry(box, v_ckey, 20))
        label(box, "Adres boşsa sohbet yalnızca bu bilgisayardaki hesaplar arasında çalışır. Sunucu olan PC'de adresi "
              "boş bırakabilirsin; diğer PC'lerde sunucunun IP adresini yaz (örn. http://192.168.1.20:8765). "
              "Anahtar her yerde aynı olmalı.", 9, color=MUTED, wraplength=640, justify="left").grid(
            row=13, column=0, columnspan=2, sticky="w")

        msg = label(box, "", 10, color=OK)
        msg.grid(row=15, column=0, columnspan=2, sticky="w", pady=(6, 0))

        def save() -> None:
            try:
                price = float(v_price.get().replace(",", "."))
                if price < 0:
                    raise ValueError
            except ValueError:
                return msgbox(a, "Hata", "Saatlik ücret geçerli bir sayı olmalı (örn. 30 veya 25,50).", "error")
            s.set("cafe_name", v_name.get().strip() or "Sizouse Internet Cafe")
            s.set("price_per_hour", price)
            s.set("currency", v_cur.get().strip() or "₺")
            s.set("downloads_dir", v_dl.get().strip())
            s.set("guest_enabled", bool(v_guest.get()))
            s.set("kiosk", bool(v_kiosk.get()))
            s.set("silent_install", bool(v_silent.get()))
            try:
                port = int(v_cport.get().strip() or 8765)
                if not 1024 <= port <= 65535:
                    raise ValueError
            except ValueError:
                return msgbox(a, "Hata", "Port 1024 ile 65535 arasında bir sayı olmalı (örn. 8765).", "error")
            s.set("chat_host", bool(v_chost.get()))
            s.set("chat_port", port)
            s.set("chat_server", v_csrv.get().strip())
            s.set("chat_key", v_ckey.get().strip() or "falcon")
            s.save()
            chat_err = a.apply_chat()
            if IS_WIN:
                try:
                    set_startup(bool(v_start.get()))
                except Exception as e:  # noqa: BLE001
                    msgbox(a, "Uyarı", f"Başlangıç kısayolu ayarlanamadı: {e}", "warn")
            a.apply_settings()
            if chat_err:
                msg.configure(text="Ayarlar kaydedildi ama: " + chat_err, fg=WARN)
            else:
                msg.configure(text="✓ Ayarlar kaydedildi.", fg=OK)

        def try_chat() -> None:
            url = v_csrv.get().strip() or (f"http://127.0.0.1:{v_cport.get().strip() or 8765}" if v_chost.get() else "")
            if not url:
                return msg.configure(text="Test için bir sunucu adresi yaz ya da önce kaydedip sunucuyu aç.", fg=WARN)
            msg.configure(text="Bağlantı deneniyor…", fg=MUTED)
            msg.update_idletasks()
            ok, text = test_server(url, v_ckey.get().strip() or "falcon")
            msg.configure(text=("✓ " if ok else "✗ ") + text, fg=OK if ok else DANGER)

        def desktop_shortcut() -> None:
            try:
                exe, pre = self_command()
                lnk = desktop_dir() / "Sizouse.lnk"
                create_lnk(lnk, exe, pre, exe, os.path.dirname(exe))
                msg.configure(text=f"✓ Kısayol oluşturuldu: {lnk}")
            except Exception as e:  # noqa: BLE001
                msgbox(a, "Hata", str(e), "error")

        r = tk.Frame(box, bg=PANEL)
        r.grid(row=14, column=0, columnspan=2, sticky="w", pady=(18, 0))
        Btn(r, "KAYDET", save).pack(side="left", padx=(0, 8))
        Btn(r, "SOHBETİ TEST ET", try_chat, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(r, "MASAÜSTÜ KISAYOLU OLUŞTUR", desktop_shortcut, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(r, "PROGRAMI KAPAT", a.quit_app, kind="danger").pack(side="left")
        label(sf.inner, f"Sizouse v{APP_VERSION}   •   Veri klasörü: {a.data_path}", 9, color=MUTED).pack(anchor="w", pady=14)

    # ---- raporlar
    def _reports(self) -> None:
        a = self.app
        hist = a.sess.history()
        today = time.strftime("%Y-%m-%d")
        paid = [h for h in hist if h.get("role") != "admin"]
        rev_today = sum(h["cost"] for h in paid if time.strftime("%Y-%m-%d", time.localtime(h["start"])) == today)
        rev_all = sum(h["cost"] for h in paid)
        tiles = tk.Frame(self.body, bg=BG)
        tiles.pack(fill="x", pady=(0, 12))
        stat_tile(tiles, "BUGÜNKÜ CİRO", fmt_money(rev_today, a.cur), OK).pack(side="left", padx=(0, 14))
        stat_tile(tiles, "TOPLAM CİRO", fmt_money(rev_all, a.cur), OK).pack(side="left", padx=(0, 14))
        stat_tile(tiles, "OTURUM SAYISI", str(len(hist))).pack(side="left", padx=(0, 14))
        tv = self._tree(self.body, [("d", "BAŞLANGIÇ", 150), ("u", "KULLANICI", 140), ("r", "TÜR", 90), ("t", "SÜRE", 100), ("c", "ÜCRET", 90), ("g", "OYNADIKLARI", 300)])
        names = {"admin": "Yönetici", "user": "Üye", "guest": "Misafir"}
        for h in hist[:300]:
            m = h["seconds"] // 60
            dur = f"{m // 60} sa {m % 60} dk" if m >= 60 else f"{m} dk {h['seconds'] % 60} sn"
            tv.insert("", "end", values=(fmt_date(h["start"]), h["user"], names.get(h["role"], h["role"]), dur,
                                         fmt_money(h["cost"], a.cur) if h["role"] != "admin" else "—",
                                         ", ".join(h.get("games") or []) or "—"))


# =========================================================================== diyaloglar
def _form_row(parent, r: int, text: str, widget: tk.Widget, extra: Optional[tk.Widget] = None) -> None:
    label(parent, text, 10, color=MUTED, anchor="w").grid(row=r, column=0, sticky="w", pady=6, padx=(0, 14))
    widget.grid(row=r, column=1, sticky="ew", pady=6)
    if extra is not None:
        extra.grid(row=r, column=2, padx=(8, 0))


class ItemDialog(Dialog):
    def __init__(self, app: "App", kind: str, item: Optional[Item] = None):
        super().__init__(app, "Düzenle" if item else "Ekle", 600)
        self.app, self.item = app, item
        title_label(self, ("Oyunu Düzenle" if kind == "game" else "Uygulamayı Düzenle") if item
                    else ("Oyun Ekle" if kind == "game" else "Uygulama Ekle"),
                    "Çalıştırılabilir dosyayı (.exe) seçin; ad ve simge otomatik doldurulur.")
        g = tk.Frame(self.body, bg=PANEL)
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        sv = lambda v: tk.StringVar(value=v)  # noqa: E731
        self.v_name = sv(item.name if item else "")
        self.v_kind = sv(item.kind if item else kind)
        self.v_path = sv(item.path if item else "")
        self.v_args = sv(item.args if item else "")
        self.v_cat = sv(item.category if item else "")
        self.v_cover = sv(item.cover if item else "")
        default_cs2_art = str(Path(__file__).parent / "assets" / "cs2_profile_card.png")
        initial_profile_art = (item.profile_art if item and item.profile_art else
                               (default_cs2_art if "counter-strike 2" in
                                ((item.name if item else "") or "").casefold() else ""))
        self.v_profile_art = sv(initial_profile_art)
        self.v_steam = sv(item.steam_id if item else "")
        self._hours0 = f"{item.playtime / 3600:.1f}".replace(".", ",") if item and item.playtime else "0"
        self.v_hours = sv(self._hours0)

        kr = tk.Frame(g, bg=PANEL)
        make_radio(kr, "Oyun", self.v_kind, "game").pack(side="left", padx=(0, 16))
        make_radio(kr, "Uygulama", self.v_kind, "app").pack(side="left")
        _form_row(g, 0, "Tür", kr)
        _form_row(g, 1, "Ad", make_entry(g, self.v_name, 40))
        _form_row(g, 2, "Dosya yolu", make_entry(g, self.v_path, 40),
                  Btn(g, "SEÇ…", self._pick_exe, kind="ghost", size=9, pady=4))
        _form_row(g, 3, "Argümanlar", make_entry(g, self.v_args, 40))
        _form_row(g, 4, "Kategori", make_entry(g, self.v_cat, 40))
        _form_row(g, 5, "Kapak resmi", make_entry(g, self.v_cover, 40),
                  Btn(g, "SEÇ…", self._pick_cover, kind="ghost", size=9, pady=4))
        label(g, "Özel görsel seçerseniz o oyun için kullanılır. Boş bırakırsanız Steam AppID üzerinden resmi Steam kapak/header görseli otomatik indirilir.",
              9, color=MUTED, wraplength=470, justify="left").grid(row=7, column=1, sticky="w")
        _form_row(g, 8, "Steam AppID", make_entry(g, self.v_steam, 40))
        label(g, "Steam oyunlarında AppID girerseniz oyun Steam üzerinden başlatılır ve kapak otomatik indirilir.",
              9, color=MUTED, wraplength=470, justify="left").grid(row=9, column=1, sticky="w")
        _form_row(g, 10, "Oynama süresi (saat)", make_entry(g, self.v_hours, 12))
        label(g, "Daha önce oynadığınız toplam saati yazın (örn. 1250 ya da 87,5). Değişmezse süre aynen kalır.",
              9, color=MUTED, wraplength=470, justify="left").grid(row=11, column=1, sticky="w")

        self.err = label(self.body, "", 10, color=DANGER)
        self.err.pack(anchor="w", pady=(10, 0))
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(12, 0))
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(row, "KAYDET", self._save).pack(side="left")

    def _pick_exe(self) -> None:
        p = filedialog.askopenfilename(
            parent=self, title="Dosya seç",
            filetypes=[("Çalıştırılabilir", "*.exe *.lnk *.bat *.cmd *.url"), ("Tüm dosyalar", "*.*")])
        if p:
            p = os.path.normpath(p)
            self.v_path.set(p)
            if not self.v_name.get().strip():
                self.v_name.set(Path(p).stem)

    def _pick_cover(self) -> None:
        p = filedialog.askopenfilename(
            parent=self, title="Kapak resmi seç",
            filetypes=[("Resim", "*.png *.jpg *.jpeg *.bmp *.webp"), ("Tüm dosyalar", "*.*")])
        if p:
            self.v_cover.set(os.path.normpath(p))

    def _save(self) -> None:
        name = self.v_name.get().strip()
        path = self.v_path.get().strip().strip('"')
        steam = self.v_steam.get().strip()
        if not name:
            return self.err.configure(text="Ad boş olamaz.")
        if not path and not steam:
            return self.err.configure(text="Bir dosya yolu seçin ya da Steam AppID girin.")
        if steam and not steam.isdigit():
            return self.err.configure(text="Steam AppID yalnızca rakamlardan oluşmalı.")
        if path and not steam and not os.path.exists(path):
            return self.err.configure(text="Bu dosya bulunamadı. Yolu kontrol edin.")
        hours = None
        if self.v_hours.get().strip() != self._hours0:
            try:
                hours = float(self.v_hours.get().strip().replace(",", "."))
                if not 0 <= hours <= 200000:
                    raise ValueError
            except ValueError:
                return self.err.configure(text="Oynama süresi saat olarak, sayı biçiminde yazılmalı (örn. 87,5).")
        a = self.app
        profile_art_path = self.v_profile_art.get().strip()
        if profile_art_path:
            if not os.path.isfile(profile_art_path):
                return self.err.configure(text="Profil kartı görseli bulunamadı.")
            try:
                art_dir = Path(a.data_path) / "game_profile_art"
                art_dir.mkdir(parents=True, exist_ok=True)
                ext = Path(profile_art_path).suffix.lower() or ".png"
                saved_art = art_dir / f"{safe_name(name) or 'game'}_{safe_name(steam) or 'custom'}{ext}"
                if os.path.normcase(os.path.abspath(profile_art_path)) != os.path.normcase(os.path.abspath(saved_art)):
                    shutil.copy2(profile_art_path, saved_art)
                profile_art_path = str(saved_art)
            except Exception as exc:
                return self.err.configure(text=f"Görsel kaydedilemedi: {exc}")
        if self.item:
            it = self.item
            if hours is not None:
                it.playtime = int(hours * 3600)
            if it.path != path:
                it.icon = ""
            it.name, it.kind, it.path, it.args = name, self.v_kind.get(), path, self.v_args.get().strip()
            it.category, it.cover, it.steam_id = self.v_cat.get().strip(), self.v_cover.get().strip(), steam
            it.profile_art = profile_art_path
            a.lib.save()
            a.images.forget(it.id)
        else:
            it = a.lib.add(Item(kind=self.v_kind.get(), name=name, path=path, args=self.v_args.get().strip(),
                                category=self.v_cat.get().strip(), cover=self.v_cover.get().strip(), steam_id=steam,
                                profile_art=profile_art_path,
                                playtime=int((hours or 0) * 3600)))
        a.ensure_assets(it)
        self.close(it)

    def run(self) -> Optional[Item]:
        self.present()
        return self.wait()


class ImportDialog(Dialog):
    def __init__(self, app: "App", kind: str):
        super().__init__(app, "İçe Aktar", 600)
        self.app = app
        self.found: list[dict] = []
        title_label(self, "İçe Aktar", "Bilgisayardaki oyun ve uygulamaları seçip kütüphaneye ekleyin.")
        self.src = tk.StringVar(value="steam" if kind == "game" else "start")
        self.kind = tk.StringVar(value=kind)
        r1 = tk.Frame(self.body, bg=PANEL)
        r1.pack(fill="x")
        label(r1, "Kaynak:", 10, color=MUTED).pack(side="left", padx=(0, 10))
        make_radio(r1, "Steam kütüphanesi", self.src, "steam", self._scan).pack(side="left", padx=(0, 14))
        make_radio(r1, "Başlat Menüsü", self.src, "start", self._scan).pack(side="left")
        r2 = tk.Frame(self.body, bg=PANEL)
        r2.pack(fill="x", pady=(6, 10))
        label(r2, "Şu olarak ekle:", 10, color=MUTED).pack(side="left", padx=(0, 10))
        make_radio(r2, "Oyun", self.kind, "game").pack(side="left", padx=(0, 14))
        make_radio(r2, "Uygulama", self.kind, "app").pack(side="left")
        box = tk.Frame(self.body, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both")
        self.lb = tk.Listbox(box, selectmode="extended", bg=PANEL2, fg=TEXT, selectbackground="#1450c8",
                             selectforeground=TEXT, bd=0, highlightthickness=0, font=(FONT, 10), height=14,
                             activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.lb.yview, style="Sz.Vertical.TScrollbar")
        self.lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True, padx=4, pady=4)
        self.status = label(self.body, "", 9, color=MUTED)
        self.status.pack(anchor="w", pady=(8, 0))
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(fill="x", pady=(12, 0))
        Btn(row, "TÜMÜNÜ SEÇ", lambda: self.lb.select_set(0, "end"), kind="ghost").pack(side="left")
        Btn(row, "SEÇİLENLERİ EKLE", self._add).pack(side="right")
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="right", padx=8)
        self._scan()

    def _scan(self) -> None:
        a = self.app
        self.lb.delete(0, "end")
        self.found = []
        if self.src.get() == "steam":
            for appid, name in scan_steam():
                if not a.lib.exists(steam_id=appid):
                    self.found.append({"name": name, "steam_id": appid, "path": ""})
            empty = "Steam bulunamadı ya da yeni eklenecek kurulu oyun yok."
            self.kind.set("game")
        else:
            for name, path in scan_start_menu():
                if not a.lib.exists(path=path):
                    self.found.append({"name": name, "steam_id": "", "path": path})
            empty = "Başlat Menüsü'nde yeni eklenecek uygulama bulunamadı (yalnızca Windows'ta çalışır)."
            self.kind.set("app")
        for f in self.found:
            self.lb.insert("end", f["name"])
        self.status.configure(text=f"{len(self.found)} öğe bulundu." if self.found else empty)

    def _add(self) -> None:
        sel = self.lb.curselection()
        if not sel:
            return self.status.configure(text="Önce listeden en az bir öğe seçin.", fg=WARN)
        a = self.app
        for i in sel:
            f = self.found[i]
            it = a.lib.add(Item(kind=self.kind.get(), name=f["name"], path=f["path"], steam_id=f["steam_id"]))
            a.ensure_assets(it)
        self.close(len(sel))

    def run(self) -> int:
        self.present()
        return self.wait() or 0


class LauncherDialog(Dialog):
    """Seçilen oyun/uygulama için masaüstü kısayolu, .bat veya .exe başlatıcı oluşturur."""

    def __init__(self, app: "App", item: Item):
        super().__init__(app, "Başlatma Dosyası Oluştur", 580)
        self.app, self.item = app, item
        title_label(self, "Başlatma Dosyası Oluştur",
                    f"“{item.name}” için çift tıkla çalışan bir dosya oluşturun. Dosya, Sizouse üzerinden başlatır.")
        self.folder = tk.StringVar(value=str(desktop_dir()))
        f = tk.Frame(self.body, bg=PANEL)
        f.pack(fill="x")
        label(f, "Klasör:", 10, color=MUTED).pack(side="left", padx=(0, 10))
        make_entry(f, self.folder, 38).pack(side="left", ipady=3)
        Btn(f, "SEÇ…", self._pick, kind="ghost", size=9, pady=4).pack(side="left", padx=8)
        col = tk.Frame(self.body, bg=PANEL)
        col.pack(fill="x", pady=(16, 0))
        for text, desc, fn in (
            ("EXE BAŞLATICI (.exe)", "Sizouse.exe kopyası; çalıştırınca arayüz açmadan doğrudan başlatır.", create_item_exe),
            ("KISAYOL (.lnk)", "Windows kısayolu; simgesi uygulamanın simgesidir.", create_item_lnk),
            ("BAŞLATMA DOSYASI (.bat)", "Basit toplu iş dosyası.", create_item_bat),
        ):
            r = tk.Frame(col, bg=PANEL)
            r.pack(fill="x", pady=5)
            Btn(r, text, lambda fn=fn: self._make(fn), kind="primary" if fn is create_item_exe else "ghost",
                size=9, width=26).pack(side="left")
            label(r, desc, 9, color=MUTED, wraplength=290, justify="left").pack(side="left", padx=12)
        self.msg = label(self.body, "", 10, color=OK, wraplength=520, justify="left")
        self.msg.pack(anchor="w", pady=(12, 0))
        Btn(self.body, "KAPAT", self.close, kind="ghost").pack(anchor="e", pady=(10, 0))

    def _pick(self) -> None:
        d = filedialog.askdirectory(parent=self, title="Klasör seç", initialdir=self.folder.get())
        if d:
            self.folder.set(os.path.normpath(d))

    def _make(self, fn) -> None:
        try:
            p = fn(self.item, Path(self.folder.get()))
            self.msg.configure(text=f"✓ Oluşturuldu: {p}", fg=OK)
        except Exception as e:  # noqa: BLE001
            self.msg.configure(text=f"Oluşturulamadı: {e}", fg=DANGER)

    def run(self) -> None:
        self.present()
        self.wait()


class CustomDownloadDialog(Dialog):
    def __init__(self, app: "App", kind: str):
        super().__init__(app, "Özel Link ile İndir", 560)
        self.app = app
        title_label(self, "Özel Link ile İndir", "Doğrudan indirme linki (.exe, .msi, .zip …) girin. Dosya indirme klasörüne kaydedilir.")
        g = tk.Frame(self.body, bg=PANEL)
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        self.v_name, self.v_url, self.v_kind = tk.StringVar(), tk.StringVar(), tk.StringVar(value=kind)
        kr = tk.Frame(g, bg=PANEL)
        make_radio(kr, "Oyun", self.v_kind, "game").pack(side="left", padx=(0, 16))
        make_radio(kr, "Uygulama", self.v_kind, "app").pack(side="left")
        _form_row(g, 0, "Ad", make_entry(g, self.v_name, 44))
        _form_row(g, 1, "İndirme linki", make_entry(g, self.v_url, 44))
        _form_row(g, 2, "Tür", kr)
        self.err = label(self.body, "", 10, color=DANGER)
        self.err.pack(anchor="w", pady=(8, 0))
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(10, 0))
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(row, "İNDİRMEYİ BAŞLAT", self._go).pack(side="left")

    def _go(self) -> None:
        url = self.v_url.get().strip()
        if not url.lower().startswith(("http://", "https://")):
            return self.err.configure(text="Link http:// veya https:// ile başlamalı.")
        name = self.v_name.get().strip() or Path(url.split("?")[0]).name or "İndirme"
        self.app.dl.start(name, url, self.v_kind.get())
        self.close(True)

    def run(self) -> bool:
        self.present()
        return bool(self.wait())


class UserDialog(Dialog):
    def __init__(self, app: "App"):
        super().__init__(app, "Yeni Kullanıcı", 460)
        self.app = app
        title_label(self, "Yeni Kullanıcı")
        g = tk.Frame(self.body, bg=PANEL)
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        self.v_name, self.v_pw, self.v_bal, self.v_role = tk.StringVar(), tk.StringVar(), tk.StringVar(value="0"), tk.StringVar(value="user")
        self.v_email = tk.StringVar()
        _form_row(g, 0, "Kullanıcı adı", make_entry(g, self.v_name, 28))
        _form_row(g, 1, "Kurtarma e-postası (zorunlu)", make_entry(g, self.v_email, 28))
        _form_row(g, 2, "Şifre", make_entry(g, self.v_pw, 28, show="•"))
        _form_row(g, 3, f"Başlangıç bakiyesi ({app.cur})", make_entry(g, self.v_bal, 12))
        self.v_free = tk.BooleanVar(value=True)
        _form_row(g, 4, "Hesap türü", make_check(g, "Ücretsiz üye (arkadaş) — bakiye ve ücret yok", self.v_free))
        self.err = label(self.body, "", 10, color=DANGER)
        self.err.pack(anchor="w", pady=(8, 0))
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(10, 0))
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(row, "OLUŞTUR", self._go).pack(side="left")

    def _go(self) -> None:
        try:
            email = self.v_email.get().strip()
            if not email:
                raise ValueError("Kurtarma e-postası zorunludur; kodlar bu adrese gönderilir.")
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                raise ValueError("Geçerli bir e-posta adresi girin.")
            bal = float(self.v_bal.get().replace(",", ".") or 0)
            self.app.users.create(self.v_name.get(), self.v_pw.get(), self.v_role.get(),
                                  bal, self.v_free.get(), email=self.v_email.get())
        except ValueError as e:
            msg = str(e)
            return self.err.configure(text="Bakiye geçerli bir sayı olmalı." if "float" in msg else msg)
        self.close(True)

    def run(self) -> bool:
        self.present()
        return bool(self.wait())


class AnnouncementDialog(Dialog):
    """Yeni duyuru / program güncelleme haberi yazar ya da var olanı düzenler."""

    def __init__(self, app: "App", item: Optional[dict] = None):
        super().__init__(app, "Duyuru Düzenle" if item else "Yeni Duyuru", 560)
        self.app = app
        self.item = item
        title_label(self, "Duyuru Düzenle" if item else "Yeni Duyuru",
                    "Yayınlanınca tüm kullanıcılara (misafirler dahil) megafon simgesinde görünür ve anında bildirilir.")
        self.v_kind = tk.StringVar(value=(item or {}).get("kind", "announcement"))
        self.v_title = tk.StringVar(value=(item or {}).get("title", ""))
        self.v_ver = tk.StringVar(value=(item or {}).get("version") or (f"v{APP_VERSION}" if not item else ""))
        self.v_pin = tk.BooleanVar(value=bool((item or {}).get("pinned")))
        kinds = tk.Frame(self.body, bg=PANEL)
        kinds.pack(fill="x")
        make_radio(kinds, "Duyuru", self.v_kind, "announcement").pack(side="left", padx=(0, 18))
        make_radio(kinds, "Program güncellemesi", self.v_kind, "update").pack(side="left")
        g = tk.Frame(self.body, bg=PANEL)
        g.pack(fill="x", pady=(8, 0))
        g.columnconfigure(1, weight=1)
        _form_row(g, 0, "Başlık", make_entry(g, self.v_title, 44))
        _form_row(g, 1, "Sürüm (güncellemede)", make_entry(g, self.v_ver, 14))
        label(self.body, f"Mesaj (en çok {BODY_MAX} karakter)", 10, color=MUTED).pack(anchor="w", pady=(6, 4))
        self.txt = tk.Text(self.body, height=9, width=60, wrap="word", bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                           relief="flat", highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT,
                           font=(FONT, 10), padx=8, pady=6)
        self.txt.pack(fill="x")
        self.txt.insert("1.0", (item or {}).get("body", ""))
        make_check(self.body, "Sabitle (listenin en üstünde kalsın)", self.v_pin).pack(anchor="w", pady=(8, 0))
        # ---- resim (isteğe bağlı)
        self._img_src = ""
        self._img_clear = False
        self._has_old = bool(item and image_path(item))
        label(self.body, "Resim (isteğe bağlı)", 10, color=MUTED).pack(anchor="w", pady=(10, 4))
        irow = tk.Frame(self.body, bg=PANEL)
        irow.pack(fill="x")
        self.thumb = tk.Label(irow, bg=PANEL2, width=22, height=6, fg=MUTED, font=(FONT, 8), text="Resim yok")
        self.thumb.pack(side="left")
        ibtn = tk.Frame(irow, bg=PANEL)
        ibtn.pack(side="left", padx=14, anchor="n")
        Btn(ibtn, "RESİM SEÇ…", self._pick_image, kind="ghost", size=9, pady=5).pack(anchor="w")
        Btn(ibtn, "RESMİ KALDIR", self._drop_image, kind="flat", size=9, pady=5).pack(anchor="w", pady=(6, 0))
        self.img_note = label(ibtn, "", 9, color=MUTED, wraplength=300, justify="left")
        self.img_note.pack(anchor="w", pady=(6, 0))
        self._show_thumb(image_path(item) if item else None)
        self.err = label(self.body, "", 10, color=DANGER)
        self.err.pack(anchor="w", pady=(8, 0))
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(10, 0))
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(row, "KAYDET" if item else "YAYINLA", self._go).pack(side="left")

    def _show_thumb(self, path) -> None:
        self._thumb_img = None
        if path:
            im = imaging.fit_image(str(path), 160, 90)
            if im is not None:
                self._thumb_img = ImageTk.PhotoImage(im)
        if self._thumb_img is not None:
            self.thumb.configure(image=self._thumb_img, text="", width=160, height=90)
        else:
            self.thumb.configure(image="", text="Resim yok", width=22, height=6)

    def _pick_image(self) -> None:
        p = filedialog.askopenfilename(
            parent=self, title="Duyuru resmi seç",
            filetypes=[("Resimler", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("Tüm dosyalar", "*.*")])
        if not p:
            return
        if imaging.fit_image(p, 16, 16) is None:
            return self.err.configure(text="Bu dosya bir resim olarak açılamadı.")
        self.err.configure(text="")
        self._img_src, self._img_clear = p, False
        self._show_thumb(p)
        self.img_note.configure(text=os.path.basename(p))

    def _drop_image(self) -> None:
        self._img_src = ""
        self._img_clear = self._has_old
        self._show_thumb(None)
        self.img_note.configure(text="Resim kaldırılacak." if self._img_clear else "")

    def _go(self) -> None:
        a = self.app
        title = " ".join(self.v_title.get().split())
        body = self.txt.get("1.0", "end").strip()
        if not title:
            return self.err.configure(text="Başlık boş olamaz.")
        if len(title) > TITLE_MAX:
            return self.err.configure(text=f"Başlık en çok {TITLE_MAX} karakter olabilir.")
        if len(body) > BODY_MAX:
            return self.err.configure(text=f"Mesaj en çok {BODY_MAX} karakter olabilir ({len(body)} yazıldı).")
        kind = self.v_kind.get() if self.v_kind.get() in ANN_KINDS else "announcement"
        ver = self.v_ver.get().strip()[:VERSION_MAX] if kind == "update" else ""
        try:
            if self.item:
                a.announcements.update(self.item["id"], kind, title, body, ver, self.v_pin.get(),
                                       image_src=self._img_src, clear_image=self._img_clear)
            else:
                s = a.sess.current
                it = a.announcements.add(kind, title, body, s.name if s else "", ver, self.v_pin.get(),
                                         image_src=self._img_src)
                if s:  # yazar kendi duyurusunu 'yeni' olarak görmesin
                    a.announcements.mark_seen(s.key, [it["id"]], s.role == "guest")
                a._ann_known.add(it["id"])
        except ValueError as e:
            return self.err.configure(text=str(e))
        a.refresh_megaphone()
        self.close(True)

    def run(self) -> bool:
        self.present()
        return bool(self.wait())


class CommentList(tk.Frame):
    """Steam tarzı profil yorumları: solda yorumu yazanın profil resmi, yanında ad,
    'x saat önce' ve yorum metni. En yeni yorum en üstte; fazlası kaydırılır."""

    def __init__(self, master, app: "App", height: int = 220, bg: str = PANEL2,
                 empty: str = "Henüz profil yorumu yok."):
        super().__init__(master, bg=bg)
        self.app, self._bg, self._empty = app, bg, empty
        # profil kartı (hover) durumu
        self._friend_hover_tip = self._friend_hover_anchor = self._friend_hover_key = None
        self._friend_hover_after = self._friend_hover_poll_after = None
        self._profile: Optional[str] = None
        self._photos: list = []
        self._texts: list = []
        self.canvas = tk.Canvas(self, bg=bg, bd=0, highlightthickness=0, height=height)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._resize)
        self._wheel_bind(self.canvas)
        self._wheel_bind(self.inner)

    def _wheel_bind(self, w) -> None:
        w.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units"))

    def _resize(self, e) -> None:
        self.canvas.itemconfigure(self._win, width=e.width)
        for lb in self._texts:
            try:
                lb.configure(wraplength=max(140, e.width - 78))
            except tk.TclError:
                pass

    def set(self, comments: list, profile: Optional[str] = None) -> None:
        """profile verilirse her yorumda Düzenle / Sil eylemleri ve ad üstünde profil kartı çalışır."""
        try:
            self._destroy_friend_hover()
        except tk.TclError:
            pass
        if profile is not None:
            self._profile = profile
        profile = getattr(self, "_profile", None)
        for w in self.inner.winfo_children():
            w.destroy()
        self._photos, self._texts = [], []
        if not comments:
            label(self.inner, self._empty, 9, color=MUTED, bg=self._bg).pack(anchor="w", padx=10, pady=12)
            return
        users = self.app.users.users
        cur = self.app.sess.current
        me, role = (cur.key, cur.role) if cur else ("", "guest")
        social = self.app.social
        for c in reversed(comments):  # en yeni üstte
            author = str(c.get("author", "Kullanıcı"))
            akey = author.lower()
            shown = users.get(akey, {}).get("name", author)
            row = tk.Frame(self.inner, bg=self._bg, padx=10, pady=8)
            row.pack(fill="x")
            photo = self.app.avatar_photo(shown, 38)
            self._photos.append(photo)
            av = tk.Label(row, image=photo, bg=self._bg, bd=0, cursor="hand2" if akey in users else "")
            av.pack(side="left", anchor="n", padx=(0, 10))
            col = tk.Frame(row, bg=self._bg)
            col.pack(side="left", fill="x", expand=True)
            head = tk.Frame(col, bg=self._bg)
            head.pack(fill="x")
            name_lb = label(head, shown, 10, True, color="#9CC8FF", bg=self._bg)
            name_lb.pack(side="left")
            if akey in users:  # ad / resim üstüne gelince profil kartı, tıklayınca profil penceresi
                for w in (name_lb, av):
                    w.configure(cursor="hand2")
                    w.bind("<Enter>", lambda e, k=akey, w=w: self._show_friend_hover(k, w))
                    w.bind("<Leave>", self._hide_friend_hover)
                    w.bind("<Button-1>", lambda e, k=akey: self._open_public_friend_profile(k))
            tools = tk.Frame(head, bg=self._bg)
            tools.pack(side="right")
            try:
                ago = fmt_ago(float(c.get("ts", time.time())))
            except (TypeError, ValueError):
                ago = ""
            if c.get("edited"):
                ago += "  ·  düzenlendi"
            label(col, ago, 8, color=MUTED, bg=self._bg).pack(anchor="w")
            body = label(col, str(c.get("text", "")), 9, color=TEXT, bg=self._bg, wraplength=520, justify="left")
            body.pack(anchor="w", pady=(3, 0))
            self._texts.append(body)
            if profile is not None and c.get("id"):
                if social.can_edit_comment(me, role, c):
                    ed = label(tools, "✎ Düzenle", 8, color=MUTED, bg=self._bg)
                    ed.pack(side="left", padx=(0, 10))
                    self._action_hover(ed, "#9CC8FF")
                    ed.bind("<Button-1>", lambda e, c=c, body=body, col=col: self._edit(profile, c, body, col))
                if social.can_delete_comment(me, role, profile, c):
                    dl = label(tools, "✕ Sil", 8, color=MUTED, bg=self._bg)
                    dl.pack(side="left")
                    self._action_hover(dl, "#F05B67")
                    dl.bind("<Button-1>", lambda e, c=c: self._delete(profile, c))
            tk.Frame(self.inner, bg=LINE, height=1).pack(fill="x", padx=10)
            for w in (row, av, col, head, body, tools):
                self._wheel_bind(w)
        self.canvas.yview_moveto(0)

    def _action_hover(self, w, color: str) -> None:
        w.configure(cursor="hand2")
        w.bind("<Enter>", lambda e: w.configure(fg=color))
        w.bind("<Leave>", lambda e: w.configure(fg=MUTED))

    def _reload(self) -> None:
        profile = getattr(self, "_profile", None)
        if profile is not None:
            self.set(self.app.social.comments(profile), profile)

    def _delete(self, profile: str, c: dict) -> None:
        if not confirm(self.app, "Yorumu sil", "Bu yorum kalıcı olarak silinsin mi?", "SİL", danger=True):
            return
        cur = self.app.sess.current
        try:
            self.app.social.delete_comment(cur.key if cur else "", cur.role if cur else "guest", profile, c.get("id"))
        except ValueError as exc:
            msgbox(self.app, "Yorum silinemedi", str(exc))
        self._reload()

    def _edit(self, profile: str, c: dict, body, col) -> None:
        """Yorum metninin yerinde düzenleme kutusu açılır; Enter kaydeder, Esc iptal eder."""
        body.pack_forget()
        box = tk.Frame(col, bg=self._bg)
        box.pack(fill="x", pady=(4, 0))
        var = tk.StringVar(value=str(c.get("text", "")))
        ent = make_entry(box, var, 40)
        ent.pack(side="left", fill="x", expand=True, ipady=4)
        err = label(col, "", 8, color=DANGER, bg=self._bg)

        def save(event=None):
            cur = self.app.sess.current
            try:
                self.app.social.edit_comment(cur.key if cur else "", cur.role if cur else "guest",
                                             profile, c.get("id"), var.get())
            except ValueError as exc:
                err.configure(text=str(exc))
                err.pack(anchor="w")
                return "break"
            self._reload()
            return "break"

        def cancel(event=None):
            self._reload()
            return "break"

        Btn(box, "KAYDET", save, size=8, pady=4, padx=10).pack(side="left", padx=(6, 0))
        Btn(box, "İPTAL", cancel, kind="ghost", size=8, pady=4, padx=10).pack(side="left", padx=(4, 0))
        ent.bind("<Return>", save)
        ent.bind("<Escape>", cancel)
        ent.focus_set()
        ent.icursor("end")


class ShowcaseBox(tk.Frame):
    """Steam'deki 'vitrin' gibi: profilin altında resim galerisi. Sahibi ekler/siler, herkes görür."""
    COLS, TW, TH = 4, 200, 124

    def __init__(self, master, app: "App", key: str, editable: bool, bg: str = PANEL):
        super().__init__(master, bg=bg, padx=4, pady=8)
        self.app, self.key, self.editable, self._bg = app, key, editable, bg
        self._photos: list = []
        self.draw()

    def _items(self) -> list[dict]:
        return showcase_items(self.app.users.users.get(self.key, {}))

    def draw(self) -> None:
        for w in self.winfo_children():
            w.destroy()
        self._photos = []
        items = self._items()
        head = tk.Frame(self, bg=self._bg)
        head.pack(fill="x")
        label(head, "VİTRİN", 10, True, color=ACCENT_H, bg=self._bg).pack(side="left")
        label(head, f"   {len(items)} / {SHOWCASE_MAX} resim", 9, color=MUTED, bg=self._bg).pack(side="left")
        if self.editable:
            Btn(head, "+  RESİM EKLE", self.add, kind="primary", size=9, pady=5).pack(side="right")
        if not items:
            label(self, "Vitrinde henüz resim yok." + (" “Resim Ekle” ile ekran görüntülerini, anılarını paylaş." if self.editable else ""),
                  9, color=MUTED, bg=self._bg).pack(anchor="w", pady=(8, 0))
            return
        grid = tk.Frame(self, bg=self._bg)
        grid.pack(anchor="w", pady=(8, 0))
        for i, it in enumerate(items):
            cell = tk.Frame(grid, bg=self._bg)
            cell.grid(row=i // self.COLS, column=i % self.COLS, padx=(0, 10), pady=(0, 10), sticky="n")
            photo = self._thumb(it["file"])
            if photo is None:
                continue
            self._photos.append(photo)
            pic = tk.Label(cell, image=photo, bg="#000000", bd=0, cursor="hand2",
                           highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
            pic.pack()
            pic.bind("<Button-1>", lambda e, n=i: self.view(n))
            pic.bind("<Enter>", lambda e, w=pic: w.configure(highlightbackground=ACCENT_H))
            pic.bind("<Leave>", lambda e, w=pic: w.configure(highlightbackground=LINE))
            cap = str(it.get("caption", "")).strip()
            if cap:
                label(cell, cap, 8, color=TEXT, bg=self._bg, wraplength=self.TW, justify="left").pack(anchor="w", pady=(3, 0))

    def _thumb(self, path: str):
        try:
            from PIL import Image, ImageOps, ImageTk
            with Image.open(path) as im:
                im = ImageOps.fit(im.convert("RGB"), (self.TW, self.TH), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(im)
        except Exception:
            return None

    def add(self) -> None:
        s = self.app.sess.current
        if not s or s.role == "guest" or s.key != self.key:
            return msgbox(self.app, "Üyelik gerekli", "Vitrine resim eklemek için üye hesabıyla giriş yap.")
        room = SHOWCASE_MAX - len(self._items())
        if room <= 0:
            return msgbox(self.app, "Vitrin dolu", f"Vitrine en fazla {SHOWCASE_MAX} resim eklenebilir. Önce birini sil.")
        paths = filedialog.askopenfilenames(parent=self.winfo_toplevel(), title="Vitrine eklenecek resimler",
                                            filetypes=[("Resimler", "*.png *.jpg *.jpeg *.webp *.bmp *.gif")])
        added, errors = 0, []
        for p in list(paths)[:room]:
            try:
                showcase_add(self.app.users, self.key, p, Path(self.app.data_path) / "showcase" / (safe_name(self.key) or "user"))
                added += 1
            except Exception as exc:
                errors.append(f"{os.path.basename(p)}: {exc}")
        if len(paths) > room:
            errors.append(f"Yer kalmadığı için {len(paths) - room} resim eklenmedi.")
        if added:
            self.app.notify(f"Vitrine {added} resim eklendi.", "ok")
        if errors:
            msgbox(self.app, "Bazı resimler eklenemedi", "\n".join(errors), "warn")
        self.draw()

    def view(self, index: int) -> None:
        ShowcaseViewer(self.app, self.key, index, self.editable).run()
        self.draw()


class ShowcaseViewer(Dialog):
    """Vitrin resmini büyük gösterir; sahibi açıklama düzenleyebilir ve silebilir."""

    def __init__(self, app: "App", key: str, index: int, editable: bool):
        super().__init__(app, "Vitrin", 940)
        self.app, self.key, self.editable, self.i = app, key, editable, index
        self.v_cap = tk.StringVar()
        self.pic = tk.Label(self.body, bg="#000000", bd=0)
        self.pic.pack()
        self.pos = label(self.body, "", 9, color=MUTED)
        self.pos.pack(pady=(6, 0))
        self.cap_label = label(self.body, "", 11, wraplength=860, justify="center")
        self.cap_label.pack(pady=(2, 6))
        self.edit_row = tk.Frame(self.body, bg=PANEL)
        if editable:
            self.edit_row.pack(fill="x", pady=(0, 6))
            make_entry(self.edit_row, self.v_cap, 60).pack(side="left", fill="x", expand=True, ipady=4)
            Btn(self.edit_row, "AÇIKLAMAYI KAYDET", self._save_cap, kind="ghost", size=9, pady=5).pack(side="left", padx=(8, 0))
            Btn(self.edit_row, "SİL", self._delete, kind="danger", size=9, pady=5).pack(side="left", padx=(8, 0))
        nav = tk.Frame(self.body, bg=PANEL)
        nav.pack()
        Btn(nav, "◀  Önceki", lambda: self._go(-1), kind="ghost", size=9).pack(side="left", padx=(0, 8))
        Btn(nav, "Kapat", self.close, kind="ghost", size=9).pack(side="left", padx=(0, 8))
        Btn(nav, "Sonraki  ▶", lambda: self._go(1), kind="ghost", size=9).pack(side="left")
        self.bind("<Left>", lambda e: self._go(-1))
        self.bind("<Right>", lambda e: self._go(1))
        self._show()

    def _items(self) -> list[dict]:
        return showcase_items(self.app.users.users.get(self.key, {}))

    def _go(self, d: int) -> None:
        n = len(self._items())
        if n:
            self.i = (self.i + d) % n
            self._show()

    def _show(self) -> None:
        items = self._items()
        if not items:
            return self.close()
        self.i = max(0, min(self.i, len(items) - 1))
        it = items[self.i]
        try:
            from PIL import Image, ImageTk
            with Image.open(it["file"]) as im:
                im = im.convert("RGB")
                im.thumbnail((900, 520), Image.Resampling.LANCZOS)
                self._photo = ImageTk.PhotoImage(im)
            self.pic.configure(image=self._photo, text="")
        except Exception:
            self.pic.configure(image="", text="Resim açılamadı", fg=MUTED)
        self.pos.configure(text=f"{self.i + 1} / {len(items)}")
        cap = str(it.get("caption", "")).strip()
        self.cap_label.configure(text=cap)
        self.v_cap.set(cap)

    def _save_cap(self) -> None:
        items = self._items()
        if items:
            showcase_caption(self.app.users, self.key, items[self.i]["file"], self.v_cap.get())
            self._show()
            self.app.notify("Açıklama kaydedildi.", "ok")

    def _delete(self) -> None:
        items = self._items()
        if items and confirm(self.app, "Resmi sil", "Bu resim vitrinden kaldırılsın mı?"):
            showcase_remove(self.app.users, self.key, items[self.i]["file"])
            self._show()

    def run(self) -> None:
        self.present()
        self.wait()


class ScreenshotWindow(Dialog):
    """Bir oyunun ekran görüntüleri: ayrı (modal olmayan) pencerede küçük resim ızgarası. Büyütmek için tıkla."""
    COLS, TW, TH = 4, 220, 124

    def __init__(self, master, app: "App", key: str, item: Item, editable: bool, on_change=None):
        super().__init__(master, f"Ekran Görüntüleri — {item.name}", 980)
        self.app, self.key, self.item, self.editable = app, key, item, editable
        self.on_change = on_change
        self._photos: list = []
        self.resizable(True, True)
        self.minsize(760, 520)
        head = tk.Frame(self.body, bg=PANEL)
        head.pack(fill="x")
        label(head, "📷  EKRAN GÖRÜNTÜLERİ", 11, True, color=ACCENT_H).pack(side="left")
        label(head, f"   {item.name}", 11, True).pack(side="left")
        self.count = label(head, "", 9, color=MUTED)
        self.count.pack(side="left", padx=(12, 0))
        if editable:
            Btn(head, "+  RESİM YÜKLE", self.upload, kind="primary", size=9, pady=5).pack(side="right")
        tk.Frame(self.body, bg=LINE, height=1).pack(fill="x", pady=(10, 10))
        self.sf = ScrollFrame(self.body, bg=PANEL)
        self.sf.pack(fill="both", expand=True)
        self.draw()

    def open(self) -> None:
        self.present()

    def present(self) -> None:  # modal değil: profil açıkken de birden çok pencere açılabilir
        self.update_idletasks()
        p = self._parent
        w, h = 980, 660
        x = p.winfo_rootx() + max(0, (p.winfo_width() - w) // 2)
        y = p.winfo_rooty() + max(0, (p.winfo_height() - h) // 2)
        self.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        dark_titlebar(self)
        self.lift()
        self.focus_force()

    def _items(self) -> list[dict]:
        return screenshot_items(self.app.users.users.get(self.key, {}), self.item.id)

    def _thumb(self, path: str):
        try:
            from PIL import Image, ImageOps, ImageTk
            with Image.open(path) as im:
                im = ImageOps.fit(im.convert("RGB"), (self.TW, self.TH), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(im)
        except Exception:
            return None

    def draw(self) -> None:
        for w in self.sf.inner.winfo_children():
            w.destroy()
        self._photos = []
        items = self._items()
        self.count.configure(text=f"{len(items)} / {SCREENSHOT_MAX} resim")
        if not items:
            hint = "“Resim Yükle” ile bu oyundan ekran görüntülerini ekleyebilirsin." if self.editable else "Bu oyun için henüz ekran görüntüsü yok."
            label(self.sf.inner, "Henüz ekran görüntüsü yok.\n" + hint, 10, color=MUTED, justify="left").pack(anchor="w", padx=6, pady=20)
            return
        grid = tk.Frame(self.sf.inner, bg=PANEL)
        grid.pack(anchor="w", padx=4)
        for i, it in enumerate(items):
            photo = self._thumb(it["file"])
            if photo is None:
                continue
            self._photos.append(photo)
            cell = tk.Frame(grid, bg=PANEL)
            cell.grid(row=i // self.COLS, column=i % self.COLS, padx=(0, 10), pady=(0, 10))
            pic = tk.Label(cell, image=photo, bg="#000000", bd=0, cursor="hand2",
                           highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
            pic.pack()
            pic.bind("<Button-1>", lambda e, n=i: self.view(n))
            pic.bind("<Enter>", lambda e, w=pic: w.configure(highlightbackground=ACCENT_H))
            pic.bind("<Leave>", lambda e, w=pic: w.configure(highlightbackground=LINE))
            label(cell, fmt_date(it.get("ts", 0)), 8, color=MUTED, bg=PANEL).pack(anchor="w", pady=(3, 0))

    def upload(self) -> None:
        s = self.app.sess.current
        if not s or s.role == "guest" or s.key != self.key:
            return msgbox(self, "Üyelik gerekli", "Ekran görüntüsü yüklemek için üye hesabıyla giriş yap.")
        room = SCREENSHOT_MAX - len(self._items())
        if room <= 0:
            return msgbox(self, "Dolu", f"Bir oyuna en fazla {SCREENSHOT_MAX} ekran görüntüsü eklenebilir. Önce birini sil.")
        paths = filedialog.askopenfilenames(parent=self, title=f"{self.item.name} — ekran görüntüleri",
                                            filetypes=[("Resimler", "*.png *.jpg *.jpeg *.webp *.bmp *.gif")])
        added, errors = 0, []
        dest = Path(self.app.data_path) / "screenshots" / (safe_name(self.key) or "user") / (safe_name(self.item.id) or "oyun")
        for p in list(paths)[:room]:
            try:
                screenshot_add(self.app.users, self.key, self.item.id, p, dest)
                added += 1
            except Exception as exc:
                errors.append(f"{os.path.basename(p)}: {exc}")
        if len(paths) > room:
            errors.append(f"Yer kalmadığı için {len(paths) - room} resim eklenmedi.")
        if added:
            self.app.notify(f"{added} ekran görüntüsü yüklendi.", "ok")
        if errors:
            msgbox(self, "Bazı resimler eklenemedi", "\n".join(errors), "warn")
        self.draw()
        self._changed()

    def view(self, index: int) -> None:
        ScreenshotViewer(self, self.app, self.key, self.item, index, self.editable).run()
        self.draw()
        self._changed()

    def _changed(self) -> None:
        if self.on_change:
            try:
                self.on_change()
            except tk.TclError:
                pass


class ScreenshotViewer(Dialog):
    """Seçilen ekran görüntüsünü büyük gösterir; önceki/sonraki ve (sahibi için) sil."""

    def __init__(self, master, app: "App", key: str, item: Item, index: int, editable: bool):
        super().__init__(master, f"{item.name} — Ekran Görüntüsü", 940)
        self.app, self.key, self.item, self.i, self.editable = app, key, item, index, editable
        self.pic = tk.Label(self.body, bg="#000000", bd=0)
        self.pic.pack()
        self.pos = label(self.body, "", 9, color=MUTED)
        self.pos.pack(pady=(6, 6))
        nav = tk.Frame(self.body, bg=PANEL)
        nav.pack()
        Btn(nav, "◀  Önceki", lambda: self._go(-1), kind="ghost", size=9).pack(side="left", padx=(0, 8))
        Btn(nav, "Kapat", self.close, kind="ghost", size=9).pack(side="left", padx=(0, 8))
        Btn(nav, "Sonraki  ▶", lambda: self._go(1), kind="ghost", size=9).pack(side="left")
        if editable:
            Btn(nav, "SİL", self._delete, kind="danger", size=9).pack(side="left", padx=(8, 0))
        self.bind("<Left>", lambda e: self._go(-1))
        self.bind("<Right>", lambda e: self._go(1))
        self._show()

    def _items(self) -> list[dict]:
        return screenshot_items(self.app.users.users.get(self.key, {}), self.item.id)

    def _go(self, d: int) -> None:
        n = len(self._items())
        if n:
            self.i = (self.i + d) % n
            self._show()

    def _show(self) -> None:
        items = self._items()
        if not items:
            return self.close()
        self.i = max(0, min(self.i, len(items) - 1))
        try:
            from PIL import Image, ImageTk
            with Image.open(items[self.i]["file"]) as im:
                im = im.convert("RGB")
                im.thumbnail((900, 520), Image.Resampling.LANCZOS)
                self._photo = ImageTk.PhotoImage(im)
            self.pic.configure(image=self._photo, text="")
        except Exception:
            self.pic.configure(image="", text="Resim açılamadı", fg=MUTED)
        self.pos.configure(text=f"{self.i + 1} / {len(items)}")

    def _delete(self) -> None:
        items = self._items()
        if items and confirm(self, "Resmi sil", "Bu ekran görüntüsü silinsin mi?", "SİL", danger=True):
            screenshot_remove(self.app.users, self.key, self.item.id, items[self.i]["file"])
            self._show()

    def run(self) -> None:
        self.present()
        self.wait()


class ReviewDialog(Dialog):
    """Steam tarzı inceleme yazma penceresi: Öneriyorum / Önermiyorum + isteğe bağlı yazı."""

    def __init__(self, app: "App", it: Item, key: str, name: str, seconds: int):
        super().__init__(app, "İnceleme Yaz", 560)
        self.app, self.it, self.key, self.name, self.seconds = app, it, key, name, seconds
        self.old = app.reviews.get(it.id, key)
        title_label(self, f"{it.name} için inceleme", f"{name} olarak yazıyorsun  ·  İncelemen tüm kullanıcılara açık görünür.")
        self.rec = tk.BooleanVar(value=bool(self.old["rec"]) if self.old else True)
        label(self.body, "Bu oyunu başkalarına önerir misin?", 11, True).pack(anchor="w")
        pick = tk.Frame(self.body, bg=PANEL)
        pick.pack(anchor="w", pady=(8, 12))
        self.b_yes = Btn(pick, "👍   Öneriyorum", lambda: self._set(True), kind="ghost", size=11, padx=22, pady=10)
        self.b_no = Btn(pick, "👎   Önermiyorum", lambda: self._set(False), kind="ghost", size=11, padx=22, pady=10)
        self.b_yes.pack(side="left", padx=(0, 8))
        self.b_no.pack(side="left")
        label(self.body, f"İncelemen (isteğe bağlı, en fazla {REVIEW_MAX_CHARS} karakter)", 10, color=MUTED).pack(anchor="w")
        self.txt = tk.Text(self.body, width=58, height=8, wrap="word", bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                           relief="flat", font=(FONT, 10), highlightthickness=1, highlightbackground=LINE,
                           highlightcolor=ACCENT, padx=8, pady=6)
        self.txt.pack(fill="x", pady=(6, 0))
        if self.old:
            self.txt.insert("1.0", str(self.old.get("text", "")))
        self.count = label(self.body, "", 9, color=MUTED)
        self.count.pack(anchor="e")
        self.txt.bind("<KeyRelease>", lambda e: self._count())
        self.err = label(self.body, "", 10, color=DANGER)
        self.err.pack(anchor="w")
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(8, 0))
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(row, "YAYINLA" if not self.old else "GÜNCELLE", self._go, kind="success").pack(side="left")
        self._set(self.rec.get())
        self._count()

    def _set(self, good: bool) -> None:
        self.rec.set(good)
        self.b_yes.set_kind("primary" if good else "ghost")
        self.b_no.set_kind("danger" if not good else "ghost")

    def _count(self) -> None:
        n = len(self.txt.get("1.0", "end").strip())
        self.count.configure(text=f"{n} / {REVIEW_MAX_CHARS}", fg=DANGER if n > REVIEW_MAX_CHARS else MUTED)

    def _go(self) -> None:
        text = self.txt.get("1.0", "end").strip()
        if len(text) > REVIEW_MAX_CHARS:
            return self.err.configure(text=f"İnceleme en fazla {REVIEW_MAX_CHARS} karakter olabilir.")
        self.app.reviews.set(self.it.id, self.key, self.name, self.rec.get(), text, self.seconds)
        self.app.notify("İncelemen yayınlandı.", "ok")
        self.close(True)

    def run(self) -> bool:
        self.present()
        return bool(self.wait())


class BalanceDialog(Dialog):
    def __init__(self, app: "App", key: str):
        super().__init__(app, "Bakiye Yükle", 420)
        self.app, self.key = app, key
        u = app.users.users[key]
        title_label(self, "Bakiye Yükle", f"{u['name']}  •  Mevcut bakiye: {fmt_money(float(u.get('balance', 0)), app.cur)}")
        self.v = tk.StringVar()
        label(self.body, f"Eklenecek tutar ({app.cur})  —  düşmek için eksi yazın", 10, color=MUTED).pack(anchor="w")
        e = make_entry(self.body, self.v, 20)
        e.pack(anchor="w", ipady=5, pady=(6, 0))
        self.err = label(self.body, "", 10, color=DANGER)
        self.err.pack(anchor="w", pady=(8, 0))
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(10, 0))
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(row, "UYGULA", self._go, kind="success").pack(side="left")
        self.bind("<Return>", lambda ev: self._go())
        self.after(100, e.focus_set)

    def _go(self) -> None:
        try:
            amount = float(self.v.get().replace(",", "."))
        except ValueError:
            return self.err.configure(text="Geçerli bir tutar girin.")
        self.app.users.add_balance(self.key, amount)
        self.close(True)

    def run(self) -> bool:
        self.present()
        return bool(self.wait())


class EmailDialog(Dialog):
    def __init__(self, app: "App", key: str):
        super().__init__(app, "Kayıtlı E-posta", 440)
        self.app, self.key = app, key
        user = app.users.users[key]
        title_label(self, "Kurtarma E-postasını Düzenle", user.get("name", key))
        self.value = tk.StringVar(value=str(user.get("email", "")))
        label(self.body, "Bu hesaba ait e-posta adresi", 10, color=MUTED).pack(anchor="w")
        make_entry(self.body, self.value, 34).pack(fill="x", ipady=6, pady=(6, 0))
        self.err = label(self.body, "", 10, color=DANGER)
        self.err.pack(anchor="w", pady=(8, 0))
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(10, 0))
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(row, "KAYDET", self._go, kind="success").pack(side="left")

    def _go(self) -> None:
        try:
            self.app.users.set_email(self.key, self.value.get())
        except ValueError as e:
            return self.err.configure(text=str(e))
        self.close(True)

    def run(self) -> bool:
        self.present()
        return bool(self.wait())


class PasswordDialog(Dialog):
    def __init__(self, app: "App", key: str):
        super().__init__(app, "Şifre Değiştir", 420)
        self.app, self.key = app, key
        title_label(self, "Şifre Değiştir", app.users.users[key]["name"])
        self.v1, self.v2 = tk.StringVar(), tk.StringVar()
        g = tk.Frame(self.body, bg=PANEL)
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        _form_row(g, 0, "Yeni şifre", make_entry(g, self.v1, 26, show="•"))
        _form_row(g, 1, "Tekrar", make_entry(g, self.v2, 26, show="•"))
        self.err = label(self.body, "", 10, color=DANGER)
        self.err.pack(anchor="w", pady=(8, 0))
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(10, 0))
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(row, "DEĞİŞTİR", self._go).pack(side="left")

    def _go(self) -> None:
        if self.v1.get() != self.v2.get():
            return self.err.configure(text="Şifreler aynı değil.")
        try:
            self.app.users.set_password(self.key, self.v1.get())
        except ValueError as e:
            return self.err.configure(text=str(e))
        self.close(True)

    def run(self) -> bool:
        self.present()
        return bool(self.wait())


# =========================================================================== canlı sohbet
class ChatView(View):
    def __init__(self, app: "App", master):
        super().__init__(app, master)
        self.rendered = 0
        self._imgs: list = []
        self._online_key: tuple = ()
        self._hint = True

        left = tk.Frame(self, bg=PANEL, width=250)
        left.pack(side="left", fill="y")
        label(left, "ÇEVRİMİÇİ", 11, True, color=MUTED, bg=PANEL).pack(anchor="w", padx=16, pady=(16, 6))
        self.online_box = tk.Frame(left, bg=PANEL)
        self.online_box.pack(fill="both", expand=True, padx=8)
        foot = tk.Frame(left, bg=PANEL)
        foot.pack(fill="x", padx=14, pady=14)

        right = tk.Frame(self, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        top = tk.Frame(right, bg=BG)
        top.pack(fill="x", padx=24, pady=(18, 6))
        label(top, "CANLI SOHBET", 18, True).pack(side="left")
        self.status = label(top, "", 10, color=MUTED)
        self.status.pack(side="right")

        wrap = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=24, pady=(4, 10))
        sb = ttk.Scrollbar(wrap, orient="vertical")
        sb.pack(side="right", fill="y")
        self.txt = tk.Text(wrap, bg=PANEL, fg=TEXT, bd=0, highlightthickness=0, wrap="word", padx=14, pady=10,
                           font=(FONT, 10), cursor="arrow", yscrollcommand=sb.set, spacing1=2, spacing3=2)
        self.txt.pack(side="left", fill="both", expand=True)
        sb.configure(command=self.txt.yview)
        self.txt.tag_configure("name", font=(FONT, 10, "bold"), foreground=ACCENT_H)
        self.txt.tag_configure("me", foreground="#7fb0ff")
        self.txt.tag_configure("admin", foreground=WARN)
        self.txt.tag_configure("time", font=(FONT, 8), foreground=MUTED)
        self.txt.tag_configure("body", lmargin1=42, lmargin2=42, spacing3=8)
        self.txt.tag_configure("hint", foreground=MUTED, justify="center", spacing1=40)
        self.txt.configure(state="disabled")

        bar = tk.Frame(right, bg=BG)
        bar.pack(fill="x", padx=24, pady=(0, 18))
        self.v_msg = tk.StringVar()
        self.entry = make_entry(bar, self.v_msg, 60)
        self.entry.pack(side="left", fill="x", expand=True, ipady=9)
        Btn(bar, "GÖNDER", self._send, pady=9).pack(side="left", padx=(8, 0))
        self.entry.bind("<Return>", lambda e: self._send())
        app.chat.on_update = self._update

    def on_show(self, **kw) -> None:
        self.app.chat.mark_read()
        self._render_all()
        self.entry.focus_set()

    def refresh(self) -> None:
        pass

    def _alive(self) -> bool:
        try:
            return bool(self.winfo_exists())
        except tk.TclError:
            return False

    # ---- çizim
    def _render_all(self) -> None:
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self._imgs.clear()
        self.rendered = 0
        self._hint = True
        self.txt.configure(state="disabled")
        self._append(self.app.chat.messages)
        self._status()
        self._online()

    def _append(self, msgs: list[dict]) -> None:
        msgs = [m for m in msgs if int(m.get("id", 0)) > self.rendered]
        t = self.txt
        stick = t.yview()[1] > 0.97
        t.configure(state="normal")
        if not msgs:
            if self._hint:
                t.delete("1.0", "end")
                t.insert("end", "Henüz mesaj yok.\nİlk mesajı sen yaz!", "hint")
            t.configure(state="disabled")
            return
        if self._hint:
            t.delete("1.0", "end")
            self._hint = False
        me = self.app.chat.user
        for m in msgs:
            user = str(m.get("user", "?"))
            img = self.app.avatar_photo(user, 30)
            self._imgs.append(img)
            t.image_create("end", image=img, padx=6, align="center")
            admin = m.get("role") == "admin"
            t.insert("end", user, ("name", "admin") if admin else (("name", "me") if user == me else ("name",)))
            if admin:
                t.insert("end", "  YÖNETİCİ", ("time", "admin"))
            stamp = datetime.fromtimestamp(float(m.get("ts", time.time()))).strftime("%H:%M")
            t.insert("end", f"   {stamp}\n", "time")
            t.insert("end", str(m.get("text", "")) + "\n", "body")
            self.rendered = max(self.rendered, int(m.get("id", 0)))
        t.configure(state="disabled")
        if stick:
            t.see("end")

    def _status(self) -> None:
        st = self.app.chat.status
        k = self.app.chat.backend.kind
        if st == "error":
            self.status.configure(text="● Bağlantı yok — yeniden deneniyor…", fg=DANGER)
        elif k == "local":
            self.status.configure(text="● Yerel sohbet (bu bilgisayar)", fg=WARN)
        else:
            self.status.configure(text="● Canlı — sunucuya bağlı", fg=OK)

    def _online(self) -> None:
        names = list(self.app.chat.online)
        me = self.app.chat.user
        if me and me not in names:
            names.insert(0, me)
        key = tuple(names) + (self.app.users.avatar_file(me.lower()) and str(self.app.users.avatar_file(me.lower())),)
        if key == self._online_key:
            return
        self._online_key = key
        for w in self.online_box.winfo_children():
            w.destroy()
        for n in names:
            row = tk.Frame(self.online_box, bg=PANEL)
            row.pack(fill="x", pady=3, padx=6)
            tk.Label(row, image=self.app.avatar_photo(n, 32), bg=PANEL, bd=0).pack(side="left")
            tk.Label(row, text=n + ("  (sen)" if n == me else ""), fg=TEXT, bg=PANEL, font=(FONT, 10, "bold")).pack(
                side="left", padx=10)
            tk.Frame(row, bg=OK, width=8, height=8).pack(side="right")
        if not names:
            label(self.online_box, "Kimse yok", 10, color=MUTED, bg=PANEL).pack(pady=10)

    def _update(self, new: list[dict]) -> None:
        if not self._alive():
            return
        if self.winfo_ismapped():
            self.app.chat.mark_read()
        self._append(new)
        self._status()
        self._online()

    def _send(self) -> None:
        text = self.v_msg.get().strip()
        if not text:
            return
        self.v_msg.set("")
        self.app.chat.send(text)


# =========================================================================== profil resmi
def pick_image(parent) -> str:
    return filedialog.askopenfilename(
        parent=parent, title="Profil resmi seç",
        filetypes=[("Resimler", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("Tüm dosyalar", "*.*")])


class ProfileDialog(Dialog):
    """Profilim ve profil içindeki arkadaş/mesaj/yorum merkezi."""
    def __init__(self, app: "App", initial_tab: int = 0):
        super().__init__(app, "Profil", 1080)
        self.app = app
        self.resizable(True, True)
        self.minsize(900, 650)
        self.selected_friend = None
        self.search_var = tk.StringVar()
        self.comment_var = tk.StringVar()
        self.dm_var = tk.StringVar()
        self._build_profile()
        self._show_avatar()
        self._load_own_comments()
        self._load_recent_games()
        self._load_now_playing(force=True)
        self._show_section("profile")

    def present(self) -> None:
        self.update_idletasks()
        parent = self._parent
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1120, max(900, sw - 100)), min(780, max(650, sh - 100))
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - w) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - h) // 2)
        self.geometry(f"{w}x{h}+{max(0,x)}+{max(0,y)}")
        self.deiconify()
        dark_titlebar(self)
        self.lift()
        self.focus_force()
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass

    def _build_profile(self):
        from .profile_sections import build_layout
        build_layout(self)  # sol menü + bölümler (Vitrin artık İçerikler bölümünde)
        s = self.app.sess.current
        hero = tk.Canvas(self.profile_tab, bg="#090b12", height=160, bd=0,
                         highlightthickness=0)
        hero.pack(fill="x", pady=(0, 10))
        self._profile_banner_canvas = hero
        self._profile_banner_image_id = hero.create_image(0, 0, anchor="nw")
        self.pic = hero
        self._profile_avatar_item = hero.create_image(70, 68, anchor="center")
        # Avatar çerçevesi artık kare ve durum rengine bağlı değil; seçilebilir tasarımlı halka.
        hero.create_oval(11, 9, 129, 127, outline="#263b55", width=7,
                         tags=("avatar_frame_outer",))
        hero.create_oval(15, 13, 125, 123, outline="#36a7ff", width=2,
                         tags=("avatar_frame",))
        # Handle clicks on the whole avatar hit area (not just the canvas image item).
        hero.bind("<Button-1>", self._profile_avatar_click)
        public_name = (self.app.users.users.get(s.key, {}).get("name") if s else "") or (s.name if s else "")
        self.profile_name_item = hero.create_text(150, 15, anchor="nw", text=public_name,
                    fill="#ff4545" if (s and s.role == "admin" and s.key == "admin") else "#FFFFFF",
                    font=(FONT, 21, "bold"))
        Btn(hero, "NICK DEĞİŞTİR", self._change_nickname, kind="ghost", size=8,
            padx=8, pady=4).place(x=150, y=52)
        self.presence_text = tk.StringVar(value=(self.app.users.users.get(s.key, {}).get(
                    "presence", getattr(self.app, "presence", "Çevrimiçi")) if s else "Çevrimiçi"))
        self._presence_colors = dict(PRESENCE_COLORS)
        # Durum yazısı avatarın hemen altında ("• Dışarıda"); çerçeve de aynı renge boyanır.
        self.profile_presence_item = hero.create_text(70, 142, anchor="center", text="",
                    fill=self._presence_colors.get(self.presence_text.get(), "#35D07F"),
                    font=(FONT, 9, "bold"), tags=("profile_presence",))
        hero.tag_bind("profile_presence", "<Enter>", lambda e: hero.configure(cursor="hand2"))
        hero.tag_bind("profile_presence", "<Leave>", lambda e: hero.configure(cursor=""))
        hero.tag_bind(self.profile_presence_item, "<Button-1>", self._open_presence_menu)
        self._refresh_profile_presence()
        self._apply_profile_frame()
        # Kurucu etiketi yalnızca ilk kurucu hesabına verilir; yeni kayıtlar alamaz.
        is_founder = bool(s and s.role == "admin" and s.key == "admin")
        member_caption = ("KURUCU  ·  OYUN PROFİLİ" if is_founder else
                          ("YÖNETİCİ  ·  OYUN PROFİLİ" if s and s.role == "admin" else
                           "SIZOUSE ÜYESİ  ·  OYUN PROFİLİ"))
        hero.create_text(150, 82, anchor="nw", text=member_caption,
                         fill="#ff4545" if is_founder else "#FFFFFF", font=(FONT, 9, "bold"))
        self.profile_founder_badge = (hero.create_text(0, 24, anchor="nw", text="KURUCU",
                                      fill="#ff4545", font=(FONT, 10, "bold"))
                                      if is_founder else None)
        if is_founder:
            self._position_founder_badge()
        self.profile_status_item = hero.create_text(150, 108, anchor="nw",
                         text="", fill="#FFFFFF", font=(FONT, 9))
        self.profile_level_title = hero.create_text(0, 18, anchor="ne", text="SEVİYE",
                         fill="#c4b5fd", font=(FONT, 9))
        self.profile_level_label = hero.create_text(0, 0, text="01",
                         fill="#c4b5fd", font=(FONT, 25, "bold"), anchor="ne")
        hero.bind("<Configure>", lambda e: self._position_profile_level(e.width))
        self.profile_status_var = tk.StringVar(value=(self.app.users.users.get(s.key, {}).get("profile_status", "") if s else ""))
        self.profile_status_button = Btn(hero, "✏️", self._edit_profile_status,
                                         kind="ghost", size=8, padx=5, pady=2)
        self.profile_status_button.place(x=420, y=99)
        self._refresh_profile_status()
        hero.bind("<Configure>", lambda e: self._render_profile_banner())
        role_caption = ("Kurucu" if is_founder else
                        ("Yönetici" if s and s.role == "admin" else
                         ("Üye" if s and s.role == "user" else "Misafir" if s else "")))
        label(self.profile_tab, role_caption, 9,
              color="#ff4545" if is_founder else MUTED).pack(anchor="e", pady=(0, 4))
        self.msg = label(self.profile_tab, "", 9, color=OK, wraplength=600)
        self.msg.pack(pady=(0, 8))
        settings = tk.Frame(self.profile_tab, bg=PANEL)
        settings.pack(fill="x", pady=(8, 4))
        Btn(settings, "PROFİL ARKA PLANINI DEĞİŞTİR", self._pick_profile_background,
            kind="ghost", size=9).pack(side="left")
        Btn(settings, "✦ PROFİL ÇERÇEVESİ", self._open_profile_frame_menu,
            kind="ghost", size=9).pack(side="left", padx=(8, 0))
        # Şu an açık olan oyun(lar): "OYNADIĞI OYUNLAR" + yeşil "● Şu an oynuyor"
        self.now_playing_box = tk.Frame(self.profile_tab, bg=PANEL, padx=4)
        self.now_playing_box.pack(fill="x")
        self._np_sig = None
        mid = tk.Frame(self.profile_tab, bg=PANEL)
        mid.pack(fill="x")
        self._build_profile_friends(mid)  # küçük kart: sağda
        recent_wrap = tk.Frame(mid, bg=PANEL, padx=4, pady=8)
        recent_wrap.pack(side="left", fill="both", expand=True)
        label(recent_wrap, "SON OYNANAN OYUNLAR", 10, True, color=ACCENT_H).pack(anchor="w")
        self.recent_games_box = tk.Frame(recent_wrap, bg=PANEL)
        self.recent_games_box.pack(fill="x", pady=(6, 0))
        comments = tk.Frame(self.profile_tab, bg=PANEL, padx=4, pady=8)
        comments.pack(fill="x", pady=(10, 0))
        self.own_comments = BannerComments(comments, self.app, self._comment_own, height=260)
        self.own_comments.pack(fill="x", pady=(8, 0))

    def _show_section(self, key: str) -> None:
        from .profile_sections import show_section
        show_section(self, key)

    def _build_profile_friends(self, parent):
        """Profil sayfasında küçük, sabit boyutlu arkadaş kartı (sağ üstte, yaklaşık 3 satır görünür)."""
        wrap = tk.Frame(parent, bg=BG, padx=8, pady=6, width=290)
        wrap.pack(side="right", anchor="n", padx=(12, 4), pady=(8, 0))
        wrap.pack_propagate(False)
        wrap.configure(height=166)
        self.profile_friends_heading = tk.Frame(wrap, bg=BG)
        self.profile_friends_heading.pack(fill="x", pady=(0, 4))
        self.profile_friends_count = label(self.profile_friends_heading, "ARKADAŞLAR  0", 9,
                                           True, color=TEXT, bg=BG)
        self.profile_friends_count.pack(side="left")
        self.profile_friends_hint = label(self.profile_friends_heading, "", 8,
                                          color=MUTED, bg=BG)
        self.profile_friends_hint.pack(side="right")

        shell = tk.Frame(wrap, bg=PANEL)
        shell.pack(fill="both", expand=True)
        canvas = tk.Canvas(shell, bg=PANEL, bd=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
        self.profile_friends_rows = tk.Frame(canvas, bg=PANEL)
        self.profile_friends_rows.bind(
            "<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.profile_friends_rows, anchor="nw", width=canvas.winfo_width())
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(
            canvas.find_withtag("all")[0], width=e.width))
        self._profile_friends_canvas = canvas
        self._refresh_profile_friends()

    def _refresh_profile_friends(self):
        rows = getattr(self, "profile_friends_rows", None)
        if rows is None:
            return
        for child in rows.winfo_children():
            child.destroy()
        session = self.app.sess.current
        friends = self.app.social.friends(session.key) if session else []
        if hasattr(self, "profile_friends_count"):
            self.profile_friends_count.configure(text=f"ARKADAŞLAR  {len(friends)}")
        if not friends:
            label(rows, "Henüz arkadaşın yok.", 9, color=MUTED, bg=PANEL).pack(
                anchor="w", padx=12, pady=12)
            return
        for key in friends:
            user = self.app.users.users.get(key, {})
            if not user:
                continue
            state = presence_of(user)
            color = PRESENCE_COLORS.get(state, MUTED)
            seen = presence_label(state) if state != "Çevrimdışı" else "Çevrimdışı · " + last_online_text(user).replace("Son Çevrimiçi ", "")
            level = user.get("level", user.get("seviye", 1))
            try:
                level_text = str(max(1, int(level)))
            except (TypeError, ValueError):
                level_text = "1"
            row = tk.Frame(rows, bg=PANEL, cursor="hand2", padx=4, pady=1)
            row.pack(fill="x", pady=0)
            avatar_photo = self.app.avatar_photo(user.get("name", key), 24)
            avatar = tk.Label(row, image=avatar_photo, bg=PANEL, bd=0)
            avatar.image = avatar_photo
            avatar.pack(side="left", padx=(2, 9))
            info = tk.Frame(row, bg=PANEL)
            info.pack(side="left", fill="x", expand=True)
            name = label(info, user.get("name", key), 9, True, color=TEXT, bg=PANEL)
            name.pack(anchor="w")
            detail = label(info, seen, 8, color=color, bg=PANEL)
            detail.pack(anchor="w")
            badge = tk.Label(row, text=level_text, fg="#E7C5FF", bg="#171326",
                             font=(FONT, 8, "bold"), padx=5, pady=1,
                             highlightthickness=1, highlightbackground="#A855F7")
            badge.pack(side="right", padx=(8, 4))
            for widget in (row, avatar, info, name, detail, badge):
                widget.bind("<Enter>", lambda e, k=key, w=name: self._show_friend_hover(k, w))
                widget.bind("<Leave>", self._hide_friend_hover)
                widget.bind("<Button-1>", lambda e, k=key: self._open_public_friend_profile(k))

    def _build_friends(self):
        left = tk.Frame(self.friends_tab, bg=PANEL, width=235)
        left.pack(side="left", fill="y", padx=(0, 12)); left.pack_propagate(False)
        label(left, "ARKADAŞ ARA", 10, True, color=ACCENT_H).pack(anchor="w")
        make_entry(left, self.search_var, 26).pack(fill="x", pady=(5, 5), ipady=5)
        Btn(left, "ARKADAŞ ARA", self._search_friends).pack(fill="x")
        self.search_results = tk.Frame(left, bg=PANEL); self.search_results.pack(fill="x", pady=(4, 10))
        label(left, "ARKADAŞ LİSTEM", 10, True, color=ACCENT_H).pack(anchor="w", pady=(4, 6))
        self.friend_list = tk.Frame(left, bg=PANEL); self.friend_list.pack(fill="both", expand=True)
        right = tk.Frame(self.friends_tab, bg=PANEL); right.pack(side="left", fill="both", expand=True)
        self.friend_title = label(right, "Bir arkadaş seç veya kullanıcı ara.", 13, True, color=MUTED, bg=PANEL)
        self.friend_title.pack(anchor="w")
        self.friend_presence = label(right, "", 9, color=OK, bg=PANEL); self.friend_presence.pack(anchor="w", pady=(2, 4))
        self.friend_games = label(right, "", 9, color=MUTED, bg=PANEL, wraplength=450)
        self.friend_games.pack(anchor="w", pady=(0, 6))
        actions = tk.Frame(right, bg=PANEL); actions.pack(fill="x", pady=(0, 5))
        Btn(actions, "PROFİLE GİT", self._go_friend_profile, size=9).pack(side="left")
        self.friend_comments = BannerComments(right, self.app, self._comment_friend, height=170)
        self.friend_comments.pack(fill="x", pady=(6, 4))
        label(right, "ARKADAŞLA ÖZEL SOHBET", 9, True, color=ACCENT_H, bg=PANEL).pack(anchor="w", pady=(10, 3))
        self.dm_history = tk.Text(right, height=6, bg=PANEL2, fg=TEXT, bd=0,
                                  wrap="word", font=(FONT, 9), state="disabled")
        self.dm_history.pack(fill="both", expand=True)
        dr = tk.Frame(right, bg=PANEL); dr.pack(fill="x", pady=(4, 0))
        make_entry(dr, self.dm_var, 48).pack(side="left", fill="x", expand=True, ipady=5)
        Btn(dr, "GÖNDER", self._send_friend_message, size=9).pack(side="left", padx=(6, 0))
        self._refresh_friend_list()

    def _change_nickname(self):
        s = self.app.sess.current
        if not s or s.role == "guest":
            return msgbox(self.app, "Üyelik gerekli", "Nick değiştirmek için üye hesabıyla giriş yap.")
        current = self.app.users.users.get(s.key, {}).get("name", s.name)
        dialog = tk.Toplevel(self)
        dialog.title("Nick değiştir")
        dialog.configure(bg=PANEL)
        dialog.resizable(False, False)
        dialog.transient(self.winfo_toplevel())
        box = tk.Frame(dialog, bg=PANEL, padx=18, pady=16)
        box.pack(fill="both", expand=True)
        label(box, "YENİ KULLANICI ADI", 10, True, color=TEXT, bg=PANEL).pack(anchor="w")
        value = tk.StringVar(value=current)
        entry = make_entry(box, value, 28)
        entry.pack(fill="x", pady=(8, 12), ipady=5)
        entry.focus_set()
        answer = {"value": None}
        actions = tk.Frame(box, bg=PANEL); actions.pack(fill="x")
        def accept():
            answer["value"] = value.get()
            dialog.destroy()
        def cancel():
            dialog.destroy()
        Btn(actions, "KAYDET", accept, size=9).pack(side="right", padx=(6, 0))
        Btn(actions, "İPTAL", cancel, kind="ghost", size=9).pack(side="right")
        entry.bind("<Return>", lambda e: accept())
        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.update_idletasks()
        dialog.geometry(f"+{self.winfo_rootx()+80}+{self.winfo_rooty()+100}")
        dialog.grab_set()
        self.wait_window(dialog)
        new_name = answer["value"]
        if new_name is None:
            return
        new_name = new_name.strip()
        if not 3 <= len(new_name) <= 20 or any(ch in new_name for ch in "\r\n\t"):
            return msgbox(self.app, "Geçersiz nick", "Nick 3-20 karakter olmalı.")
        for key, user in self.app.users.users.items():
            if key != s.key and str(user.get("name", "")).casefold() == new_name.casefold():
                return msgbox(self.app, "Nick kullanılıyor", "Bu kullanıcı adı zaten alınmış.")
        self.app.users.users[s.key]["name"] = new_name
        s.name = new_name
        self.app.users.save()
        self._profile_banner_canvas.itemconfigure(self.profile_name_item, text=new_name)
        self._position_founder_badge()
        self._refresh_profile_presence()
        self.app._update_session_labels()
        self.app.notify("Kullanıcı adın güncellendi.", "ok")

    def _position_founder_badge(self):
        badge = getattr(self, "profile_founder_badge", None)
        canvas = getattr(self, "_profile_banner_canvas", None)
        name_item = getattr(self, "profile_name_item", None)
        if badge and canvas and name_item:
            bounds = canvas.bbox(name_item)
            if bounds:
                canvas.coords(badge, bounds[2] + 14, 17)

    def _refresh_profile_presence(self):
        state = self.presence_text.get() or "Çevrimiçi"
        color = self._presence_colors.get(state, "#35D07F")
        canvas = self._profile_banner_canvas
        canvas.itemconfigure(self.profile_presence_item, text="• " + presence_label(state) + " ▾", fill=color)
        canvas.coords(self.profile_presence_item, 70, 142)
        # Durum rengi yalnızca durum etiketinde gösterilir; profil çerçevesi seçilen temada kalır.
        self._apply_profile_frame()

    def _is_founder(self):
        s = self.app.sess.current
        key = str(getattr(s, "key", "") or "").strip().casefold()
        return bool(s and s.role == "admin" and key in {"admin", "sizouse"})

    def _has_premium_access(self):
        s = self.app.sess.current
        if not s:
            return False
        if self._is_founder():
            return True
        data = self.app.users.users.get(s.key, {})
        if data.get("premium_active") is True:
            return True
        try:
            import time
            return float(data.get("premium_until", 0) or 0) > time.time()
        except (TypeError, ValueError):
            return False

    def _apply_profile_frame(self):
        canvas = getattr(self, "_profile_banner_canvas", None)
        if not canvas:
            return
        s = self.app.sess.current
        data = self.app.users.users.get(s.key, {}) if s else {}
        style = data.get("profile_frame_style", "classic")
        styles = {
            "classic": ("#36a7ff", "#263b55", 2, 5),
            "neon": ("#31e6ff", "#1265b8", 3, 7),
            "royal": ("#b69cff", "#6045a8", 3, 7),
            "carbon": ("#aeb8c7", "#566274", 2, 6),
            "aurora": ("#51e0ad", "#397bd8", 3, 7),
            "gold": ("#f0c66e", "#9b7132", 4, 8),
        }
        inner, outer, iw, ow = styles.get(style, styles["classic"])
        canvas.itemconfigure("avatar_frame", outline=inner, width=iw)
        canvas.itemconfigure("avatar_frame_outer", outline=outer, width=ow)

    def _open_profile_frame_menu(self, event=None):
        s = self.app.sess.current
        if not s or s.role == "guest":
            return msgbox(self.app, "Üyelik gerekli",
                          "Profil çerçevesi kullanmak için üye hesabıyla giriş yap.", "info")
        premium = self._has_premium_access()
        menu = tk.Menu(self, **menu_style())
        options = [
            ("Klasik Mavi", "classic"),
            ("Neon Mavi", "neon"),
            ("Royal Mor", "royal"),
            ("Carbon Gümüş", "carbon"),
            ("Aurora", "aurora"),
            ("Founder Altın", "gold"),
        ]
        current = self.app.users.users.get(s.key, {}).get("profile_frame_style", "classic")
        for title, key in options:
            locked = key != "classic" and not premium
            caption = title + ("  🔒 Premium" if locked else ("  ✓" if key == current else ""))
            menu.add_command(label=caption, state=("disabled" if locked else "normal"),
                             command=lambda value=key: self._set_profile_frame(value))
        try:
            menu.tk_popup(event.x_root if event else self.winfo_pointerx(),
                          event.y_root if event else self.winfo_pointery())
        finally:
            menu.grab_release()

    def _set_profile_frame(self, style):
        s = self.app.sess.current
        if not s:
            return
        if style != "classic" and not self._has_premium_access():
            return msgbox(self.app, "Premium gerekli",
                          "Özel profil çerçeveleri Premium üyeliğe özeldir.", "info")
        self.app.users.users[s.key]["profile_frame_style"] = style
        self.app.users.save()
        self._apply_profile_frame()
        self.app.notify("Profil çerçeven güncellendi.", "ok")

    def _open_presence_menu(self, event=None):
        menu = tk.Menu(self, **menu_style())
        choices = tuple((k, PRESENCE_COLORS[k]) for k in
                        ("Çevrimiçi", "Müsait Değil", "Dışarda", "Gizli", "Çevrimdışı"))
        for state, color in choices:
            menu.add_command(label="●  " + presence_label(state), foreground=color,
                             command=lambda value=state: self._choose_profile_presence(value))
        try:
            menu.tk_popup(event.x_root if event else self.winfo_pointerx(),
                          event.y_root if event else self.winfo_pointery())
        finally:
            menu.grab_release()

    def _choose_profile_presence(self, state):
        self.presence_text.set(state)
        self._refresh_profile_presence()
        self._save_presence()

    def _position_profile_level(self, width):
        canvas = getattr(self, "_profile_banner_canvas", None)
        if canvas:
            canvas.coords(self.profile_level_title, max(10, width - 18), 18)
            canvas.coords(self.profile_level_label, max(10, width - 18), 48)

    def _refresh_profile_status(self):
        s = self.app.sess.current
        data = self.app.users.users.get(s.key, {}) if s else {}
        message = (data.get("profile_status") or "").strip()
        canvas = getattr(self, "_profile_banner_canvas", None)
        if canvas:
            canvas.itemconfigure(self.profile_status_item,
                                 text=message if message else "Durum mesajı ekle...")
            canvas.itemconfigure(self.profile_status_item,
                                 fill="#FFFFFF" if message else "#E0E7F2")
            button = getattr(self, "profile_status_button", None)
            if button:
                bounds = canvas.bbox(self.profile_status_item)
                x = (bounds[2] + 8) if bounds else 420
                button.place(x=min(x, max(360, canvas.winfo_width() - 42)), y=99)

    def _edit_profile_status(self):
        s = self.app.sess.current
        if not s or s.role == "guest":
            return msgbox(self.app, "Üyelik gerekli", "Profil durum mesajı için üye hesabıyla giriş yap.")
        dialog = tk.Toplevel(self)
        dialog.title("Profil durum mesajı")
        dialog.configure(bg=PANEL)
        dialog.resizable(False, False)
        dialog.transient(self.winfo_toplevel())
        box = tk.Frame(dialog, bg=PANEL, padx=18, pady=16)
        box.pack(fill="both", expand=True)
        label(box, "PROFİL DURUM MESAJI", 10, True, color=TEXT, bg=PANEL).pack(anchor="w")
        value = tk.StringVar(value=self.app.users.users.get(s.key, {}).get("profile_status", ""))
        entry = make_entry(box, value, 54)
        entry.pack(fill="x", pady=(8, 5), ipady=6)
        label(box, "Diğer kullanıcılar profilinde bu yazıyı görebilir. En fazla 120 karakter.",
              8, color=MUTED, bg=PANEL).pack(anchor="w")
        def save():
            message = value.get().strip()
            if len(message) > 120:
                return msgbox(self, "Çok uzun", "Durum mesajı en fazla 120 karakter olabilir.")
            self.app.users.users[s.key]["profile_status"] = message
            self.app.users.save()
            self._refresh_profile_status()
            dialog.destroy()
            self.app.notify("Profil durum mesajı kaydedildi.", "ok")
        row = tk.Frame(box, bg=PANEL); row.pack(fill="x", pady=(12, 0))
        Btn(row, "KAYDET", save).pack(side="left")
        Btn(row, "İPTAL", dialog.destroy, kind="ghost").pack(side="left", padx=8)
        entry.focus_set()

    def _render_profile_banner(self):
        if hasattr(self, "profile_presence_item"):
            self._refresh_profile_presence()
        canvas = getattr(self, "_profile_banner_canvas", None)
        if canvas is None:
            return
        path = None
        session = self.app.sess.current
        if session:
            path = self.app.users.users.get(session.key, {}).get("profile_background")
        width = max(1, canvas.winfo_width())
        height = max(1, canvas.winfo_height())
        if hasattr(self, "profile_level_title"):
            self._position_profile_level(width)
        try:
            from PIL import Image, ImageTk, ImageOps
            if path and os.path.isfile(path):
                with Image.open(path) as source:
                    image = ImageOps.fit(source.convert("RGB"), (width, height),
                                         method=Image.Resampling.LANCZOS)
            else:
                image = Image.new("RGB", (width, height), "#090b12")
            # A subtle dark overlay keeps profile text readable.
            overlay = Image.new("RGBA", image.size, (4, 7, 15, 95))
            image = Image.alpha_composite(image.convert("RGBA"), overlay)
            self._profile_banner_photo = ImageTk.PhotoImage(image)
            canvas.itemconfigure(self._profile_banner_image_id, image=self._profile_banner_photo)
            canvas.coords(self._profile_banner_image_id, 0, 0)
            canvas.tag_lower(self._profile_banner_image_id)
        except Exception:
            pass

    def _pick_profile_background(self):
        s = self.app.sess.current
        if not s or s.role == "guest":
            return msgbox(self.app, "Üyelik gerekli", "Arka plan değiştirmek için üye hesabıyla giriş yap.")
        path = filedialog.askopenfilename(parent=self, title="Profil arka planı seç",
            filetypes=[("Resimler", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if not path:
            return
        try:
            from PIL import Image, ImageTk
            with Image.open(path) as im:
                im = im.convert("RGB")
                im.thumbnail((1600, 500), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(im)
            bg_dir = Path(self.app.data_path) / "profile_backgrounds"
            bg_dir.mkdir(parents=True, exist_ok=True)
            saved_path = bg_dir / f"{safe_name(s.key) or 'user'}_background{Path(path).suffix.lower()}"
            shutil.copy2(path, saved_path)
            self.app.users.users[s.key]["profile_background"] = str(saved_path)
            self.app.users.save()
            self._profile_bg_photo = photo
            self.after_idle(self._render_profile_banner)
            self.app.notify("Profil arka planı güncellendi.", "ok")
        except Exception as exc:
            msgbox(self.app, "Resim açılamadı", str(exc), "error")

    def _apply_profile_background(self):
        self._render_profile_banner()

    def _save_presence(self):
        s = self.app.sess.current
        state = self.presence_text.get()
        if s and s.role != "guest":
            self.app.users.users[s.key]["presence"] = state
            if state in PRESENCE_PICKABLE:  # bir sonraki girişte hatırlanır; Çevrimdışı hatırlanmaz
                self.app.users.users[s.key]["presence_pref"] = state
            self.app.users.save()
        self.app.presence = state
        self._refresh_profile_presence()
        self.app._auto_away = False
        self.app._refresh_presence()
        self.app.notify("Profil durumun güncellendi.", "ok")

    def _load_now_playing(self, force=False) -> bool:
        """Şu an çalışan oyunları profilin üstünde gösterir. Liste değiştiyse True döner."""
        box = getattr(self, "now_playing_box", None)
        if box is None:
            return False
        running = [it for it in self.app.lib.items if is_running(it.id)]
        sig = tuple(it.id for it in running)
        if not force and sig == getattr(self, "_np_sig", None):
            return False
        self._np_sig = sig
        for w in box.winfo_children():
            w.destroy()
        self._np_photos = []
        if not running:
            return True
        label(box, "OYNADIĞI OYUNLAR", 10, True, color=ACCENT_H).pack(anchor="w", pady=(8, 0))
        for item in running[:3]:
            row = tk.Frame(box, bg=PANEL2, padx=12, pady=8,
                           highlightthickness=1, highlightbackground="#2a3a52")
            row.pack(fill="x", pady=(6, 0))
            try:
                ph = self.app.images.round_tile(item, 44)
                self._np_photos.append(ph)
                tk.Label(row, image=ph, bg=PANEL2, bd=0).pack(side="left", padx=(0, 14))
            except Exception:  # noqa: BLE001
                pass
            col = tk.Frame(row, bg=PANEL2)
            col.pack(side="left")
            label(col, item.name, 11, True, color="white", bg=PANEL2).pack(anchor="w")
            label(col, "● Şu an oynuyor", 8, color="#35d07f", bg=PANEL2).pack(anchor="w", pady=(3, 0))
        return True

    def _load_recent_games(self):
        for w in self.recent_games_box.winfo_children():
            w.destroy()
        session = self.app.sess.current
        user = self.app.users.users.get(session.key, {}) if session and session.role != "guest" else {}
        stats = user.get("game_stats", {})
        recent = []
        for item in self.app.lib.items:
            stat = stats.get(item.id, {})
            last = float(stat.get("last_played", 0) or 0)
            if last:
                recent.append((last, item, stat))
        recent.sort(key=lambda row: row[0], reverse=True)
        if not recent:
            label(self.recent_games_box,
                  "Henüz bu kullanıcıya ait oyun süresi yok. Oyun oynadıkça burada görünecek.",
                  9, color=MUTED, bg=PANEL).pack(anchor="w", pady=6)
            return
        for last_ts, item, stat in recent[:5]:
            row = tk.Frame(self.recent_games_box, bg=PANEL2, padx=8, pady=6)
            row.pack(fill="x", pady=3)
            try:
                img = self.app.images.cover(item, 150, 58)
                pic = tk.Label(row, image=img, bg=PANEL2)
                pic.image = img
                pic.pack(side="left", padx=(0, 10))
            except Exception:
                pass
            info = tk.Frame(row, bg=PANEL2)
            info.pack(side="left", fill="x", expand=True)
            label(info, item.name, 10, True, bg=PANEL2).pack(anchor="w")
            last = datetime.fromtimestamp(last_ts).strftime("%d %b %Y")
            seconds = int(stat.get("playtime", 0) or 0)
            label(info, f"Toplam oynama: {fmt_duration(seconds)}  ·  Son oynama: {last}",
                  8, color=MUTED, bg=PANEL2).pack(anchor="w", pady=(3, 0))
            n_shots = screenshot_count(user, item.id)
            shot_btn = tk.Label(info, text=f"📷  Ekran Görüntüleri  {n_shots}", bg="#1b2a44", fg="#9fc0ff",
                                font=(FONT, 8, "bold"), padx=10, pady=3, cursor="hand2")
            shot_btn.pack(anchor="w", pady=(6, 0))
            shot_btn.bind("<Button-1>", lambda e, it=item: ScreenshotWindow(self.winfo_toplevel(), self.app, session.key, it, True, on_change=self._load_recent_games).open())
            shot_btn.bind("<Enter>", lambda e, w=shot_btn: w.configure(bg=ACCENT_D, fg=TEXT))
            shot_btn.bind("<Leave>", lambda e, w=shot_btn: w.configure(bg="#1b2a44", fg="#9fc0ff"))
            # CS2 profil kartı görseli Son Oynananlar satırında kullanılmaz.
            # Soldaki normal Steam oyun kapağı korunur.
            art_path = getattr(item, "profile_art", "")
            is_cs2 = "counter-strike 2" in item.name.casefold()
            if not is_cs2 and art_path and os.path.isfile(art_path):
                try:
                    from PIL import Image, ImageTk, ImageOps
                    with Image.open(art_path) as source:
                        art = ImageOps.fit(source.convert("RGB"), (180, 64),
                                           method=Image.Resampling.LANCZOS)
                    art_photo = ImageTk.PhotoImage(art)
                    art_label = tk.Label(row, image=art_photo, bg=PANEL2, bd=0)
                    art_label.image = art_photo
                    art_label.pack(side="right", padx=(8, 4))
                except Exception:
                    pass

    def _build_groups(self):
        from .group_ui import build_groups_section
        build_groups_section(self)

    def _refresh_groups(self):
        from .group_ui import refresh_groups_section
        refresh_groups_section(self)

    def _create_group(self):
        from .group_ui import create_group_action
        create_group_action(self)

    def _join_group(self, group_id):
        from .group_ui import join_group_action
        join_group_action(self, group_id)

    def _cancel_group_request(self, group_id):
        from .group_ui import cancel_request_action
        cancel_request_action(self, group_id)

    def _profile_avatar_click(self, event):
        # The avatar and its blue frame occupy this fixed hit box.
        if 14 <= event.x <= 126 and 12 <= event.y <= 124:
            self._pick()
            return "break"
        return None

    def _show_avatar(self):
        s = self.app.sess.current
        if s:
            photo = self.app.avatar_photo(s.name, 104)
            self._profile_avatar_photo = photo
            self._profile_banner_canvas.itemconfigure(self._profile_avatar_item, image=photo)

    def _pick(self):
        s = self.app.sess.current; path = pick_image(self)
        if not path or not s: return
        try: self.app.set_avatar(s.key, path)
        except ValueError as e: return self.msg.configure(text=str(e), fg=DANGER)
        self.msg.configure(text="Profil resmin güncellendi.", fg=OK)
        self._show_avatar()
        if getattr(self, "_avatar_toast_job", None):
            try: self.after_cancel(self._avatar_toast_job)
            except tk.TclError: pass
        self._avatar_toast_job = self.after(3000, lambda: self.msg.configure(text="") if self.msg.winfo_exists() else None)

    def _clear(self):
        s = self.app.sess.current
        if s:
            self.app.clear_avatar(s.key)
            self.msg.configure(text="Profil resmin kaldırıldı.", fg=MUTED); self._show_avatar()

    def _load_own_comments(self):
        s = self.app.sess.current
        if not s: return
        self.own_comments.set(self.app.social.comments(s.key), s.key)

    def _comment_own(self):
        s = self.app.sess.current; text = self.own_comments.get_text()
        if not s or not text: return
        self.app.social.comment(s.key, s.key, text)
        self.own_comments.clear(); self._load_own_comments()

    def _search_friends(self):
        for w in self.search_results.winfo_children(): w.destroy()
        s = self.app.sess.current
        if not s: return
        q = self.search_var.get().strip().casefold()
        found = [(k,u) for k,u in self.app.users.users.items()
                 if q and q in str(u.get("name", k)).casefold() and k != s.key][:15]
        for key, user in found:
            row = tk.Frame(self.search_results, bg=PANEL); row.pack(fill="x", pady=2)
            label(row, user.get("name", key), 9, bg=PANEL).pack(side="left")
            Btn(row, "EKLE", lambda k=key:self._add_friend(k), size=8, pady=3).pack(side="right")
        if not found:
            label(self.search_results, "Kullanıcı bulunamadı.", 8, color=MUTED, bg=PANEL).pack(anchor="w")

    def _add_friend(self, key):
        s = self.app.sess.current
        if not s: return
        try: self.app.social.add_friend(s.key, key)
        except ValueError as e: return msgbox(self.app, "Bilgi", str(e))
        self._refresh_friend_list(); self._show_friend(key)
        self.app.notify("Arkadaş eklendi.", "ok")

    def _refresh_friend_list(self):
        for w in self.friend_list.winfo_children(): w.destroy()
        s = self.app.sess.current
        if not s: return
        for key in self.app.social.friends(s.key):
            user = self.app.users.users.get(key)
            if not user: continue
            row = tk.Frame(self.friend_list, bg=PANEL, cursor="hand2"); row.pack(fill="x", pady=3)
            tk.Label(row, image=self.app.avatar_photo(user.get("name", key), 30), bg=PANEL).pack(side="left")
            label(row, user.get("name", key), 9, True, bg=PANEL).pack(side="left", padx=6)
            for widget in (row, *row.winfo_children()):
                widget.bind("<Button-1>", lambda e, k=key:self._show_friend(k))
        if not self.app.social.friends(s.key):
            label(self.friend_list, "Henüz arkadaşın yok.", 8, color=MUTED, bg=PANEL).pack(anchor="w")

    def _show_friend(self, key):
        self.selected_friend = key
        user = self.app.users.users.get(key, {})
        state = presence_of(user)
        colors = PRESENCE_COLORS
        self.friend_title.configure(text=user.get("name", key))
        status_message = (user.get("profile_status") or "").strip()
        self.friend_presence.configure(
            text=("● " + state if state != "Çevrimdışı" else "Şu Anda Çevrimdışı  ·  " + last_online_text(user))
                 + (f"   ·   {status_message}" if status_message else ""),
            fg=colors.get(state, MUTED))
        played = []
        for session in reversed(self.app.sess.history()):
            if str(session.get("user", "")).casefold() == key:
                for game in session.get("games", []):
                    if game not in played: played.append(game)
        self.friend_games.configure(text="Oynadığı oyunlar: " + (", ".join(played[:10]) if played else "Henüz oyun etkinliği yok."))
        self.friend_comments.set(self.app.social.comments(key), key)
        self._load_friend_messages()

    def _go_friend_profile(self):
        if self.selected_friend: self._show_friend(self.selected_friend)

    def _comment_friend(self):
        s = self.app.sess.current; text = self.friend_comments.get_text()
        if not s or not self.selected_friend or not text: return
        self.app.social.comment(s.key, self.selected_friend, text)
        self.friend_comments.clear(); self._show_friend(self.selected_friend)

    def _load_friend_messages(self):
        s = self.app.sess.current
        self.dm_history.configure(state="normal"); self.dm_history.delete("1.0", "end")
        if s and self.selected_friend:
            for m in self.app.social.messages(s.key, self.selected_friend):
                stamp = datetime.fromtimestamp(m["ts"]).strftime("%H:%M")
                self.dm_history.insert("end", f"{m['from']} · {stamp}\n{m['text']}\n\n")
        self.dm_history.configure(state="disabled"); self.dm_history.see("end")

    def _send_friend_message(self):
        s = self.app.sess.current; text = self.dm_var.get().strip()
        if not s or not self.selected_friend:
            return msgbox(self.app, "Bilgi", "Önce bir arkadaş seç.")
        if not text: return
        self.app.social.send(s.key, self.selected_friend, text)
        self.dm_var.set(""); self._load_friend_messages()

    def run(self):
        self.present()
        self.wait()


class ProfilePage(View):
    """Ana uygulama içinde açılan profil sekmesi; eski profil penceresinin tüm işlevlerini taşır."""
    def __getattr__(self, name):
        # Reuse every callback/helper from the former dialog, bound to this page.
        dialog_method = getattr(ProfileDialog, name, None)
        if callable(dialog_method):
            return dialog_method.__get__(self, type(self))
        raise AttributeError(name)

    def __init__(self, app: "App", master):
        super().__init__(app, master)
        self.body = self
        self.selected_friend = None
        self.search_var = tk.StringVar()
        self.comment_var = tk.StringVar()
        self.dm_var = tk.StringVar()
        ProfileDialog._build_profile(self)
        ProfileDialog._show_avatar(self)
        ProfileDialog._apply_profile_background(self)
        ProfileDialog._load_own_comments(self)
        ProfileDialog._load_recent_games(self)
        ProfileDialog._load_now_playing(self, force=True)
        self._show_section("profile")
        self._live_job = self.after(2500, self._live_tick)

    def _hide_friend_hover(self, event=None):
        # Leave olayları bazı Tk alt widget'larında kaçabildiği için
        # kartın kapanmasını periyodik imleç kontrolü de güvenceye alır.
        pending = getattr(self, "_friend_hover_after", None)
        if pending:
            try:
                self.after_cancel(pending)
            except tk.TclError:
                pass
            self._friend_hover_after = None
        if getattr(self, "_friend_hover_tip", None):
            self._schedule_friend_hover_poll(100)

    def _close_friend_hover_if_outside(self):
        self._friend_hover_after = None
        tip = getattr(self, "_friend_hover_tip", None)
        anchor = getattr(self, "_friend_hover_anchor", None)
        if not tip:
            return
        try:
            px, py = self.winfo_pointerxy()

            def inside(widget):
                if widget is None or not widget.winfo_exists():
                    return False
                x, y = widget.winfo_rootx(), widget.winfo_rooty()
                return (x <= px <= x + widget.winfo_width()
                        and y <= py <= y + widget.winfo_height())

            if inside(tip) or inside(anchor):
                self._schedule_friend_hover_poll(140)
                return
        except tk.TclError:
            pass
        self._destroy_friend_hover()

    def _schedule_friend_hover_poll(self, delay=140):
        old = getattr(self, "_friend_hover_poll_after", None)
        if old:
            try:
                self.after_cancel(old)
            except tk.TclError:
                pass
        self._friend_hover_poll_after = self.after(
            delay, self._close_friend_hover_if_outside)

    def _destroy_friend_hover(self):
        for attr in ("_friend_hover_after", "_friend_hover_poll_after"):
            pending = getattr(self, attr, None)
            if pending:
                try:
                    self.after_cancel(pending)
                except tk.TclError:
                    pass
            setattr(self, attr, None)
        tip = getattr(self, "_friend_hover_tip", None)
        if tip:
            try:
                tip.destroy()
            except tk.TclError:
                pass
        self._friend_hover_tip = None
        self._friend_hover_anchor = None
        self._friend_hover_key = None

    def _show_friend_hover(self, key, anchor):
        # Aynı satırın alt widget'ları arasında gezerken ikinci kart açma.
        pending = getattr(self, "_friend_hover_after", None)
        if pending:
            try:
                self.after_cancel(pending)
            except tk.TclError:
                pass
            self._friend_hover_after = None
        current = getattr(self, "_friend_hover_tip", None)
        if current and getattr(self, "_friend_hover_key", None) == key:
            self._friend_hover_anchor = anchor
            self._schedule_friend_hover_poll(180)
            return
        self._destroy_friend_hover()
        self._friend_hover_anchor = anchor
        self._friend_hover_key = key
        self._friend_hover_after = self.after(
            420, lambda k=key, w=anchor: self._create_friend_hover(k, w))

    def _create_friend_hover(self, key, anchor):
        user = self.app.users.users.get(key, {})
        if not user or not anchor.winfo_exists(): return
        self._friend_hover_after = None
        tip = tk.Toplevel(self.winfo_toplevel())
        self._friend_hover_tip = tip
        self._friend_hover_anchor = anchor
        self._friend_hover_key = key
        tip.overrideredirect(True)
        tip.configure(bg="#090D16")
        tip.attributes("-topmost", True)
        width, height = 292, 174
        sx, sy = anchor.winfo_rootx(), anchor.winfo_rooty()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        # Kartı arkadaş adının hemen yanına yerleştir; sağda yer yoksa soluna al.
        appwin = self.winfo_toplevel()
        left, top = appwin.winfo_rootx(), appwin.winfo_rooty()
        right, bottom = left + appwin.winfo_width(), top + appwin.winfo_height()
        x = sx + anchor.winfo_width() + 10
        if x + width > min(right, sw):
            x = sx - width - 10
        x = max(0, min(x, sw - width))
        y = sy - 8
        y = max(0, min(y, sh - height))
        tip.geometry(f"{width}x{height}+{int(x)}+{int(y)}")

        canvas = tk.Canvas(tip, width=width, height=height,
                           bg="#111927", bd=0, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        bg_path = user.get("profile_background")
        if bg_path and os.path.isfile(bg_path):
            try:
                from PIL import Image, ImageTk, ImageOps
                with Image.open(bg_path) as im:
                    im = ImageOps.fit(im.convert("RGB"), (width, height))
                bg_photo = ImageTk.PhotoImage(im)
                canvas.create_image(0, 0, image=bg_photo, anchor="nw")
                tip._hover_bg_photo = bg_photo
                # Görseli kapatmadan yazıların okunmasını sağlar.
                canvas.create_rectangle(0, 0, width, height,
                                        fill="#080D18", stipple="gray50",
                                        outline="")
            except Exception:
                pass
        av_photo = self.app.avatar_photo(user.get("name", key), 42)
        tip._hover_avatar_photo = av_photo
        canvas.create_image(15, 80, image=av_photo, anchor="nw")
        name = user.get("name", key)
        canvas.create_text(65, 88, text=name, anchor="w",
                           fill="#FFFFFF", font=(FONT, 11, "bold"))
        state = presence_of(user)
        canvas.create_text(65, 111, text=("● " + state) if state != "Çevrimdışı" else "Şu Anda Çevrimdışı",
                           anchor="w", fill=PRESENCE_COLORS.get(state, MUTED), font=(FONT, 8))
        if state == "Çevrimdışı":
            canvas.create_text(65, 125, text=last_online_text(user), anchor="w",
                               fill="#D7DCE8", font=(FONT, 8))
        level = user.get("level", user.get("seviye", 1))
        canvas.create_text(65, 139,
                           text=f"{user.get('rank', 'Üye')}  ·  {level} Seviye",
                           anchor="w", fill="#D7DCE8", font=(FONT, 8))
        for widget in (tip, canvas):
            widget.bind("<Enter>", self._cancel_friend_hover_close)
            widget.bind("<Leave>", self._hide_friend_hover)
        self._schedule_friend_hover_poll(160)

    def _cancel_friend_hover_close(self, event=None):
        pending = getattr(self, "_friend_hover_after", None)
        if pending:
            try: self.after_cancel(pending)
            except tk.TclError: pass
        self._friend_hover_after = None

    def _open_public_friend_profile(self, key):
        user = self.app.users.users.get(key, {})
        if not user: return
        self._hide_friend_hover()
        cur = self.app.sess.current
        win = tk.Toplevel(self)
        win.title(user.get("name", key) + " - Profil")
        win.configure(bg=BG)
        win.geometry("780x620")
        win.minsize(620, 480)
        outer = tk.Frame(win, bg=BG, padx=16, pady=14)
        outer.pack(fill="both", expand=True)
        hero = tk.Frame(outer, bg=PANEL, height=126)
        hero.pack(fill="x")
        hero.pack_propagate(False)
        bg_path = user.get("profile_background")
        if bg_path and os.path.isfile(bg_path):
            try:
                from PIL import Image, ImageTk, ImageOps
                with Image.open(bg_path) as im:
                    im = ImageOps.fit(im.convert("RGB"), (748, 126))
                photo = ImageTk.PhotoImage(im)
                cover = tk.Label(hero, image=photo, bd=0)
                cover.image = photo
                cover.place(x=0, y=0, relwidth=1, relheight=1)
            except Exception: pass
        av_photo = self.app.avatar_photo(user.get("name", key), 92)
        av = tk.Label(hero, image=av_photo, bg=PANEL, bd=0)
        av.image = av_photo
        av.place(x=16, y=16)
        # Kullanıcı adının arkasında ayrı, düz renkli kart kullanma; banner ile bütünleşsin.
        info = tk.Frame(hero, bg=PANEL, bd=0, highlightthickness=0)
        info.place(x=122, y=14)
        name_row = tk.Frame(info, bg=PANEL, bd=0, highlightthickness=0)
        name_row.pack(anchor="w")
        is_founder = bool(key.casefold() == "admin" and user.get("role", "admin") == "admin")
        label(name_row, user.get("name", key), 18, True,
              color="#ff4545" if is_founder else "#FFFFFF", bg=PANEL).pack(side="left")
        if is_founder:
            label(name_row, "KURUCU", 10, True, color="#ff4545", bg=PANEL).pack(side="left", padx=(10, 0), pady=(5, 0))
        profile_link = label(name_row, "Profil Git", 9, True,
                             color=ACCENT_H, bg=PANEL, cursor="hand2")
        profile_link.pack(side="left", padx=(12, 0), pady=(5, 0))
        def open_user_profile(_event=None):
            """Sohbet başlığındaki Profil Git bağlantısından gerçek kullanıcı profilini aç."""
            current_user = self.app.users.users.get(key, {})
            if not current_user:
                return "break"

            profile_win = tk.Toplevel(self.winfo_toplevel())
            profile_win.title(f"{current_user.get('name', key)} - Kullanıcı Profili")
            profile_win.configure(bg=BG)
            profile_win.geometry("760x600")
            profile_win.minsize(600, 460)

            _sf = ScrollFrame(profile_win, bg=BG)
            _sf.pack(fill="both", expand=True)
            shell = _sf.inner
            shell.configure(padx=18, pady=16)
            banner = tk.Canvas(shell, bg="#090b12", height=150, bd=0,
                               highlightthickness=0)
            banner.pack(fill="x")
            banner_path = current_user.get("profile_background")
            banner_photo = None
            if banner_path and os.path.isfile(banner_path):
                try:
                    from PIL import Image, ImageTk, ImageOps
                    with Image.open(banner_path) as im:
                        im = ImageOps.fit(im.convert("RGB"), (724, 150))
                    banner_photo = ImageTk.PhotoImage(im)
                except Exception:
                    banner_photo = None
            if banner_photo:
                banner.create_image(0, 0, image=banner_photo, anchor="nw")
                profile_win._banner_photo = banner_photo

            profile_avatar = self.app.avatar_photo(current_user.get("name", key), 104)
            banner.create_image(70, 75, image=profile_avatar)
            profile_win._profile_avatar = profile_avatar
            is_founder = bool(key.casefold() == "admin" and current_user.get("role", "admin") == "admin")
            name_bounds = banner.create_text(142, 25, anchor="nw",
                               text=current_user.get("name", key),
                               fill="#ff4545" if is_founder else "#FFFFFF",
                               font=(FONT, 19, "bold"))
            if is_founder:
                banner.create_text(0, 33, anchor="nw", text="KURUCU",
                                   fill="#ff4545", font=(FONT, 10, "bold"),
                                   tags=("founder_label",))
                def place_founder_label(_event=None):
                    bounds = banner.bbox(name_bounds)
                    if bounds:
                        banner.coords("founder_label", bounds[2] + 12, 33)
                banner.bind("<Configure>", place_founder_label)
                place_founder_label()

            def refresh_profile_presence():
                if not profile_win.winfo_exists():
                    return
                latest = self.app.users.users.get(key, {})
                state = presence_of(latest)
                banner.itemconfigure(
                    presence_item,
                    text=("● " + state) if state != "Çevrimdışı" else "Şu Anda Çevrimdışı",
                    fill=PRESENCE_COLORS.get(state, MUTED))
                banner.itemconfigure(last_item,
                    text=last_online_text(latest) if state == "Çevrimdışı" else "")
                profile_win.after(15000, refresh_profile_presence)

            presence_item = banner.create_text(144, 62, anchor="nw", text="",
                                                fill=MUTED, font=(FONT, 10, "bold"))
            last_item = banner.create_text(144, 86, anchor="nw", text="",
                                           fill="#D7DCE8", font=(FONT, 9))
            rank_level = current_user.get("level", current_user.get("seviye", 1))
            banner.create_text(144, 110, anchor="nw",
                text=f"{'Kurucu' if is_founder else current_user.get('rank', 'Üye')}  ·  Seviye {rank_level}",
                fill="#ff4545" if is_founder else TEXT,
                font=(FONT, 9, "bold" if is_founder else "normal"))
            refresh_profile_presence()

            # Oyun etkinliği
            played_games = []
            for session in reversed(self.app.sess.history()):
                if str(session.get("user", "")).casefold() == key:
                    for game in session.get("games", []):
                        if game not in played_games:
                            played_games.append(game)
            games_panel = tk.Frame(shell, bg=PANEL, padx=14, pady=12)
            games_panel.pack(fill="x", pady=(14, 10))
            label(games_panel, "OYUN ETKİNLİĞİ", 10, True,
                  color=ACCENT_H, bg=PANEL).pack(anchor="w")
            label(games_panel, ", ".join(played_games[:12]) if played_games else "Henüz oyun etkinliği yok.",
                  9, color=TEXT, bg=PANEL, wraplength=680).pack(anchor="w", pady=(7, 0))

            ShowcaseBox(shell, self.app, key, False).pack(fill="x", padx=10, pady=(0, 10))

            comments_panel = tk.Frame(shell, bg=PANEL, padx=14, pady=12)
            comments_panel.pack(fill="both", expand=True)
            def add_public_comment():
                session = self.app.sess.current
                comment = comments_list.get_text()
                if not session:
                    return msgbox(self.app, "Giriş gerekli", "Yorum yazmak için giriş yapmalısın.")
                if session.role == "guest":
                    return msgbox(self.app, "Üyelik gerekli", "Profil yorumu yazmak için üye hesabıyla giriş yap.")
                if not comment:
                    return
                self.app.social.comment(session.key, key, comment)
                comments_list.clear()
                comments_list.set(self.app.social.comments(key), key)

            comments_list = BannerComments(comments_panel, self.app, add_public_comment, height=220)
            comments_list.pack(fill="x")
            comments_list.set(self.app.social.comments(key), key)
            dark_titlebar(profile_win)
            profile_win.transient(self.winfo_toplevel())
            profile_win.lift()
            profile_win.focus_force()
            return "break"

        profile_link.bind("<Button-1>", open_user_profile)
        profile_link.configure(cursor="hand2")
        state_lbl = label(info, "", 10, True, bg=PANEL)
        state_lbl.pack(anchor="w")
        sub_lbl = label(info, "", 9, color="#D7DCE8", bg=PANEL)
        sub_lbl.pack(anchor="w")
        level = user.get("level", user.get("seviye", 1))
        label(info, f"{user.get('rank', 'Üye')}  ·  Seviye {level}",
              9, color=TEXT, bg=PANEL).pack(anchor="w", pady=(4, 0))

        def paint_state():
            """Çevrimdışıyken 'Şu Anda Çevrimdışı / Son Çevrimiçi 48 gün önce' yazar; süre kendiliğinden güncellenir."""
            if not win.winfo_exists():
                return
            u = self.app.users.users.get(key, {})
            st = presence_of(u)
            if st == "Çevrimdışı":
                state_lbl.configure(text="Şu Anda Çevrimdışı", fg="#9AA3B5")
                sub_lbl.configure(text=last_online_text(u))
            else:
                state_lbl.configure(text="● " + st, fg=PRESENCE_COLORS.get(st, MUTED))
                sub_lbl.configure(text="")
            win.after(15000, paint_state)

        paint_state()

        label(outer, "SOHBET", 10, True, color=ACCENT_H, bg=BG).pack(anchor="w", pady=(16, 6))
        panel = tk.Frame(outer, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        panel.pack(fill="both", expand=True)
        name = user.get("name", key)
        is_friend = bool(cur and cur.role != "guest" and cur.key != key and key in self.app.social.friends(cur.key))
        if not is_friend:
            msg = ("Bu senin kendi profilin." if cur and cur.key == key else
                   "Sohbet etmek için önce arkadaş olmalısınız.")
            label(panel, msg, 10, color=MUTED, bg=PANEL).pack(pady=40)
            dark_titlebar(win)
            win.transient(self.winfo_toplevel())
            win.lift()
            return

        wrap = tk.Frame(panel, bg=PANEL)
        wrap.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(wrap, orient="vertical")
        sb.pack(side="right", fill="y")
        hist = tk.Text(wrap, bg=PANEL, fg=TEXT, bd=0, highlightthickness=0, wrap="word", padx=14, pady=10,
                       font=(FONT, 10), cursor="arrow", yscrollcommand=sb.set, spacing1=2, spacing3=2,
                       state="disabled", height=1)  # height=1: alttaki mesaj çubuğu her zaman görünür kalsın
        hist.pack(side="left", fill="both", expand=True)
        sb.configure(command=hist.yview)
        hist.tag_configure("me", font=(FONT, 10, "bold"), foreground="#7fb0ff")
        hist.tag_configure("other", font=(FONT, 10, "bold"), foreground="#FFFFFF")
        hist.tag_configure("time", font=(FONT, 8), foreground=MUTED)
        hist.tag_configure("body", lmargin1=2, lmargin2=2, spacing3=8)
        hist.tag_configure("hint", foreground=MUTED, justify="center", spacing1=60)

        bar = tk.Frame(outer, bg=BG)
        bar.pack(fill="x", pady=(10, 0))
        var = tk.StringVar()
        entry = make_entry(bar, var, 50)
        entry.pack(side="left", fill="x", expand=True, ipady=8)
        err = label(outer, "", 9, color=DANGER, bg=BG)
        err.pack(anchor="w", pady=(4, 0))
        sig = {"v": None}

        def draw(force=False):
            msgs = self.app.social.messages(cur.key, key)
            now_sig = (len(msgs), msgs[-1].get("ts") if msgs else 0)
            if not force and now_sig == sig["v"]:
                return
            first = sig["v"] is None
            stick = first or hist.yview()[1] > 0.97
            sig["v"] = now_sig
            hist.configure(state="normal")
            hist.delete("1.0", "end")
            if not msgs:
                hist.insert("end", f"{name} ile henüz mesajın yok.\nİlk mesajı sen yaz!", "hint")
            for m in msgs:
                mine = m.get("from") == cur.key
                who = "Sen" if mine else name
                stamp = datetime.fromtimestamp(float(m.get("ts", time.time()))).strftime("%d.%m %H:%M")
                hist.insert("end", who, "me" if mine else "other")
                hist.insert("end", f"   {stamp}\n", "time")
                hist.insert("end", str(m.get("text", "")) + "\n", "body")
            hist.configure(state="disabled")
            if stick:
                hist.see("end")

        def send(event=None):
            text = var.get().strip()
            if not text:
                return "break"
            try:
                self.app.social.send(cur.key, key, text)
            except ValueError as exc:
                err.configure(text=str(exc))
                return "break"
            err.configure(text="")
            var.set("")
            draw()
            hist.see("end")
            return "break"

        Btn(bar, "GÖNDER", send, pady=8).pack(side="left", padx=(8, 0))
        entry.bind("<Return>", send)

        def poll():
            if not win.winfo_exists():
                return
            now_cur = self.app.sess.current
            if now_cur is None or now_cur.key != cur.key:  # oturum kapandı: pencere de kapansın
                win.destroy()
                return
            draw()
            win.after(1500, poll)

        draw(True)
        win.after(1500, poll)
        dark_titlebar(win)
        win.transient(self.winfo_toplevel())
        win.lift()
        entry.focus_set()

    def refresh(self):
        try:
            ProfileDialog._show_avatar(self)
            ProfileDialog._apply_profile_background(self)
            ProfileDialog._load_own_comments(self)
            ProfileDialog._load_recent_games(self)
            ProfileDialog._load_now_playing(self, force=True)
            ProfileDialog._refresh_profile_friends(self)
            state = getattr(self.app, "presence", None)
            if state and state != self.presence_text.get():
                self.presence_text.set(state)
            ProfileDialog._refresh_profile_presence(self)
        except (tk.TclError, AttributeError):
            pass

    def sync_presence(self):
        """Uygulamadaki durumu (üst bar / arkadaş penceresi / otomatik dışarıda) profile yansıtır."""
        try:
            state = getattr(self.app, "presence", None)
            if self.app.sess.current and state and state != self.presence_text.get():
                self.presence_text.set(state)
            ProfileDialog._refresh_profile_presence(self)
        except (tk.TclError, AttributeError):
            pass

    def _live_tick(self):
        """Oyun açılıp kapanınca ve durum değişince profil kendiliğinden güncellenir."""
        try:
            if not self.winfo_exists():
                return
            if ProfileDialog._load_now_playing(self):
                ProfileDialog._load_recent_games(self)
            self.sync_presence()
            self._live_job = self.after(2500, self._live_tick)
        except (tk.TclError, AttributeError):
            pass

    def on_show(self, **kw):
        self.refresh()


class FriendsView(View):
    """ARKADAŞLAR sekmesi: solda Steam tarzı koyu arkadaş paneli, sağda seçilen kişinin profili,
    yorumları ve özel mesajları. Her yerde (liste, istek, yorum, mesaj) kişinin profil resmi görünür."""

    SIDE_BG = "#0c111b"      # sol panel zemini
    SELF_BG = "#131c30"      # kendi profil kartı
    ROW_SEL = "#18233a"      # seçili / üzerine gelinen satır
    SEC_FG = "#7c8aa5"       # bölüm başlıkları
    YELLOW = "#e7b34c"

    def __init__(self, app, master):
        super().__init__(app, master)
        self.selected: Optional[str] = None
        self._sig = None
        self._dm_sig = None
        self._photos: list = []
        self._dm_photos: list = []
        self.search_visible = False
        cur = app.sess.current
        if not cur or cur.role == "guest":
            label(self, "Arkadaş özellikleri için üye hesabıyla giriş yapmalısın.", 12, color=MUTED).pack(pady=60)
            self.guest = True
            return
        self.guest = False

        # ---------------- sol panel
        side = tk.Frame(self, bg=self.SIDE_BG, width=320)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        head = tk.Frame(side, bg=self.SIDE_BG)
        head.pack(fill="x", padx=14, pady=(14, 8))
        label(head, "ARKADAŞLAR", 12, True, color=self.SEC_FG, bg=self.SIDE_BG).pack(side="left")
        self.mode_lb = label(head, "", 8, True, bg=self.SIDE_BG)
        self.mode_lb.pack(side="right")
        Btn(side, "+   ARKADAŞ ARA", self.toggle_search, kind="success", size=10, pady=10).pack(fill="x", padx=10)

        self.search_panel = tk.Frame(side, bg=self.SIDE_BG)
        srow = tk.Frame(self.search_panel, bg=self.SIDE_BG)
        srow.pack(fill="x", padx=10, pady=(8, 0))
        self.search = tk.StringVar()
        self.search_entry = make_entry(srow, self.search, 18)
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=5)
        self.search_entry.bind("<Return>", lambda e: self.search_users())
        Btn(srow, "ARA", self.search_users, size=8, pady=5, padx=12).pack(side="left", padx=(6, 0))
        self.results = tk.Frame(self.search_panel, bg=self.SIDE_BG)
        self.results.pack(fill="x", padx=10, pady=(4, 2))

        self.list_holder = tk.Frame(side, bg=self.SIDE_BG)
        self.list_holder.pack(fill="both", expand=True, pady=(8, 8))
        self.sf = ScrollFrame(self.list_holder, bg=self.SIDE_BG)
        self.sf.pack(fill="both", expand=True)
        self.list = self.sf.inner

        # ---------------- sağ panel
        right = tk.Frame(self, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(18, 24), pady=18)
        self.profile = tk.Frame(right, bg=PANEL2, padx=18, pady=14, highlightthickness=1, highlightbackground=LINE)
        self.profile.pack(fill="x")
        self.p_avatar = tk.Label(self.profile, bg=PANEL2, bd=0)
        self.p_avatar.pack(side="left", padx=(0, 14))
        pinfo = tk.Frame(self.profile, bg=PANEL2)
        pinfo.pack(side="left", fill="x", expand=True)
        self.p_name = label(pinfo, "Bir arkadaş seç veya kullanıcı ara.", 13, True, bg=PANEL2)
        self.p_name.pack(anchor="w")
        self.p_state = label(pinfo, "", 9, color=MUTED, bg=PANEL2)
        self.p_state.pack(anchor="w", pady=(2, 0))
        self.p_games = label(pinfo, "", 9, color=MUTED, bg=PANEL2, wraplength=640, justify="left")
        self.p_games.pack(anchor="w", pady=(4, 0))
        self.p_open = Btn(self.profile, "PROFİLİ AÇ", lambda: self.selected and self._open_public_friend_profile(self.selected),
                          kind="ghost", size=8, pady=5)

        cbox = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground=LINE, padx=14, pady=10)
        cbox.pack(fill="x", pady=(12, 0))
        self.comments = BannerComments(cbox, app, self.add_comment, height=200)
        self.comments.pack(fill="x")

        dbox = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground=LINE, padx=14, pady=10)
        dbox.pack(fill="both", expand=True, pady=(12, 0))
        label(dbox, "ÖZEL MESAJLAŞMA", 10, True, color=ACCENT_H).pack(anchor="w", pady=(0, 6))
        dwrap = tk.Frame(dbox, bg=PANEL2)
        dwrap.pack(fill="both", expand=True)
        dsb = ttk.Scrollbar(dwrap, orient="vertical")
        self.dm = tk.Text(dwrap, bg=PANEL2, fg=TEXT, bd=0, wrap="word", font=(FONT, 10), state="disabled",
                          padx=10, pady=8, yscrollcommand=dsb.set, height=8, cursor="arrow")
        dsb.configure(command=self.dm.yview)
        dsb.pack(side="right", fill="y")
        self.dm.pack(side="left", fill="both", expand=True)
        self.dm.tag_configure("hdr", foreground="#9CC8FF", font=(FONT, 10, "bold"), spacing1=6)
        self.dm.tag_configure("me", foreground=OK)
        self.dm.tag_configure("time", foreground=MUTED, font=(FONT, 8))
        self.dm.tag_configure("body", foreground=TEXT, lmargin1=36, lmargin2=36, spacing3=4)
        drow = tk.Frame(dbox, bg=PANEL)
        drow.pack(fill="x", pady=(8, 0))
        self.dm_text = tk.StringVar()
        self.dm_entry = make_entry(drow, self.dm_text, 60)
        self.dm_entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.dm_entry.bind("<Return>", lambda e: (self.send_dm(), "break")[1])
        Btn(drow, "GÖNDER", self.send_dm).pack(side="left", padx=(8, 0))

        self.refresh()
        self.after(1800, self._live_refresh)

    # ------------------------------------------------------------------ yaşam döngüsü
    def on_show(self, select: Optional[str] = None, **kw) -> None:
        if self.guest:
            return
        self._sig = None
        self.refresh()
        if select and select in self.app.users.users:
            self.select(select)

    def _live_refresh(self) -> None:
        try:
            if not self.winfo_exists():
                return
            if self.winfo_ismapped():
                self.refresh()
                self._load_dm(only_if_changed=True)
            self.after(1800, self._live_refresh)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ sol liste
    def _me(self) -> str:
        cur = self.app.sess.current
        return cur.key if cur else ""

    def _state_of(self, user: dict) -> str:
        st = presence_of(user)
        return "Çevrimdışı" if st == "Gizli" else st  # gizli kişiler başkalarına çevrimdışı görünür

    def _signature(self):
        me = self._me()
        users = self.app.users.users
        friends = self.app.social.friends(me)
        pend = self.app.social.pending_requests(me)
        return (tuple(friends), tuple(pend), self.selected, self.app.presence,
                tuple((k, self._state_of(users.get(k, {})), users.get(k, {}).get("name"),
                       str(self.app.users.avatar_file(k) or "")) for k in list(friends) + list(pend)),
                str(self.app.users.avatar_file(me) or ""))

    def refresh(self) -> None:
        if self.guest or not self.winfo_exists():
            return
        kind = getattr(self.app.chat.backend, "kind", "local")
        if self.app.chat.status == "error":
            self.mode_lb.configure(text="● Bağlantı yok", fg=DANGER)
        elif kind == "local":
            self.mode_lb.configure(text="● Yerel", fg=WARN)
        else:
            self.mode_lb.configure(text="● Canlı", fg=OK)
        sig = self._signature()
        if sig == self._sig:
            return
        self._sig = sig
        self._draw_list()

    def _section(self, text: str) -> None:
        label(self.list, text, 9, True, color=self.SEC_FG, bg=self.SIDE_BG).pack(anchor="w", padx=14, pady=(14, 4))

    def _row(self, key: str, user: dict, sub: str, sub_color: str, bar: str, selected: bool = False,
             size: int = 36, name_fg: str = TEXT, name_suffix: str = "", on_click=None,
             base: Optional[str] = None, actions=None):
        base = base or self.SIDE_BG
        bg = self.ROW_SEL if selected else base
        row = tk.Frame(self.list, bg=bg, cursor="hand2")
        row.pack(fill="x", padx=(10, 0), pady=1)
        tk.Frame(row, bg=bar, width=3).pack(side="left", fill="y")
        if actions:  # sağdaki düğmeler önce yerleşir ki ad uzun olsa da kesilmesin
            actions(row, bg)
        name = str(user.get("name") or key)
        photo = self.app.avatar_photo(name, size)
        self._photos.append(photo)
        av = tk.Label(row, image=photo, bg=bg, bd=0, cursor="hand2")
        av.pack(side="left", padx=(10, 10), pady=7)
        info = tk.Frame(row, bg=bg, cursor="hand2")
        info.pack(side="left", fill="x", expand=True)
        n = label(info, name + name_suffix, 10, True, color=name_fg, bg=bg)
        n.pack(anchor="w")
        n.configure(cursor="hand2")
        s = label(info, sub, 8, color=sub_color, bg=bg)
        s.pack(anchor="w")
        s.configure(cursor="hand2")
        parts = (row, av, info, n, s)
        if on_click:
            for w in parts:
                w.bind("<Button-1>", lambda e: on_click())
        if not selected:
            def enter(e, ws=parts):
                for w in ws:
                    w.configure(bg=self.ROW_SEL)

            def leave(e, ws=parts, base=base):
                for w in ws:
                    w.configure(bg=base)
            for w in parts:
                w.bind("<Enter>", enter)
                w.bind("<Leave>", leave)
        return row, parts

    def _draw_list(self) -> None:
        for w in self.list.winfo_children():
            w.destroy()
        self._photos = []
        me = self._me()
        users = self.app.users.users
        social = self.app.social

        pend = [k for k in social.pending_requests(me) if k in users]
        if pend:
            self._section(f"ARKADAŞLIK İSTEKLERİ — {len(pend)}")
            for k in pend:
                u = users[k]
                def acts(row, bg, k=k):
                    box = tk.Frame(row, bg=bg)
                    box.pack(side="right", padx=6)
                    Btn(box, "KABUL", lambda: self.accept(k), kind="success", size=8, pady=3, padx=8).pack(side="left")
                    Btn(box, "✕", lambda: self.ignore(k), kind="ghost", size=8, pady=3, padx=7).pack(side="left", padx=(4, 0))
                self._row(k, u, "Arkadaşlık isteği gönderdi", self.YELLOW, "#2f6bff", size=40,
                          on_click=lambda k=k: self.select(k), actions=acts)

        cur = self.app.sess.current
        me_user = users.get(me, {})
        disp = me_user.get("name") or (cur.name if cur else me)
        self._row(me, {"name": disp}, "Profilim", self.YELLOW, self.YELLOW, size=38, name_fg="white",
                  name_suffix="  (sen)", base=self.SELF_BG, on_click=lambda: self.app.show("profile"))

        online, offline = [], []
        for k in social.friends(me):
            u = users.get(k)
            if not u:
                continue
            (offline if self._state_of(u) == "Çevrimdışı" else online).append((k, u))
        online.sort(key=lambda t: str(t[1].get("name", t[0])).casefold())
        offline.sort(key=lambda t: str(t[1].get("name", t[0])).casefold())

        if online:
            self._section(f"ÇEVRİMİÇİ — {len(online)}")
            for k, u in online:
                st = self._state_of(u)
                self._friend(k, u, st, PRESENCE_COLORS.get(st, MUTED), PRESENCE_COLORS.get(st, OK), TEXT)
        self._section(f"ÇEVRİMDIŞI — {len(offline)}")
        for k, u in offline:
            self._friend(k, u, "Çevrimdışı", MUTED, "#4a5568", MUTED)
        if not online and not offline:
            label(self.list, "Henüz arkadaşın yok.\nYukarıdaki ARKADAŞ ARA düğmesiyle ekleyebilirsin.", 9,
                  color=MUTED, bg=self.SIDE_BG, justify="left").pack(anchor="w", padx=14, pady=8)

    def _friend(self, k: str, u: dict, state: str, sub_color: str, bar: str, name_fg: str) -> None:
        sub = state
        if state == "Çevrimdışı":
            sub = "Çevrimdışı · " + last_online_text(u).replace("Son Çevrimiçi ", "")
        row, parts = self._row(k, u, sub, sub_color, bar, selected=(k == self.selected), name_fg=name_fg,
                               on_click=lambda k=k: self.select(k))
        for w in parts:
            w.bind("<Button-3>", lambda e, k=k: self._menu(e, k))

    def _menu(self, event, key: str) -> None:
        m = tk.Menu(self, **menu_style())
        m.add_command(label="Profili aç", command=lambda: self._open_public_friend_profile(key))
        m.add_command(label="Sohbet penceresi aç", command=lambda: (self.app.open_friends_chat(),
                                                                  self.app._friends_chat_window.open_chat(key)))
        m.add_separator()
        m.add_command(label="Arkadaşlıktan çıkar", command=lambda: self.remove(key))
        m.add_command(label="Engelle", command=lambda: self.block(key))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    # ------------------------------------------------------------------ arama / istekler
    def toggle_search(self) -> None:
        if self.search_visible:
            self.search_panel.pack_forget()
            self.search_visible = False
            self.search.set("")
            for w in self.results.winfo_children():
                w.destroy()
        else:
            self.search_panel.pack(fill="x", before=self.list_holder)
            self.search_visible = True
            self.search_entry.focus_set()

    def search_users(self) -> None:
        for w in self.results.winfo_children():
            w.destroy()
        self._res_photos = []
        me = self._me()
        q = self.search.get().strip().casefold()
        friends = set(self.app.social.friends(me))
        matches = [(k, u) for k, u in self.app.users.users.items()
                   if q and k != me and (q in k.casefold() or q in str(u.get("name", "")).casefold())][:8]
        for k, u in matches:
            row = tk.Frame(self.results, bg=self.SIDE_BG)
            row.pack(fill="x", pady=2)
            photo = self.app.avatar_photo(str(u.get("name") or k), 30)
            self._res_photos.append(photo)
            tk.Label(row, image=photo, bg=self.SIDE_BG, bd=0).pack(side="left")
            label(row, u.get("name", k), 9, True, bg=self.SIDE_BG).pack(side="left", padx=8)
            if k in friends:
                label(row, "Arkadaşın", 8, color=OK, bg=self.SIDE_BG).pack(side="right")
            else:
                Btn(row, "İSTEK GÖNDER", lambda x=k: self.add_friend(x), size=8, pady=3, padx=8).pack(side="right")
        if not matches:
            label(self.results, "Kullanıcı bulunamadı." if q else "Aramak için bir ad yaz.", 9, color=MUTED,
                  bg=self.SIDE_BG).pack(anchor="w", pady=4)

    def add_friend(self, k: str) -> None:
        try:
            self.app.social.request_friend(self._me(), k)
        except ValueError as exc:
            msgbox(self.app, "Arkadaşlık", str(exc))
            return
        self.app.notify("Arkadaşlık isteği gönderildi.", "ok")
        self.search_users()

    def accept(self, k: str) -> None:
        try:
            self.app.social.accept_friend(self._me(), k)
        except ValueError as exc:
            msgbox(self.app, "Arkadaşlık", str(exc))
        self.app.notifs.mark_read_for(self._me(), ("friend_request",), k)
        self.app.refresh_bell()
        self._sig = None
        self.refresh()
        self.select(k)

    def ignore(self, k: str) -> None:
        self.app.social.ignore_friend(self._me(), k)
        self.app.notifs.mark_read_for(self._me(), ("friend_request",), k)
        self.app.refresh_bell()
        self._sig = None
        self.refresh()

    def remove(self, k: str) -> None:
        name = self.app.users.users.get(k, {}).get("name", k)
        if not confirm(self.app, "Arkadaşlıktan çıkar", f"{name} arkadaş listenden çıkarılsın mı?", "ÇIKAR", danger=True):
            return
        self.app.social.remove_friend(self._me(), k)
        if self.selected == k:
            self.selected = None
            self._clear_right()
        self._sig = None
        self.refresh()

    def block(self, k: str) -> None:
        name = self.app.users.users.get(k, {}).get("name", k)
        if not confirm(self.app, "Engelle", f"{name} engellensin mi? Arkadaşlık ve bekleyen istekler kaldırılır.", "ENGELLE", danger=True):
            return
        try:
            self.app.social.block_user(self._me(), k)
        except ValueError as exc:
            msgbox(self.app, "Engelle", str(exc))
            return
        if self.selected == k:
            self.selected = None
            self._clear_right()
        self._sig = None
        self.refresh()

    # ------------------------------------------------------------------ sağ panel
    def _clear_right(self) -> None:
        self.p_avatar.configure(image="")
        self.p_name.configure(text="Bir arkadaş seç veya kullanıcı ara.")
        self.p_state.configure(text="")
        self.p_games.configure(text="")
        self.p_open.pack_forget()
        self.comments.set([], None)
        self.dm.configure(state="normal")
        self.dm.delete("1.0", "end")
        self.dm.configure(state="disabled")

    def select(self, k: str) -> None:
        u = self.app.users.users.get(k)
        if not u:
            return
        self.selected = k
        self._dm_sig = None
        name = str(u.get("name") or k)
        photo = self.app.avatar_photo(name, 64)
        self._p_photo = photo
        self.p_avatar.configure(image=photo)
        st = self._state_of(u)
        extra = ("  ·  " + last_online_text(u)) if st == "Çevrimdışı" else ""
        self.p_name.configure(text=name)
        self.p_state.configure(text=f"● {st}{extra}", fg=PRESENCE_COLORS.get(st, MUTED))
        played: list = []
        for session in reversed(self.app.sess.history()):
            if str(session.get("user", "")).lower() == k:
                for game in session.get("games", []):
                    if game not in played:
                        played.append(game)
        self.p_games.configure(text="Oynadığı oyunlar: " + (", ".join(played[:10]) if played else "Henüz oyun etkinliği yok."))
        self.p_open.pack(side="right", anchor="n")
        self.comments.set(self.app.social.comments(k), k)
        self._sig = None
        self.refresh()
        self._load_dm()

    def add_comment(self) -> None:
        if not self.selected:
            return msgbox(self.app, "Bilgi", "Önce bir profil seç.")
        try:
            self.app.social.comment(self._me(), self.selected, self.comments.get_text())
        except ValueError as exc:
            return msgbox(self.app, "Yorum", str(exc))
        self.comments.clear()
        self.comments.set(self.app.social.comments(self.selected), self.selected)

    def _load_dm(self, only_if_changed: bool = False) -> None:
        if not self.selected:
            return
        me = self._me()
        msgs = self.app.social.messages(me, self.selected)
        sig = (self.selected, len(msgs), msgs[-1].get("ts") if msgs else 0)
        if only_if_changed and sig == self._dm_sig:
            return
        self._dm_sig = sig
        if self.winfo_ismapped() and self.app.notifs.mark_read_for(me, ("message",), self.selected):
            self.app.refresh_bell()
        users = self.app.users.users
        self.dm.configure(state="normal")
        self.dm.delete("1.0", "end")
        self._dm_photos = []
        for m in msgs:
            sender = str(m.get("from", ""))
            name = str(users.get(sender, {}).get("name") or sender)
            try:
                photo = self.app.avatar_photo(name, 28)  # mesajı gönderenin profil resmi
                self._dm_photos.append(photo)
                self.dm.image_create("end", image=photo, align="center", padx=4)
            except tk.TclError:
                pass
            stamp = datetime.fromtimestamp(float(m.get("ts", time.time()))).strftime("%H:%M")
            self.dm.insert("end", name, ("hdr", "me") if sender == me else ("hdr",))
            self.dm.insert("end", f"   {stamp}\n", "time")
            body = str(m.get("text", "")).replace("\\r\\n", "\n").replace("\\n", "\n").strip()
            self.dm.insert("end", body + "\n", "body")
        self.dm.configure(state="disabled")
        self.dm.see("end")

    def send_dm(self) -> None:
        if not self.selected:
            return msgbox(self.app, "Bilgi", "Önce bir arkadaş seç.")
        txt = self.dm_text.get().strip()
        if not txt:
            return
        try:
            self.app.social.send(self._me(), self.selected, txt)
        except ValueError as exc:
            return msgbox(self.app, "Mesaj gönderilemedi", str(exc))
        self.dm_text.set("")
        self._load_dm()
        self.dm_entry.focus_set()


class SupportView(View):
    """Kullanıcı destek merkezi: talep oluşturma, geçmiş ve yönetici yanıtlarını görme."""
    def __init__(self, app, master):
        super().__init__(app, master)
        self.kind = tk.StringVar(value="Öneri")
        self.priority = tk.StringVar(value="Normal")
        self.subject = tk.StringVar()
        self.result = None
        self.history = None
        self._build()

    def _build(self):
        outer = tk.Frame(self, bg=BG)
        outer.pack(fill="both", expand=True, padx=30, pady=24)
        head = tk.Frame(outer, bg=BG)
        head.pack(fill="x", pady=(0, 16))
        label(head, "SİZOUSE DESTEK MERKEZİ", 20, True, color=TEXT).pack(anchor="w")
        label(head, "Öneri, şikâyet, hata, hesap, oyun ve ödeme konularında talep oluştur.",
              9, color=MUTED).pack(anchor="w", pady=(4, 0))
        body = tk.Frame(outer, bg=BG)
        body.pack(fill="both", expand=True)
        form = tk.Frame(body, bg=PANEL, padx=22, pady=18,
                        highlightthickness=1, highlightbackground=LINE)
        form.pack(side="left", fill="both", expand=True, padx=(0, 12))
        label(form, "YENİ DESTEK TALEBİ", 12, True, color=ACCENT_H).pack(anchor="w", pady=(0, 12))

        label(form, "Talep türü", 9, True, color=MUTED).pack(anchor="w")
        kinds = tk.Frame(form, bg=PANEL); kinds.pack(fill="x", pady=(5, 12))
        for val in ("Öneri", "Şikâyet", "Hata bildirimi", "Hesap / giriş", "Oyun / uygulama", "Ödeme / bakiye", "Diğer"):
            make_radio(kinds, val, self.kind, val).pack(side="left", padx=(0, 8), pady=3)

        label(form, "Konu başlığı", 9, True, color=MUTED).pack(anchor="w")
        make_entry(form, self.subject, 60).pack(fill="x", ipady=6, pady=(4, 10))
        row = tk.Frame(form, bg=PANEL); row.pack(fill="x")
        label(row, "Öncelik", 9, True, color=MUTED).pack(side="left")
        ttk.Combobox(row, textvariable=self.priority, values=("Düşük", "Normal", "Yüksek", "Acil"),
                     state="readonly", width=14).pack(side="left", padx=10)
        label(form, "Açıklama (en az 10 karakter)", 9, True, color=MUTED).pack(anchor="w", pady=(12, 4))
        self.msg = tk.Text(form, height=9, bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                           bd=0, wrap="word", font=(FONT, 10), padx=10, pady=8)
        self.msg.pack(fill="both", expand=True)
        self.result = label(form, "", 9, color=OK)
        self.result.pack(anchor="w", pady=(8, 0))
        Btn(form, "TALEBİ GÖNDER", self.submit, size=10, pady=9).pack(anchor="e", pady=(8, 0))

        side = tk.Frame(body, bg=PANEL, width=360, padx=16, pady=16,
                        highlightthickness=1, highlightbackground=LINE)
        side.pack(side="right", fill="both")
        side.pack_propagate(False)
        label(side, "TALEPLERİM", 12, True, color=ACCENT_H).pack(anchor="w")
        label(side, "Gönderdiğin bildirimlerin durumunu ve yanıtları burada görürsün.",
              8, color=MUTED, wraplength=320, justify="left").pack(anchor="w", pady=(4, 10))
        self.history = tk.Frame(side, bg=PANEL)
        self.history.pack(fill="both", expand=True)
        self.refresh()

    def on_show(self, **kw):
        self.refresh()

    def refresh(self):
        if self.history is None:
            return
        for w in self.history.winfo_children():
            w.destroy()
        session = self.app.sess.current
        user = session.name if session else ""
        tickets = [t for t in self.app.social.data.get("tickets", [])
                   if str(t.get("user", "")).casefold() == user.casefold()]
        for item in reversed(tickets[-30:]):
            card = tk.Frame(self.history, bg=PANEL2, padx=10, pady=9)
            card.pack(fill="x", pady=4)
            color = OK if item.get("status") in ("Çözüldü", "Yanıtlandı") else WARN
            label(card, item.get("subject") or item.get("kind", "Destek talebi"),
                  9, True, color=TEXT, bg=PANEL2).pack(anchor="w")
            label(card, f"{item.get('kind','')} · {item.get('priority','Normal')} · {item.get('status','Yeni')}",
                  8, color=color, bg=PANEL2).pack(anchor="w", pady=(3, 0))
            if item.get("reply"):
                label(card, "Destek yanıtı: " + item["reply"], 8, color=ACCENT_H,
                      bg=PANEL2, wraplength=300, justify="left").pack(anchor="w", pady=(5, 0))
        if not tickets:
            label(self.history, "Henüz destek talebin yok.", 9, color=MUTED, bg=PANEL).pack(anchor="w", pady=12)

    def submit(self):
        subject = self.subject.get().strip()
        text = self.msg.get("1.0", "end").strip()
        if len(subject) < 3:
            return msgbox(self.app, "Eksik bilgi", "Lütfen en az 3 karakterlik bir konu başlığı yaz.")
        if len(text) < 10:
            return msgbox(self.app, "Eksik bilgi", "Lütfen sorunu veya önerini en az 10 karakterle açıkla.")
        session = self.app.sess.current
        if not session or session.role == "guest":
            return msgbox(self.app, "Üyelik gerekli", "Destek talebi göndermek için üye hesabıyla giriş yapmalısın.")
        self.app.social.ticket(session.name, self.kind.get(), text, subject, self.priority.get())
        self.subject.set("")
        self.msg.delete("1.0", "end")
        self.result.configure(text="✓ Talebin kaydedildi. Destek geçmişinden durumunu takip edebilirsin.", fg=OK)
        self.refresh()


class PagedCommentList(CommentList):
    """Sayfalı yorum listesi: sayfa 1 en yeni yorumları gösterir; düzenle/sil sonrası aynı sayfada kalır."""
    PER_PAGE = 10
    EMPTY_CENTER = False   # True: "Henüz yorum yok." ortada, geniş boşlukla
    FULL_H = 220

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.page = 0
        self.show_all = False

    def total_pages(self, n: int) -> int:
        return 1 if self.show_all else max(1, -(-n // self.PER_PAGE))

    def _slice(self, comments: list) -> list:
        if self.show_all:
            return comments
        n = len(comments)
        self.page = max(0, min(self.page, self.total_pages(n) - 1))
        end = n - self.page * self.PER_PAGE
        return comments[max(0, end - self.PER_PAGE):end]

    def load(self, profile: str) -> None:
        self._profile = profile
        comments = self.app.social.comments(profile)
        if not comments:  # boş durum: ortalanmış "Henüz yorum yok."
            try:
                self._destroy_friend_hover()
            except tk.TclError:
                pass
            for w in self.inner.winfo_children():
                w.destroy()
            if self.EMPTY_CENTER:
                label(self.inner, self._empty, 9, color="#8b93ab", bg=self._bg).pack(pady=30)
                self.canvas.configure(height=90)
            else:
                label(self.inner, self._empty, 9, color=MUTED, bg=self._bg).pack(anchor="w", padx=10, pady=12)
                self.canvas.configure(height=60)
            return
        self.canvas.configure(height=self.FULL_H)
        self.set(self._slice(comments), profile)

    def _reload(self) -> None:
        if getattr(self, "_profile", None) is not None:
            self.load(self._profile)


class BannerComments(tk.Frame):
    """Mavi başlık bantlı yorum bölümü (genel profil tasarımı): 'Yorumlar' bandı + ‹ 1 › sayfalama,
    avatarlı 'Yorum ekle' kutusu + GÖNDER, altında sayfalı yorum listesi.
    API: set(comments, profile) · get_text() · clear(). Gönder'e basınca / Enter'da on_send() çağrılır."""
    BANNER, INPUT, BLUE, SUB, PALE = "#14296b", "#0d1322", "#2472ff", "#8b93ab", "#c9d6f0"

    def __init__(self, master, app: "App", on_send, height: int = 260, bg: str = PANEL):
        super().__init__(master, bg=bg)
        self.app, self.on_send, self._bg = app, on_send, bg
        self._profile: Optional[str] = None
        self._placeholder = True
        banner = tk.Frame(self, bg=self.BANNER, padx=17, pady=14)
        banner.pack(fill="x")
        left = tk.Frame(banner, bg=self.BANNER)
        left.pack(side="left")
        label(left, "Yorumlar", 12, True, color="white", bg=self.BANNER).pack(anchor="w")
        self.all_lb = label(left, "", 8, color=self.PALE, bg=self.BANNER, cursor="hand2")
        self.all_lb.pack(anchor="w", pady=(10, 0))
        self.all_lb.bind("<Button-1>", lambda e: self._toggle_all())
        pager = tk.Frame(banner, bg=self.BANNER)
        pager.pack(side="right")
        self.prev_lb = label(pager, "‹", 11, True, color=self.SUB, bg=self.BANNER, cursor="hand2")
        self.prev_lb.pack(side="left", padx=8)
        self.page_lb = label(pager, "1", 10, True, color=self.PALE, bg=self.BANNER)
        self.page_lb.pack(side="left", padx=6)
        self.next_lb = label(pager, "›", 11, True, color=self.SUB, bg=self.BANNER, cursor="hand2")
        self.next_lb.pack(side="left", padx=8)
        self.prev_lb.bind("<Button-1>", lambda e: self._go(1))   # eski sayfa
        self.next_lb.bind("<Button-1>", lambda e: self._go(-1))  # yeni sayfa

        cur = app.sess.current
        self.can_comment = bool(cur and cur.role != "guest")
        if self.can_comment:
            add = tk.Frame(self, bg=bg)
            add.pack(fill="x", pady=(18, 0), padx=14)
            self.me_av = tk.Label(add, bg=bg, bd=0, image=app.avatar_photo(cur.name, 36))
            self.me_av.pack(side="left", padx=(0, 6))
            self.var = tk.StringVar(value="Yorum ekle")
            self.entry = tk.Entry(add, textvariable=self.var, bg=self.INPUT, fg=self.SUB, insertbackground="white",
                                  relief="flat", font=(FONT, 11, "italic"), highlightthickness=1,
                                  highlightbackground=self.INPUT, highlightcolor=self.BLUE)
            self.entry.pack(side="left", fill="x", expand=True, ipady=10, padx=(4, 8))
            self.entry.bind("<FocusIn>", self._focus_in)
            self.entry.bind("<FocusOut>", self._focus_out)
            self.entry.bind("<Return>", lambda e: (self._send(), "break")[1])
            send = Btn(add, "GÖNDER", self._send, size=9, pady=8, padx=20)
            send._colors = (self.BLUE, "#3a82ff", "#1c5fd6")
            send.configure(bg=self.BLUE)
            send.pack(side="left")

        self.list = PagedCommentList(self, app, height=height, bg=bg, empty="Henüz yorum yok.")
        self.list.EMPTY_CENTER = True
        self.list.FULL_H = height
        self.list.pack(fill="x", pady=(10, 0))
        self._load()

    # ---- giriş kutusu
    def _focus_in(self, _e=None) -> None:
        if self._placeholder:
            self._placeholder = False
            self.var.set("")
            self.entry.configure(fg="white", font=(FONT, 11))

    def _focus_out(self, _e=None) -> None:
        if not self.var.get().strip():
            self._placeholder = True
            self.var.set("Yorum ekle")
            self.entry.configure(fg=self.SUB, font=(FONT, 11, "italic"))

    def get_text(self) -> str:
        return "" if (not self.can_comment or self._placeholder) else self.var.get().strip()

    def clear(self) -> None:
        if not self.can_comment:
            return
        self.var.set("")
        self._placeholder = False
        if self.focus_get() is not self.entry:
            self._focus_out()

    def _send(self) -> None:
        if self.get_text():
            self.on_send()

    # ---- liste / sayfalama
    def set(self, comments: list, profile: Optional[str] = None) -> None:
        if profile != self._profile:
            self.list.page, self.list.show_all = 0, False
        self._profile = profile
        self._load()

    def _go(self, step: int) -> None:
        n = len(self.app.social.comments(self._profile)) if self._profile else 0
        self.list.show_all = False
        self.list.page = max(0, min(self.list.page + step, self.list.total_pages(n) - 1))
        self._load()

    def _toggle_all(self) -> None:
        self.list.show_all = not self.list.show_all
        self.list.page = 0
        self._load()

    def _load(self) -> None:
        n = len(self.app.social.comments(self._profile)) if self._profile else 0
        self.list.load(self._profile) if self._profile else self.list.load("")
        pages = self.list.total_pages(n)
        self.page_lb.configure(text=str(self.list.page + 1))
        self.prev_lb.configure(fg=self.SUB if self.list.page + 1 >= pages else "white")
        self.next_lb.configure(fg=self.SUB if self.list.page == 0 else "white")
        self.all_lb.configure(text=f"Tüm yorumları görüntüle ({n} yorum)" if not self.list.show_all
                              else f"Sayfalara böl ({n} yorum)")


class PublicProfileWindow(tk.Toplevel):
    """Bir kullanıcının herkese açık profili: üstte küçük kimlik şeridi, altında büyük profil resmi,
    oynadığı oyunlar ve sayfalı yorumlar. Koyu, sade ve Steam benzeri görünüm."""

    BG = "#05070d"
    HEAD = "#0a101e"
    PANEL = "#080b13"
    BORDER = "#171e30"
    BANNER = "#14296b"
    INPUT = "#0d1322"
    BLUE = "#2472ff"
    SUB = "#8b93ab"
    SECTION = "#8c94b0"
    ORANGE = "#f5a623"
    GREEN = "#35d07f"

    def __init__(self, app: "App", key: str, master=None):
        super().__init__(master or app)
        self.app, self.key = app, key
        self._photos: list = []
        self._game_photos: list = []
        self._tick_sig = None
        user = app.users.users.get(key, {})
        self.title(f"{user.get('name', key)} - Profil")
        self.configure(bg=self.BG)
        self.geometry("980x640")
        self.minsize(720, 520)
        dark_titlebar(self)
        self.protocol("WM_DELETE_WINDOW", self._close)

        # ---- üst kimlik şeridi
        self.head = tk.Frame(self, bg=self.HEAD, height=84)
        self.head.pack(fill="x")
        self.head.pack_propagate(False)
        self.h_av = tk.Label(self.head, bg=self.HEAD, bd=0)
        self.h_av.pack(side="left", padx=(32, 20), pady=16)
        hi = tk.Frame(self.head, bg=self.HEAD)
        hi.pack(side="left")
        self.h_name = label(hi, "", 12, True, color="white", bg=self.HEAD)
        self.h_name.pack(anchor="w")
        self.h_state = label(hi, "", 8, bg=self.HEAD)
        self.h_state.pack(anchor="w", pady=(3, 0))

        # ---- kaydırmalı içerik
        self.sf = ScrollFrame(self, bg=self.BG)
        self.sf.pack(fill="both", expand=True, padx=(10, 0))
        body = self.sf.inner
        body.configure(padx=24, pady=20)

        hero = tk.Frame(body, bg=self.BG)
        hero.pack(fill="x")
        self.b_av = tk.Label(hero, bg=self.BG, bd=0)
        self.b_av.pack(side="left", padx=(2, 24))
        hi2 = tk.Frame(hero, bg=self.BG)
        hi2.pack(side="left", anchor="center")
        self.b_name = label(hi2, "", 20, True, color="white", bg=self.BG)
        self.b_name.pack(anchor="w")
        self.b_role = label(hi2, "", 9, color=self.SUB, bg=self.BG)
        self.b_role.pack(anchor="w", pady=(8, 0))
        self.b_state = label(hi2, "", 9, bg=self.BG)
        self.b_state.pack(anchor="w", pady=(14, 0))

        label(body, "OYNADIĞI OYUNLAR", 9, True, color=self.SECTION, bg=self.BG).pack(anchor="w", padx=3, pady=(26, 8))
        self.games = tk.Frame(body, bg=self.BG)
        self.games.pack(fill="x")

        # ---- profil yorumları: "PROFİL YORUMLARI" panelinin (Profilim) birebir aynısı
        cur = app.sess.current
        self.can_comment = bool(cur and cur.role != "guest")
        self._placeholder = False
        cbox = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground=LINE, padx=14, pady=10)
        cbox.pack(fill="x", pady=(26, 0))
        head = tk.Frame(cbox, bg=PANEL)
        head.pack(fill="x", pady=(0, 6))
        label(head, "PROFİL YORUMLARI", 10, True, color=ACCENT_H, bg=PANEL).pack(side="left")
        pager = tk.Frame(head, bg=PANEL)
        pager.pack(side="right")
        self.prev_lb = label(pager, "‹", 11, True, color=MUTED, bg=PANEL, cursor="hand2")
        self.prev_lb.pack(side="left", padx=6)
        self.page_lb = label(pager, "1", 9, True, color=ACCENT_H, bg=PANEL)
        self.page_lb.pack(side="left", padx=4)
        self.next_lb = label(pager, "›", 11, True, color=MUTED, bg=PANEL, cursor="hand2")
        self.next_lb.pack(side="left", padx=6)
        self.prev_lb.bind("<Button-1>", lambda e: self._go(1))   # eski sayfa
        self.next_lb.bind("<Button-1>", lambda e: self._go(-1))  # yeni sayfa
        self.all_lb = label(head, "", 8, color=MUTED, bg=PANEL, cursor="hand2")
        self.all_lb.pack(side="right", padx=(0, 14))
        self.all_lb.bind("<Button-1>", lambda e: self._toggle_all())

        self.list = PagedCommentList(cbox, app, height=220, bg=PANEL2, empty="Henüz profil yorumu yok.")
        self.list.pack(fill="x")

        if self.can_comment:
            crow = tk.Frame(cbox, bg=PANEL)
            crow.pack(fill="x", pady=(8, 0))
            self.v_comment = tk.StringVar()
            self.entry = make_entry(crow, self.v_comment, 60)
            self.entry.pack(side="left", fill="x", expand=True, ipady=5)
            self.entry.bind("<Return>", lambda e: (self._send(), "break")[1])
            Btn(crow, "YORUM EKLE", self._send, size=9).pack(side="left", padx=(8, 0))

        self.refresh()
        self.after(2500, self._tick)

    # ------------------------------------------------------------------ yer tutucu / gönderme
    def _focus_in(self, _e=None) -> None:
        if self._placeholder:
            self._placeholder = False
            self.v_comment.set("")
            self.entry.configure(fg="white", font=(FONT, 11))

    def _focus_out(self, _e=None) -> None:
        if not self.v_comment.get().strip():
            self._placeholder = True
            self.v_comment.set("Yorum ekle")
            self.entry.configure(fg=self.SUB, font=(FONT, 11, "italic"))

    def _send(self) -> None:
        if self._placeholder:
            return
        cur = self.app.sess.current
        if not cur or cur.role == "guest":
            return
        try:
            self.app.social.comment(cur.key, self.key, self.v_comment.get())
        except ValueError as exc:
            return msgbox(self, "Yorum", str(exc))
        self.v_comment.set("")
        self.list.page = 0
        self._load_comments()
        self.entry.focus_set()

    # ------------------------------------------------------------------ sayfalama
    def _go(self, step: int) -> None:
        """step=+1 eski yorumlara, -1 yeni yorumlara."""
        n = len(self.app.social.comments(self.key))
        self.list.show_all = False
        self.list.page = max(0, min(self.list.page + step, self.list.total_pages(n) - 1))
        self._load_comments()

    def _toggle_all(self) -> None:
        self.list.show_all = not self.list.show_all
        self.list.page = 0
        self._load_comments()

    def _load_comments(self) -> None:
        n = len(self.app.social.comments(self.key))
        self.list.load(self.key)
        pages = self.list.total_pages(n)
        self.page_lb.configure(text=str(self.list.page + 1))
        self.prev_lb.configure(fg=MUTED if self.list.page + 1 >= pages else ACCENT_H)
        self.next_lb.configure(fg=MUTED if self.list.page == 0 else ACCENT_H)
        self.all_lb.configure(text=f"Tüm yorumları görüntüle ({n} yorum)" if not self.list.show_all
                              else f"Sayfalara böl ({n} yorum)")
        self._tick_sig_comments = n

    # ------------------------------------------------------------------ içerik
    def _playing(self, user: dict) -> list:
        """Şu an oynanan oyunlar: kendi hesabında çalışan oyunlar; başkasında son dakikada etkinlik."""
        cur = self.app.sess.current
        out = []
        stats = user.get("game_stats", {}) if isinstance(user.get("game_stats"), dict) else {}
        for it in self.app.lib.items:
            if cur and cur.key == self.key:
                if is_running(it.id):
                    out.append(it)
            else:
                last = float((stats.get(it.id) or {}).get("last_played", 0) or 0)
                if last and time.time() - last < 120 and presence_of(user) != "Çevrimdışı":
                    out.append(it)
        return out

    def _state(self, user: dict) -> tuple[str, str]:
        cur = self.app.sess.current
        st = (getattr(self.app, "presence", "Çevrimiçi") if cur and cur.key == self.key else presence_of(user))
        if st == "Gizli" and not (cur and cur.key == self.key):
            st = "Çevrimdışı"
        return st, PRESENCE_COLORS.get(st, MUTED)

    def refresh(self) -> None:
        user = self.app.users.users.get(self.key)
        if not user:
            return self._close()
        name = str(user.get("name") or self.key)
        st, color = self._state(user)
        playing = self._playing(user)
        sig = (name, st, tuple(i.id for i in playing), str(self.app.users.avatar_file(self.key) or ""),
               tuple(sorted((k, int((v or {}).get("playtime", 0) or 0) // 60) for k, v in
                            (user.get("game_stats") or {}).items())) if isinstance(user.get("game_stats"), dict) else ())
        if sig != self._tick_sig:
            self._tick_sig = sig
            self._photos = []
            ph = self.app.avatar_photo(name, 52)
            self._photos.append(ph)
            self.h_av.configure(image=ph)
            big = self.app.avatar_photo(name, 96)
            self._photos.append(big)
            self.b_av.configure(image=big)
            self.title(f"{name} - Profil")
            self.h_name.configure(text=name)
            self.h_state.configure(text=f"● {presence_label(st)}", fg=color)
            self.b_name.configure(text=name)
            self.b_role.configure(text="Yönetici" if user.get("role") == "admin" else "Üye")
            if playing:
                self.b_state.configure(text="● Oynuyor: " + ", ".join(i.name for i in playing[:2]), fg=self.ORANGE)
            else:
                extra = ("  ·  " + last_online_text(user)) if st == "Çevrimdışı" else ""
                self.b_state.configure(text=f"● {presence_label(st)}{extra}", fg=color)
            self._draw_games(user, {i.id for i in playing})
            cur = self.app.sess.current
            if self.can_comment and cur:
                me_name = self.app.users.users.get(cur.key, {}).get("name") or cur.name
                mp = self.app.avatar_photo(str(me_name), 40)
                self._photos.append(mp)
                self.me_av.configure(image=mp)
        csig = tuple((c.get("id"), c.get("text"), c.get("edited"), c.get("author")) for c in self.app.social.comments(self.key))
        if csig != getattr(self, "_csig", None):  # yorumlar değişmediyse listeyi yeniden çizme (kaydırma/yanıp sönme olmasın)
            self._csig = csig
            self._load_comments()

    def _draw_games(self, user: dict, playing_ids: set) -> None:
        for w in self.games.winfo_children():
            w.destroy()
        self._game_photos = []
        stats = user.get("game_stats", {}) if isinstance(user.get("game_stats"), dict) else {}
        rows = []
        for it in self.app.lib.items:
            stat = stats.get(it.id) or {}
            last = float(stat.get("last_played", 0) or 0)
            if last or it.id in playing_ids:
                rows.append((it.id in playing_ids, last, it, stat))
        rows.sort(key=lambda r: (not r[0], -r[1]))
        if not rows:
            label(self.games, "Henüz oyun etkinliği yok.", 9, color=self.SUB, bg=self.BG).pack(anchor="w", padx=3, pady=4)
            return
        for now, last, it, stat in rows[:6]:
            row = tk.Frame(self.games, bg=self.PANEL, highlightthickness=1, highlightbackground=self.BORDER,
                           height=60, padx=14)
            row.pack(fill="x", pady=(0, 6))
            row.pack_propagate(False)
            try:
                ph = self.app.images.round_tile(it, 44)
                self._game_photos.append(ph)
                tk.Label(row, image=ph, bg=self.PANEL, bd=0).pack(side="left", padx=(0, 14))
            except Exception:  # noqa: BLE001
                pass
            col = tk.Frame(row, bg=self.PANEL)
            col.pack(side="left", fill="y", pady=10)
            label(col, it.name, 11, True, color="white", bg=self.PANEL).pack(anchor="w")
            if now:
                label(col, "● Şu an oynuyor", 8, color=self.GREEN, bg=self.PANEL).pack(anchor="w", pady=(3, 0))
            else:
                pt = int(stat.get("playtime", 0) or 0)
                txt = "Son oynama: " + fmt_ago(last) + (f"  ·  Toplam {fmt_duration(pt)}" if pt else "")
                label(col, txt, 8, color=self.SUB, bg=self.PANEL).pack(anchor="w", pady=(3, 0))

    def _tick(self) -> None:
        try:
            if not self.winfo_exists():
                return
            self.refresh()
            self.after(2500, self._tick)
        except tk.TclError:
            pass

    def _close(self) -> None:
        try:
            self.app._public_profiles.pop(self.key, None)
        except AttributeError:
            pass
        self.destroy()




class CommunityView(View):
    """Steam benzeri Topluluk merkezi; tüm alt bölümler aynı ana içerik alanında açılır."""
    SECTIONS = [
        ("all", "Tümü"), ("screenshots", "Ekran Görüntüleri"), ("art", "Çizimler"),
        ("videos", "Videolar"), ("news", "Haberler"), ("reviews", "İncelemeler"),
    ]

    def __init__(self, app, master):
        super().__init__(app, master)
        self.section = "all"
        self.profile_key = None
        self._build_shell()

    def _build_shell(self):
        self.configure(bg=BG)
        self.head = tk.Frame(self, bg=BG, padx=24, pady=18)
        self.head.pack(fill="x")
        label(self.head, "Topluluk", 22, True, color="#ffffff", bg=BG).pack(anchor="w")
        label(self.head, "Oyunlardan ekran görüntüleri, çizimler, haberler ve oyuncu incelemeleri.",
              10, color=MUTED, bg=BG).pack(anchor="w", pady=(4, 12))
        self.tabs = tk.Frame(self.head, bg=BG)
        self.tabs.pack(fill="x")
        self.body = ScrollFrame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=24, pady=(0, 14))

    def on_show(self, profile_key=None, section=None, **kw):
        self.profile_key = profile_key if profile_key in self.app.users.users else None
        if section in dict(self.SECTIONS):
            self.section = section
        self._render()

    def _render(self):
        for w in self.tabs.winfo_children():
            w.destroy()
        for w in self.body.inner.winfo_children():
            w.destroy()
        if self.profile_key:
            Btn(self.tabs, "← TOPLULUĞA DÖN", lambda: self.app.show("community"), kind="ghost", size=9,
                padx=12, pady=6).pack(side="left", padx=(0, 12))
            u = self.app.users.users[self.profile_key]
            label(self.tabs, f"{u.get('name', self.profile_key)} · Topluluk Profili", 11, True,
                  color=ACCENT_H, bg=BG).pack(side="left", pady=7)
            self._render_user_profile(self.body.inner, self.profile_key)
            return
        for key, title in self.SECTIONS:
            selected = key == self.section
            Btn(self.tabs, title, lambda k=key: self._pick(k),
                kind="primary" if selected else "ghost", size=9, padx=10, pady=6).pack(side="left", padx=(0, 5))
        self._render_feed(self.body.inner, self.section)

    def _pick(self, key):
        self.section = key
        self._render()

    def _card(self, parent, title, subtitle="", body=""):
        card = tk.Frame(parent, bg="#172331", padx=14, pady=11,
                        highlightthickness=1, highlightbackground=LINE)
        card.pack(fill="x", pady=(0, 9))
        label(card, title, 11, True, color=ACCENT_H, bg="#172331").pack(anchor="w")
        if subtitle:
            label(card, subtitle, 8, color=MUTED, bg="#172331").pack(anchor="w", pady=(3, 0))
        if body:
            label(card, body, 10, color=TEXT, bg="#172331", wraplength=850, justify="left").pack(anchor="w", pady=(7, 0))
        return card

    def _render_feed(self, parent, section):
        a = self.app
        entries = []
        if section in ("all", "screenshots", "art"):
            from .social import screenshot_items, showcase_items
            for key, user in a.users.users.items():
                uname = user.get("name", key)
                if section in ("all", "screenshots"):
                    for item in a.lib.items:
                        for shot in screenshot_items(user, item.id):
                            entries.append((float(shot.get("ts", 0) or 0), "screenshots",
                                            f"{uname} · {item.name}", "Ekran görüntüsü paylaştı."))
                if section in ("all", "art"):
                    for art in showcase_items(user):
                        entries.append((float(art.get("ts", 0) or 0), "art",
                                        f"{uname} · Topluluk çizimi", str(art.get("caption", "") or "Vitrinine yeni bir görsel ekledi.")))
        if section in ("all", "reviews"):
            for item in a.lib.items:
                for author, rv in a.reviews.for_game(item.id):
                    uname = a.users.users.get(author, {}).get("name", rv.get("name", author))
                    entries.append((float(rv.get("ts", 0) or 0), "reviews",
                                    f"{uname} · {item.name}", ("Tavsiye Ediliyor" if rv.get("rec") else "Tavsiye Edilmiyor") + (f" · {rv.get('text','')}" if rv.get("text") else "")))
        if section in ("all", "news"):
            try:
                a.announcements.reload_if_changed()
                for news in a.announcements.all():
                    entries.append((float(news.get("ts", 0) or 0), "news",
                                    str(news.get("title", "Sizouse Haberleri")),
                                    str(news.get("body", news.get("text", "")))))
            except Exception:
                pass
        if section == "videos":
            self._card(parent, "Henüz video paylaşımı yok", "Videolar", "Video paylaşımı için henüz bu sürümde bir yükleme altyapısı bulunmuyor.")
            return
        entries.sort(key=lambda x: x[0], reverse=True)
        if not entries:
            names = dict(self.SECTIONS)
            self._card(parent, f"{names[section]} bölümünde henüz içerik yok",
                       "Topluluk", "Paylaşımlar burada listelenecek.")
            return
        for ts, kind, title, body in entries[:100]:
            self._card(parent, title, f"{dict(self.SECTIONS).get(kind, 'Topluluk')} · {fmt_ago(ts) if ts else ''}", body)

    def _render_user_profile(self, parent, key):
        """Steam tarzı geniş topluluk profili; aynı ana uygulama görünümünde kalır."""
        from .social import screenshot_items, showcase_items
        user = self.app.users.users.get(key, {})
        self._community_photos = []

        # Geniş kapak / profil bandı
        # Kapak alanını ekranın tamamına yayma: görsel oranına uygun,
        # daha kompakt ve solda hizalı bir profil bandı kullan.
        hero_width, hero_height = 1200, 150
        hero = tk.Frame(parent, bg="#101923", width=hero_width, height=hero_height,
                        highlightthickness=1, highlightbackground=LINE)
        hero.pack(anchor="w", pady=(0, 12))
        hero.pack_propagate(False)
        banner = tk.Canvas(hero, bg="#101923", width=hero_width, height=hero_height,
                           bd=0, highlightthickness=0)
        banner.pack(fill="both", expand=True)
        banner_photo = None
        bg_path = user.get("profile_background")
        if bg_path and os.path.isfile(bg_path):
            try:
                from PIL import Image, ImageTk, ImageOps
                with Image.open(bg_path) as im:
                    im = ImageOps.fit(im.convert("RGB"), (hero_width, hero_height),
                                      method=Image.Resampling.LANCZOS)
                banner_photo = ImageTk.PhotoImage(im)
                self._community_photos.append(banner_photo)
                banner.create_image(0, 0, image=banner_photo, anchor="nw")
                banner.create_rectangle(0, 0, hero_width, hero_height, fill="#07111c",
                                        stipple="gray50", outline="")
            except Exception:
                banner_photo = None

        # avatar and details
        avatar = self.app.avatar_photo(user.get("name", key), 104)
        self._community_photos.append(avatar)
        banner.create_image(62, 75, image=avatar, anchor="center")
        banner.create_rectangle(9, 18, 115, 132, outline="#58b8e8", width=2)
        is_founder = bool(key.casefold() == "admin" and user.get("role", "admin") == "admin")
        name = user.get("name", key)
        banner.create_text(136, 18, anchor="nw", text=name,
                           fill="#ff4545" if is_founder else "#ffffff",
                           font=(FONT, 21, "bold"))
        if is_founder:
            banner.create_text(136, 50, anchor="nw", text="KURUCU",
                               fill="#ff4545", font=(FONT, 9, "bold"))
        state = presence_label(presence_of(user))
        banner.create_text(136, 75, anchor="nw", text="● " + state,
                           fill=PRESENCE_COLORS.get(state, MUTED),
                           font=(FONT, 9, "bold"))
        status = str(user.get("profile_status", "") or "")
        if status:
            banner.create_text(136, 98, anchor="nw", text=status[:80],
                               fill="#d8e0eb", font=(FONT, 9))
        level = user.get("level", user.get("seviye", 1))
        try:
            level = max(1, int(level))
        except (TypeError, ValueError):
            level = 1
        banner.create_text(1160, 18, anchor="ne", text="SEVİYE",
                           fill="#c4b5fd", font=(FONT, 9))
        banner.create_text(1160, 43, anchor="ne", text=f"{level:02d}",
                           fill="#d8c4ff", font=(FONT, 25, "bold"))

        # Banner ile aynı genişlikte, dengeli iki kolonlu profil alt alanı.
        # İçeriği pencerenin tamamına yaymak yerine banner genişliğinde tut.
        columns = tk.Frame(parent, bg=BG, width=1200)
        columns.pack(anchor="w", fill="none", pady=(0, 0))

        left = tk.Frame(columns, bg=BG, width=890)
        left.pack(side="left", fill="both", expand=False, padx=(0, 14))

        right = tk.Frame(columns, bg=BG, width=296)
        right.pack(side="right", fill="both", expand=False)

        label(left, "SON OYNANAN OYUNLAR", 10, True,
              color=ACCENT_H, bg=BG).pack(anchor="w", pady=(0, 7))

        stats = user.get("game_stats", {}) if isinstance(user.get("game_stats"), dict) else {}
        recent = []
        for item in self.app.lib.items:
            stat = stats.get(item.id, {}) if isinstance(stats.get(item.id), dict) else {}
            last = float(stat.get("last_played", 0) or 0)
            if last:
                recent.append((last, item, stat))
        recent.sort(key=lambda row: row[0], reverse=True)

        if not recent:
            empty = tk.Frame(left, bg=PANEL, padx=14, pady=15,
                             highlightthickness=1, highlightbackground=LINE)
            empty.pack(fill="x")
            label(empty, "Henüz oyun etkinliği yok.", 9,
                  color=MUTED, bg=PANEL).pack(anchor="w")
        for last_ts, item, stat in recent[:5]:
            row = tk.Frame(left, bg=PANEL2, padx=8, pady=6,
                           highlightthickness=1, highlightbackground=LINE)
            row.pack(fill="x", pady=(0, 5))
            try:
                # Yatay kapak görseli; boş görsel yerine uygulamanın oyun kapağı üreticisi.
                photo = self.app.images.cover(item, 164, 68)
                self._community_photos.append(photo)
                tk.Label(row, image=photo, bg=PANEL2, bd=0).pack(
                    side="left", padx=(0, 10))
            except Exception:
                pass
            detail = tk.Frame(row, bg=PANEL2)
            detail.pack(side="left", fill="both", expand=True, pady=2)
            label(detail, item.name, 10, True, color=TEXT, bg=PANEL2).pack(anchor="w")
            try:
                last_text = datetime.fromtimestamp(last_ts).strftime("%d %b %Y")
            except Exception:
                last_text = "—"
            label(detail,
                  f"Toplam oynama: {fmt_duration(int(stat.get('playtime', 0) or 0))}   ·   Son oynama: {last_text}",
                  8, color=MUTED, bg=PANEL2).pack(anchor="w", pady=(5, 0))
            nshots = len(screenshot_items(user, item.id))
            label(detail, f"▣  Ekran Görüntüleri  {nshots}", 8,
                  color=ACCENT_H, bg=PANEL2).pack(anchor="w", pady=(4, 0))

        # Arkadaş paneli banner genişliğine göre hizalanır; dar ve boş görünmez.
        friend_keys = self.app.social.friends(key)
        friend_header = tk.Frame(right, bg=BG)
        friend_header.pack(fill="x", pady=(0, 7))
        label(friend_header, "ARKADAŞLAR", 10, True,
              color=ACCENT_H, bg=BG).pack(side="left")
        count_badge = tk.Label(friend_header, text=str(len(friend_keys)),
                               fg="#dceeff", bg="#173b59",
                               font=(FONT, 8, "bold"), padx=7, pady=2)
        count_badge.pack(side="right")

        friends_box = tk.Frame(right, bg=PANEL, padx=8, pady=7,
                               highlightthickness=1, highlightbackground=LINE)
        friends_box.pack(fill="both", expand=True)
        if not friend_keys:
            label(friends_box, "Henüz arkadaş yok.", 8,
                  color=MUTED, bg=PANEL).pack(anchor="w", padx=5, pady=8)
        for friend_key in friend_keys[:10]:
            friend = self.app.users.users.get(friend_key, {})
            if not friend:
                continue
            friend_row = tk.Frame(friends_box, bg=PANEL2, cursor="hand2",
                                  padx=6, pady=5)
            friend_row.pack(fill="x", pady=2)
            fp = self.app.avatar_photo(friend.get("name", friend_key), 32)
            self._community_photos.append(fp)
            av = tk.Label(friend_row, image=fp, bg=PANEL2, bd=0, cursor="hand2")
            av.pack(side="left", padx=(0, 8))
            info = tk.Frame(friend_row, bg=PANEL2, cursor="hand2")
            info.pack(side="left", fill="x", expand=True)
            label(info, friend.get("name", friend_key), 9, True,
                  color=TEXT, bg=PANEL2).pack(anchor="w")
            fs = presence_label(presence_of(friend))
            label(info, fs, 8, color=PRESENCE_COLORS.get(fs, MUTED),
                  bg=PANEL2).pack(anchor="w", pady=(2, 0))
            badge = tk.Label(friend_row,
                             text=str(friend.get("level", friend.get("seviye", 1))),
                             fg="#E7C5FF", bg="#171326", font=(FONT, 8, "bold"),
                             padx=5, pady=1, highlightthickness=1,
                             highlightbackground="#A855F7")
            badge.pack(side="right", padx=(4, 0))
            for widget in (friend_row, av, info, badge):
                widget.bind("<Button-1>", lambda e, k=friend_key:
                            self.app.show("community", profile_key=k))

        # Topluluk içerikleri profilin altında ayrı kartlar halinde
        content_wrap = tk.Frame(parent, bg=BG)
        content_wrap.pack(fill="x", pady=(16, 0))
        content_tabs = tk.Frame(content_wrap, bg=BG)
        content_tabs.pack(fill="x", pady=(0, 9))
        label(content_tabs, "TOPLULUK İÇERİKLERİ", 10, True,
              color=ACCENT_H, bg=BG).pack(side="left")
        shots = []
        for item in self.app.lib.items:
            shots.extend((item.name, shot) for shot in screenshot_items(user, item.id))
        arts = showcase_items(user)
        reviews = []
        for item in self.app.lib.items:
            review = self.app.reviews.get(item.id, key)
            if review:
                reviews.append((item.name, review))
        comments = self.app.social.comments(key)

        sections = [
            (f"Ekran Görüntüleri · {len(shots)}",
             "\\n".join(f"• {game}: {shot.get('caption') or 'Ekran görüntüsü'}"
                         for game, shot in shots[-8:]) or "Henüz ekran görüntüsü paylaşılmamış."),
            (f"Çizimler ve Vitrin · {len(arts)}",
             "\\n".join(f"• {art.get('caption') or 'Topluluk görseli'}"
                         for art in arts[-8:]) or "Henüz çizim veya vitrin görseli yok."),
            (f"İncelemeler · {len(reviews)}",
             "\\n\\n".join(f"{game} · {'Tavsiye Ediliyor' if review.get('rec') else 'Tavsiye Edilmiyor'}\\n{review.get('text', '')}"
                              for game, review in reviews[-8:]) or "Henüz inceleme yazılmamış."),
            (f"Profil Yorumları · {len(comments)}",
             "\\n".join(f"• {self.app.users.users.get(c.get('author', ''), {}).get('name', c.get('author', ''))}: {c.get('text', '')}"
                         for c in comments[-8:]) or "Henüz profil yorumu yok.")
        ]
        for title, body in sections:
            self._card(content_wrap, title, body=body)


def _open_public_profile(self, key):
    """Kullanıcı profilini ayrı pencere yerine ana Topluluk görünümünde aç."""
    if key not in self.app.users.users:
        return
    try:
        self._hide_friend_hover()
    except Exception:
        pass
    self.app.show("community", profile_key=key)


ProfilePage._open_public_friend_profile = _open_public_profile  # eski büyük pencere yerine yeni tasarım

# Yorum listesi, ProfilePage'in arkadaş profil kartı (hover) ve profil penceresi yöntemlerini aynen kullanır.
for _name in ("_hide_friend_hover", "_close_friend_hover_if_outside", "_schedule_friend_hover_poll",
              "_destroy_friend_hover", "_show_friend_hover", "_create_friend_hover",
              "_cancel_friend_hover_close", "_open_public_friend_profile"):
    setattr(CommentList, _name, getattr(ProfilePage, _name))
    setattr(FriendsView, _name, getattr(ProfilePage, _name))
del _name


# =========================================================================== PREMIUM
class PremiumView(View):
    """Kurucu üyelik ve ücretli kullanıcı planları."""
    BG0 = "#0a1220"
    CARD0 = "#111f32"
    BLUE = "#36a7ff"
    GOLD = "#e6bd69"

    def __init__(self, app: "App", master):
        super().__init__(app, master)
        self.configure(bg=self.BG0)
        self._build()

    def _card(self, parent, title, subtitle, accent=None):
        accent = accent or self.BLUE
        box = tk.Frame(parent, bg=self.CARD0, highlightthickness=1,
                       highlightbackground="#263b55")
        tk.Frame(box, bg=accent, height=3).pack(fill="x")
        body = tk.Frame(box, bg=self.CARD0, padx=17, pady=15)
        body.pack(fill="both", expand=True)
        tk.Label(body, text=title, bg=self.CARD0, fg="#f4f8ff",
                 font=(FONT, 12, "bold")).pack(anchor="w")
        tk.Label(body, text=subtitle, bg=self.CARD0, fg="#9bb0ca",
                 font=(FONT, 9), justify="left", wraplength=330).pack(anchor="w", pady=(7, 0))
        return box, body

    def _build(self):
        founder = self._is_founder()
        outer = tk.Frame(self, bg=self.BG0)
        outer.pack(fill="both", expand=True, padx=28, pady=24)

        head = tk.Frame(outer, bg=self.BG0)
        head.pack(fill="x")
        tk.Label(head, text="SIZOUSE MEMBERSHIP", bg=self.BG0, fg="#8bb8e8",
                 font=(FONT, 9, "bold")).pack(anchor="w")
        tk.Label(head, text="PREMIUM EXPERIENCE", bg=self.BG0, fg="#ffffff",
                 font=(FONT, 25, "bold")).pack(anchor="w", pady=(4, 2))
        tk.Label(head, text="Kurucu ayrıcalıkları ve üyeler için Premium planları.",
                 bg=self.BG0, fg="#9bb0ca", font=(FONT, 10)).pack(anchor="w")

        hero_bg = "#182d43" if founder else "#122a45"
        hero = tk.Frame(outer, bg=hero_bg, highlightthickness=1,
                        highlightbackground=self.GOLD if founder else "#27608d")
        hero.pack(fill="x", pady=(20, 16))
        hi = tk.Frame(hero, bg=hero_bg, padx=24, pady=21)
        hi.pack(fill="x")
        left = tk.Frame(hi, bg=hero_bg)
        left.pack(side="left", fill="both", expand=True)
        if founder:
            tag, title, desc = ("✦  FOUNDER • KURUCU HESABI",
                                "Kurucu üyeliğin aktif.",
                                "Sizouse'un kurucu hesabı olarak Premium ayrıcalıkların açık.\nKurucu rozeti ve kurucu statüsü yalnızca bu hesaba tanımlıdır.")
            status_title, status_desc = "FOUNDER AKTİF", "Ücretsiz • Süresiz kurucu erişimi"
        else:
            tag, title, desc = ("✦  SIZOUSE PREMIUM",
                                "Premium'a yükselt.",
                                "Aylık veya yıllık üyelik seçerek Premium özelliklere erişebilirsin.\nKurucu üyelik satışa açık değildir; yalnızca kurucu hesabına özeldir.")
            status_title, status_desc = "ÜCRETSİZ PLAN", "Premium özellikler kilitli"
        tk.Label(left, text=tag, bg=hero_bg, fg=self.GOLD,
                 font=(FONT, 10, "bold")).pack(anchor="w")
        tk.Label(left, text=title, bg=hero_bg, fg="#ffffff",
                 font=(FONT, 22, "bold")).pack(anchor="w", pady=(8, 4))
        tk.Label(left, text=desc, bg=hero_bg, fg="#b3c9e2",
                 font=(FONT, 9), justify="left").pack(anchor="w")
        status = tk.Frame(hi, bg="#0d2036", padx=17, pady=13,
                          highlightthickness=1,
                          highlightbackground=self.GOLD if founder else "#315577")
        status.pack(side="right", padx=(18, 0))
        tk.Label(status, text="HESAP DURUMU", bg="#0d2036", fg="#89a8c9",
                 font=(FONT, 8, "bold")).pack()
        tk.Label(status, text=status_title, bg="#0d2036",
                 fg=self.GOLD if founder else "#ffffff",
                 font=(FONT, 12, "bold")).pack(pady=(5, 0))
        tk.Label(status, text=status_desc, bg="#0d2036", fg="#b5c8df",
                 font=(FONT, 8)).pack(pady=(4, 0))

        section = tk.Frame(outer, bg=self.BG0)
        section.pack(fill="x", pady=(2, 8))
        tk.Label(section, text="PREMIUM AYRICALIKLARI", bg=self.BG0,
                 fg="#ffffff", font=(FONT, 12, "bold")).pack(anchor="w", pady=(0, 10))
        grid = tk.Frame(section, bg=self.BG0)
        grid.pack(fill="x")
        items = [
            ("✦", "Özel profil çerçeveleri", "Neon, Aurora, Royal, Carbon ve kurucuya özel altın çerçeveler."),
            ("◈", "Gelişmiş profil vitrini", "Favori oyunlarını, rozetlerini ve başarılarını öne çıkar."),
            ("◎", "Genişletilmiş sosyal alan", "Gelişmiş arkadaş ve topluluk deneyimi için özel alanlar."),
            ("♫", "Özel bildirim deneyimi", "Bildirim görünümünü ve kişisel tercihlerini özelleştir."),
            ("▣", "Genişletilmiş medya alanı", "Profil görselleri ve vitrin içerikleri için ek seçenekler."),
            ("⚡", "Erken erişim", "Yeni Sizouse özelliklerine öncelikli erişim."),
            ("🏅", "Özel Premium rozeti", "Profilinde Premium üyelik rozetini göster."),
            ("🎨", "Profil renk paletleri", "Profil alanında farklı renk kombinasyonları kullan."),
            ("🖼", "Geniş profil galerisi", "Daha fazla profil görseli ve vitrin içeriği alanı."),
            ("🔔", "Gelişmiş durum seçenekleri", "Profil durumunu ve görünümünü daha ayrıntılı kişiselleştir."),
            ("🎮", "Oyun vitrini", "Öne çıkarmak istediğin oyunları profilinde sergile."),
            ("✧", "Özel kurucu ayrıcalıkları", "Kurucu hesabına özel Founder etiketi ve altın görünüm."),
        ]
        for i, (ico, title, desc) in enumerate(items):
            card, body = self._card(grid, title, desc, self.GOLD if founder else self.BLUE)
            card.grid(row=i // 4, column=i % 4, sticky="nsew", padx=5, pady=5)
            tk.Label(body, text=ico, bg=self.CARD0,
                     fg=self.GOLD if founder else self.BLUE,
                     font=(FONT, 19, "bold")).pack(anchor="w", pady=(0, 7))
            tk.Label(body, text="KURUCUN İÇİN AÇIK" if founder else "PREMIUM ÜYELİK GEREKLİ",
                     bg=self.CARD0, fg=self.GOLD if founder else "#7893b3",
                     font=(FONT, 8, "bold")).pack(anchor="w")
        for col in range(4):
            grid.grid_columnconfigure(col, weight=1, uniform="premium")

        plans = tk.Frame(outer, bg=self.BG0)
        plans.pack(fill="x", pady=(12, 0))
        tk.Label(plans, text="ÜYELİK PLANLARI", bg=self.BG0,
                 fg="#ffffff", font=(FONT, 12, "bold")).pack(anchor="w", pady=(0, 9))
        row = tk.Frame(plans, bg=self.BG0)
        row.pack(fill="x")

        # Founder is not a purchasable plan. It is granted only to the configured founder account.
        founder_card, founder_body = self._card(
            row, "FOUNDER • KURUCU", "Satışa kapalı • Yalnızca Sizouse kurucusuna özel", self.GOLD)
        founder_card.pack(side="left", fill="both", expand=True, padx=5)
        tk.Label(founder_body, text="ÖZEL ERİŞİM", bg=self.CARD0, fg=self.GOLD,
                 font=(FONT, 14, "bold")).pack(anchor="w", pady=(9, 4))
        tk.Label(founder_body, text="Kurucu hesabında otomatik etkin." if founder
                 else "Bu üyelik yalnızca kurucu hesabına tanımlıdır.",
                 bg=self.CARD0, fg="#a9bdd5", font=(FONT, 8)).pack(anchor="w")

        for title, subtitle, accent in (
            ("PREMIUM AYLIK", "Ücretli üyelik • Aylık ödeme", self.BLUE),
            ("PREMIUM YILLIK", "Ücretli üyelik • Yıllık ödeme", "#9c8cff"),
        ):
            card, body = self._card(row, title, subtitle, accent)
            card.pack(side="left", fill="both", expand=True, padx=5)
            tk.Label(body, text="SATIN ALMA", bg=self.CARD0, fg=accent,
                     font=(FONT, 14, "bold")).pack(anchor="w", pady=(9, 4))
            tk.Label(body, text="Ödeme altyapısı bağlanınca açılacak.",
                     bg=self.CARD0, fg="#a9bdd5", font=(FONT, 8)).pack(anchor="w")
            Btn(body, "ÖDEME ALTYAPISI BEKLENİYOR",
                lambda: self._payment_notice(), kind="ghost",
                size=8, padx=10, pady=7).pack(anchor="w", pady=(10, 0))

        footer = tk.Frame(outer, bg=self.BG0)
        footer.pack(fill="x", pady=(15, 0))
        note = ("Kurucu erişimi yönetici rolü ve kurucu hesap adıyla kontrol edilir. "
                "Diğer kullanıcılar ücretli aylık/yıllık planlara tabidir. "
                "Gerçek tahsilat için ödeme sağlayıcısı ve sunucu taraflı lisans doğrulaması gerekir.")
        tk.Label(footer, text=note, bg=self.BG0, fg="#829ab7",
                 font=(FONT, 8), wraplength=950, justify="left").pack(anchor="w")

    def _payment_notice(self):
        msgbox(self, "Ödeme sistemi",
               "Aylık ve yıllık üyelikler ücretli olacak şekilde ayrıldı. "
               "Gerçek ödeme almak için bir ödeme sağlayıcısı hesabı ve güvenli lisans sunucusu bağlanmalıdır. "
               "Bu bağlantı yapılmadan kart bilgisi alınmaz ve üyelik satışı başlatılmaz.",
               "info")

    def refresh(self):
        pass
