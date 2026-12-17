# -*- coding: utf-8 -*-
"""Sizouse - bildirim arayüzü: çan paneli, ekran içi bildirim kutusu ve ses ayarları penceresi."""
from __future__ import annotations

import shutil
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import TYPE_CHECKING, Optional

from PIL import ImageTk

from . import imaging
from .announcements import image_path, kind_color, kind_label
from .core import data_dir, safe_name
from .notifications import KINDS, fmt_ago, item_text, prefs_for, save_prefs, validate_custom_sound
from .ui import (
    ACCENT, ACCENT_D, ACCENT_H, BG_DEEP, FONT, LINE, MUTED, OK, PANEL, PANEL2, TEXT, WARN,
    Btn, Dialog, ScrollFrame, label, make_check, msgbox, title_label, SURFACE_HI,
)

if TYPE_CHECKING:
    from .app import App

POPUP_W = 400


def kind_style(kind: str) -> tuple[str, str, str]:
    return KINDS.get(kind, ("Bildirim", "•", ACCENT))


def avatar_chip(app: "App", parent: tk.Misc, it: dict, size: int, bg: str) -> tuple[tk.Misc, list]:
    """Bildirimi gönderen kişinin profil resmi (sağ altta küçük tür rozetiyle).

    Mesaj, yorum, arkadaşlık isteği ve istek kabulü gönderen kişinin resmiyle görünür.
    Gönderen yoksa (destek yanıtı, özet bildirimi) eski renkli simge kutusu kullanılır.
    Dönüş: (yerleştirilecek kutu, tıklama bağlanacak parçalar).
    """
    _, glyph, color = kind_style(str(it.get("kind", "")))
    who = str(it.get("who", "") or "")
    user = app.users.users.get(who)
    if not who or not user:
        chip = tk.Label(parent, text=glyph, bg=color, fg="white", font=(FONT, 12, "bold"), width=3, cursor="hand2")
        return chip, [chip]
    box = tk.Frame(parent, bg=bg, width=size + 6, height=size + 6, cursor="hand2")
    box.pack_propagate(False)
    photo = app.avatar_photo(str(user.get("name") or who), size)
    av = tk.Label(box, image=photo, bg=bg, bd=0, cursor="hand2")
    av.image = photo  # type: ignore[attr-defined]
    av.place(x=0, y=0)
    badge = tk.Label(box, text=glyph, bg=color, fg="white", font=(FONT, 7, "bold"), width=2, cursor="hand2")
    badge.place(relx=1.0, rely=1.0, anchor="se")
    return box, [box, av, badge]


