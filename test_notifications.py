# -*- coding: utf-8 -*-
"""Bildirim deposu, olay kancaları ve ses sistemi testi (arayüz gerekmez):  python tools/test_notifications.py"""
import os, sys, tempfile, time, wave
from pathlib import Path

os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="sznotif_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sizouse import imaging, notifications as N
from sizouse.social import SocialStore

ok = 0
def check(c, m):
    global ok; assert c, "BAŞARISIZ: " + m; ok += 1; print("  ✓", m)

print("Bildirim deposu")
st = N.NotificationStore()
a = st.add("ali", "friend_request", "Arkadaşlık isteği", "Veli sana istek gönderdi.", who="veli")
check(st.unread_count("ali") == 1 and st.items("ali")[0]["id"] == a["id"], "bildirim eklendi, okunmamış sayısı 1")
st.add("ali", "message", "Veli", "selam", who="veli")
m2 = st.add("ali", "message", "Veli", "nasılsın", who="veli")
check(len(st.items("ali")) == 2 and m2["n"] == 2 and st.unread_count("ali") == 3, "aynı kişiden okunmamış mesajlar tek satırda birleşti (n=2)")
check("2 yeni mesaj" in N.item_text(m2) and "nasılsın" in N.item_text(m2), "birleşen mesaj metni sayıyı içerir")
st.add("ali", "message", "Ayşe", "merhaba", who="ayse")
check(len(st.items("ali")) == 3, "farklı kişiden mesaj ayrı satır")
check(st.mark_read_for("ali", ("message",), "veli") == 1 and st.unread_count("ali") == 2, "sohbet açılınca yalnızca o kişinin mesajları okundu oldu")
st.add("ali", "message", "Veli", "yeni", who="veli")
check(len([i for i in st.items("ali") if i["kind"] == "message" and i["who"] == "veli"]) == 2, "okunmuş satır birleşmez, yeni satır açılır")
check(st.mark_read("ali") >= 1 and st.unread_count("ali") == 0, "tümünü okundu yap")
st.remove("ali", a["id"]); check(all(i["id"] != a["id"] for i in st.items("ali")), "tek bildirim silindi")
st.clear("ali"); check(st.items("ali") == [], "temizle")
for i in range(130): st.add("veli", "comment", "Yeni yorum", f"x{i}", who=f"k{i}")
check(len(st.items("veli")) == N.MAX_PER_USER, "kullanıcı başına en çok 100 bildirim saklanır")
st2 = N.NotificationStore()
check(len(st2.items("veli")) == N.MAX_PER_USER, "bildirimler diskten yeniden okundu (kalıcı)")
time.sleep(0.02); st2.add("veli", "support", "Destek yanıtı", "cevap", ref="1")
check(st.reload_if_changed() and any(i["kind"] == "support" for i in st.items("veli")), "başka işlemin yazdığı bildirim reload_if_changed ile alındı")
check(not st.reload_if_changed(), "değişiklik yoksa yeniden yükleme yapılmaz")

print("Zaman metni")
now = 1_000_000.0
check(N.fmt_ago(now - 5, now) == "az önce" and N.fmt_ago(now - 300, now) == "5 dk önce", "az önce / dk")
check(N.fmt_ago(now - 3 * 3600, now) == "3 sa önce" and N.fmt_ago(now - 2 * 86400, now) == "2 gün önce", "sa / gün")

print("Olay kancaları (SocialStore → bildirim)")
ev = []
s = SocialStore(); s.on_event = lambda *a: ev.append(a)
s.request_friend("ali", "veli");               check(ev[-1][:3] == ("veli", "friend_request", "ali"), "arkadaşlık isteği → alıcıya olay")
s.accept_friend("veli", "ali");                check(ev[-1][:3] == ("ali", "friend_accept", "veli"), "kabul → isteği gönderene olay")
s.send("ali", "veli", "selam");                check(ev[-1][:3] == ("veli", "message", "ali") and ev[-1][4] == "selam", "mesaj → alıcıya olay")
s.comment("ali", "veli", "güzel profil");      check(ev[-1][:3] == ("veli", "comment", "ali"), "yorum → profil sahibine olay")
n = len(ev); s.comment("veli", "veli", "kendime");   check(len(ev) == n, "kendi profiline yorum bildirim üretmez")
t = s.ticket("ali", "Öneri", "metin", "konu")
s.update_ticket(t["id"], status="İnceleniyor");    check(len(ev) == n, "yanıtsız durum değişikliği bildirim üretmez")
s.update_ticket(t["id"], reply="Teşekkürler");     check(ev[-1][:2] == ("ali", "support"), "destek yanıtı → talep sahibine olay")
s.update_ticket(t["id"], reply="Teşekkürler");     check(sum(1 for e in ev if e[1] == "support") == 1, "aynı yanıt tekrar kaydedilince ikinci bildirim yok")
s2 = SocialStore(); s2.on_event = lambda *a: 1 / 0
s2.request_friend("x", "y"); check("x" in s2.pending_requests("y"), "bildirim hatası asıl işlemi bozmaz")

