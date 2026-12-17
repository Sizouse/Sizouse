# -*- coding: utf-8 -*-
"""Sizouse - profil sayfasının Steam tarzı sol menüsü ve bölümleri.

Aktivite · Profil · Arkadaşlar · Gruplar · İçerikler · Rozetler · Envanter · Retrospektif
`self`: ProfileDialog veya ProfilePage (ikisi de aynı yardımcıları paylaşır).
"""
from __future__ import annotations

import time
import tkinter as tk
from typing import Optional

from .core import PRESENCE_COLORS, fmt_ago, fmt_date, fmt_duration, last_online_text, presence_label, presence_of
from .profile_stats import compute_badges, hours_text, user_stats
from .social import screenshot_items, showcase_items
from .ui import (ACCENT, ACCENT_D, ACCENT_H, DANGER, FONT, LINE, MUTED, OK, PANEL, PANEL2, TEXT, WARN, Btn,
                 ScrollFrame, label, make_entry, tr_upper)

SECTIONS = [
    ("activity", "Aktivite"),
    ("profile", "Profil"),
    ("friends", "Arkadaşlar"),
    ("groups", "Gruplar"),
    ("content", "İçerikler"),
    ("badges", "Rozetler"),
    ("inventory", "Envanter"),
    ("retro", "Sizouse Retrospektifi"),
]
SIDE_BG, SIDE_SEL, SIDE_HOVER = "#101829", "#2a3d66", "#1b2742"


# =========================================================================== yerleşim + yan menü
def build_layout(self) -> None:
    """Notebook yerine: solda menü, sağda seçilen bölüm. `self._profile_scroll` Profil bölümüdür."""
    outer = tk.Frame(self.body, bg=PANEL)
    outer.pack(fill="both", expand=True)
    side = tk.Frame(outer, bg=SIDE_BG, width=214)
    side.pack(side="left", fill="y")
    side.pack_propagate(False)
    tk.Frame(outer, bg=LINE, width=1).pack(side="left", fill="y")
    self._content = tk.Frame(outer, bg=PANEL)
    self._content.pack(side="left", fill="both", expand=True)

    s = self.app.sess.current
    name = self.app.users.users.get(s.key, {}).get("name", s.name) if s and s.role != "guest" else (s.name if s else "")
    label(side, tr_upper(name) or "PROFİL", 15, True, color=ACCENT_H, bg=SIDE_BG).pack(anchor="w", padx=18, pady=(18, 10))
    self._side_items: dict[str, tk.Label] = {}
    for key, text in SECTIONS:
        it = tk.Label(side, text=text, bg=SIDE_BG, fg="#c6d4df", font=(FONT, 10), anchor="w", padx=18, pady=9, cursor="hand2")
        it.pack(fill="x")
        it.bind("<Button-1>", lambda e, k=key: self._show_section(k))
        it.bind("<Enter>", lambda e, k=key: _paint_side(self, hover=k))
        it.bind("<Leave>", lambda e: _paint_side(self))
        self._side_items[key] = it

    self._profile_scroll = ScrollFrame(self._content, bg=PANEL)
    self.profile_tab = self._profile_scroll.inner
    self.profile_tab.configure(padx=18, pady=14)
    self.groups_tab = tk.Frame(self._content, bg=PANEL, padx=16, pady=14)
    self.friends_tab = tk.Frame(self._content, bg=PANEL, padx=12, pady=12)  # eski kodla uyum için
    self._sections: dict = {"profile": self._profile_scroll, "groups": self.groups_tab}
    self._section_key: Optional[str] = None
    self._groups_built = False


def _paint_side(self, hover: str = "") -> None:
    cur = getattr(self, "_section_key", None)
    for k, w in getattr(self, "_side_items", {}).items():
        sel = k == cur
        w.configure(bg=SIDE_SEL if sel else (SIDE_HOVER if k == hover else SIDE_BG), fg=TEXT if sel else "#c6d4df",
                    font=(FONT, 10, "bold" if sel else "normal"))


