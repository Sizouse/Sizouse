# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['Sizouse.py'],
    pathex=[],
    binaries=[],
    datas=[('C:/Users/sibel/Downloads/Sizouse_Guncelleme_Se%C3%A7Find_Hatasi_Duzeltildi/Sizouse/sizouse/assets', 'sizouse/assets'), ('C:/Users/sibel/Downloads/Sizouse_Guncelleme_Se%C3%A7Find_Hatasi_Duzeltildi/Sizouse/sizouse/catalog.json', 'sizouse')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Sizouse',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:/Users/sibel/Downloads/Sizouse_Guncelleme_Se%C3%A7Find_Hatasi_Duzeltildi/Sizouse/sizouse/assets/sizouse.ico'],
)