# =========================================================================== çan paneli
class NotificationPopup(tk.Toplevel):
    """Çana tıklayınca açılan, çerçevesiz bildirim listesi."""

    def __init__(self, app: "App", anchor: tk.Misc) -> None:
        super().__init__(app)
        self.app = app
        self.closed = False
        self.overrideredirect(True)
        self.configure(bg=ACCENT_D)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.inner = tk.Frame(self, bg=PANEL)
        self.inner.pack(fill="both", expand=True, padx=1, pady=1)
        self._build()
        self.update_idletasks()
        n = len(self._items())
        h = max(190, min(560, 62 + max(1, n) * 80))
        try:
            x = anchor.winfo_rootx() + anchor.winfo_width() - POPUP_W
            y = anchor.winfo_rooty() + anchor.winfo_height() + 6
            x = max(8, min(x, self.winfo_screenwidth() - POPUP_W - 8))
        except tk.TclError:
            x, y = 100, 70
        self.geometry(f"{POPUP_W}x{h}+{x}+{y}")
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<FocusOut>", lambda e: self.after(120, self._maybe_close))
        try:
            self.focus_force()
        except tk.TclError:
            pass

    # ---- yardımcılar
    def _user(self) -> str:
        s = self.app.sess.current
        return s.key if s else ""

    def _items(self) -> list[dict]:
        return self.app.notifs.items(self._user())

    def _maybe_close(self) -> None:
        if self.closed:
            return
        try:
            w = self.focus_displayof()
            if w is None or w.winfo_toplevel() is not self:
                self.close()
        except tk.TclError:
            self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.app._notif_popup = None
        self.app._notif_popup_closed_at = time.time()
        try:
            self.destroy()
        except tk.TclError:
            pass

    # ---- çizim
    def _build(self) -> None:
        for w in self.inner.winfo_children():
            w.destroy()
        items = self._items()
        unread = self.app.notifs.unread_count(self._user())
        head = tk.Frame(self.inner, bg=BG_DEEP)
        head.pack(fill="x")
        label(head, "BİLDİRİMLER", 11, True, bg=BG_DEEP).pack(side="left", padx=(14, 6), pady=12)
        if unread:
            tk.Label(head, text=f" {unread} yeni ", bg="#e8202e", fg="white", font=(FONT, 8, "bold")).pack(side="left")
        s = self.app.sess.current
        prefs = prefs_for(self.app.users, s.key if s and s.role != "guest" else "")
        mute_text = "SESİ AÇ" if not prefs.get("enabled", True) else "SESİ KAPAT"
        Btn(head, mute_text, self._toggle_sound, kind="flat", size=8, padx=6, pady=4).pack(side="right", padx=(0, 6))
        Btn(head, "TEMİZLE", self._clear, kind="flat", size=8, padx=6, pady=4).pack(side="right")
        Btn(head, "TÜMÜNÜ OKU", self._read_all, kind="flat", size=8, padx=6, pady=4).pack(side="right")
        tk.Frame(self.inner, bg=ACCENT_D, height=1).pack(fill="x")

        if not items:
            box = tk.Frame(self.inner, bg=PANEL)
            box.pack(fill="both", expand=True)
            tk.Label(box, image=self.app.images.bell(56, 0), bg=PANEL, bd=0).pack(pady=(26, 8))
            label(box, "Henüz bildirimin yok", 11, True, bg=PANEL).pack()
            label(box, "Arkadaşlık isteği, mesaj ve yorumlar burada görünür.", 9, color=MUTED, bg=PANEL).pack(pady=(4, 0))
            return
        sf = ScrollFrame(self.inner, bg=PANEL)
        sf.pack(fill="both", expand=True)
        for it in items:
            self._row(sf.inner, it)

    def _row(self, parent: tk.Misc, it: dict) -> None:
        unread = not it.get("read")
        bg = PANEL2 if unread else PANEL
        row = tk.Frame(parent, bg=bg, cursor="hand2")
        row.pack(fill="x", padx=6, pady=2)
        bar = tk.Frame(row, bg=ACCENT_H if unread else bg, width=3)
        bar.pack(side="left", fill="y")
        chip, chip_parts = avatar_chip(self.app, row, it, 40, bg)
        chip.pack(side="left", padx=(8, 10), pady=10)
        x = tk.Label(row, text="✕", fg=MUTED, bg=bg, cursor="hand2", font=(FONT, 9))
        x.pack(side="right", padx=8)
        box = tk.Frame(row, bg=bg, cursor="hand2")
        box.pack(side="left", fill="x", expand=True, pady=6)
        top = tk.Frame(box, bg=bg)
        top.pack(fill="x")
        t1 = tk.Label(top, text=str(it.get("title", "")), fg=TEXT if unread else MUTED, bg=bg,
                      font=(FONT, 10, "bold"), cursor="hand2")
        t1.pack(side="left")
        t2 = tk.Label(top, text=fmt_ago(float(it.get("ts", 0))), fg=MUTED, bg=bg, font=(FONT, 8), cursor="hand2")
        t2.pack(side="right", padx=6)
        t3 = tk.Label(box, text=item_text(it), fg="#c9d6f0" if unread else MUTED, bg=bg, font=(FONT, 9),
                      wraplength=250, justify="left", anchor="w", cursor="hand2")
        t3.pack(anchor="w")
        for w in (row, bar, *chip_parts, box, top, t1, t2, t3):
            w.bind("<Button-1>", lambda e, it=it: self._open(it))
        x.bind("<Button-1>", lambda e, it=it: (self._dismiss(it), "break")[1])

    # ---- eylemler
    def _open(self, it: dict) -> None:
        self.close()
        self.app.open_notification(it)

    def _dismiss(self, it: dict) -> None:
        self.app.notifs.remove(self._user(), it["id"])
        self.app.refresh_bell()
        self._build()

    def _read_all(self) -> None:
        self.app.notifs.mark_read(self._user())
        self.app.refresh_bell()
        self._build()

    def _clear(self) -> None:
        self.app.notifs.clear(self._user())
        self.app.refresh_bell()
        self._build()

    def _toggle_sound(self) -> None:
        s = self.app.sess.current
        if not s or s.role == "guest":
            return
        prefs = prefs_for(self.app.users, s.key)
        prefs["enabled"] = not bool(prefs.get("enabled", True))
        save_prefs(self.app.users, s.key, prefs)
        self._build()