def show_section(self, key: str) -> None:
    if key not in dict(SECTIONS):
        key = "profile"
    for f in self._sections.values():
        f.pack_forget()
    self._section_key = key
    _paint_side(self)
    if key == "profile":
        frame = self._profile_scroll
    elif key == "groups":
        frame = self.groups_tab
        if self._groups_built:
            self._refresh_groups()
        else:
            self._build_groups()
            self._groups_built = True
    else:
        if key not in self._sections:
            sf = ScrollFrame(self._content, bg=PANEL)
            sf.inner.configure(padx=22, pady=18)
            self._sections[key] = sf
        frame = self._sections[key]
        for w in frame.inner.winfo_children():
            w.destroy()
        s = self.app.sess.current
        if not s or s.role == "guest":
            _title(frame.inner, dict(SECTIONS)[key])
            label(frame.inner, "Bu bölüm için üye hesabıyla giriş yapmalısın.", 10, color=MUTED).pack(anchor="w", pady=10)
        else:
            RENDER[key](self, frame.inner, s.key)
        frame.to_top()
    frame.pack(fill="both", expand=True)


# =========================================================================== ortak parçalar
def _title(inner, text: str, sub: str = "") -> None:
    label(inner, tr_upper(text), 14, True, color=ACCENT_H).pack(anchor="w")
    if sub:
        label(inner, sub, 9, color=MUTED, wraplength=720, justify="left").pack(anchor="w", pady=(2, 0))
    tk.Frame(inner, bg=LINE, height=1).pack(fill="x", pady=(10, 12))


def _row(inner, pady: int = 3) -> tk.Frame:
    r = tk.Frame(inner, bg=PANEL2, padx=12, pady=9)
    r.pack(fill="x", pady=pady)
    return r


def _cover(self, parent, item, w: int = 150, h: int = 58, bg: str = PANEL2) -> Optional[tk.Label]:
    try:
        img = self.app.images.cover(item, w, h)
    except Exception:
        return None
    lb = tk.Label(parent, image=img, bg=bg, bd=0)
    lb.image = img
    return lb


def _open_shots(self, item, key: str, refresh) -> None:
    from .views import ScreenshotWindow
    ScreenshotWindow(self.winfo_toplevel(), self.app, key, item, True, on_change=refresh).open()


# =========================================================================== 1) Aktivite
def render_activity(self, inner, key: str) -> None:
    app = self.app
    user = app.users.users.get(key, {})
    _title(inner, "Aktivite", "Son hareketlerin: oynadığın oyunlar, yüklediğin resimler, incelemelerin ve yorumlar.")
    gstats = user.get("game_stats") if isinstance(user.get("game_stats"), dict) else {}
    ev: list[tuple[float, str, str, str]] = []
    for it in app.lib.items:
        st = gstats.get(it.id)
        if isinstance(st, dict) and float(st.get("last_played", 0) or 0):
            ev.append((float(st["last_played"]), "🎮", f"{it.name} oynadın", f"Toplam {fmt_duration(int(st.get('playtime', 0) or 0))}"))
        shots = screenshot_items(user, it.id)
        if shots:
            ev.append((max(float(x.get("ts", 0) or 0) for x in shots), "📷", f"{it.name} için {len(shots)} ekran görüntüsü yükledin", ""))
        rv = app.reviews.get(it.id, key)
        if rv:
            ev.append((float(rv.get("ts", 0) or 0), "👍" if rv.get("rec") else "👎", f"{it.name} için inceleme yazdın", str(rv.get("text", ""))[:90]))
    for sh in showcase_items(user)[-5:]:
        ev.append((float(sh.get("ts", 0) or 0), "🖼", "Vitrine resim ekledin", str(sh.get("caption", ""))))
    for c in app.social.comments(key)[-5:]:
        who = app.users.users.get(c.get("author", ""), {}).get("name", c.get("author", "Biri"))
        ev.append((float(c.get("ts", 0) or 0), "💬", f"{who} profiline yorum yazdı", str(c.get("text", ""))[:90]))
    if float(user.get("created", 0) or 0):
        ev.append((float(user["created"]), "👤", "Sizouse'a katıldın", ""))
    ev.sort(key=lambda e: e[0], reverse=True)
    if not ev:
        return label(inner, "Henüz bir aktivite yok. Oyun oynadıkça burada görünecek.", 10, color=MUTED).pack(anchor="w")
    for ts, icon, text, sub in ev[:40]:
        r = _row(inner)
        label(r, icon, 16, bg=PANEL2).pack(side="left", padx=(0, 12))
        col = tk.Frame(r, bg=PANEL2)
        col.pack(side="left", fill="x", expand=True)
        label(col, text, 10, True, bg=PANEL2).pack(anchor="w")
        if sub:
            label(col, sub, 9, color=MUTED, bg=PANEL2, wraplength=560, justify="left").pack(anchor="w", pady=(2, 0))
        label(r, fmt_ago(ts) if ts else "", 9, color=MUTED, bg=PANEL2).pack(side="right")