print("Ses üretimi")
for kind in N.KINDS:
    data = N.synth_wav(kind, 70)
    p = Path(os.environ["SIZOUSE_HOME"]) / f"{kind}.wav"; p.write_bytes(data)
    with wave.open(str(p)) as w:
        dur = w.getnframes() / w.getframerate()
        check(w.getnchannels() == 1 and w.getsampwidth() == 2 and 0.2 < dur < 1.0, f"'{kind}' geçerli .wav ({dur:.2f} sn)")
def peak(b):
    import array; a = array.array("h"); a.frombytes(b[44:]); return max(abs(x) for x in a)
check(peak(N.synth_wav("message", 100)) > peak(N.synth_wav("message", 30)) > 0, "ses seviyesi genliği değiştirir")

print("Tercihler")
class U:  # users.json yerine
    def __init__(self): self.users = {"ali": {"name": "Ali"}}; self.saved = 0
    def save(self): self.saved += 1
u = U()
p = N.prefs_for(u, "ali")
check(p["enabled"] and p["volume"] == 70 and all(p["kinds"].values()) and p["mute_busy"], "varsayılan tercihler")
p["enabled"] = False; p["volume"] = 40; p["kinds"]["comment"] = False
N.save_prefs(u, "ali", p)
p2 = N.prefs_for(u, "ali")
check(not p2["enabled"] and p2["volume"] == 40 and not p2["kinds"]["comment"] and u.saved == 1, "tercihler kullanıcıya kaydedildi")
u.users["ali"]["notify"] = {"enabled": "evet", "volume": "abc", "kinds": {"message": 3}, "custom": {"bilinmeyen": "x"}}
p3 = N.prefs_for(u, "ali")
check(p3["enabled"] is True and p3["volume"] == 70 and p3["kinds"]["message"] is True and p3["custom"] == {}, "bozuk tercih değerleri varsayılana döner")
check(N.prefs_for(u, None) == N.default_prefs(), "misafir/oturumsuz için varsayılan")

print("SoundManager")
played = []
sm = N.SoundManager(Path(tempfile.mkdtemp()), player=lambda path: played.append(path) or True)
pr = N.default_prefs()
check(sm.play("message", pr) and played[-1].exists(), "ses çalındı (dosya üretildi)")
check(not sm.play("message", pr) and len(played) == 1, "aynı türden ardışık sesler kısa aralıkta engellenir")
check(sm.play("friend_request", pr), "farklı tür hemen çalınır")
pr2 = N.default_prefs(); pr2["enabled"] = False
check(not sm.play("comment", pr2) and sm.play("comment", pr2, force=True), "ses kapalıyken çalmaz; TEST (force) çalar")
pr3 = N.default_prefs(); pr3["kinds"]["support"] = False
check(not sm.play("support", pr3), "tür kapalıysa çalmaz")
pr4 = N.default_prefs()
check(not sm.play("friend_accept", pr4, busy=True) and sm.play("friend_accept", pr4, busy=False), "Müsait Değil durumunda susar")
pr4["mute_busy"] = False; time.sleep(0.4)
check(sm.play("friend_accept", pr4, busy=True), "‘Müsait Değil’de sustur kapalıysa çalar")
pr5 = N.default_prefs(); pr5["volume"] = 0
check(not sm.play("support", pr5, force=True), "seviye 0 iken çalmaz")
check(not sm.play("yok", pr), "bilinmeyen tür çalmaz")
sm_fail = N.SoundManager(Path(tempfile.mkdtemp()), player=lambda path: False)
check(not sm_fail.play("message", N.default_prefs()) and sm_fail.failed_last, "çalıcı yoksa failed_last işaretlenir (Tk zil yedeği için)")

print("Özel ses")
src = Path(tempfile.mkdtemp()) / "benim.wav"
src.write_bytes(N.synth_wav("comment", 100))
N.validate_custom_sound(str(src)); check(True, "geçerli .wav kabul edildi")
bad = src.with_name("bozuk.wav"); bad.write_bytes(b"RIFFxxxx")
try: N.validate_custom_sound(str(bad)); check(False, "bozuk dosya reddedilmeli")
except ValueError: check(True, "bozuk/yanlış biçim reddedildi")
big = src.with_name("buyuk.wav"); big.write_bytes(b"0" * (N.MAX_CUSTOM_BYTES + 1))
try: N.validate_custom_sound(str(big)); check(False, "büyük dosya reddedilmeli")
except ValueError as e: check("büyük" in str(e), "3 MB üstü reddedildi")
pc = N.default_prefs(); pc["custom"]["message"] = str(src); pc["volume"] = 50; time.sleep(0.4)
sm.play("message", pc)
check(played[-1].name.startswith("custom_message_50_"), "özel ses seçilince o dosya (seviyeye göre ölçeklenmiş) çalınır")
check(peak(played[-1].read_bytes()) < peak(src.read_bytes()), "özel ses de seviyeye göre kısılır")
src.unlink(); time.sleep(0.4); sm.play("message", pc)
check(not played[-1].name.startswith("custom_"), "özel dosya silinmişse varsayılan sese döner")

print("Çan simgesi")
for c in (0, 1, 9, 10, 99):
    im = imaging.make_bell(36, c); check(im.size == (36, 36), f"çan resmi üretildi (sayı={c})")
check(imaging.make_bell(36, 1).tobytes() != imaging.make_bell(36, 0).tobytes(), "rozetli çan farklı çizilir")
print(f"\nTÜM BİLDİRİM TESTLERİ GEÇTİ ({ok} kontrol)")