# =========================================================================== ekran içi bildirim kutusu
class Toast(tk.Frame):
    """Yeni bildirim gelince sağ üstte birkaç saniye görünen küçük kutu."""

    def __init__(self, app: "App", master: tk.Misc) -> None:
        super().__init__(master, bg="#14284d", highlightthickness=1, highlightbackground=ACCENT)
        self.app = app
        self._job: Optional[str] = None
        self._item: Optional[dict] = None
        self.chip_holder = tk.Frame(self, bg="#14284d")
        self.chip_holder.pack(side="left", fill="y", padx=(8, 0), pady=6)
        self._chip_parts: list = []
        col = tk.Frame(self, bg="#14284d")
        col.pack(side="left", padx=12, pady=8)
        self.t_title = tk.Label(col, text="", fg=TEXT, bg="#14284d", font=(FONT, 10, "bold"), anchor="w")
        self.t_title.pack(anchor="w")
        self.t_text = tk.Label(col, text="", fg="#c9d6f0", bg="#14284d", font=(FONT, 9), anchor="w",
                               justify="left", wraplength=260)
        self.t_text.pack(anchor="w")
        for w in (self, self.chip_holder, col, self.t_title, self.t_text):
            w.bind("<Button-1>", lambda e: self._click())

    def show(self, it: dict) -> None:
        self._item = it
        for w in self.chip_holder.winfo_children():
            w.destroy()
        chip, parts = avatar_chip(self.app, self.chip_holder, it, 38, "#14284d")
        chip.pack()
        for w in parts:
            w.bind("<Button-1>", lambda e: self._click())
        self.t_title.configure(text=str(it.get("title", "")))
        self.t_text.configure(text=item_text(it)[:140])
        self.place(relx=1.0, x=-16, y=72, anchor="ne")
        self.lift()
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(5000, self.hide)

    def hide(self) -> None:
        self._job = None
        try:
            self.place_forget()
        except tk.TclError:
            pass

    def _click(self) -> None:
        it, self._item = self._item, None
        self.hide()
        if it:
            self.app.open_notification(it)