# =========================================================================== 3) Arkadaşlar
def render_friends(self, inner, key: str) -> None:
    app = self.app
    friends = app.social.friends(key)
    _title(inner, f"Arkadaşlar  {len(friends)}", "Kullanıcı adı yazarak arkadaşlık isteği gönder; gelen istekleri buradan kabul et.")
    add = tk.Frame(inner, bg=PANEL)
    add.pack(fill="x")
    var = tk.StringVar()
    make_entry(add, var, 28).pack(side="left", ipady=5)
    msg = label(inner, "", 9, color=MUTED)

    def send() -> None:
        name = var.get().strip().lower()
        target = next((k for k, u in app.users.users.items() if k == name or str(u.get("name", "")).lower() == name), None)
        if not name:
            return msg.configure(text="Bir kullanıcı adı yaz.", fg=WARN)
        if not target:
            return msg.configure(text="Böyle bir kullanıcı bulunamadı.", fg=DANGER)
        try:
            app.social.request_friend(key, target)
        except ValueError as e:
            return msg.configure(text=str(e), fg=DANGER)
        var.set("")
        app.notify(f"{app.users.users[target].get('name', target)} kişisine istek gönderildi.", "ok")
        msg.configure(text="İstek gönderildi.", fg=OK)

    Btn(add, "İSTEK GÖNDER", send, size=9, pady=6).pack(side="left", padx=(8, 0))
    msg.pack(anchor="w", pady=(6, 0))

    pend = app.social.pending_requests(key)
    if pend:
        label(inner, f"GELEN İSTEKLER  {len(pend)}", 10, True, color=WARN).pack(anchor="w", pady=(14, 4))
        for rk in pend:
            r = _row(inner)
            label(r, app.users.users.get(rk, {}).get("name", rk), 10, True, bg=PANEL2).pack(side="left")

            def act(k=rk, accept=True) -> None:
                try:
                    (app.social.accept_friend if accept else app.social.ignore_friend)(key, k)
                except ValueError:
                    pass
                show_section(self, "friends")

            Btn(r, "RED", lambda k=rk: act(k, False), kind="danger", size=8, padx=10, pady=4).pack(side="right", padx=(6, 0))
            Btn(r, "KABUL", lambda k=rk: act(k, True), kind="success", size=8, padx=10, pady=4).pack(side="right")

    label(inner, "ARKADAŞ LİSTEM", 10, True, color=ACCENT_H).pack(anchor="w", pady=(16, 4))
    if not friends:
        return label(inner, "Henüz arkadaşın yok.", 10, color=MUTED).pack(anchor="w")
    for fk in friends:
        u = app.users.users.get(fk)
        if not u:
            continue
        state = presence_of(u)
        r = _row(inner)
        photo = app.avatar_photo(u.get("name", fk), 40)
        av = tk.Label(r, image=photo, bg=PANEL2, bd=0)
        av.image = photo
        av.pack(side="left", padx=(0, 12))
        col = tk.Frame(r, bg=PANEL2)
        col.pack(side="left", fill="x", expand=True)
        label(col, u.get("name", fk), 11, True, bg=PANEL2).pack(anchor="w")
        seen = presence_label(state) if state != "Çevrimdışı" else "Çevrimdışı · " + last_online_text(u).replace("Son Çevrimiçi ", "")
        label(col, seen, 9, color=PRESENCE_COLORS.get(state, MUTED), bg=PANEL2).pack(anchor="w")
        Btn(r, "SOHBET", lambda k=fk: app.open_chat(k), kind="ghost", size=8, padx=10, pady=4).pack(side="right", padx=(6, 0))
        Btn(r, "PROFİL", lambda k=fk: self._open_public_friend_profile(k), size=8, padx=10, pady=4).pack(side="right")


