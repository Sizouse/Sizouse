# -*- coding: utf-8 -*-
"""Sizouse - arayüz bileşenleri (koyu mavi tema, Steam tarzı)."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from PIL import Image, ImageTk

from . import imaging
from .core import Item, covers_dir, resource_path

# ---- renkler (S logosundan: koyu siyah-mavi + parlak mavi + beyaz)
# Steam'den esinlenen koyu mavi-gri arayüz paleti.
# Sizouse markası, logosu ve özgün ekranları korunur.
BG = "#1b2838"
BG_DEEP = "#171a21"
PANEL = "#1b2838"
PANEL2 = "#202c3c"
CARD = "#223447"
LINE = "#2a475e"
ACCENT = "#1a9fff"
ACCENT_H = "#66c0f4"
ACCENT_D = "#126eaa"
TEXT = "#c7d5e0"
MUTED = "#8f98a0"
OK = "#5cba47"
WARN = "#e5a84b"
DANGER = "#c94b58"
FONT = "Segoe UI"

# ---- ek jetonlar (Steam istemcisi esintili katmanlar)
HEADER = "#171a21"      # üst menü / alt çubuk
SURFACE = "#16202d"     # kartlar, yan paneller
SURFACE_HI = "#1e2d3d"  # üzerine gelince
INPUT = "#101a26"       # giriş kutuları (içe gömük görünüm)
HOVER = "#2a475e"
STEAM_GREEN = "#5ba32b"


def asset(name: str) -> str:
    return str(resource_path(f"sizouse/assets/{name}"))


def set_icon(win: tk.Misc) -> None:
    try:
        win.iconbitmap(asset("sizouse.ico"))  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        try:
            img = tk.PhotoImage(file=asset("logo_badge.png"))
            win.iconphoto(True, img)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass


def dark_titlebar(win: tk.Misc) -> None:
    """Windows 10/11'de başlık çubuğunu koyu yapar."""
    try:
        import ctypes

        win.update_idletasks()
        windll = getattr(ctypes, "windll")
        hwnd = windll.user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            if windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                break
    except Exception:  # noqa: BLE001
        pass


