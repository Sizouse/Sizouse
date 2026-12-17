# -*- coding: utf-8 -*-
"""Profil ekranlarındaki "Son Oynanan Oyunlar" için ortak kart tasarımı (v1.28.0).

Üç profil ekranı (kendi profilin, topluluk profili, arkadaş profili) aynı kartı kullanır.
Süre yalnızca SAAT olarak gösterilir; dakika/saniye yazılmaz.
"""
from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from .core import fmt_ago, fmt_hours
from .ui import ACCENT_H, FONT, LINE, MUTED, OK, TEXT

CARD_BG = "#16202d"
CARD_HOVER = "#1d2b3d"
BAR_BG = "#0f1722"
BAR_FG = "#1a9fff"
HOURS_FG = "#e5eef5"


def _hours_value(sec: int) -> tuple[str, str]:
    """('1.250', 'saat') gibi büyük sayı + birim çifti."""
    txt = fmt_hours(sec)
    if txt.endswith(" saat"):
        return txt[:-5], "saat"
    return txt, ""


def recent_game_card(parent: tk.Misc, app, item, stat: dict, last_ts: float, *, max_sec: int,
                     photos: list, playing: bool = False, bg: str = CARD_BG,
                     shots_count: Optional[int] = None,
                     on_shots: Optional[Callable[[], None]] = None) -> tk.Frame:
    """Tek bir "son oynanan oyun" kartı: solda geniş kapak, sağda ad, büyük saat sayısı,
    toplam sürenin en çok oynanan oyuna oranını gösteren çubuk, son oynama zamanı."""
    sec = int((stat or {}).get("playtime", 0) or 0)
    card = tk.Frame(parent, bg=bg, highlightthickness=1, highlightbackground=LINE)
    try:
        img = app.images.cover(item, 200, 88)
        photos.append(img)
        tk.Label(card, image=img, bg=bg, bd=0).pack(side="left")
    except Exception:  # noqa: BLE001
        pass
    body = tk.Frame(card, bg=bg)
    body.pack(side="left", fill="both", expand=True, padx=14, pady=8)

    top = tk.Frame(body, bg=bg)
    top.pack(fill="x")
    tk.Label(top, text=item.name, bg=bg, fg="white", font=(FONT, 11, "bold"), anchor="w").pack(side="left")
    if playing:
        tk.Label(top, text="● ŞU AN OYNUYOR", bg=bg, fg=OK, font=(FONT, 8, "bold")).pack(side="right")

    num, unit = _hours_value(sec)
    mid = tk.Frame(body, bg=bg)
    mid.pack(fill="x", pady=(4, 0))
    tk.Label(mid, text=num, bg=bg, fg=HOURS_FG, font=(FONT, 20, "bold")).pack(side="left")
    if unit:
        tk.Label(mid, text=" " + unit, bg=bg, fg=ACCENT_H, font=(FONT, 10, "bold")).pack(side="left", pady=(8, 0))
    tk.Label(mid, text="  toplam oynama", bg=bg, fg=MUTED, font=(FONT, 8)).pack(side="left", pady=(10, 0))

    ratio = (sec / max_sec) if max_sec > 0 else 0.0
    bar = tk.Canvas(body, height=5, bg=BAR_BG, highlightthickness=0, bd=0)
    bar.pack(fill="x", pady=(4, 0))
    bar.bind("<Configure>", lambda e, b=bar, r=ratio: (
        b.delete("all"), b.create_rectangle(0, 0, int(e.width * max(0.03, min(1.0, r))) if r > 0 else 0, 5,
                                            fill=BAR_FG, width=0)))

    foot = tk.Frame(body, bg=bg)
    foot.pack(fill="x", pady=(5, 0))
    when = "Şu an oynuyor" if playing else "Son oynama: " + fmt_ago(last_ts)
    tk.Label(foot, text=when, bg=bg, fg=MUTED, font=(FONT, 8)).pack(side="left")
    if shots_count is not None:
        chip = tk.Label(foot, text=f"▣ Ekran görüntüleri  {shots_count}", bg="#1b2a44", fg="#9fc0ff",
                        font=(FONT, 8, "bold"), padx=8, pady=2,
                        cursor="hand2" if on_shots else "")
        chip.pack(side="right")
        if on_shots:
            chip.bind("<Button-1>", lambda e: on_shots())
    return card


def recent_rows(app, user: dict, limit: int = 5) -> list[tuple[float, object, dict]]:
    """Kullanıcının oyun istatistiklerinden, en son oynanana göre sıralı (zaman, oyun, istatistik)."""
    stats = user.get("game_stats", {}) if isinstance(user.get("game_stats"), dict) else {}
    rows = []
    for item in app.lib.items:
        stat = stats.get(item.id)
        stat = stat if isinstance(stat, dict) else {}
        last = float(stat.get("last_played", 0) or 0)
        if last:
            rows.append((last, item, stat))
    rows.sort(key=lambda r: r[0], reverse=True)
    return rows[:limit]