# =========================================================================== 5) İçerikler
def render_content(self, inner, key: str) -> None:
    app = self.app
    user = app.users.users.get(key, {})
    again = lambda: show_section(self, "content") if getattr(self, "_section_key", "") == "content" else None  # noqa: E731
    _title(inner, "İçerikler", "Vitrinin, yüklediğin ekran görüntüleri ve yazdığın incelemeler.")
    from .views import ShowcaseBox  # döngüsel içe aktarmayı önlemek için burada
    self.showcase_box = ShowcaseBox(inner, app, key, True)
    self.showcase_box.pack(fill="x", pady=(0, 14))
    label(inner, "EKRAN GÖRÜNTÜLERİ", 10, True, color=ACCENT_H).pack(anchor="w", pady=(0, 6))
    any_shot = False
    for it in app.lib.items:
        n = len(screenshot_items(user, it.id))
        if not n:
            continue
        any_shot = True
        r = _row(inner)
        pic = _cover(self, r, it)
        if pic:
            pic.pack(side="left", padx=(0, 12))
        col = tk.Frame(r, bg=PANEL2)
        col.pack(side="left", fill="x", expand=True)
        label(col, it.name, 10, True, bg=PANEL2).pack(anchor="w")
        label(col, f"📷  {n} ekran görüntüsü", 9, color=MUTED, bg=PANEL2).pack(anchor="w", pady=(3, 0))
        Btn(r, "GÖRÜNTÜLE", lambda i=it: _open_shots(self, i, key, again), size=9, pady=6).pack(side="right")
    if not any_shot:
        label(inner, "Henüz ekran görüntün yok. Profil → Son Oynanan Oyunlar'daki “📷 Ekran Görüntüleri” düğmesiyle yükleyebilirsin.",
              9, color=MUTED, wraplength=640, justify="left").pack(anchor="w")
    label(inner, "İNCELEMELERİM", 10, True, color=ACCENT_H).pack(anchor="w", pady=(20, 6))
    mine = [(i, app.reviews.get(i.id, key)) for i in app.lib.items]
    mine = [(i, r) for i, r in mine if r]
    if not mine:
        return label(inner, "Henüz inceleme yazmadın. Bir oyunun sayfasından yazabilirsin.", 9, color=MUTED).pack(anchor="w")
    for it, rv in sorted(mine, key=lambda x: float(x[1].get("ts", 0) or 0), reverse=True):
        r = _row(inner)
        label(r, "👍" if rv.get("rec") else "👎", 16, bg=PANEL2).pack(side="left", padx=(0, 12), anchor="n")
        col = tk.Frame(r, bg=PANEL2)
        col.pack(side="left", fill="x", expand=True)
        label(col, f"{it.name}  ·  {'Öneriyorum' if rv.get('rec') else 'Önermiyorum'}", 10, True, bg=PANEL2).pack(anchor="w")
        if rv.get("text"):
            label(col, str(rv["text"]), 9, color="#c8d2e8", bg=PANEL2, wraplength=620, justify="left").pack(anchor="w", pady=(3, 0))
        label(r, fmt_date(rv.get("ts", 0)), 8, color=MUTED, bg=PANEL2).pack(side="right", anchor="n")


