# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: one file, no console window.

    pyinstaller installer/sakha.spec --distpath dist --workpath build --noconfirm

Produces ``dist/Sakha.exe``. The Inno Setup script (``sakha.iss``) wraps that
single exe into ``SakhaSetup.exe`` for a normal double-click install.
"""
from PyInstaller.utils.hooks import collect_submodules

hidden = collect_submodules("sakha") + [
    "pystray._win32",
    "PIL._tkinter_finder",
    "tkinter",
    "tkinter.ttk",
    "tkinter.messagebox",
    "tkinter.colorchooser",
    "tkinter.filedialog",
]

a = Analysis(
    ["launcher.py"],
    pathex=["."],
    binaries=[],
    datas=[],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "matplotlib", "numpy", "pandas", "scipy"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Sakha",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
