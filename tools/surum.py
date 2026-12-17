# -*- coding: utf-8 -*-
"""Programın sürüm numarasını yazar (Yayinla.bat kullanır)."""
import re
from pathlib import Path
src = (Path(__file__).resolve().parent.parent / "sizouse" / "core.py").read_text(encoding="utf-8")
print(re.search(r'APP_VERSION\s*=\s*"([\d.]+)"', src).group(1))