# =========================================================================== ses ayarları
class NotificationSettingsDialog(Dialog):
    """Bildirim sesi: aç/kapat, seviye, tür bazlı ayar, test ve özel .wav seçimi (değişiklikler anında kaydedilir)."""

    def __init__(self, app: "App") -> None:
        super().__init__(app, "Bildirim ve Ses Ayarları", 560)
        self.app = app
        s = app.sess.current
        self.key = s.key if s and s.role != "guest" else ""
        self.prefs = prefs_for(app.users, self.key)
        title_label(self, "Bildirim ve Ses Ayarları",
                    "Bu ayarlar yalnızca senin hesabın içindir ve anında kaydedilir.")
        self.msg = label(self.body, "", 9, color=MUTED, wraplength=500, justify="left")

        self.v_on = tk.BooleanVar(value=self.prefs["enabled"])
        c = make_check(self.body, "Bildirim seslerini çal", self.v_on)
        c.configure(command=self._save)
        c.pack(anchor="w")
        self.v_busy = tk.BooleanVar(value=self.prefs["mute_busy"])
        c2 = make_check(self.body, "“Müsait Değil” durumundayken sesleri sustur (bildirimler yine gelir)", self.v_busy)
        c2.configure(command=self._save)
        c2.pack(anchor="w", pady=(2, 8))

        vr = tk.Frame(self.body, bg=PANEL)
        vr.pack(fill="x", pady=(0, 10))
        label(vr, "Ses seviyesi", 10, color=MUTED, bg=PANEL).pack(side="left")
        self.v_vol_text = tk.StringVar(value=f"%{self.prefs['volume']}")
        self.scale = tk.Scale(vr, from_=0, to=100, orient="horizontal", showvalue=False, length=300, bd=0,
                              highlightthickness=0, bg=PANEL, fg=TEXT, troughcolor=LINE, activebackground=ACCENT_H,
                              command=self._vol_moved)
        self.scale.set(self.prefs["volume"])
        self.scale.pack(side="left", padx=12)
        label(vr, "", 10, True, bg=PANEL, textvariable=self.v_vol_text, width=5).pack(side="left")
        self.scale.bind("<ButtonRelease-1>", lambda e: self._vol_done())

        tk.Frame(self.body, bg=LINE, height=1).pack(fill="x", pady=(2, 8))
        self.vars: dict[str, tk.BooleanVar] = {}
        self.custom_lbl: dict[str, tk.Label] = {}
        self.reset_btn: dict[str, Btn] = {}
        for kind, (name, glyph, color) in KINDS.items():
            row = tk.Frame(self.body, bg=PANEL)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=glyph, bg=color, fg="white", font=(FONT, 10, "bold"), width=3).pack(side="left")
            v = tk.BooleanVar(value=self.prefs["kinds"].get(kind, True))
            self.vars[kind] = v
            ck = make_check(row, name, v)
            ck.configure(command=self._save)
            ck.pack(side="left", padx=(8, 0))
            rb = Btn(row, "SIFIRLA", lambda k=kind: self._reset(k), kind="flat", size=8, padx=6, pady=3)
            rb.pack(side="right")
            self.reset_btn[kind] = rb
            Btn(row, "SES SEÇ…", lambda k=kind: self._pick(k), kind="ghost", size=8, padx=8, pady=3).pack(side="right", padx=4)
            Btn(row, "TEST", lambda k=kind: self._test(k), kind="primary", size=8, padx=10, pady=3).pack(side="right")
            cl = label(self.body, "", 8, color=MUTED, bg=PANEL)
            cl.pack(anchor="w", padx=(38, 0))
            self.custom_lbl[kind] = cl
        self._show_custom()

        self.msg.pack(anchor="w", pady=(10, 0))
        if not self.key:
            self.msg.configure(text="Misafir hesaplarda bildirim ayarı kaydedilmez.", fg=WARN)
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(12, 0))
        Btn(row, "KAPAT", self.close, kind="ghost").pack()

    def _show_custom(self) -> None:
        for kind, lb in self.custom_lbl.items():
            path = self.prefs["custom"].get(kind)
            lb.configure(text=f"Özel ses: {path.replace(chr(92), '/').split('/')[-1]}" if path else "Varsayılan ses")
            self.reset_btn[kind].set_enabled(bool(path))

    def _save(self) -> None:
        self.prefs["enabled"] = bool(self.v_on.get())
        self.prefs["mute_busy"] = bool(self.v_busy.get())
        self.prefs["kinds"] = {k: bool(v.get()) for k, v in self.vars.items()}
        if self.key:
            save_prefs(self.app.users, self.key, self.prefs)

    def _vol_moved(self, value) -> None:
        self.v_vol_text.set(f"%{int(float(value))}")

    def _vol_done(self) -> None:
        self.prefs["volume"] = int(float(self.scale.get()))
        self._save()
        self._test("message")

    def _test(self, kind: str) -> None:
        if not self.app.sounds.play(kind, self.prefs, force=True):
            try:
                self.app.bell()
            except tk.TclError:
                pass
            if int(self.prefs.get("volume", 0)) <= 0:
                self.msg.configure(text="Ses seviyesi 0; sesi yükselt.", fg=WARN)

    def _pick(self, kind: str) -> None:
        path = filedialog.askopenfilename(parent=self, title="Bildirim sesi seç (.wav)",
                                          filetypes=[("WAV ses dosyası", "*.wav"), ("Tüm dosyalar", "*.*")])
        if not path:
            return
        try:
            validate_custom_sound(path)
        except ValueError as e:
            self.msg.configure(text=str(e), fg=WARN)
            return
        dest_dir = data_dir() / "sounds" / "custom"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{safe_name(self.key) or 'user'}_{kind}.wav"
        try:
            shutil.copyfile(path, dest)  # özgün dosya silinse/taşınsa da ses kaybolmasın
        except OSError as e:
            self.msg.configure(text=f"Dosya kopyalanamadı: {e}", fg=WARN)
            return
        self.prefs["custom"][kind] = str(dest)
        self._save()
        self._show_custom()
        self.msg.configure(text="✓ Özel ses ayarlandı.", fg=OK)
        self._test(kind)

    def _reset(self, kind: str) -> None:
        self.prefs["custom"].pop(kind, None)
        self._save()
        self._show_custom()
        self.msg.configure(text="Varsayılan sese dönüldü.", fg=MUTED)

    def run(self) -> None:
        self.present()
        self.wait()


