# -*- coding: utf-8 -*-
"""Sohbet sunucusu + istemci uçtan uca testi (arayüz gerekmez):  python tools/test_chat.py"""
import os, sys, tempfile, time
from pathlib import Path

os.environ["SIZOUSE_HOME"] = tempfile.mkdtemp(prefix="szchat_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from sizouse.chat import HttpBackend, test_server
from sizouse.chat_server import ChatServer

srv = ChatServer(18765, "anahtar", Path(os.environ["SIZOUSE_HOME"]) / "c.json", host="127.0.0.1")
assert srv.start(), srv.error
url = "http://127.0.0.1:18765"
a, b = HttpBackend(url, "anahtar"), HttpBackend(url, "anahtar")

assert test_server(url, "anahtar")[0]
assert test_server(url, "yanlis") == (False, "Anahtar hatalı.")
assert not HttpBackend(url, "yanlis").send("x", "merhaba", "user")

assert a.send("Admin", "selam", "admin") and b.send("Emre", "merhaba", "user")
r = a.poll(0, "Admin"); b.poll(0, "Emre")
assert [m["user"] for m in r["messages"]] == ["Admin", "Emre"], r
assert r["messages"][0]["role"] == "admin"
assert set(a.poll(0, "Admin")["online"]) == {"Admin", "Emre"}
assert a.poll(r["messages"][-1]["id"], "Admin")["messages"] == []

# profil resmi eşitleme
png = Path(os.environ["SIZOUSE_HOME"]) / "av.png"
Image.new("RGB", (200, 200), (200, 50, 50)).save(png)
b.push_avatar("Emre", png)
vers = a.poll(0, "Admin")["avatars"]
assert "Emre" in vers
dest = Path(os.environ["SIZOUSE_HOME"]) / "got.png"
assert a.fetch_avatar("Emre", dest) and dest.stat().st_size > 50
b.push_avatar("Emre", None)
assert "Emre" not in a.poll(0, "Admin")["avatars"]

# hız sınırı + uzun mesaj kısaltma
for i in range(40):
    b.send("Spam", f"m{i}", "user")
assert sum(1 for m in a.poll(0, "Admin")["messages"] if m["user"] == "Spam") == 30
a.send("Admin", "x" * 2000, "user")
assert len(a.poll(0, "Admin")["messages"][-1]["text"]) == 500

# yeniden başlatınca geçmiş korunur
srv.stop()
srv2 = ChatServer(18766, "anahtar", Path(os.environ["SIZOUSE_HOME"]) / "c.json", host="127.0.0.1")
assert srv2.start() and len(srv2.state.messages) > 30
srv2.stop()
print("TÜM SOHBET TESTLERİ GEÇTİ")
