# -*- coding: utf-8 -*-
"""Sizouse sohbet sunucusunu programdan bağımsız çalıştırır (7/24 açık bir PC / sunucu için).

Kullanım:   python SohbetSunucu.py [port] [anahtar]
Örnek:      python SohbetSunucu.py 8765 falcon
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sizouse.chat_server import main

if __name__ == "__main__":
    main()