# =========================================================================== duyuru paneli
ANN_W = 440


class AnnouncementPopup(tk.Toplevel):
    """Megafona tıklayınca açılan, herkese görünen duyuru ve program güncelleme listesi."""

    def __init__(self, app: "App", anchor: tk.Misc) -> None:
        super().__init__(app)
        self.app = app
        self.closed = False
        self._new: set = set()  # bu açılışta 'YENİ' etiketi taşıyacak duyurular
        self._thumbs: list = []
        self.overrideredirect(True)
        self.configure(bg=ACCENT_D)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.inner = tk.Frame(self, bg=PANEL)
        self.inner.pack(fill="both", expand=True, padx=1, pady=1)
        self._build()
        self.update_idletasks()
        its = self.app.announcements.all()
        h = max(200, min(580, 70 + sum(120 + (130 if image_path(i) else 0) for i in its[:4]) if its else 200))
        try:
            x = anchor.winfo_rootx() + anchor.winfo_width() - ANN_W
            y = anchor.winfo_rooty() + anchor.winfo_height() + 6
            x = max(8, min(x, self.winfo_screenwidth() - ANN_W - 8))
        except tk.TclError:
            x, y = 100, 70
        self.geometry(f"{ANN_W}x{h}+{x}+{y}")
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<FocusOut>", lambda e: self.after(120, self._maybe_close))
        try:
            self.focus_force()
        except tk.TclError:
            pass

    # ---- yardımcılar
    def _who(self) -> tuple[str, bool]:
        s = self.app.sess.current
        return (s.key if s else "guest"), bool(not s or s.role == "guest")

    def _maybe_close(self) -> None:
        if self.closed:
            return
        try:
            w = self.focus_displayof()
            if w is None or w.winfo_toplevel() is not self:
                self.close()
        except tk.TclError:
            self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.app._ann_popup = None
        self.app._ann_popup_closed_at = time.time()
        try:
            self.destroy()
        except tk.TclError:
            pass

    def _manage(self) -> None:
        self.close()
        self.app.show("admin", tab="announcements")

    def _clear_all(self) -> None:
        if not self.app.sess.is_admin:
            return
        if not messagebox.askyesno("Duyuruları temizle",
                                   "Tüm kullanıcılar için bütün duyurular silinsin mi?", parent=self):
            return
        self.app.announcements.clear_all()
        self._new.clear()
        self.app.refresh_megaphone(force=True)
        self._build()

    # ---- çizim
    def _build(self) -> None:
        for w in self.inner.winfo_children():
            w.destroy()
        store = self.app.announcements
        user, guest = self._who()
        self._new |= {i["id"] for i in store.unseen(user, guest)}
        items = store.all()
        head = tk.Frame(self.inner, bg=BG_DEEP)
        head.pack(fill="x")
        label(head, "DUYURULAR", 11, True, bg=BG_DEEP).pack(side="left", padx=(14, 6), pady=12)
        if self._new:
            tk.Label(head, text=f" {len(self._new)} yeni ", bg="#e8202e", fg="white",
                     font=(FONT, 8, "bold")).pack(side="left")
        if self.app.sess.is_admin:
            Btn(head, "TEMİZLE", self._clear_all, kind="flat", size=8, padx=8, pady=4).pack(side="right", padx=(0, 6))
            Btn(head, "YÖNET", self._manage, kind="flat", size=8, padx=8, pady=4).pack(side="right", padx=(0, 8))
        tk.Frame(self.inner, bg=ACCENT_D, height=1).pack(fill="x")

        if not items:
            box = tk.Frame(self.inner, bg=PANEL)
            box.pack(fill="both", expand=True)
            tk.Label(box, image=self.app.images.megaphone(56, 0), bg=PANEL, bd=0).pack(pady=(26, 8))
            label(box, "Henüz duyuru yok", 11, True, bg=PANEL).pack()
            label(box, "Duyurular ve program güncelleme haberleri burada görünür.", 9, color=MUTED,
                  bg=PANEL, wraplength=ANN_W - 60, justify="center").pack(pady=(4, 0))
        else:
            sf = ScrollFrame(self.inner, bg=PANEL)
            sf.pack(fill="both", expand=True)
            for it in items:
                self._card(sf.inner, it)
        # panel açıldı → bu duyurular görüldü say (etiketler bu açılış için kalır), rozeti güncelle
        if store.mark_seen(user, [i["id"] for i in items], guest):
            self.app.refresh_megaphone()

    def _card(self, parent: tk.Misc, it: dict) -> None:
        color = kind_color(str(it.get("kind")))
        card = tk.Frame(parent, bg=PANEL2, cursor="hand2")
        card.pack(fill="x", padx=8, pady=(8, 0))
        tk.Frame(card, bg=color, width=4).pack(side="left", fill="y")
        col = tk.Frame(card, bg=PANEL2, cursor="hand2")
        col.pack(side="left", fill="both", expand=True, padx=12, pady=10)
        top = tk.Frame(col, bg=PANEL2)
        top.pack(fill="x")
        tk.Label(top, text=f" {kind_label(it)} ", bg=color, fg="white", font=(FONT, 7, "bold")).pack(side="left")
        if it.get("pinned"):
            label(top, "  ★ SABİT", 8, True, color=WARN, bg=PANEL2).pack(side="left")
        if it["id"] in self._new:
            tk.Label(top, text=" YENİ ", bg="#14284d", fg=ACCENT_H, font=(FONT, 7, "bold")).pack(side="right")
        label(col, str(it.get("title", "")), 11, True, bg=PANEL2, wraplength=ANN_W - 70,
              justify="left").pack(anchor="w", pady=(6, 0))
        ip = image_path(it)
        if ip is not None:
            im = imaging.fit_image(str(ip), ANN_W - 72, 130)
            if im is not None:
                ph = ImageTk.PhotoImage(im)
                self._thumbs.append(ph)
                tk.Label(col, image=ph, bg=PANEL2, bd=0).pack(anchor="w", pady=(6, 0))
        body = " ".join(str(it.get("body", "")).split())
        if body:
            short = body if len(body) <= 150 else body[:147] + "…"
            label(col, short, 9, color="#c9d6f0", bg=PANEL2, wraplength=ANN_W - 70,
                  justify="left").pack(anchor="w", pady=(4, 0))
        who = str(it.get("author") or "")
        meta = fmt_ago(float(it.get("ts", 0)))
        label(col, f"{who}  ·  {meta}   —   açmak için tıkla" if who else f"{meta}   —   açmak için tıkla", 8,
              color=MUTED, bg=PANEL2).pack(anchor="w", pady=(6, 0))
        # tüm kart (alt parçalar dahil) tıklanabilir
        def bind_all(w: tk.Misc) -> None:
            w.bind("<Button-1>", lambda e, i=it: self._open(i))
            w.bind("<Enter>", lambda e: self._paint_card(card, col, True))
            w.bind("<Leave>", lambda e: self._paint_card(card, col, False))
            for ch in w.winfo_children():
                bind_all(ch)
        bind_all(card)

    def _paint_card(self, card, col, on: bool) -> None:
        bg = SURFACE_HI if on else PANEL2
        for w in (card, col):
            try:
                w.configure(bg=bg)
            except tk.TclError:
                pass

    def _open(self, it: dict) -> None:
        """Duyuruya tıklanınca: panel kapanır, duyurunun tamamı (resim + tam metin) ayrı pencerede açılır."""
        app = self.app
        self.close()
        AnnouncementDetail(app, it).run()


