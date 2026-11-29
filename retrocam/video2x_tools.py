"""Video2X — ИИ-увеличение (Real-ESRGAN) на видеокарте через Vulkan. Скачивается по запросу в tools\\video2x."""

import logging
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from .config import DATA_DIR
from .ffmpeg_tools import CREATE_NO_WINDOW, DownloadCancelled, download_file

log = logging.getLogger('retrocam.video2x')

VIDEO2X_VERSION = '6.4.0'
VIDEO2X_URL = f'https://github.com/k4yt3x/video2x/releases/download/{VIDEO2X_VERSION}/video2x-windows-amd64.zip'
VIDEO2X_DIR = DATA_DIR / 'tools' / 'video2x'
VCREDIST_URL = 'https://aka.ms/vs/17/release/vc_redist.x64.exe'

# Windows не нашёл нужную DLL (обычно — нет Microsoft Visual C++ Redistributable). QProcess отдаёт код без знака
DLL_NOT_FOUND = {0xC0000135, -1073741515}

_GPU_RE = re.compile(r'^\s*(\d+)\.\s+(.+?)\s*$')


def video2x_path() -> str | None:
    if not VIDEO2X_DIR.is_dir():
        return None
    found = next(VIDEO2X_DIR.rglob('video2x.exe'), None)
    return str(found) if found else None


def download_video2x(on_progress, is_cancelled) -> Path:
    with tempfile.TemporaryDirectory(prefix='retrocam-') as tmp:
        archive = Path(tmp) / 'video2x.zip'
        download_file(VIDEO2X_URL, archive, on_progress, is_cancelled)
        if is_cancelled():
            raise DownloadCancelled()
        shutil.rmtree(VIDEO2X_DIR, ignore_errors=True)
        VIDEO2X_DIR.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(VIDEO2X_DIR)  # рядом с video2x.exe нужны его DLL и папка models
    path = video2x_path()
    if path is None:
        raise RuntimeError('в архиве нет video2x.exe')
    log.info('Video2X %s установлен: %s', VIDEO2X_VERSION, path)
    return Path(path)


def list_gpus(path: str) -> list[tuple[int, str]]:
    """Видеокарты, которые видит Video2X (Vulkan): строки вида «0. NVIDIA GeForce RTX 3060»."""
    try:
        result = subprocess.run([path, '--list-gpus'], capture_output=True, timeout=30,
                                creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        log.exception('video2x --list-gpus не запустился')
        return []
    text = (result.stdout + result.stderr).decode('utf-8', errors='replace')
    gpus = [(int(m.group(1)), m.group(2)) for m in map(_GPU_RE.match, text.splitlines()) if m]
    log.info('Видеокарты Video2X: %s', gpus)
    return gpus


def pick_gpu(gpus: list[tuple[int, str]]) -> tuple[int, str] | None:
    """NVIDIA, если есть. Иначе — первая в списке: Video2X и сам берёт её по умолчанию."""
    for index, name in gpus:
        if 'nvidia' in name.lower():
            return index, name
    return gpus[0] if gpus else None
