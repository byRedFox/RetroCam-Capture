"""FFmpeg: поиск, загрузка при первом запуске и список устройств DirectShow."""

import logging
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import APP_ID, VERSION
from .config import TOOLS_DIR

log = logging.getLogger('retrocam.ffmpeg')

# Готовые сборки FFmpeg для Windows x64 (с libx264 и FLAC). Пробуем по очереди
DOWNLOAD_URLS = (
    'https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip',
    'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip',
)

# Адаптер «USB Video DVR» определяется в Windows как USB2.0 PC CAMERA, USB\VID_18EC&PID_5555&MI_00.
# Сюда же можно дописывать другие проверенные адаптеры
ADAPTER_IDS = ('vid_18ec&pid_5555',)
# Звук того же адаптера Windows называет «Microphone (2- USB2.0 MIC)» — цифра в начале бывает разной
ADAPTER_AUDIO_NAMES = ('usb2.0 mic',)

CREATE_NO_WINDOW = 0x08000000  # чтобы при вызове ffmpeg не мелькало чёрное окно консоли


class DownloadCancelled(Exception):
    pass


def ffmpeg_path() -> str | None:
    """Свой ffmpeg из папки tools, иначе — установленный в системе (PATH)."""
    local = TOOLS_DIR / 'ffmpeg.exe'
    if local.is_file():
        return str(local)
    return shutil.which('ffmpeg')


def ffprobe_path(ffmpeg: str) -> str | None:
    """ffprobe лежит рядом с ffmpeg и в нашей папке tools, и в сборках из PATH."""
    sibling = Path(ffmpeg).with_name('ffprobe.exe')
    return str(sibling) if sibling.is_file() else shutil.which('ffprobe')


def is_adapter_id(text: str) -> bool:
    text = text.lower()
    return any(device_id in text for device_id in ADAPTER_IDS)


def is_adapter_audio(name: str) -> bool:
    name = name.lower()
    return any(hint in name for hint in ADAPTER_AUDIO_NAMES)


def instance_key(text: str) -> str:
    """Общая часть пути устройства у DirectShow и Qt: usb#vid_xxxx&pid_xxxx&mi_00#7&2821cd82&0&0000."""
    match = re.search(r'usb#vid_[0-9a-f]{4}&pid_[0-9a-f]{4}[^#]*#[^#]+', text.lower())
    return match.group(0) if match else ''


def download_ffmpeg(on_progress, is_cancelled) -> Path:
    """Скачивает архив FFmpeg и кладёт ffmpeg.exe и ffprobe.exe в tools\\ffmpeg.

    on_progress(done_mb, total_mb) — total_mb = 0, если сервер не сообщил размер.
    """
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    last_error: Exception | None = None
    for url in DOWNLOAD_URLS:
        try:
            with tempfile.TemporaryDirectory(prefix='retrocam-') as tmp:
                archive = Path(tmp) / 'ffmpeg.zip'
                download_file(url, archive, on_progress, is_cancelled)
                _extract(archive)
            if not (TOOLS_DIR / 'ffmpeg.exe').is_file():
                raise RuntimeError('в архиве нет ffmpeg.exe')
            log.info('FFmpeg установлен из %s', url)
            return TOOLS_DIR / 'ffmpeg.exe'
        except DownloadCancelled:
            raise
        except Exception as error:  # noqa: BLE001 — пробуем следующий источник
            log.warning('FFmpeg не скачался из %s: %s', url, error)
            last_error = error
    raise RuntimeError(str(last_error) if last_error else 'нет источников')


def download_file(url: str, target: Path, on_progress, is_cancelled) -> None:
    request = urllib.request.Request(url, headers={'User-Agent': f'{APP_ID}/{VERSION}'})
    with urllib.request.urlopen(request, timeout=60) as response, open(target, 'wb') as file:
        total = int(response.headers.get('Content-Length') or 0)
        done = 0
        while chunk := response.read(256 * 1024):
            if is_cancelled():
                raise DownloadCancelled()
            file.write(chunk)
            done += len(chunk)
            on_progress(done / 1_048_576, total / 1_048_576)


def _extract(archive: Path) -> None:
    with zipfile.ZipFile(archive) as zf:
        for name in zf.namelist():
            base = name.rsplit('/', 1)[-1].lower()
            if '/bin/' in name.lower() and base in ('ffmpeg.exe', 'ffprobe.exe'):
                with zf.open(name) as source, open(TOOLS_DIR / base, 'wb') as target:
                    shutil.copyfileobj(source, target)


@dataclass
class DshowDevice:
    name: str          # понятное имя, например «USB2.0 PC CAMERA»
    kind: str          # video | audio
    alt: str = ''      # уникальное имя @device_pnp_… — его ffmpeg тоже принимает

    @property
    def input_name(self) -> str:
        return self.alt or self.name

    @property
    def is_adapter(self) -> bool:
        return is_adapter_id(self.alt)


_DEVICE_RE = re.compile(r'\]\s+"(.+)"(?:\s+\((video|audio|none)\))?\s*$')
_ALT_RE = re.compile(r'Alternative name\s+"(.+)"')


def list_dshow_devices(ffmpeg: str) -> list[DshowDevice]:
    """Устройства DirectShow так, как их видит ffmpeg (по этим именам он и пишет)."""
    try:
        result = subprocess.run(
            [ffmpeg, '-hide_banner', '-list_devices', 'true', '-f', 'dshow', '-i', 'dummy'],
            capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        log.exception('ffmpeg -list_devices не запустился')
        return []
    text = result.stderr.decode('utf-8', errors='replace')
    devices: list[DshowDevice] = []
    kind_hint = ''  # старые версии ffmpeg пишут заголовки разделов вместо (video)/(audio)
    for line in text.splitlines():
        if 'DirectShow video devices' in line:
            kind_hint = 'video'
            continue
        if 'DirectShow audio devices' in line:
            kind_hint = 'audio'
            continue
        alt = _ALT_RE.search(line)
        if alt:
            if devices:
                devices[-1].alt = alt.group(1)
            continue
        match = _DEVICE_RE.search(line)
        if match:
            kind = match.group(2) or kind_hint
            if kind in ('video', 'audio'):
                devices.append(DshowDevice(match.group(1), kind))
    log.info('DirectShow: %s', [(d.kind, d.name) for d in devices])
    return devices


def match_audio(devices: list[DshowDevice], description: str) -> DshowDevice | None:
    """Аудиоустройство DirectShow по имени из Windows. DirectShow обрезает имена до 31 символа."""
    for device in devices:
        if device.kind == 'audio' and (device.name == description or description.startswith(device.name)):
            return device
    return None


def match_video(devices: list[DshowDevice], qt_id: str, description: str) -> DshowDevice | None:
    key = instance_key(qt_id)
    videos = [d for d in devices if d.kind == 'video']
    if key:
        for device in videos:
            if instance_key(device.alt) == key:
                return device
    for device in videos:
        if device.name == description:
            return device
    return None
