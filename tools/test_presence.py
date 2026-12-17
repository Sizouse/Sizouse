# -*- coding: utf-8 -*-
"""Çevrimiçi/çevrimdışı durum testleri:  python tools/test_presence.py"""
import os, sys, tempfile, time
from pathlib import Path

os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="szpres_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sizouse import core

us, st = core.UserStore(), core.Settings()
sm = core.SessionManager(us, st)
k = us.create("Ahmet", "1111", "user")

# giriş -> otomatik Çevrimiçi
sm.login(k)
assert us.users[k]["presence"] == "Çevrimiçi" and core.presence_of(us.users[k]) == "Çevrimiçi"
# kullanıcı elle "Dışarda" seçerse bir sonraki girişte hatırlanır
us.users[k]["presence"] = "Dışarda"; us.users[k]["presence_pref"] = "Dışarda"
# çıkış -> otomatik Çevrimdışı + son görülme kaydı
sm.logout()
u = us.users[k]
assert u["presence"] == "Çevrimdışı" and core.presence_of(u) == "Çevrimdışı"
assert abs(u["last_seen"] - time.time()) < 5
assert core.last_online_text(u) == "Son Çevrimiçi az önce"
# tekrar giriş -> kayıtlı tercih
sm.login(k); assert us.users[k]["presence"] == "Dışarda"; sm.logout()
# Çevrimdışı elle seçilse de bir sonraki girişte tercih olarak kalmaz
us.users[k]["presence_pref"] = "Çevrimdışı"; sm.login(k)
assert us.users[k]["presence"] == "Çevrimiçi"
# kalp atışı durursa (program çöktü / PC kapandı) başkaları çevrimdışı görür
us.users[k]["last_seen"] = time.time() - 600
assert core.presence_of(us.users[k]) == "Çevrimdışı"
us.users[k]["last_seen"] = time.time()
assert core.presence_of(us.users[k]) == "Çevrimiçi"
# eski kayıt (last_seen yok) çevrimiçi görünmez
assert core.presence_of({"presence": "Çevrimiçi"}) == "Çevrimdışı"
# süre yazıları
now = 1_000_000.0
for sec, exp in ((5, "az önce"), (300, "5 dakika önce"), (7300, "2 saat önce"), (20 * 86400 + 5, "20 gün önce"), (48 * 86400 + 5, "1 ay önce"), (400 * 86400, "1 yıl önce")):
    assert core.fmt_ago(now - sec, now) == exp, (sec, core.fmt_ago(now - sec, now))
assert core.last_online_text({"last_seen": time.time() - 48 * 86400}) == "Son Çevrimiçi 1 ay önce"
assert core.last_online_text({}) == "Son görülme bilgisi yok"
print("TÜM DURUM TESTLERİ GEÇTİ")
