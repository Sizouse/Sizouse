# -*- coding: utf-8 -*-
"""Sizouse - grup arayüzü.

* build_groups_section / refresh_groups_section : Profil > Gruplar sekmesi (liste, oluştur, katıl)
* GroupWindow : grubun kendi penceresi (Sohbet · Konular · Üyeler · İstekler · Ayarlar + canlı üye listesi)
* MemberDialog, NewTopicDialog : üye yönetimi ve yeni konu penceresi
Mantık groups.py'dedir; burada yalnızca görüntü ve tıklamalar vardır.
"""
from __future__ import annotations

import os
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, ttk
from typing import Optional

from PIL import Image, ImageTk

from .core import PRESENCE_COLORS, open_path, presence_label, presence_of
from .groups import PERMS, ROLE_COLOR, ROLE_LABEL, ROLE_RANK
from .ui import (ACCENT, ACCENT_H, BG, DANGER, FONT, LINE, MUTED, OK, PANEL, PANEL2, TEXT, WARN, Btn, Dialog,
                 ScrollFrame, confirm, dark_titlebar, label, make_check, make_entry, msgbox, set_icon)

ACTIVE_STATES = ("Çevrimiçi", "Müsait Değil", "Dışarda")


# =========================================================================== yardımcılar
def _uname(app, key: str) -> str:
    return app.users.users.get(key, {}).get("name") or key


def _state(app, key: str, me: str) -> str:
    """Grupta görünen durum. Gizli kişiler başkalarına çevrimdışı görünür."""
    if key == me:
        st = getattr(app, "presence", "") or "Çevrimiçi"
        return "Çevrimiçi" if st in ("Gizli", "Çevrimdışı") else st
    st = presence_of(app.users.users.get(key, {}))
    return "Çevrimdışı" if st == "Gizli" else st


def _group_photo(app, g: dict, size: int):
    return app.images.avatar("grp:" + g["id"], app.social.avatar_path(g), size)


