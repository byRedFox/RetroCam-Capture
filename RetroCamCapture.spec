# -*- mode: python ; coding: utf-8 -*-
# Сборка: python -m PyInstaller --noconfirm RetroCamCapture.spec  (или просто build.bat)
import glob
import os

import PySide6

# Значок необязателен: без него сборка всё равно пройдёт
ICON = 'icon.ico' if os.path.exists('icon.ico') else None
DATAS = [(name, '.') for name in ('icon.ico',) if os.path.exists(name)]

# Камера, звук и плеер Qt работают через плагин multimedia и встроенные библиотеки FFmpeg из PySide6.
# Кладём их в сборку явно — без них Qt берёт движок Windows, и MKV с FLAC может не открыться
QT_DIR = os.path.dirname(PySide6.__file__)
BINARIES = [(path, 'PySide6/plugins/multimedia')
            for path in glob.glob(os.path.join(QT_DIR, 'plugins', 'multimedia', '*.dll'))]
BINARIES += [(path, 'PySide6')
             for pattern in ('avcodec*.dll', 'avformat*.dll', 'avutil*.dll', 'swresample*.dll', 'swscale*.dll')
             for path in glob.glob(os.path.join(QT_DIR, pattern))]

a = Analysis(
    ['RetroCamCapture.py'],
    pathex=[],
    binaries=BINARIES,
    datas=DATAS,  # вшиваются в .exe
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'numpy', 'pandas', 'matplotlib', 'PyQt5', 'PyQt6', 'PySide2', 'scipy'],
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
    name='RetroCamCapture',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX ломает DLL Qt
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[ICON] if ICON else None,
    # Автор, версия и права в свойствах .exe (правый клик → «Свойства» → «Подробно»)
    version='version_info.txt' if os.path.exists('version_info.txt') else None,
)
