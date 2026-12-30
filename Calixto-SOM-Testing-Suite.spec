# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller build for the Calixto SOM Testing Suite.
#
#   Windows:  build_windows.bat         (see BUILD.md)
#   manual:   pyinstaller --noconfirm --clean Calixto-SOM-Testing-Suite.spec
#
# Produces ONE file, dist/Calixto-SOM-Testing-Suite(.exe), with Python, Qt,
# pyserial, openpyxl, all board packages and their images built in.
# Adding or changing a board means rebuilding the exe.

import os
import re
import sys

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(SPECPATH)
APP_NAME = "Calixto-SOM-Testing-Suite"
PRODUCT = "Calixto SOM Testing Suite"
COMPANY = "Calixto Systems"

with open(os.path.join(ROOT, "app", "version.py"), encoding="utf-8") as f:
    VERSION = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', f.read()).group(1)


# ---------------------------------------------------------------------------
# Data files: images, kept at the same relative paths as in the source tree,
# so the code's os.path.dirname(__file__) + "assets" lookups work unchanged.
# Full-size camera originals (*_original.*) are not used by the app: skipped.
# ---------------------------------------------------------------------------
ASSET_EXT = (".png", ".jpg", ".jpeg", ".ico", ".svg")

datas = []
for top in ("app", "Boards"):
    for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, top)):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        if os.path.basename(dirpath) != "assets":
            continue
        for name in filenames:
            if name.lower().endswith(ASSET_EXT) and "_original" not in name:
                src = os.path.join(dirpath, name)
                datas.append((src, os.path.relpath(dirpath, ROOT)))


# ---------------------------------------------------------------------------
# Board packages are found at runtime by Boards/registry.py (pkgutil scan),
# so PyInstaller can't see them through imports: list them explicitly.
# ---------------------------------------------------------------------------
hiddenimports = collect_submodules("Boards") + [
    "serial.tools.list_ports",
    "openpyxl",
    "PIL.Image",          # openpyxl needs Pillow to put the logo in the report
    "app.report_excel",
]


# ---------------------------------------------------------------------------
# Windows file properties (right-click the exe > Properties > Details)
# ---------------------------------------------------------------------------
version_file = None
if sys.platform == "win32":
    nums = tuple(int(x) for x in (VERSION.split(".") + ["0"] * 4)[:4])
    version_file = os.path.join(workpath, "version_info.txt")
    os.makedirs(workpath, exist_ok=True)
    with open(version_file, "w", encoding="utf-8") as f:
        f.write(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', '{COMPANY}'),
      StringStruct('FileDescription', '{PRODUCT}'),
      StringStruct('FileVersion', '{VERSION}'),
      StringStruct('InternalName', '{APP_NAME}'),
      StringStruct('OriginalFilename', '{APP_NAME}.exe'),
      StringStruct('ProductName', '{PRODUCT}'),
      StringStruct('ProductVersion', '{VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""")


a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # Not used by the app; keeps the exe smaller
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "IPython", "PyQt5", "PyQt6", "tools"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=APP_NAME,
    console=False,          # GUI app: no black console window
    icon=os.path.join(ROOT, "app", "assets", "calixto.ico"),
    version=version_file,
    upx=False,              # UPX-packed exes trigger more antivirus false positives
    debug=False,
    strip=False,
    runtime_tmpdir=None,
)