def _pick_image(parent, title: str = "Resim seç") -> str:
    return filedialog.askopenfilename(
        parent=parent, title=title,
        filetypes=[("Resimler", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("Tüm dosyalar", "*.*")])


def _click(widget, cb) -> None:
    """Bir çerçeveye ve tüm çocuklarına tıklama bağlar."""
    widget.bind("<Button-1>", lambda e: cb())
    for c in widget.winfo_children():
        _click(c, cb)


def _err(parent, e: Exception) -> None:
    msgbox(parent.winfo_toplevel(), "Grup", str(e), "error")


def _refresh_profile_groups(app) -> None:
    page = app.views.get("profile") if hasattr(app, "views") else None
    try:
        if page is not None and getattr(page, "_groups_built", False):
            page._refresh_groups()
    except tk.TclError:
        pass


# =========================================================================== Profil > Gruplar sekmesi
def build_groups_section(self) -> None:
    """`self`: ProfileDialog / ProfilePage. Grup listesini, oluşturma ve arama alanlarını kurar."""
    box = self.groups_tab
    label(box, "GRUPLAR", 15, True, bg=PANEL).pack(anchor="w")
    label(box, "Topluluk gruplarına katıl veya yeni bir grup oluştur. Grupta sohbet edebilir, konu açabilir, "
               "yöneticilerle birlikte grubu yönetebilirsin.", 9, color=MUTED, bg=PANEL, wraplength=760,
          justify="left").pack(anchor="w", pady=(3, 12))
    row = tk.Frame(box, bg=PANEL)
    row.pack(fill="x")
    self.group_name = tk.StringVar()
    make_entry(row, self.group_name, 32).pack(side="left", fill="x", expand=True, ipady=5)
    Btn(row, "GRUP OLUŞTUR", self._create_group, size=9).pack(side="left", padx=8)
    opts = tk.Frame(box, bg=PANEL)
    opts.pack(fill="x", pady=(6, 0))
    self.group_approval = tk.BooleanVar(value=False)
    make_check(opts, "Katılmak için yönetici onayı gereksin", self.group_approval).pack(side="left")
    frow = tk.Frame(box, bg=PANEL)
    frow.pack(fill="x", pady=(12, 0))
    label(frow, "Grup ara:", 9, color=MUTED, bg=PANEL).pack(side="left")
    self.group_filter = tk.StringVar()
    fe = make_entry(frow, self.group_filter, 24)
    fe.pack(side="left", padx=8, ipady=3)
    self.group_filter.trace_add("write", lambda *a: self._refresh_groups())
    self.groups_list = tk.Frame(box, bg=PANEL)
    self.groups_list.pack(fill="both", expand=True, pady=(10, 0))
    self._refresh_groups()


def refresh_groups_section(self) -> None:
    for w in self.groups_list.winfo_children():
        w.destroy()
    app, soc = self.app, self.app.social
    s = app.sess.current
    me = s.key if s and s.role != "guest" else ""
    q = self.group_filter.get().strip().casefold() if hasattr(self, "group_filter") else ""
    groups = [g for g in soc.all_groups() if not q or q in g["name"].casefold()]
    # önce üyesi olduklarım, sonra diğerleri
    groups.sort(key=lambda g: (me not in g["members"], g["name"].casefold()))
    if not groups:
        msg = "Aramana uyan grup yok." if q else "Henüz grup oluşturulmamış."
        label(self.groups_list, msg, 9, color=MUTED, bg=PANEL).pack(anchor="w")
        return
    for g in groups:
        _group_row(self, g, me)


def _group_row(self, g: dict, me: str) -> None:
    app, soc = self.app, self.app.social
    row = tk.Frame(self.groups_list, bg=PANEL2, padx=10, pady=8)
    row.pack(fill="x", pady=3)
    tk.Label(row, image=_group_photo(app, g, 44), bg=PANEL2, bd=0).pack(side="left")
    info = tk.Frame(row, bg=PANEL2)
    info.pack(side="left", padx=12, fill="x", expand=True)
    top = tk.Frame(info, bg=PANEL2)
    top.pack(anchor="w")
    label(top, g.get("name", "Grup"), 10, True, bg=PANEL2).pack(side="left")
    if g.get("approval"):
        label(top, "🔒 onaylı", 8, color=WARN, bg=PANEL2).pack(side="left", padx=8)
    active = sum(1 for u in g["members"] if _state(app, u, me) in ACTIVE_STATES)
    label(info, f"{len(g['members'])} üye  ·  {active} çevrimiçi", 8, color=MUTED, bg=PANEL2).pack(anchor="w")
    if g.get("description"):
        short = g["description"] if len(g["description"]) < 90 else g["description"][:87] + "…"
        label(info, short, 8, color=MUTED, bg=PANEL2).pack(anchor="w")

    right = tk.Frame(row, bg=PANEL2)
    right.pack(side="right")
    if not me:
        label(right, "Üye girişi gerekli", 8, color=MUTED, bg=PANEL2).pack()
    elif me in g["members"]:
        role = soc.role_of(g, me)
        label(right, ROLE_LABEL[role], 8, True, color=ROLE_COLOR[role], bg=PANEL2).pack(side="left", padx=(0, 10))
        if g["requests"] and soc.is_staff(g, me):
            label(right, f"{len(g['requests'])} istek", 8, True, color=WARN, bg=PANEL2).pack(side="left", padx=(0, 10))
        Btn(right, "AÇ", lambda gid=g["id"]: GroupWindow.open_for(app, gid), size=8, pady=5).pack(side="left")
        _click(info, lambda gid=g["id"]: GroupWindow.open_for(app, gid))
    elif me in g.get("banned", []):
        label(right, "YASAKLI", 8, True, color=DANGER, bg=PANEL2).pack()
    elif me in g.get("requests", []):
        label(right, "İSTEK BEKLİYOR", 8, True, color=WARN, bg=PANEL2).pack(side="left", padx=(0, 8))
        Btn(right, "İPTAL", lambda gid=g["id"]: self._cancel_group_request(gid), kind="ghost", size=8, pady=5).pack(side="left")
    else:
        Btn(right, "İSTEK GÖNDER" if g.get("approval") else "KATIL",
            lambda gid=g["id"]: self._join_group(gid), size=8, pady=5).pack()


def create_group_action(self) -> None:
    s = self.app.sess.current
    if not s or s.role == "guest":
        return msgbox(self.app, "Üyelik gerekli", "Grup oluşturmak için üye hesabıyla giriş yap.")
    try:
        g = self.app.social.create_group(s.key, self.group_name.get(), approval=self.group_approval.get())
    except ValueError as e:
        return msgbox(self.app, "Grup", str(e))
    self.group_name.set("")
    self._refresh_groups()
    GroupWindow.open_for(self.app, g["id"])


def join_group_action(self, group_id) -> None:
    s = self.app.sess.current
    if not s or s.role == "guest":
        return msgbox(self.app, "Üyelik gerekli", "Gruba katılmak için üye hesabıyla giriş yap.")
    try:
        res = self.app.social.join_group(group_id, s.key)
    except ValueError as e:
        return msgbox(self.app, "Grup", str(e))
    self._refresh_groups()
    if res == "requested":
        msgbox(self.app, "İstek gönderildi", "Bu grup katılım için onay istiyor. İsteğin yöneticilere iletildi; "
                                             "onaylandığında bildirim alacaksın.", "ok")
    elif res == "joined":
        GroupWindow.open_for(self.app, group_id)


def cancel_request_action(self, group_id) -> None:
    s = self.app.sess.current
    if s:
        try:
            self.app.social.cancel_request(group_id, s.key)
        except ValueError as e:
            msgbox(self.app, "Grup", str(e))
        self._refresh_groups()


# =========================================================================== zengin kayıt (sohbet / konu gövdesi)
class RichLog(tk.Frame):
    """Avatarlı, resim destekli, kaydırılabilir mesaj listesi."""

    def __init__(self, master, app, bg: str = PANEL):
        super().__init__(master, bg=bg, highlightthickness=1, highlightbackground=LINE)
        self.app, self._bg = app, bg
        self._refs: list = []
        self._hint = False
        sb = ttk.Scrollbar(self, orient="vertical")
        sb.pack(side="right", fill="y")
        self.txt = tk.Text(self, bg=bg, fg=TEXT, bd=0, highlightthickness=0, wrap="word", padx=14, pady=10,
                           font=(FONT, 10), cursor="arrow", yscrollcommand=sb.set, spacing1=2, spacing3=2)
        self.txt.pack(side="left", fill="both", expand=True)
        sb.configure(command=self.txt.yview)
        t = self.txt
        t.tag_configure("name", font=(FONT, 10, "bold"), foreground=ACCENT_H)
        t.tag_configure("me", foreground="#7fb0ff")
        t.tag_configure("time", font=(FONT, 8), foreground=MUTED)
        t.tag_configure("body", lmargin1=42, lmargin2=42, spacing3=8)
        t.tag_configure("hint", foreground=MUTED, justify="center", spacing1=40)
        for r, c in ROLE_COLOR.items():
            t.tag_configure("role_" + r, font=(FONT, 8, "bold"), foreground=c)
        t.configure(state="disabled")

    def clear(self, hint: str = "") -> None:
        t = self.txt
        t.configure(state="normal")
        t.delete("1.0", "end")
        for w in t.winfo_children():
            w.destroy()
        self._refs.clear()
        self._hint = bool(hint)
        if hint:
            t.insert("end", hint, "hint")
        t.configure(state="disabled")

    def _thumb(self, path: str):
        try:
            with Image.open(path) as im:
                im = im.convert("RGB")
                im.thumbnail((360, 260), Image.Resampling.LANCZOS)
                ph = ImageTk.PhotoImage(im)
        except Exception:  # noqa: BLE001
            return None
        self._refs.append(ph)
        return ph

    def add(self, user_key: str, ts: float, text: str = "", image: Optional[str] = None, on_delete=None,
            me: str = "", role: str = "", force_end: bool = False) -> None:
        t = self.txt
        stick = force_end or t.yview()[1] > 0.97
        t.configure(state="normal")
        if self._hint:
            t.delete("1.0", "end")
            self._hint = False
        shown = _uname(self.app, user_key)
        ph = self.app.avatar_photo(shown, 30)
        self._refs.append(ph)
        t.image_create("end", image=ph, padx=6, align="center")
        t.insert("end", shown, ("name", "me") if user_key == me else ("name",))
        if role in ("owner", "admin", "mod"):
            t.insert("end", "  " + ROLE_LABEL[role], ("role_" + role,))
        t.insert("end", "   " + datetime.fromtimestamp(float(ts or time.time())).strftime("%d.%m %H:%M"), "time")
        if on_delete:
            x = tk.Label(t, text="  ✕", fg=MUTED, bg=self._bg, cursor="hand2", font=(FONT, 8, "bold"))
            x.bind("<Button-1>", lambda e: on_delete())
            x.bind("<Enter>", lambda e, w=x: w.configure(fg=DANGER))
            x.bind("<Leave>", lambda e, w=x: w.configure(fg=MUTED))
            t.window_create("end", window=x)
        t.insert("end", "\n")
        if text:
            t.insert("end", text + "\n", "body")
        if image:
            ph2 = self._thumb(image)
            if ph2 is not None:
                t.insert("end", "      ", "body")
                lab = tk.Label(t, image=ph2, bg=self._bg, bd=0, cursor="hand2")
                lab.bind("<Button-1>", lambda e, p=image: open_path(p))
                t.window_create("end", window=lab)
                t.insert("end", "\n", "body")
            else:
                t.insert("end", "[resim bulunamadı]\n", "body")
        t.configure(state="disabled")
        if stick:
            t.see("end")


class Composer(tk.Frame):
    """Metin kutusu + resim ekle + gönder. `on_send(text, image_path_or_None)` ValueError fırlatabilir."""

    def __init__(self, master, on_send, bg: str = BG):
        super().__init__(master, bg=bg)
        self._on_send = on_send
        self._bg = bg
        self.image = ""
        self.notice = label(self, "", 9, color=WARN, bg=bg)
        self.chip = tk.Frame(self, bg=bg)
        self.chip_lbl = label(self.chip, "", 9, color=ACCENT_H, bg=bg)
        self.chip_lbl.pack(side="left")
        x = tk.Label(self.chip, text="  ✕", fg=MUTED, bg=bg, cursor="hand2", font=(FONT, 9, "bold"))
        x.pack(side="left")
        x.bind("<Button-1>", lambda e: self.clear_image())
        self.bar = tk.Frame(self, bg=bg)
        self.bar.pack(fill="x")
        self.var = tk.StringVar()
        self.entry = make_entry(self.bar, self.var, 50)
        self.entry.pack(side="left", fill="x", expand=True, ipady=9)
        self.btn_img = Btn(self.bar, "📎 RESİM", self._pick, kind="ghost", size=9, pady=9)
        self.btn_img.pack(side="left", padx=(8, 0))
        self.btn_send = Btn(self.bar, "GÖNDER", self._send, pady=9)
        self.btn_send.pack(side="left", padx=(8, 0))
        self.entry.bind("<Return>", lambda e: self._send())

    def set_state(self, can_text: bool, can_image: bool, notice: str = "") -> None:
        self.entry.configure(state="normal" if can_text else "disabled")
        self.btn_send.set_enabled(can_text)
        self.btn_img.set_enabled(can_text and can_image)
        if not can_image:
            self.clear_image()
        if notice and not can_text:
            self.notice.configure(text=notice)
            self.notice.pack(anchor="w", pady=(0, 4), before=self.bar)
        else:
            self.notice.pack_forget()

    def clear_image(self) -> None:
        self.image = ""
        self.chip.pack_forget()

    def _pick(self) -> None:
        p = _pick_image(self.winfo_toplevel())
        if p:
            self.image = p
            self.chip_lbl.configure(text="📎 " + os.path.basename(p))
            self.chip.pack(anchor="w", pady=(0, 4), before=self.bar)

    def _send(self) -> None:
        text = self.var.get().strip()
        if not text and not self.image:
            return
        if str(self.entry.cget("state")) == "disabled":
            return
        try:
            self._on_send(text, self.image or None)
        except ValueError as e:
            return _err(self, e)
        self.var.set("")
        self.clear_image()
        self.entry.focus_set()


# =========================================================================== diyaloglar
class NewTopicDialog(Dialog):
    def __init__(self, master, app, gid: str):
        super().__init__(master, "Yeni konu", 560)
        self.app, self.gid = app, gid
        me = app.sess.current.key
        g = app.social.group(gid)
        label(self.body, "YENİ KONU", 14, True, color=ACCENT_H).pack(anchor="w")
        label(self.body, g["name"] if g else "", 9, color=MUTED).pack(anchor="w", pady=(2, 10))
        label(self.body, "Başlık", 9, color=MUTED).pack(anchor="w")
        self.v_title = tk.StringVar()
        make_entry(self.body, self.v_title, 60).pack(fill="x", ipady=5, pady=(2, 10))
        label(self.body, "İçerik", 9, color=MUTED).pack(anchor="w")
        self.txt = tk.Text(self.body, height=9, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat",
                           font=(FONT, 10), wrap="word", highlightthickness=1, highlightbackground=LINE,
                           highlightcolor=ACCENT, padx=8, pady=6)
        self.txt.pack(fill="x", pady=(2, 8))
        self.image = ""
        self.can_img = bool(g and app.social.can(g, me, "image"))
        irow = tk.Frame(self.body, bg=PANEL)
        irow.pack(fill="x")
        self.btn_img = Btn(irow, "📎 RESİM EKLE", self._pick, kind="ghost", size=9, pady=6)
        self.btn_img.pack(side="left")
        self.btn_img.set_enabled(self.can_img)
        self.img_lbl = label(irow, "" if self.can_img else "Bu grupta resim ekleme yetkin yok.", 9,
                             color=MUTED if self.can_img else WARN)
        self.img_lbl.pack(side="left", padx=10)
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(anchor="e", pady=(16, 0))
        Btn(row, "VAZGEÇ", self.close, kind="ghost").pack(side="left", padx=(0, 8))
        Btn(row, "KONUYU AÇ", self._submit).pack(side="left")
        self.present()

    def _pick(self) -> None:
        p = _pick_image(self)
        if p:
            self.image = p
            self.img_lbl.configure(text="📎 " + os.path.basename(p), fg=ACCENT_H)

    def _submit(self) -> None:
        me = self.app.sess.current.key
        try:
            t = self.app.social.topic_create(self.gid, me, self.v_title.get(), self.txt.get("1.0", "end"),
                                             self.image or None)
        except ValueError as e:
            return _err(self, e)
        self.close(t["id"])


class MemberDialog(Dialog):
    """Bir üyeyi yönet: rol ver, yetkileri aç/kapat, sustur, çıkar, yasakla."""

    def __init__(self, master, app, gid: str, target: str, on_change=None):
        super().__init__(master, "Üye", 470)
        self.app, self.gid, self.target, self.on_change = app, gid, target, on_change
        self.me = app.sess.current.key
        self.soc = app.social
        self._draw()
        self.present()

    def _draw(self) -> None:
        for w in self.body.winfo_children():
            w.destroy()
        soc, app, target, me = self.soc, self.app, self.target, self.me
        g = soc.group(self.gid)
        if g is None or target not in g["members"]:
            return self.close()
        role = soc.role_of(g, target)
        head = tk.Frame(self.body, bg=PANEL)
        head.pack(fill="x")
        tk.Label(head, image=app.avatar_photo(_uname(app, target), 56), bg=PANEL, bd=0).pack(side="left")
        info = tk.Frame(head, bg=PANEL)
        info.pack(side="left", padx=14)
        label(info, _uname(app, target), 14, True).pack(anchor="w")
        label(info, ROLE_LABEL[role], 9, True, color=ROLE_COLOR[role]).pack(anchor="w")
        st = _state(app, target, me)
        stl = tk.Frame(info, bg=PANEL)
        stl.pack(anchor="w")
        tk.Frame(stl, bg=PRESENCE_COLORS.get(st, MUTED), width=8, height=8).pack(side="left")
        label(stl, " " + presence_label(st), 9, color=PRESENCE_COLORS.get(st, MUTED)).pack(side="left")
        Btn(self.body, "PROFİLİNİ GÖRÜNTÜLE", self._profile, kind="ghost", size=9, pady=6).pack(anchor="w", pady=(12, 0))
        tk.Frame(self.body, bg=LINE, height=1).pack(fill="x", pady=12)

        arank, trank = soc.rank(g, me), soc.rank(g, target)
        if target == me or arank <= trank or arank < ROLE_RANK["mod"]:
            label(self.body, "Bu üye üzerinde yönetim yetkin yok." if target != me else "Bu sensin.", 9,
                  color=MUTED).pack(anchor="w")
            Btn(self.body, "KAPAT", self.close, kind="ghost").pack(anchor="e", pady=(14, 0))
            return

        # ---- roller
        if arank >= ROLE_RANK["admin"]:
            label(self.body, "ROL", 9, True, color=MUTED).pack(anchor="w")
            rr = tk.Frame(self.body, bg=PANEL)
            rr.pack(fill="x", pady=(4, 10))
            options = [("member", "ÜYE")]
            options.append(("mod", "MODERATÖR"))
            if arank >= ROLE_RANK["owner"]:
                options.append(("admin", "YÖNETİCİ"))
            for key, txt in options:
                Btn(rr, txt, lambda k=key: self._role(k), kind="primary" if role == key else "ghost",
                    size=8, pady=5, padx=12).pack(side="left", padx=(0, 6))

        # ---- yetkiler
        if not soc.is_staff(g, target):
            label(self.body, "YETKİLER", 9, True, color=MUTED).pack(anchor="w")
            label(self.body, "Kapalı olan yetki bu üye için engellenir.", 8, color=MUTED).pack(anchor="w", pady=(0, 4))
            self._vars: dict[str, tk.BooleanVar] = {}
            for p, txt in PERMS:
                allowed = arank >= ROLE_RANK["admin"] or p == "chat"
                v = tk.BooleanVar(value=soc.can(g, target, p))
                self._vars[p] = v
                cb = make_check(self.body, txt + ("  (susturma)" if p == "chat" and arank < ROLE_RANK["admin"] else ""), v)
                cb.configure(command=lambda k=p: self._perm(k), state="normal" if allowed else "disabled")
                cb.pack(anchor="w")
            if arank >= ROLE_RANK["admin"] and g["perms"].get(target):
                Btn(self.body, "YETKİLERİ VARSAYILANA DÖNDÜR", self._reset, kind="ghost", size=8, pady=4).pack(anchor="w", pady=(6, 0))
        tk.Frame(self.body, bg=LINE, height=1).pack(fill="x", pady=12)

        # ---- tehlikeli işlemler
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(fill="x")
        Btn(row, "GRUPTAN ÇIKAR", lambda: self._kick(False), kind="danger", size=8, pady=5).pack(side="left")
        if arank >= ROLE_RANK["admin"]:
            Btn(row, "YASAKLA", lambda: self._kick(True), kind="danger", size=8, pady=5).pack(side="left", padx=6)
        if arank >= ROLE_RANK["owner"]:
            Btn(row, "SAHİPLİĞİ DEVRET", self._transfer, kind="ghost", size=8, pady=5).pack(side="left")
        Btn(self.body, "KAPAT", self.close, kind="ghost").pack(anchor="e", pady=(14, 0))

    def _done(self) -> None:
        if self.on_change:
            self.on_change()
        try:
            self._draw()
            self.update_idletasks()
            self.geometry("")
        except tk.TclError:
            pass

    def _do(self, fn, *a) -> None:
        try:
            fn(self.gid, self.me, self.target, *a)
        except ValueError as e:
            _err(self, e)
        self._done()

    def _profile(self) -> None:
        from .views import PublicProfileWindow
        reg = self.app._public_profiles
        win = reg.get(self.target)
        try:
            if win is not None and win.winfo_exists():
                win.deiconify(); win.lift(); win.focus_force()
                return
        except tk.TclError:
            pass
        if self.target in self.app.users.users:
            reg[self.target] = PublicProfileWindow(self.app, self.target, self._parent)

    def _role(self, role: str) -> None:
        self._do(self.soc.set_role, role)

    def _perm(self, perm: str) -> None:
        self._do(self.soc.set_member_perm, perm, self._vars[perm].get())

    def _reset(self) -> None:
        self._do(self.soc.reset_member_perms)

    def _kick(self, ban: bool) -> None:
        name = _uname(self.app, self.target)
        if not confirm(self, "Yasakla" if ban else "Gruptan çıkar",
                       f"{name} {'gruptan yasaklanacak ve bir daha katılamayacak' if ban else 'gruptan çıkarılacak'}. Emin misin?",
                       "EVET", danger=True):
            return
        try:
            self.soc.kick(self.gid, self.me, self.target, ban=ban)
        except ValueError as e:
            return _err(self, e)
        if self.on_change:
            self.on_change()
        self.close()

    def _transfer(self) -> None:
        name = _uname(self.app, self.target)
        if not confirm(self, "Sahipliği devret",
                       f"Grubun kurucusu {name} olacak, sen yönetici olarak kalacaksın. Emin misin?", "DEVRET", danger=True):
            return
        try:
            self.soc.transfer_owner(self.gid, self.me, self.target)
        except ValueError as e:
            return _err(self, e)
        if self.on_change:
            self.on_change()
        self.close()


# =========================================================================== grup penceresi
class GroupWindow(tk.Toplevel):
    _open: dict = {}
    TABS = (("chat", "💬  SOHBET"), ("topics", "📋  KONULAR"), ("members", "👥  ÜYELER"),
            ("requests", "📨  İSTEKLER"), ("settings", "⚙  AYARLAR"))

    @classmethod
    def open_for(cls, app, gid: str) -> Optional["GroupWindow"]:
        s = app.sess.current
        g = app.social.group(gid)
        if not s or s.role == "guest" or g is None or s.key not in g["members"]:
            return None
        win = cls._open.get(gid)
        try:
            if win is not None and win.winfo_exists():
                win.deiconify(); win.lift(); win.focus_force()
                return win
        except tk.TclError:
            pass
        cls._open[gid] = win = cls(app, gid)
        return win

    def __init__(self, app, gid: str):
        super().__init__(app)
        self.app, self.gid = app, gid
        self.soc = app.social
        self.me = app.sess.current.key
        self.g = self.soc.group(gid)
        self.configure(bg=BG)
        self.title(f"{self.g['name']} — Grup")
        self.geometry("1080x700")
        self.minsize(900, 580)
        set_icon(self)
        self.tab = "chat"
        self._pages: dict[str, tk.Frame] = {}
        self._sigs: dict = {}
        self._rendered_chat = 0
        self._open_topic: Optional[str] = None
        self._tab_btns: dict[str, tk.Label] = {}
        self._tabs_key = None
        self._job = None
        self._build()
        self._sync(first=True)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(30, lambda: dark_titlebar(self))
        self._job = self.after(2000, self._tick)

    # ------------------------------------------------------------------ kurulum
    def _build(self) -> None:
        head = tk.Frame(self, bg=PANEL, padx=18, pady=12)
        head.pack(fill="x")
        self.head_av = tk.Label(head, bg=PANEL, bd=0)
        self.head_av.pack(side="left")
        mid = tk.Frame(head, bg=PANEL)
        mid.pack(side="left", padx=14, fill="x", expand=True)
        self.head_name = label(mid, "", 16, True, bg=PANEL)
        self.head_name.pack(anchor="w")
        self.head_desc = label(mid, "", 9, color=MUTED, bg=PANEL, wraplength=640, justify="left")
        self.head_desc.pack(anchor="w")
        self.head_stat = label(mid, "", 9, color=ACCENT_H, bg=PANEL)
        self.head_stat.pack(anchor="w", pady=(2, 0))
        right = tk.Frame(head, bg=PANEL)
        right.pack(side="right")
        self.head_role = label(right, "", 9, True, bg=PANEL)
        self.head_role.pack(anchor="e")
        Btn(right, "GRUPTAN AYRIL", self._leave, kind="danger", size=8, pady=5).pack(anchor="e", pady=(6, 0))
        tk.Frame(self, bg=LINE, height=1).pack(fill="x")

        self.tabbar = tk.Frame(self, bg=PANEL2)
        self.tabbar.pack(fill="x")
        tk.Frame(self, bg=LINE, height=1).pack(fill="x")

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        side = tk.Frame(body, bg=PANEL, width=240)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        tk.Frame(body, bg=LINE, width=1).pack(side="right", fill="y")
        label(side, "ÜYELER", 10, True, color=MUTED, bg=PANEL).pack(anchor="w", padx=14, pady=(12, 4))
        self.side_scroll = ScrollFrame(side, bg=PANEL)
        self.side_scroll.pack(fill="both", expand=True)
        self.side_inner = self.side_scroll.inner
        self.main = tk.Frame(body, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)

    def _alive(self) -> bool:
        try:
            return bool(self.winfo_exists())
        except tk.TclError:
            return False

    def _close(self) -> None:
        if self._job:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        GroupWindow._open.pop(self.gid, None)
        self.destroy()

    # ------------------------------------------------------------------ yetki özetleri
    @property
    def role(self) -> str:
        return self.soc.role_of(self.g, self.me)

    def _rank(self) -> int:
        return self.soc.rank(self.g, self.me)

    def _allowed_tabs(self) -> list[str]:
        out = ["chat", "topics", "members"]
        if self._rank() >= ROLE_RANK["mod"]:
            out.append("requests")
        if self._rank() >= ROLE_RANK["admin"]:
            out.append("settings")
        return out

    # ------------------------------------------------------------------ canlı yenileme
    def _tick(self) -> None:
        if not self._alive():
            return
        try:
            self._sync()
        except tk.TclError:
            return
        if self._alive():
            self._job = self.after(2000, self._tick)

    def _sync(self, first: bool = False) -> None:
        g = self.soc.group(self.gid)
        if g is None or self.me not in g["members"]:
            why = "Bu grup silindi." if g is None else "Artık bu grubun üyesi değilsin."
            try:
                self.app.notify(why, "warn")
            except Exception:  # noqa: BLE001
                pass
            _refresh_profile_groups(self.app)
            return self._close()
        self.g = g
        self._paint_header()
        tabs = self._allowed_tabs()
        tkey = (tuple(tabs), len(g["requests"]) if "requests" in tabs else 0)
        if tkey != self._tabs_key:
            self._tabs_key = tkey
            self._build_tabs(tabs)
        if self.tab not in tabs:
            self.tab = "chat"
        if first or self._changed("side", self._side_sig()):
            self._render_side()
        if first:
            self._show_tab(self.tab)
        else:
            self._refresh_tab()

    def _changed(self, name: str, sig) -> bool:
        if self._sigs.get(name) == sig:
            return False
        self._sigs[name] = sig
        return True

    def _side_sig(self):
        g = self.g
        return tuple((u, _state(self.app, u, self.me), self.soc.role_of(g, u)) for u in g["members"]) + (
            tuple(sorted(g["banned"])),)

    def _paint_header(self) -> None:
        g = self.g
        sig = (g["name"], g["description"], g["approval"], self.soc.avatar_path(g), len(g["members"]), self.role,
               tuple(_state(self.app, u, self.me) in ACTIVE_STATES for u in g["members"]))
        if not self._changed("head", sig):
            return
        self.title(f"{g['name']} — Grup")
        self.head_av.configure(image=_group_photo(self.app, g, 64))
        self.head_name.configure(text=g["name"])
        self.head_desc.configure(text=g["description"] or "Açıklama yok.")
        active = sum(1 for u in g["members"] if _state(self.app, u, self.me) in ACTIVE_STATES)
        lock = "   ·   🔒 Katılım onaylı" if g["approval"] else ""
        self.head_stat.configure(text=f"👥 {len(g['members'])} üye   ·   🟢 {active} çevrimiçi{lock}")
        self.head_role.configure(text=ROLE_LABEL[self.role], fg=ROLE_COLOR[self.role])

    def _build_tabs(self, tabs: list[str]) -> None:
        for w in self.tabbar.winfo_children():
            w.destroy()
        self._tab_btns.clear()
        names = dict(self.TABS)
        for k in tabs:
            txt = names[k]
            if k == "requests" and self.g["requests"]:
                txt += f"  ({len(self.g['requests'])})"
            b = tk.Label(self.tabbar, text=txt, bg=PANEL2, fg=WARN if (k == "requests" and self.g["requests"]) else MUTED,
                         font=(FONT, 9, "bold"), padx=16, pady=10, cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, kk=k: self._show_tab(kk))
            self._tab_btns[k] = b
        self._paint_tabs()

    def _paint_tabs(self) -> None:
        for k, b in self._tab_btns.items():
            sel = k == self.tab
            warn = k == "requests" and self.g["requests"]
            b.configure(bg=BG if sel else PANEL2, fg=TEXT if sel else (WARN if warn else MUTED))

    def _show_tab(self, key: str) -> None:
        if key not in self._allowed_tabs():
            key = "chat"
        for f in self._pages.values():
            f.pack_forget()
        self.tab = key
        self._paint_tabs()
        if key not in self._pages:
            page = tk.Frame(self.main, bg=BG, padx=18, pady=14)
            self._pages[key] = page
            getattr(self, "_build_" + key)(page)
        self._pages[key].pack(fill="both", expand=True)
        self._sigs.pop("tab_" + key, None)
        self._refresh_tab(force=True)

    def _refresh_tab(self, force: bool = False) -> None:
        k = self.tab
        if k == "chat":
            self._chat_update()
        elif k == "topics":
            sig = self._topics_sig()
            if force or self._changed("tab_topics", sig):
                self._render_topics()
        elif k == "members":
            sig = (self._side_sig(), tuple(sorted((u, tuple(sorted(p.items()))) for u, p in self.g["perms"].items())),
                   tuple(self.g["defaults"].items()))
            if force or self._changed("tab_members", sig):
                self._render_members()
        elif k == "requests":
            if force or self._changed("tab_requests", tuple(self.g["requests"])):
                self._render_requests()
        elif k == "settings":
            if force:
                self._render_settings()

    # ------------------------------------------------------------------ sağ panel: kim aktif, kim çevrimdışı
    def _render_side(self) -> None:
        for w in self.side_inner.winfo_children():
            w.destroy()
        g, soc, app, me = self.g, self.soc, self.app, self.me

        def key(u):
            return (-soc.rank(g, u), _uname(app, u).casefold())

        act = sorted((u for u in g["members"] if _state(app, u, me) in ACTIVE_STATES), key=key)
        off = sorted((u for u in g["members"] if _state(app, u, me) not in ACTIVE_STATES), key=key)
        for title, users, dim in ((f"ÇEVRİMİÇİ — {len(act)}", act, False), (f"ÇEVRİMDIŞI — {len(off)}", off, True)):
            label(self.side_inner, title, 8, True, color=OK if not dim else MUTED, bg=PANEL).pack(
                anchor="w", padx=14, pady=(10, 4))
            if not users:
                label(self.side_inner, "Kimse yok", 9, color=MUTED, bg=PANEL).pack(anchor="w", padx=14)
            for u in users:
                self._side_row(u, dim)

    def _side_row(self, u: str, dim: bool) -> None:
        st = _state(self.app, u, self.me)
        role = self.soc.role_of(self.g, u)
        row = tk.Frame(self.side_inner, bg=PANEL, padx=10, pady=4, cursor="hand2")
        row.pack(fill="x")
        tk.Label(row, image=self.app.avatar_photo(_uname(self.app, u), 30), bg=PANEL, bd=0).pack(side="left")
        info = tk.Frame(row, bg=PANEL)
        info.pack(side="left", padx=8, fill="x", expand=True)
        nm = tk.Frame(info, bg=PANEL)
        nm.pack(anchor="w")
        label(nm, _uname(self.app, u) + ("  (sen)" if u == self.me else ""), 9, True,
              color=MUTED if dim else TEXT, bg=PANEL).pack(side="left")
        if role != "member":
            label(nm, "  " + ROLE_LABEL[role], 7, True, color=ROLE_COLOR[role], bg=PANEL).pack(side="left")
        label(info, presence_label(st), 8, color=PRESENCE_COLORS.get(st, MUTED), bg=PANEL).pack(anchor="w")
        tk.Frame(row, bg=PRESENCE_COLORS.get(st, MUTED), width=9, height=9).pack(side="right")
        _click(row, lambda uu=u: self._member_click(uu))

    def _member_click(self, u: str) -> None:
        MemberDialog(self, self.app, self.gid, u, on_change=self._force_refresh)

    def _force_refresh(self) -> None:
        self._sigs.clear()
        if self._alive():
            self._sync(first=True)

    # ------------------------------------------------------------------ SOHBET
    def _build_chat(self, page: tk.Frame) -> None:
        self.chat_log = RichLog(page, self.app)
        self.chat_log.pack(fill="both", expand=True, pady=(0, 10))
        self.composer = Composer(page, self._chat_send)
        self.composer.pack(fill="x")
        self._rendered_chat = 0
        self._chat_perm_sig = None

    def _chat_send(self, text: str, image: Optional[str]) -> None:
        self.soc.chat_send(self.gid, self.me, text, image)
        self._chat_update(force_end=True)

    def _chat_update(self, force_end: bool = False) -> None:
        if "chat" not in self._pages:
            return
        g, soc = self.g, self.soc
        psig = (soc.can(g, self.me, "chat"), soc.can(g, self.me, "image"))
        if psig != self._chat_perm_sig:
            self._chat_perm_sig = psig
            self.composer.set_state(psig[0], psig[1], "Bu grupta sohbette yazma yetkin yok (susturuldun).")
        msgs = soc.chat_messages(self.gid)
        ids = [int(m["id"]) for m in msgs]
        # silinen mesaj varsa baştan çiz
        if self._rendered_chat and (not ids or ids[-1] < self._rendered_chat or
                                    self._sigs.get("chat_ids") != tuple(i for i in ids if i <= self._rendered_chat)):
            self._rendered_chat = 0
        if self._rendered_chat == 0:
            self.chat_log.clear("Henüz mesaj yok.\nİlk mesajı sen yaz!" if not msgs else "")
        new = [m for m in msgs if int(m["id"]) > self._rendered_chat]
        for m in new:
            can_del = m["user"] == self.me or soc.is_staff(g, self.me)
            self.chat_log.add(m["user"], m["ts"], m.get("text", ""), soc.image_path(g, m.get("image", "")),
                              (lambda mid=m["id"]: self._chat_delete(mid)) if can_del else None,
                              me=self.me, role=soc.role_of(g, m["user"]), force_end=force_end or self._rendered_chat == 0)
            self._rendered_chat = int(m["id"])
        self._sigs["chat_ids"] = tuple(ids)

    def _chat_delete(self, mid: int) -> None:
        try:
            self.soc.chat_delete(self.gid, self.me, mid)
        except ValueError as e:
            _err(self, e)
        self._rendered_chat = 0
        self._chat_update()

    # ------------------------------------------------------------------ KONULAR
    def _build_topics(self, page: tk.Frame) -> None:
        self.topics_host = page

    def _topics_sig(self):
        g = self.g
        if self._open_topic:
            t = self.soc.topic(self.gid, self._open_topic)
            tsig = (t["updated"], len(t["posts"]), t["pinned"], t["locked"]) if t else None
            return ("view", self._open_topic, tsig, self.soc.can(g, self.me, "reply"), self.soc.can(g, self.me, "image"))
        return ("list", tuple((t["id"], t["updated"], len(t["posts"]), t["pinned"], t["locked"]) for t in g["topics"]),
                self.soc.can(g, self.me, "topic"))

    def _render_topics(self) -> None:
        for w in self.topics_host.winfo_children():
            w.destroy()
        if self._open_topic and self.soc.topic(self.gid, self._open_topic):
            self._render_topic_view(self._open_topic)
        else:
            self._open_topic = None
            self._render_topic_list()

    def _render_topic_list(self) -> None:
        host, g, soc = self.topics_host, self.g, self.soc
        top = tk.Frame(host, bg=BG)
        top.pack(fill="x", pady=(0, 10))
        label(top, "KONULAR", 14, True, color=ACCENT_H).pack(side="left")
        b = Btn(top, "＋ YENİ KONU", self._new_topic, size=9, pady=6)
        b.pack(side="right")
        if not soc.can(g, self.me, "topic"):
            b.set_enabled(False)
            label(top, "Konu açma yetkin yok", 9, color=WARN).pack(side="right", padx=10)
        sf = ScrollFrame(host, bg=BG)
        sf.pack(fill="both", expand=True)
        topics = soc.topics(self.gid)
        if not topics:
            label(sf.inner, "Henüz konu yok. İlk konuyu sen aç!", 10, color=MUTED, bg=BG).pack(pady=30)
        for t in topics:
            row = tk.Frame(sf.inner, bg=PANEL2, padx=12, pady=9, cursor="hand2")
            row.pack(fill="x", pady=3)
            tk.Label(row, image=self.app.avatar_photo(_uname(self.app, t["author"]), 34), bg=PANEL2, bd=0).pack(side="left")
            info = tk.Frame(row, bg=PANEL2)
            info.pack(side="left", padx=12, fill="x", expand=True)
            prefix = ("📌 " if t.get("pinned") else "") + ("🔒 " if t.get("locked") else "")
            label(info, prefix + t["title"], 10, True, bg=PANEL2).pack(anchor="w")
            label(info, f"{_uname(self.app, t['author'])}  ·  {datetime.fromtimestamp(t['ts']).strftime('%d.%m.%Y %H:%M')}",
                  8, color=MUTED, bg=PANEL2).pack(anchor="w")
            n = len(t["posts"])
            label(row, f"💬 {n}", 9, True, color=ACCENT_H if n else MUTED, bg=PANEL2).pack(side="right")
            _click(row, lambda tid=t["id"]: self._open_topic_view(tid))

    def _new_topic(self) -> None:
        d = NewTopicDialog(self, self.app, self.gid)
        tid = d.wait() if hasattr(d, "wait") else None
        if tid:
            self._open_topic_view(tid)

    def _open_topic_view(self, tid: str) -> None:
        self._open_topic = tid
        self._sigs.pop("tab_topics", None)
        self._refresh_tab(force=True)

    def _close_topic_view(self) -> None:
        self._open_topic = None
        self._refresh_tab(force=True)

    def _render_topic_view(self, tid: str) -> None:
        host, g, soc = self.topics_host, self.g, self.soc
        t = soc.topic(self.gid, tid)
        top = tk.Frame(host, bg=BG)
        top.pack(fill="x", pady=(0, 8))
        Btn(top, "← KONULAR", self._close_topic_view, kind="ghost", size=8, pady=5).pack(side="left")
        label(top, ("📌 " if t["pinned"] else "") + ("🔒 " if t["locked"] else "") + t["title"], 13, True,
              color=ACCENT_H, wraplength=560, justify="left").pack(side="left", padx=12)
        if soc.is_staff(g, self.me):
            Btn(top, "SİL", lambda: self._topic_delete(tid), kind="danger", size=8, pady=5).pack(side="right")
            Btn(top, "KİLİDİ AÇ" if t["locked"] else "KİLİTLE", lambda: self._topic_flag(tid, locked=not t["locked"]),
                kind="ghost", size=8, pady=5).pack(side="right", padx=6)
            Btn(top, "SABİTLEMEYİ KALDIR" if t["pinned"] else "SABİTLE", lambda: self._topic_flag(tid, pinned=not t["pinned"]),
                kind="ghost", size=8, pady=5).pack(side="right")
        elif t["author"] == self.me:
            Btn(top, "KONUMU SİL", lambda: self._topic_delete(tid), kind="danger", size=8, pady=5).pack(side="right")

        log = RichLog(host, self.app)
        log.pack(fill="both", expand=True, pady=(0, 10))
        log.add(t["author"], t["ts"], t.get("text", ""), soc.image_path(g, t.get("image", "")), None,
                me=self.me, role=soc.role_of(g, t["author"]), force_end=False)
        for p in t["posts"]:
            can_del = p["author"] == self.me or soc.is_staff(g, self.me)
            log.add(p["author"], p["ts"], p.get("text", ""), soc.image_path(g, p.get("image", "")),
                    (lambda pid=p["id"]: self._post_delete(tid, pid)) if can_del else None,
                    me=self.me, role=soc.role_of(g, p["author"]))
        comp = Composer(host, lambda text, img: self._reply(tid, text, img))
        comp.pack(fill="x")
        can_reply = soc.can(g, self.me, "reply") and (not t["locked"] or soc.is_staff(g, self.me))
        comp.set_state(can_reply, soc.can(g, self.me, "image"),
                       "Bu konu kilitli." if t["locked"] else "Bu grupta cevap yazma yetkin yok.")

    def _reply(self, tid: str, text: str, image: Optional[str]) -> None:
        self.soc.topic_reply(self.gid, self.me, tid, text, image)
        self._sigs.pop("tab_topics", None)
        self._refresh_tab(force=True)

    def _topic_flag(self, tid: str, **kw) -> None:
        try:
            self.soc.topic_flag(self.gid, self.me, tid, **kw)
        except ValueError as e:
            _err(self, e)
        self._refresh_tab(force=True)

    def _topic_delete(self, tid: str) -> None:
        if not confirm(self, "Konuyu sil", "Bu konu ve tüm cevapları silinecek. Emin misin?", "SİL", danger=True):
            return
        try:
            self.soc.topic_delete(self.gid, self.me, tid)
        except ValueError as e:
            _err(self, e)
        self._open_topic = None
        self._refresh_tab(force=True)

    def _post_delete(self, tid: str, pid: str) -> None:
        try:
            self.soc.post_delete(self.gid, self.me, tid, pid)
        except ValueError as e:
            _err(self, e)
        self._refresh_tab(force=True)

    # ------------------------------------------------------------------ ÜYELER
    def _build_members(self, page: tk.Frame) -> None:
        top = tk.Frame(page, bg=BG)
        top.pack(fill="x", pady=(0, 8))
        label(top, "ÜYELER", 14, True, color=ACCENT_H).pack(side="left")
        label(page, "Bir üyeye tıklayarak rol verebilir, yetkilerini düzenleyebilir veya gruptan çıkarabilirsin.",
              9, color=MUTED, bg=BG).pack(anchor="w", pady=(0, 8))
        self.members_scroll = ScrollFrame(page, bg=BG)
        self.members_scroll.pack(fill="both", expand=True)

    def _render_members(self) -> None:
        inner = self.members_scroll.inner
        for w in inner.winfo_children():
            w.destroy()
        g, soc, app = self.g, self.soc, self.app
        order = sorted(g["members"], key=lambda u: (-soc.rank(g, u), _uname(app, u).casefold()))
        for u in order:
            st = _state(app, u, self.me)
            role = soc.role_of(g, u)
            row = tk.Frame(inner, bg=PANEL2, padx=12, pady=8, cursor="hand2")
            row.pack(fill="x", pady=3)
            tk.Label(row, image=app.avatar_photo(_uname(app, u), 36), bg=PANEL2, bd=0).pack(side="left")
            info = tk.Frame(row, bg=PANEL2)
            info.pack(side="left", padx=12)
            label(info, _uname(app, u) + ("  (sen)" if u == self.me else ""), 10, True, bg=PANEL2).pack(anchor="w")
            sl = tk.Frame(info, bg=PANEL2)
            sl.pack(anchor="w")
            tk.Frame(sl, bg=PRESENCE_COLORS.get(st, MUTED), width=8, height=8).pack(side="left")
            label(sl, "  " + presence_label(st), 8, color=PRESENCE_COLORS.get(st, MUTED), bg=PANEL2).pack(side="left")
            label(row, ROLE_LABEL[role], 8, True, color=ROLE_COLOR[role], bg=PANEL2).pack(side="right")
            if role == "member":
                own = g["perms"].get(u, {})
                off = [txt for p, txt in PERMS if not soc.can(g, u, p)]
                if off:
                    label(row, "Kısıtlı: " + ", ".join(off), 8, color=WARN, bg=PANEL2).pack(side="right", padx=14)
            _click(row, lambda uu=u: self._member_click(uu))

    # ------------------------------------------------------------------ İSTEKLER
    def _build_requests(self, page: tk.Frame) -> None:
        label(page, "KATILIM İSTEKLERİ", 14, True, color=ACCENT_H).pack(anchor="w", pady=(0, 4))
        label(page, "Gruba katılmak isteyenleri onayla veya reddet.", 9, color=MUTED, bg=BG).pack(anchor="w", pady=(0, 8))
        self.req_scroll = ScrollFrame(page, bg=BG)
        self.req_scroll.pack(fill="both", expand=True)

    def _render_requests(self) -> None:
        inner = self.req_scroll.inner
        for w in inner.winfo_children():
            w.destroy()
        reqs = list(self.g["requests"])
        if not reqs:
            label(inner, "Bekleyen istek yok.", 10, color=MUTED, bg=BG).pack(pady=30)
        for u in reqs:
            row = tk.Frame(inner, bg=PANEL2, padx=12, pady=9)
            row.pack(fill="x", pady=3)
            tk.Label(row, image=self.app.avatar_photo(_uname(self.app, u), 38), bg=PANEL2, bd=0).pack(side="left")
            label(row, _uname(self.app, u), 10, True, bg=PANEL2).pack(side="left", padx=12)
            Btn(row, "REDDET", lambda uu=u: self._decide(uu, False), kind="danger", size=8, pady=5).pack(side="right")
            Btn(row, "ONAYLA", lambda uu=u: self._decide(uu, True), kind="success", size=8, pady=5).pack(side="right", padx=6)

    def _decide(self, user: str, ok: bool) -> None:
        try:
            (self.soc.approve_request if ok else self.soc.reject_request)(self.gid, self.me, user)
        except ValueError as e:
            _err(self, e)
        self._force_refresh()

    # ------------------------------------------------------------------ AYARLAR
    def _build_settings(self, page: tk.Frame) -> None:
        self.settings_scroll = ScrollFrame(page, bg=BG)
        self.settings_scroll.pack(fill="both", expand=True)

    def _render_settings(self) -> None:
        inner = self.settings_scroll.inner
        for w in inner.winfo_children():
            w.destroy()
        g, soc = self.g, self.soc
        label(inner, "GRUP AYARLARI", 14, True, color=ACCENT_H, bg=BG).pack(anchor="w", pady=(0, 10))

        # ---- grup resmi
        box = tk.Frame(inner, bg=PANEL2, padx=14, pady=12)
        box.pack(fill="x", pady=4)
        label(box, "GRUP RESMİ", 9, True, color=MUTED, bg=PANEL2).pack(anchor="w")
        r = tk.Frame(box, bg=PANEL2)
        r.pack(fill="x", pady=(8, 0))
        tk.Label(r, image=_group_photo(self.app, g, 72), bg=PANEL2, bd=0).pack(side="left")
        bb = tk.Frame(r, bg=PANEL2)
        bb.pack(side="left", padx=16)
        Btn(bb, "RESİM DEĞİŞTİR", self._set_avatar, size=9, pady=6).pack(anchor="w")
        Btn(bb, "RESMİ KALDIR", self._clear_avatar, kind="ghost", size=9, pady=6).pack(anchor="w", pady=(6, 0))

        # ---- bilgiler
        box = tk.Frame(inner, bg=PANEL2, padx=14, pady=12)
        box.pack(fill="x", pady=4)
        label(box, "GRUP ADI", 9, True, color=MUTED, bg=PANEL2).pack(anchor="w")
        self.v_name = tk.StringVar(value=g["name"])
        make_entry(box, self.v_name, 40).pack(fill="x", ipady=5, pady=(3, 8))
        label(box, "AÇIKLAMA", 9, True, color=MUTED, bg=PANEL2).pack(anchor="w")
        self.v_desc = tk.StringVar(value=g["description"])
        make_entry(box, self.v_desc, 40).pack(fill="x", ipady=5, pady=(3, 8))
        self.v_appr = tk.BooleanVar(value=g["approval"])
        make_check(box, "Gruba katılmak için yönetici/moderatör onayı gereksin", self.v_appr).pack(anchor="w")
        Btn(box, "KAYDET", self._save_info, size=9, pady=6).pack(anchor="e", pady=(8, 0))

        # ---- varsayılan yetkiler
        box = tk.Frame(inner, bg=PANEL2, padx=14, pady=12)
        box.pack(fill="x", pady=4)
        label(box, "VARSAYILAN ÜYE YETKİLERİ", 9, True, color=MUTED, bg=PANEL2).pack(anchor="w")
        label(box, "Yeni ve ayrı yetkisi verilmemiş tüm üyeler için geçerlidir. Tek bir üyenin yetkisini "
                   "Üyeler sekmesinden değiştirebilirsin.", 8, color=MUTED, bg=PANEL2, wraplength=620, justify="left").pack(anchor="w", pady=(2, 6))
        self._dvars: dict[str, tk.BooleanVar] = {}
        for p, txt in PERMS:
            v = tk.BooleanVar(value=g["defaults"].get(p, True))
            self._dvars[p] = v
            cb = make_check(box, txt, v)
            cb.configure(command=lambda k=p: self._default_perm(k))
            cb.pack(anchor="w")

        # ---- yasaklılar
        if g["banned"]:
            box = tk.Frame(inner, bg=PANEL2, padx=14, pady=12)
            box.pack(fill="x", pady=4)
            label(box, "YASAKLI KİŞİLER", 9, True, color=MUTED, bg=PANEL2).pack(anchor="w", pady=(0, 6))
            for u in g["banned"]:
                rr = tk.Frame(box, bg=PANEL2)
                rr.pack(fill="x", pady=2)
                label(rr, _uname(self.app, u), 10, bg=PANEL2).pack(side="left")
                Btn(rr, "YASAĞI KALDIR", lambda uu=u: self._unban(uu), kind="ghost", size=8, pady=4).pack(side="right")

        # ---- tehlikeli bölge
        if soc.role_of(g, self.me) == "owner":
            box = tk.Frame(inner, bg=PANEL2, padx=14, pady=12)
            box.pack(fill="x", pady=4)
            label(box, "TEHLİKELİ BÖLGE", 9, True, color=DANGER, bg=PANEL2).pack(anchor="w")
            Btn(box, "GRUBU TAMAMEN SİL", self._delete_group, kind="danger", size=9, pady=6).pack(anchor="w", pady=(8, 0))

    def _set_avatar(self) -> None:
        p = _pick_image(self, "Grup resmi seç")
        if not p:
            return
        try:
            self.soc.set_group_avatar(self.gid, self.me, p)
        except ValueError as e:
            return _err(self, e)
        self.app.images.forget_avatar("grp:" + self.gid)
        self._force_refresh()
        _refresh_profile_groups(self.app)

    def _clear_avatar(self) -> None:
        try:
            self.soc.clear_group_avatar(self.gid, self.me)
        except ValueError as e:
            return _err(self, e)
        self._force_refresh()
        _refresh_profile_groups(self.app)

    def _save_info(self) -> None:
        try:
            self.soc.update_group(self.gid, self.me, name=self.v_name.get(), description=self.v_desc.get(),
                                  approval=self.v_appr.get())
        except ValueError as e:
            return _err(self, e)
        _refresh_profile_groups(self.app)
        msgbox(self, "Kaydedildi", "Grup ayarları güncellendi.", "ok")
        self._force_refresh()

    def _default_perm(self, perm: str) -> None:
        try:
            self.soc.set_default_perm(self.gid, self.me, perm, self._dvars[perm].get())
        except ValueError as e:
            _err(self, e)

    def _unban(self, user: str) -> None:
        try:
            self.soc.unban(self.gid, self.me, user)
        except ValueError as e:
            _err(self, e)
        self._force_refresh()

    def _delete_group(self) -> None:
        if not confirm(self, "Grubu sil", f"\"{self.g['name']}\" grubu, tüm sohbeti ve konularıyla birlikte kalıcı olarak "
                                           "silinecek. Emin misin?", "KALICI SİL", danger=True):
            return
        try:
            self.soc.delete_group(self.gid, self.me)
        except ValueError as e:
            return _err(self, e)
        _refresh_profile_groups(self.app)
        self._close()

    # ------------------------------------------------------------------ ayrıl
    def _leave(self) -> None:
        if not confirm(self, "Gruptan ayrıl", f"\"{self.g['name']}\" grubundan ayrılmak istiyor musun?", "AYRIL", danger=True):
            return
        try:
            self.soc.leave_group(self.gid, self.me)
        except ValueError as e:
            return _err(self, e)
        _refresh_profile_groups(self.app)
        self._close()