def setup_styles(root: tk.Misc) -> None:
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    # Steam gibi ince, oksuz kaydırma çubuğu (desteklenmezse sessizce varsayılana döner)
    try:
        st.layout("Sz.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {
            "sticky": "ns", "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    except tk.TclError:
        pass
    st.configure(
        "Sz.Vertical.TScrollbar",
        background="#3d4450", troughcolor=BG_DEEP, bordercolor=BG_DEEP, arrowcolor=MUTED,
        lightcolor="#3d4450", darkcolor="#3d4450", gripcount=0, relief="flat", width=10, arrowsize=10,
    )
    st.map("Sz.Vertical.TScrollbar", background=[("active", "#5b6b7d"), ("pressed", ACCENT_D)],
           lightcolor=[("active", "#5b6b7d")], darkcolor=[("active", "#5b6b7d")])
    st.configure(
        "Sz.Horizontal.TProgressbar",
        troughcolor=PANEL2, background=ACCENT, bordercolor=PANEL2,
        lightcolor=ACCENT, darkcolor=ACCENT, thickness=10,
    )
    st.configure(
        "Treeview", background=PANEL2, fieldbackground=PANEL2, foreground=TEXT,
        rowheight=32, borderwidth=0, font=(FONT, 10),
    )
    st.configure("Treeview.Heading", background=HEADER, foreground=ACCENT_H, font=(FONT, 9, "bold"), relief="flat")
    st.map("Treeview", background=[("selected", HOVER)], foreground=[("selected", "#ffffff")])
    st.map("Treeview.Heading", background=[("active", PANEL)])


# --------------------------------------------------------------------------- küçük yardımcılar
def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def label(master, text: str = "", size: int = 11, bold: bool = False, color: str = TEXT, **kw) -> tk.Label:
    bg = kw.pop("bg", None) or master.cget("bg")
    return tk.Label(master, text=text, fg=color, bg=bg, font=(FONT, size, "bold" if bold else "normal"), **kw)


def make_entry(master, textvariable: Optional[tk.StringVar] = None, width: int = 30, show: str = "") -> tk.Entry:
    return tk.Entry(
        master, textvariable=textvariable, width=width, show=show,
        bg=INPUT, fg="#ffffff", insertbackground="#ffffff", relief="flat", font=(FONT, 11),
        highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT,
        disabledbackground=PANEL, disabledforeground=MUTED, selectbackground=ACCENT_D, selectforeground="#ffffff",
    )


def menu_style() -> dict:
    """Tüm açılır menüler için ortak (Steam benzeri koyu) görünüm."""
    return dict(tearoff=0, bg="#16202d", fg=TEXT, activebackground=HOVER, activeforeground="#ffffff",
                bd=0, relief="flat", activeborderwidth=0, font=(FONT, 9))


def make_search(master, textvariable: tk.StringVar, width: int = 24, hint: str = "Ara", bg: Optional[str] = None) -> tk.Frame:
    """Steam mağazası tarzı arama kutusu: solda büyüteç, boşken silik ipucu, odaklanınca mavi çerçeve.
    Dönen çerçevenin `.entry` özniteliği içindeki Entry'dir."""
    box = tk.Frame(master, bg=INPUT, highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
    try:
        icon = ImageTk.PhotoImage(imaging.make_search_icon(16))
        ic = tk.Label(box, image=icon, bg=INPUT, bd=0)
        ic.image = icon  # type: ignore[attr-defined]
        ic.pack(side="left", padx=(8, 0))
    except Exception:  # noqa: BLE001
        pass
    ent = tk.Entry(box, textvariable=textvariable, width=width, bg=INPUT, fg="#ffffff", insertbackground="#ffffff",
                   relief="flat", bd=0, font=(FONT, 10), highlightthickness=0, selectbackground=ACCENT_D)
    ent.pack(side="left", fill="x", expand=True, ipady=6, padx=(6, 8))
    ph = tk.Label(box, text=hint, bg=INPUT, fg=MUTED, font=(FONT, 10), cursor="xterm")

    def sync(*_a) -> None:
        try:
            if textvariable.get():
                ph.place_forget()
            else:
                ph.place(in_=ent, x=1, rely=0.5, anchor="w")
        except tk.TclError:
            pass

    textvariable.trace_add("write", sync)
    ph.bind("<Button-1>", lambda e: ent.focus_set())
    ent.bind("<FocusIn>", lambda e: box.configure(highlightbackground=ACCENT))
    ent.bind("<FocusOut>", lambda e: box.configure(highlightbackground=LINE))
    sync()
    box.entry = ent  # type: ignore[attr-defined]
    return box


def section_title(master, text: str, right: Optional[tk.Widget] = None, bg: Optional[str] = None, size: int = 10) -> tk.Frame:
    """Bölüm başlığı: solda mavi çentik, büyük harf başlık, yanında ince çizgi (Steam bölüm başlıkları gibi)."""
    bg = bg or master.cget("bg")
    row = tk.Frame(master, bg=bg)
    tk.Frame(row, bg=ACCENT, width=3, height=14).pack(side="left", padx=(0, 8))
    tk.Label(row, text=tr_upper(text), fg=ACCENT_H, bg=bg, font=(FONT, size, "bold")).pack(side="left")
    tk.Frame(row, bg=LINE, height=1).pack(side="left", fill="x", expand=True, padx=(12, 0), pady=(2, 0))
    return row


def make_check(master, text: str, variable: tk.BooleanVar) -> tk.Checkbutton:
    bg = master.cget("bg")
    return tk.Checkbutton(
        master, text=text, variable=variable, bg=bg, fg=TEXT, selectcolor=PANEL2,
        activebackground=bg, activeforeground=TEXT, font=(FONT, 10), bd=0, highlightthickness=0, cursor="hand2",
    )


def make_radio(master, text: str, variable: tk.StringVar, value: str, command: Optional[Callable] = None) -> tk.Radiobutton:
    bg = master.cget("bg")
    return tk.Radiobutton(
        master, text=text, variable=variable, value=value, command=command, bg=bg, fg=TEXT,
        selectcolor=PANEL2, activebackground=bg, activeforeground=TEXT, font=(FONT, 10),
        bd=0, highlightthickness=0, cursor="hand2",
    )


class Btn(tk.Label):
    """Düz, hover efektli düğme (tk.Label tabanlı).

    primary (mavi) ve success (yeşil) Steam'in imza degradesiyle çizilir; diğerleri düz renklidir.
    Degrade, düğmenin gerçek boyutu belli olunca (<Configure>) üretilir; metin değişince yeniden üretilir."""

    # (normal, üzerinde, basılı, yazı rengi)
    KINDS = {
        "primary": ("#1a9fff", "#47b4ff", "#126eaa", "#ffffff"),
        "success": ("#5c8a1f", "#78b02a", "#486d18", "#d2efa9"),
        "ghost": ("#2a465e", "#3a6486", "#1d3345", ACCENT_H),
        "danger": ("#3a1620", DANGER, "#a8323f", "#ffd9de"),
        "flat": (PANEL, PANEL2, BG, MUTED),
        "discord": ("#5865F2", "#6f7bf5", "#4752c4", TEXT),
    }
    HOVER_FG = {"success": "#ffffff", "ghost": "#ffffff", "danger": "#ffffff", "flat": TEXT}
    GRADIENT = ("primary", "success")

    def __init__(self, master, text: str, command: Optional[Callable[[], None]] = None, kind: str = "primary",
                 size: int = 10, padx: int = 18, pady: int = 8, width: Optional[int] = None, **kw):
        self.kind = kind
        self.command = command
        self._enabled = True
        self._state = 0
        self._img_size: Optional[tuple[int, int]] = None
        self._imgs: dict = {}
        n, h, p, fg = self.KINDS[kind]
        self._colors = (n, h, p)
        # bd=0: degrade görseli tam boyutu kaplasın; eski 2 px kenarlık dolgudan telafi edilir
        self._pad = (padx + 2, pady + 2)
        opts: dict = dict(text=text, bg=n, fg=fg, font=(FONT, size, "bold"), padx=self._pad[0], pady=self._pad[1],
                          cursor="hand2", bd=0, highlightthickness=0)
        if width:
            opts["width"] = width
        opts.update(kw)
        self._no_grad = bool(width) or "image" in kw  # sabit karakter genişliği / simgeli düğmeler düz kalır
        self._grad = kind in self.GRADIENT and not self._no_grad
        super().__init__(master, **opts)
        self.bind("<Enter>", lambda e: self._paint(1))
        self.bind("<Leave>", lambda e: self._paint(0))
        self.bind("<ButtonPress-1>", lambda e: self._paint(2))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", self._on_size, add="+")

    # ---- degrade
    def _on_size(self, e) -> None:
        if not self._grad or not self._enabled or e.width < 12 or e.height < 12:
            return
        if self._img_size == (e.width, e.height):
            return
        self._img_size = (e.width, e.height)
        self._imgs.clear()
        self._show_img()

    def _show_img(self) -> None:
        if not self._img_size:
            return
        w, h = self._img_size
        key = (w, h, self._state, self.kind)
        img = self._imgs.get(key)
        if img is None:
            try:
                img = ImageTk.PhotoImage(imaging.make_button(w, h, self.kind, self._state))
            except Exception:  # noqa: BLE001
                self._grad = False
                return
            self._imgs[key] = img
        tk.Label.configure(self, image=img, compound="center", padx=0, pady=0)

    def _drop_img(self) -> None:
        if self._img_size is not None:
            self._img_size = None
            tk.Label.configure(self, image="", compound="none", padx=self._pad[0], pady=self._pad[1])

    def configure(self, cnf=None, **kw):  # noqa: D401
        if "text" in kw or (isinstance(cnf, dict) and "text" in cnf):
            self._drop_img()  # yeni metin -> boyut değişebilir; degrade yeniden üretilecek
        return tk.Label.configure(self, cnf, **kw)

    config = configure

    def _paint(self, state: int) -> None:
        self._state = state
        if not self._enabled:
            return
        fg = self.KINDS[self.kind][3]
        if state and self.kind in self.HOVER_FG:
            fg = self.HOVER_FG[self.kind]
        if self._grad and self._img_size:
            self._show_img()
            tk.Label.configure(self, fg=fg)
        else:
            tk.Label.configure(self, bg=self._colors[state], fg=fg)

    def _release(self, e) -> None:
        if not self._enabled:
            return
        inside = 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height()
        self._paint(1 if inside else 0)
        if inside and self.command:
            self.command()

    def set_enabled(self, on: bool) -> None:
        self._enabled = on
        if not on:
            self._drop_img()
            tk.Label.configure(self, bg=PANEL2, fg=MUTED, cursor="arrow")
        else:
            self._state = 0
            tk.Label.configure(self, bg=self._colors[0], fg=self.KINDS[self.kind][3], cursor="hand2")
            self._drop_img()  # boyut yeniden ölçülsün
            self.after_idle(self._regen)

    def set_text(self, text: str) -> None:
        self.configure(text=text)

    def set_kind(self, kind: str) -> None:
        if kind == self.kind:
            return
        n, h, p, fg = self.KINDS[kind]
        self._drop_img()
        self.kind = kind
        self._colors = (n, h, p)
        self._grad = kind in self.GRADIENT and not self._no_grad
        self._imgs.clear()
        tk.Label.configure(self, bg=n, fg=fg)
        self.after_idle(self._regen)

    def _regen(self) -> None:
        """Boyut değişmeden türü/etkinliği değişen düğmede degradeyi yeniden kur."""
        try:
            if not self._grad or not self._enabled or not self.winfo_exists():
                return
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w >= 12 and h >= 12:
            self._img_size = (w, h)
            self._show_img()


class ScrollFrame(tk.Frame):
    """Dikey kaydırmalı çerçeve. İçerik `.inner` içine konur."""

    is_scrollframe = True

    def __init__(self, master, bg: str = BG, **kw):
        super().__init__(master, bg=bg, **kw)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="Sz.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.vbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))

    def scroll(self, delta: int) -> None:
        if self.inner.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-delta / 120) * 3, "units")

    def to_top(self) -> None:
        self.canvas.yview_moveto(0)


