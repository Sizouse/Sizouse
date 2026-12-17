# -*- coding: utf-8 -*-
"""Oyun incelemeleri (Steam tarzı) testleri."""
import os, sys, tempfile
os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sizouse.social import ReviewStore, review_label

def check(c, m):
    assert c, "BAŞARISIZ: " + m
    print("  ✓", m)

assert review_label(0, 0)[0] == "İnceleme yok"
check(review_label(0, 0)[2] == 0, "inceleme yok etiketi")
check(review_label(2, 0)[0] == "Olumlu", "az sayıda olumlu = Olumlu")
check(review_label(9, 1)[0] == "Çok Olumlu", "%90 / 10 inceleme = Çok Olumlu")
check(review_label(30, 0)[0] == "Aşırı Olumlu", "30/30 = Aşırı Olumlu")
check(review_label(7, 3)[0] == "Çoğunlukla Olumlu", "%70")
check(review_label(5, 5)[0] == "Karışık", "%50 karışık")
check(review_label(3, 7)[0] == "Çoğunlukla Olumsuz", "%30")
check(review_label(0, 2)[0] == "Olumsuz" and review_label(0, 9)[0] == "Çok Olumsuz", "olumsuz seviyeleri")
check(review_label(1, 9)[2] == -1, "olumsuz işareti")

r = ReviewStore()
r.set("g1", "ali", "Ali", True, "  harika oyun  ", 7200)
r.set("g1", "veli", "Veli", False, "x" * 1500, 0)
check(r.counts("g1") == (1, 1), "olumlu/olumsuz sayımı")
check(r.get("g1", "ali")["text"] == "harika oyun", "metin kırpıldı")
check(len(r.get("g1", "veli")["text"]) == 1000, "metin 1000 karakterle sınırlı")
ts = r.get("g1", "ali")["ts"]
r.set("g1", "ali", "Ali", False, "fikir değiştirdim", 9000)
check(r.get("g1", "ali")["ts"] == ts and r.get("g1", "ali")["edited"] > 0, "düzenlemede yayın zamanı korunur")
check(r.counts("g1") == (0, 2), "düzenleme sayımı günceller")
check(len(r.for_game("g1")) == 2, "liste")
r2 = ReviewStore()
check(r2.get("g1", "veli") is not None, "diske kaydedildi (herkes aynı veriyi görür)")
check(r2.delete("g1", "veli") and not r2.delete("g1", "veli"), "silme")
r2.delete("g1", "ali")
check("g1" not in r2.data, "boş oyun kaydı temizlenir")
open(os.path.join(os.environ["SIZOUSE_HOME"], "reviews.json"), "w").write("[1,2]")
check(ReviewStore().data == {}, "bozuk dosyada çökmez")
r = ReviewStore()
r.set("g2", "ali", "Ali", True, "iyi", 0)
check(r.vote("g2", "ali", "veli", "up") == "added" and r.vote_counts(r.get("g2", "ali")) == (1, 0, 0), "beğen oyu")
r.vote("g2", "ali", "veli", "down")
check(r.vote_counts(r.get("g2", "ali")) == (0, 1, 0), "beğenmedi, beğeniyi değiştirir (dışlayıcı)")
check(r.vote("g2", "ali", "veli", "down") == "removed" and r.vote_counts(r.get("g2", "ali")) == (0, 0, 0), "aynı oy geri alınır")
r.vote("g2", "ali", "veli", "funny"); r.vote("g2", "ali", "ayse", "funny"); r.vote("g2", "ali", "veli", "up")
check(r.vote_counts(r.get("g2", "ali")) == (1, 0, 2), "komik bağımsız, birden çok kişi")
try: r.vote("g2", "ali", "ali", "up"); check(False, "kendi oyu engellenmeli")
except ValueError: check(True, "kendi incelemesine oy verilemez")
r.set("g2", "ali", "Ali", True, "düzenlendi", 0)
check(r.vote_counts(r.get("g2", "ali")) == (1, 0, 2), "düzenleyince oylar korunur")
check(ReviewStore().vote_counts(ReviewStore().get("g2", "ali")) == (1, 0, 2), "oylar diske kaydedilir")
print("TÜM İNCELEME TESTLERİ GEÇTİ")
