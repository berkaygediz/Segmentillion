# -*- mode: python ; coding: utf-8 -*-

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = Path(SPECPATH).resolve()
ICON = ROOT / "segmentillion_icon.ico"
VERSION_FILE = ROOT / "installer" / "version_info.txt"
PYTHON_VERSION = f"{sys.version_info.major}.{sys.version_info.minor}"
SITE_PACKAGES = (
    Path(sys.prefix) / "Lib" / "site-packages"
    if os.name == "nt"
    else Path(sys.prefix) / "lib" / f"python{PYTHON_VERSION}" / "site-packages"
)
LLAMA_DIR = SITE_PACKAGES / "llama_cpp"

llama_binaries = [(str(LLAMA_DIR / "*"), "llama_cpp")] if LLAMA_DIR.is_dir() else []
llama_datas = [(str(LLAMA_DIR / "*"), "llama_cpp")] if LLAMA_DIR.is_dir() else []
datas = [(str(ICON), ".")] + copy_metadata("keyring") + llama_datas
hiddenimports = collect_submodules("keyring.backends")
if LLAMA_DIR.is_dir():
    hiddenimports.append("llama_cpp")

a = Analysis(
    [os.path.join("src", "segmentillion", "main.py")],
    pathex=[str(ROOT / "src")],
    binaries=llama_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=2,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Segmentillion",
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
    icon=[str(ICON)] if os.name == "nt" else [],
    version=str(VERSION_FILE) if os.name == "nt" else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Segmentillion",
)
