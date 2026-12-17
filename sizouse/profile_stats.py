# -*- coding: utf-8 -*-
"""Sizouse - profil istatistikleri ve rozet hesapları (arayüzden bağımsız, test edilebilir)."""
from __future__ import annotations

import time

from .social import screenshot_items, showcase_items


def user_stats(app, key: str) -> dict:
    """Bir kullanıcının profil özetini üretir: süreler, sayılar, en çok oynanan oyun…"""
    user = app.users.users.get(key, {})
    gstats = user.get("game_stats") if isinstance(user.get("game_stats"), dict) else {}
    games = [i for i in app.lib.items if i.kind == "game"]
    rows = []
    for it in app.lib.items:
        st = gstats.get(it.id)
        if isinstance(st, dict):
            pt, last = int(st.get("playtime", 0) or 0), float(st.get("last_played", 0) or 0)
            if pt or last:
                rows.append((it, pt, last))
    total = sum(r[1] for r in rows)
    top = max(rows, key=lambda r: r[1], default=None)
    recent = max(rows, key=lambda r: r[2], default=None)
    shots = sum(len(screenshot_items(user, i.id)) for i in app.lib.items)
    reviews = [(i, app.reviews.get(i.id, key)) for i in app.lib.items]
    reviews = [(i, r) for i, r in reviews if r]
    comments_in = [c for c in app.social.comments(key) if c.get("author") != key]
    created = float(user.get("created", 0) or 0)
    return {
        "total_seconds": total, "played": len(rows), "owned": len(games),
        "top": top, "recent": recent, "screenshots": shots, "reviews": reviews,
        "friends": len(app.social.friends(key)), "showcase": len(showcase_items(user)),
        "logins": int(user.get("logins", 0) or 0), "comments_in": len(comments_in),
        "member_days": int((time.time() - created) // 86400) if created else 0,
        "is_founder": user.get("role") == "admin" and key == "admin", "rows": rows,
    }


def compute_badges(st: dict) -> list[dict]:
    """Her rozet için {icon, name, desc, cur, goal, have} döndürür (hepsi istatistiklerden hesaplanır)."""
    hours = st["total_seconds"] / 3600

    def b(icon, name, desc, cur, goal):
        cur = min(float(cur), float(goal))
        return {"icon": icon, "name": name, "desc": desc, "cur": cur, "goal": goal, "have": cur >= goal}

    return [
        b("👑", "Kurucu", "Sizouse'un kurucusu", 1 if st["is_founder"] else 0, 1),
        b("🎮", "İlk Adım", "İlk oyununu oyna", st["played"], 1),
        b("⏱", "Isınma Turu", "Toplam 10 saat oyna", hours, 10),
        b("🏃", "Maratoncu", "Toplam 50 saat oyna", hours, 50),
        b("🏆", "Efsane", "Toplam 100 saat oyna", hours, 100),
        b("📚", "Koleksiyoncu", "Kütüphanende 20 oyun olsun", st["owned"], 20),
        b("📷", "Fotoğrafçı", "10 ekran görüntüsü yükle", st["screenshots"], 10),
        b("🖼", "Vitrin Ustası", "Vitrine 3 resim ekle", st["showcase"], 3),
        b("🦋", "Sosyal Kelebek", "5 arkadaş edin", st["friends"], 5),
        b("✍", "Yorumcu", "İlk incelemeni yaz", len(st["reviews"]), 1),
        b("🎭", "Eleştirmen", "5 inceleme yaz", len(st["reviews"]), 5),
        b("🔥", "Sadık Üye", "10 kez giriş yap", st["logins"], 10),
        b("💬", "Gündemde", "Profiline 5 yorum gelsin", st["comments_in"], 5),
    ]


def hours_text(seconds: int) -> str:
    h = seconds / 3600
    return f"{h:.1f} saat" if h >= 1 else f"{int(seconds // 60)} dk"