class AnnouncementDetail(Dialog):
    """Tek bir duyurunun tamamı: tür etiketi, başlık, resim, tam metin, yazan ve tarih. Yöneticide DÜZENLE düğmesi."""

    def __init__(self, app: "App", item: dict) -> None:
        super().__init__(app, "Duyuru", 660)
        self.app, self.item = app, item
        color = kind_color(str(item.get("kind")))
        top = tk.Frame(self.body, bg=PANEL)
        top.pack(fill="x")
        tk.Label(top, text=f" {kind_label(item)} ", bg=color, fg="white", font=(FONT, 8, "bold")).pack(side="left")
        if item.get("pinned"):
            label(top, "  ★ SABİT", 9, True, color=WARN).pack(side="left")
        label(self.body, str(item.get("title", "")), 17, True, wraplength=600, justify="left").pack(anchor="w", pady=(10, 2))
        who = str(item.get("author") or "")
        stamp = time.strftime("%d.%m.%Y %H:%M", time.localtime(float(item.get("ts", 0) or 0)))
        meta = f"{who}  ·  {stamp}" if who else stamp
        if item.get("edited"):
            meta += "  ·  düzenlendi"
        label(self.body, meta, 9, color=MUTED).pack(anchor="w")
        tk.Frame(self.body, bg=LINE, height=1).pack(fill="x", pady=(10, 10))
        sf = ScrollFrame(self.body, bg=PANEL)
        sf.canvas.configure(height=440)
        sf.pack(fill="x")
        self._img = None
        ip = image_path(item)
        if ip is not None:
            im = imaging.fit_image(str(ip), 590, 330)  # kırpmadan sığdır: oranı koru
            try:
                from PIL import Image
                with Image.open(ip) as src:
                    src = src.convert("RGB")
                    src.thumbnail((590, 400), Image.Resampling.LANCZOS)
                    self._img = ImageTk.PhotoImage(src.copy())
            except Exception:  # noqa: BLE001
                self._img = ImageTk.PhotoImage(im) if im is not None else None
            if self._img is not None:
                tk.Label(sf.inner, image=self._img, bg=PANEL, bd=0).pack(anchor="w", pady=(0, 12))
        body = str(item.get("body", "")).strip()
        label(sf.inner, body or "(Mesaj yok)", 11, color=TEXT if body else MUTED, wraplength=585,
              justify="left").pack(anchor="w")
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(fill="x", pady=(14, 0))
        if app.sess.is_admin:
            Btn(row, "DÜZENLE", self._edit, kind="ghost").pack(side="left")
        Btn(row, "KAPAT", self.close).pack(side="right")

    def _edit(self) -> None:
        from .views import AnnouncementDialog  # geç içe aktarma: views bu modülü de kullanır

        if AnnouncementDialog(self.app, self.item).run():
            self.app.refresh_megaphone()
            self.close(True)

    def run(self) -> bool:
        self.present()
        return bool(self.wait())
