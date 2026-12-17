# -*- coding: utf-8 -*-
"""Sizouse başlatıcı giriş noktası.

Bu dosya tek başına çalışmaz: yanında 'sizouse' klasörü (program kodu) bulunmalıdır.
Sorun olursa sessizce kapanmak yerine nedenini bir pencerede gösterir ve
%APPDATA%\\Sizouse\\crash.log dosyasına yazar.
"""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def fatal(title, text):
    try:
        import tkinter
        from tkinter import messagebox

        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror(title, text)
        root.destroy()
    except Exception:  # noqa: BLE001
        print(f"{title}\n{text}")


def write_log(text):
    try:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        folder = os.path.join(base, "Sizouse")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "crash.log")
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n" + "-" * 60 + "\n")
        return path
    except Exception:  # noqa: BLE001
        return ""


try:
    from sizouse.app import main
except ModuleNotFoundError as e:
    if e.name == "PIL":
        fatal("Sizouse - Eksik paket",
              "Pillow paketi kurulu değil.\n\nKomut istemine şunu yazın:\n    py -3 -m pip install pillow\n\nSonra tekrar deneyin.")
    elif e.name and e.name.split(".")[0] == "sizouse":
        fatal("Sizouse - Program dosyaları bulunamadı",
              "'sizouse' klasörü bulunamadı.\n\nSizouse.py tek başına çalışmaz; yanında 'sizouse' klasörü olmalıdır.\n"
              "ZIP'in tamamını bir klasöre çıkarın (Tümünü ayıkla) ve oradaki Calistir.bat dosyasını çalıştırın.\n\n"
              f"Aranan konum:\n{HERE}")
    else:
        tb = traceback.format_exc()
        fatal("Sizouse - Başlatılamadı", f"Eksik modül: {e.name}\n\nPython'un tkinter ile kurulu olduğundan emin olun.\n\n{tb[-600:]}")
    sys.exit(1)

if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        tb = traceback.format_exc()
        log = write_log(tb)
        fatal("Sizouse - Beklenmeyen hata", f"Program çöktü.\n\n{tb[-800:]}\n\nKayıt: {log}")
        sys.exit(1)