# =========================================================================== 6) Rozetler
def render_badges(self, inner, key: str) -> None:
    badges = compute_badges(user_stats(self.app, key))
    got = sum(1 for b in badges if b["have"])
    _title(inner, "Rozetler", f"{got} / {len(badges)} rozet kazandın. Rozetler oynadıkça, paylaştıkça ve arkadaş edindikçe açılır.")
    grid = tk.Frame(inner, bg=PANEL)
    grid.pack(anchor="w")
    for i, b in enumerate(badges):
        card = tk.Frame(grid, bg=PANEL2, padx=14, pady=12, width=190, height=150,
                        highlightthickness=1, highlightbackground=ACCENT if b["have"] else LINE)
        card.grid(row=i // 3, column=i % 3, padx=(0, 12), pady=(0, 12))
        card.pack_propagate(False)
        label(card, b["icon"], 26, bg=PANEL2, color=TEXT if b["have"] else MUTED).pack()
        label(card, b["name"], 10, True, bg=PANEL2, color=TEXT if b["have"] else MUTED).pack(pady=(2, 0))
        label(card, b["desc"], 8, color=MUTED, bg=PANEL2, wraplength=160, justify="center").pack()
        if b["have"]:
            label(card, "✔ KAZANILDI", 8, True, color=OK, bg=PANEL2).pack(pady=(6, 0))
        else:
            cur = b["cur"]
            shown = f"{cur:.1f}" if b["goal"] in (10, 50, 100) and cur % 1 else f"{int(cur)}"
            label(card, f"{shown} / {b['goal']}", 8, True, color=WARN, bg=PANEL2).pack(pady=(6, 0))


# =========================================================================== 7) Envanter
def render_inventory(self, inner, key: str) -> None:
    app = self.app
    st = user_stats(app, key)
    by_id = {r[0].id: r for r in st["rows"]}
    games = [i for i in app.lib.items if i.kind == "game"]
    games.sort(key=lambda i: (-(by_id[i.id][1] if i.id in by_id else 0), i.name.casefold()))
    _title(inner, "Envanter", f"Kütüphanendeki {len(games)} oyun · toplam {hours_text(st['total_seconds'])} oynama süresi.")
    grid = tk.Frame(inner, bg=PANEL)
    grid.pack(anchor="w")
    for i, it in enumerate(games[:60]):
        card = tk.Frame(grid, bg=PANEL2, padx=8, pady=8, width=200, height=130)
        card.grid(row=i // 4, column=i % 4, padx=(0, 10), pady=(0, 10))
        card.pack_propagate(False)
        pic = _cover(self, card, it, 184, 70)
        if pic:
            pic.pack()
        head = tk.Frame(card, bg=PANEL2)
        head.pack(fill="x", pady=(5, 0))
        label(head, ("★ " if it.favorite else "") + it.name, 9, True, bg=PANEL2).pack(anchor="w")
        pt = by_id[it.id][1] if it.id in by_id else 0
        label(card, hours_text(pt) if pt else "Henüz oynanmadı", 8, color=ACCENT_H if pt else MUTED, bg=PANEL2).pack(anchor="w")
    if not games:
        label(inner, "Kütüphanende oyun yok.", 10, color=MUTED).pack(anchor="w")


# =========================================================================== 8) Retrospektif
def render_retro(self, inner, key: str) -> None:
    st = user_stats(self.app, key)
    _title(inner, "Sizouse Retrospektifi", "Şimdiye kadarki Sizouse özetin.")
    hero = tk.Frame(inner, bg="#14223f", padx=24, pady=20, highlightthickness=1, highlightbackground=ACCENT_D)
    hero.pack(fill="x")
    label(hero, "TOPLAM OYNAMA SÜREN", 9, True, color=MUTED, bg="#14223f").pack(anchor="w")
    label(hero, hours_text(st["total_seconds"]) if st["total_seconds"] else "0 dk", 34, True, color=TEXT, bg="#14223f").pack(anchor="w")
    days = st["total_seconds"] / 86400
    label(hero, f"≈ {days:.1f} gün" if days >= 0.1 else "Oynadıkça burası dolacak.", 10, color=ACCENT_H, bg="#14223f").pack(anchor="w")
    tiles = tk.Frame(inner, bg=PANEL)
    tiles.pack(fill="x", pady=(12, 0))
    data = [("OYNANAN OYUN", f"{st['played']} / {st['owned']}"), ("GİRİŞ", str(st["logins"])),
            ("EKRAN GÖRÜNTÜSÜ", str(st["screenshots"])), ("İNCELEME", str(len(st["reviews"]))),
            ("ARKADAŞ", str(st["friends"])), ("ÜYELİK", f"{st['member_days']} gün")]
    for i, (k, v) in enumerate(data):
        t = tk.Frame(tiles, bg=PANEL2, padx=16, pady=12, width=150)
        t.grid(row=i // 3, column=i % 3, padx=(0, 10), pady=(0, 10), sticky="w")
        label(t, k, 8, color=MUTED, bg=PANEL2).pack(anchor="w")
        label(t, v, 16, True, color=ACCENT_H, bg=PANEL2).pack(anchor="w")
    for title, row in (("EN ÇOK OYNADIĞIN OYUN", st["top"]), ("SON OYNADIĞIN OYUN", st["recent"])):
        label(inner, title, 10, True, color=ACCENT_H).pack(anchor="w", pady=(12, 4))
        if not row:
            label(inner, "Henüz oyun oynamadın.", 9, color=MUTED).pack(anchor="w")
            continue
        it, pt, last = row
        r = _row(inner)
        pic = _cover(self, r, it, 200, 78)
        if pic:
            pic.pack(side="left", padx=(0, 14))
        col = tk.Frame(r, bg=PANEL2)
        col.pack(side="left")
        label(col, it.name, 13, True, bg=PANEL2).pack(anchor="w")
        label(col, f"Toplam {hours_text(pt)}  ·  Son oynama: {fmt_ago(last) if last else '—'}", 9, color=MUTED, bg=PANEL2).pack(anchor="w", pady=(4, 0))


RENDER = {"activity": render_activity, "friends": render_friends, "content": render_content,
          "badges": render_badges, "inventory": render_inventory, "retro": render_retro}
