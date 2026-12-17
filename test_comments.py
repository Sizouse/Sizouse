# -*- coding: utf-8 -*-
"""Profil yorumu silme / düzenleme yetki testleri:  python tools/test_comments.py"""
import os, sys, tempfile
from pathlib import Path

os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="szcm_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sizouse.social import SocialStore

s = SocialStore()
s.comment("ahmet", "mert", "Selam"); s.comment("selin", "mert", "Merhaba"); s.comment("mert", "mert", "Kendi yorumum")
cs = s.comments("mert"); assert len(cs) == 3 and all(c.get("id") for c in cs)
ids = {c["author"]: c["id"] for c in cs}

def fails(fn, *a):
    try: fn(*a)
    except ValueError: return True
    return False

# düzenleme: yalnızca yazan
s.edit_comment("ahmet", "user", "mert", ids["ahmet"], "  Selam, akşam gel  ")
c = next(x for x in s.comments("mert") if x["id"] == ids["ahmet"])
assert c["text"] == "Selam, akşam gel" and c.get("edited")
assert fails(s.edit_comment, "mert", "user", "mert", ids["ahmet"], "hile")      # profil sahibi bile düzenleyemez
assert fails(s.edit_comment, "admin", "admin", "mert", ids["ahmet"], "hile")    # yönetici de düzenleyemez
assert fails(s.edit_comment, "ahmet", "user", "mert", ids["ahmet"], "   ")      # boş olamaz
assert fails(s.edit_comment, "ahmet", "guest", "mert", ids["ahmet"], "x")       # misafir yapamaz
assert fails(s.edit_comment, "ahmet", "user", "mert", "yok", "x")

# silme: yazan, profil sahibi, yönetici
assert fails(s.delete_comment, "selin", "user", "mert", ids["ahmet"])           # üçüncü kişi silemez
assert fails(s.delete_comment, "ahmet", "guest", "mert", ids["ahmet"])
s.delete_comment("ahmet", "user", "mert", ids["ahmet"])                         # yazan
s.delete_comment("mert", "user", "mert", ids["selin"])                          # profil sahibi
s.delete_comment("admin", "admin", "mert", ids["mert"])                         # yönetici
assert s.comments("mert") == []
assert fails(s.delete_comment, "admin", "admin", "mert", ids["mert"])           # zaten silinmiş
# eski kayıtlara kimlik verilir ve kalıcıdır
s.data["comments"]["x"] = [{"author": "a", "text": "eski", "ts": 1.0}]
i = s.comments("x")[0]["id"]; s2 = SocialStore(); assert s2.comments("x")[0]["id"] == i
print("TÜM YORUM TESTLERİ GEÇTİ")
