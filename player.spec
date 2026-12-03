# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller：pyinstaller --noconfirm --clean player.spec"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

project = Path(SPECPATH)

datas = [
    (str(project / "resources" / "style_light.qss"), "resources"),
    (str(project / "resources" / "app.ico"), "resources"),
    (str(project / "resources" / "app_icon.png"), "resources"),
    (str(project / "resources" / "app_icon.svg"), "resources"),
]
binaries: list = []
hiddenimports: list = [
    "PySide6.QtSvg",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "Crypto.Cipher.AES",
    "Crypto.Util",
]

tmp = collect_all("Crypto")
datas += tmp[0]
binaries += tmp[1]
hiddenimports += tmp[2]

a = Analysis(
    ["main.py"],
    pathex=[str(project)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "numpy",
        "pytest",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.Qt3DAnimation",
        "PySide6.Qt3DExtras",
        "PySide6.QtQuick",
        "PySide6.QtQml",
        "PySide6.QtBluetooth",
        "PySide6.QtWebEngine",
    ],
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
    name="松林听歌",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=str(project / "resources" / "app.ico"),
)