def install_wheel(root: tk.Misc) -> None:
    """Fare tekerleği: imlecin altındaki ScrollFrame'i kaydırır."""

    def on_wheel(e) -> None:
        w = root.winfo_containing(e.x_root, e.y_root)
        while w is not None:
            if getattr(w, "is_scrollframe", False):
                w.scroll(e.delta)  # type: ignore[attr-defined]
                return
            w = getattr(w, "master", None)

    root.bind_all("<MouseWheel>", on_wheel)


# --------------------------------------------------------------------------- görseller (tk uyumlu)
class Images:
    """PIL görsellerini PhotoImage'a çevirir ve önbellekler."""

    def __init__(self) -> None:
        self._c: dict = {}

    def _photo(self, key, make: Callable[[], Image.Image]) -> ImageTk.PhotoImage:
        if key not in self._c:
            self._c[key] = ImageTk.PhotoImage(make())
        return self._c[key]

    def _asset(self, name: str, size: int) -> ImageTk.PhotoImage:
        def mk() -> Image.Image:
            im = Image.open(asset(name)).convert("RGBA")
            return im.resize((size, size), Image.Resampling.LANCZOS)

        return self._photo((name, size), mk)

    def logo(self, size: int) -> ImageTk.PhotoImage:
        return self._asset("logo_s.png", size)

    def badge(self, size: int) -> ImageTk.PhotoImage:
        return self._asset("logo_badge.png", size)

    def cafe(self, size: int) -> Optional[ImageTk.PhotoImage]:
        try:
            return self._asset("cafe_logo.png", size)
        except OSError:
            return None

    def hero(self, w: int, h: int) -> ImageTk.PhotoImage:
        w = max(400, (w // 40) * 40)
        return self._photo(("hero", w, h), lambda: imaging.make_hero(w, h))

    def cover(self, it: Item, w: int, h: int) -> ImageTk.PhotoImage:
        def mk() -> Image.Image:
            c = imaging.fit_image(it.cover, w, h) if it.cover else None
            return c or imaging.make_cover(it.name, w, h, it.icon)

        return self._photo(("cover", it.id, it.cover, it.icon, w, h), mk)

    def banner(self, it: Item, w: int, h: int) -> ImageTk.PhotoImage:
        return self._photo(("banner", it.id, it.cover, it.hero, it.icon, w, h),
                           lambda: imaging.make_banner(it.name, w, h, it.cover, it.icon, it.hero))

    def featured(self, it: Item, w: int, h: int) -> ImageTk.PhotoImage:
        """Ana sayfa 'öne çıkan' kaydırıcısı için geniş afiş (solda koyu perde)."""
        w = max(400, (w // 20) * 20)
        return self._photo(("featured", it.id, it.cover, it.hero, it.icon, w, h),
                           lambda: imaging.make_featured(it.name, w, h, it.cover, it.hero, it.icon))

    def game_logo(self, it: Item, max_w: int, max_h: int) -> Optional[ImageTk.PhotoImage]:
        """Steam kütüphanesindeki şeffaf oyun logosu (yoksa None)."""
        if not it.logo or not os.path.exists(it.logo):
            return None

        def mk() -> Image.Image:
            with Image.open(it.logo) as im:
                im = im.convert("RGBA")
            r = min(max_w / im.width, max_h / im.height)
            return im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.Resampling.LANCZOS)

        try:
            return self._photo(("logo", it.id, it.logo, max_w, max_h), mk)
        except Exception:  # noqa: BLE001
            return None

    def tile(self, it: Item, size: int) -> ImageTk.PhotoImage:
        return self._photo(("tile", it.id, it.cover, it.icon, size),
                           lambda: imaging.make_icon_tile(it.name, size, it.icon, it.cover))

    def round_tile(self, it: Item, size: int) -> ImageTk.PhotoImage:
        """Yuvarlak oyun simgesi (profildeki 'Oynadığı oyunlar' satırları)."""
        return self._photo(("round", it.id, it.cover, it.icon, size),
                           lambda: imaging.make_round_tile(it.name, size, it.icon, it.cover))

    def has_store_art(self, key: str) -> bool:
        return (covers_dir() / f"store_{key}.jpg").exists() or (covers_dir() / f"fav_{key}.png").exists()

    def store(self, key: str, name: str, w: int, h: int) -> ImageTk.PhotoImage:
        """Mağaza kartı: Steam başlık resmi > sitenin logosu (favicon) > üretilmiş kapak."""
        hdr, fav = covers_dir() / f"store_{key}.jpg", covers_dir() / f"fav_{key}.png"
        mode = "hdr" if hdr.exists() else ("fav" if fav.exists() else "none")

        def mk() -> Image.Image:
            if mode == "hdr":
                c = imaging.fit_image(str(hdr), w, h)
                if c is not None:
                    return c
            if mode == "fav":
                return imaging.make_cover(name, w, h, str(fav), icon_scale=0.62)
            return imaging.make_cover(name, w, h)

        return self._photo(("store", key, mode, w, h), mk)

    def avatar(self, name: str, path: Optional[str], size: int) -> ImageTk.PhotoImage:
        """Yuvarlak profil resmi (dosya değişince yeniden üretilir)."""
        try:
            stamp = os.path.getmtime(path) if path else 0
        except OSError:
            stamp = 0
        return self._photo(("avatar", name, path, stamp, size), lambda: imaging.make_avatar(path, name, size))

    def bell(self, size: int, count: int = 0, hover: bool = False) -> ImageTk.PhotoImage:
        """Bildirim çanı (okunmamış sayısı kırmızı rozetle)."""
        return self._photo(("bell", size, count, hover), lambda: imaging.make_bell(size, count, hover))

    def megaphone(self, size: int, count: int = 0, hover: bool = False) -> ImageTk.PhotoImage:
        """Duyuru megafonu (görülmemiş duyuru sayısı kırmızı rozetle)."""
        return self._photo(("megaphone", size, count, hover), lambda: imaging.make_megaphone(size, count, hover))

    def discord(self, size: int) -> ImageTk.PhotoImage:
        return self._photo(("discord", size), lambda: imaging.make_discord_badge(size))

    def forget_avatar(self, name: str) -> None:
        for k in [k for k in self._c if isinstance(k, tuple) and k and k[0] == "avatar" and k[1] == name]:
            del self._c[k]

    def forget(self, item_id: str) -> None:
        for k in [k for k in self._c if isinstance(k, tuple) and len(k) > 1 and k[1] == item_id]:
            del self._c[k]


# --------------------------------------------------------------------------- diyaloglar
class Dialog(tk.Toplevel):
    def __init__(self, master, title: str, width: int = 460):
        super().__init__(master)
        self.withdraw()
        self.title(title)
        self.configure(bg=PANEL, highlightthickness=1, highlightbackground=LINE, highlightcolor=LINE)
        self.resizable(False, False)
        self._width = width
        self._parent = master.winfo_toplevel()
        self.transient(self._parent)
        set_icon(self)
        tk.Frame(self, bg=ACCENT, height=3).pack(fill="x")  # Steam penceresi gibi mavi üst şerit
        self.body = tk.Frame(self, bg=PANEL, padx=24, pady=20)
        self.body.pack(fill="both", expand=True)
        self.result = None
        self.bind("<Escape>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)

    def present(self) -> None:
        self.update_idletasks()
        w = max(self.winfo_reqwidth(), self._width)
        h = self.winfo_reqheight()
        p = self._parent
        x = p.winfo_rootx() + max(0, (p.winfo_width() - w) // 2)
        y = p.winfo_rooty() + max(0, (p.winfo_height() - h) // 3)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.deiconify()
        dark_titlebar(self)
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        self.focus_force()

    def close(self, result=None) -> None:
        self.result = result
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def wait(self):
        self._parent.wait_window(self)
        return self.result


def title_label(d: Dialog, text: str, sub: str = "") -> None:
    label(d.body, text, 15, True).pack(anchor="w")
    if sub:
        label(d.body, sub, 10, color=MUTED, wraplength=d._width - 60, justify="left").pack(anchor="w", pady=(4, 0))
    sep = tk.Frame(d.body, bg=LINE, height=1)
    sep.pack(fill="x", pady=(12, 14))


def msgbox(master, title: str, text: str, kind: str = "info") -> None:
    d = Dialog(master, title, 440)
    color = {"info": ACCENT_H, "error": DANGER, "ok": OK, "warn": WARN}.get(kind, ACCENT_H)
    label(d.body, title, 14, True, color=color).pack(anchor="w")
    label(d.body, text, 10, color=TEXT, wraplength=390, justify="left").pack(anchor="w", pady=(10, 16))
    Btn(d.body, "TAMAM", d.close).pack(anchor="e")
    d.bind("<Return>", lambda e: d.close())
    d.present()
    d.wait()


def confirm(master, title: str, text: str, yes: str = "EVET", no: str = "VAZGEÇ", danger: bool = False) -> bool:
    d = Dialog(master, title, 440)
    label(d.body, title, 14, True).pack(anchor="w")
    label(d.body, text, 10, color=MUTED, wraplength=390, justify="left").pack(anchor="w", pady=(10, 16))
    row = tk.Frame(d.body, bg=PANEL)
    row.pack(anchor="e")
    Btn(row, no, lambda: d.close(False), kind="ghost").pack(side="left", padx=(0, 8))
    Btn(row, yes, lambda: d.close(True), kind="danger" if danger else "primary").pack(side="left")
    d.present()
    return bool(d.wait())


def ask_password(master, title: str, text: str) -> Optional[str]:
    d = Dialog(master, title, 400)
    title_label(d, title, text)
    var = tk.StringVar()
    e = make_entry(d.body, var, 34, show="•")
    e.pack(fill="x", ipady=6)
    row = tk.Frame(d.body, bg=PANEL)
    row.pack(anchor="e", pady=(16, 0))
    Btn(row, "VAZGEÇ", lambda: d.close(None), kind="ghost").pack(side="left", padx=(0, 8))
    Btn(row, "TAMAM", lambda: d.close(var.get())).pack(side="left")
    d.bind("<Return>", lambda ev: d.close(var.get()))
    d.present()
    e.focus_set()
    return d.wait()
