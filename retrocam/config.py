"""Папки программы, журнал и настройки.

Всё, что программа создаёт сама, лежит рядом с .exe (как у портативных программ). Если рядом писать
нельзя (например, .exe положили в Program Files), — в %LOCALAPPDATA%\\RetroCamCapture.
"""

import json
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import APP_ID, APP_NAME

log = logging.getLogger('retrocam')


def _program_dir() -> Path:
    if getattr(sys, 'frozen', False):  # собранный .exe
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _is_writable(folder: Path) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / '.write_test'
        probe.write_text('ok', encoding='utf-8')
        probe.unlink()
        return True
    except OSError:
        return False


def _data_dir() -> Path:
    program = _program_dir()
    if _is_writable(program):
        return program
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / APP_ID


DATA_DIR = _data_dir()
TOOLS_DIR = DATA_DIR / 'tools' / 'ffmpeg'   # ffmpeg.exe и ffprobe.exe, скачиваются при первом запуске
LOG_DIR = DATA_DIR / 'logs'
SETTINGS_FILE = DATA_DIR / 'settings.json'
DEFAULT_CAPTURES_DIR = Path.home() / 'Videos' / APP_NAME

DEFAULTS = {
    'language': 'ru',          # ru | en
    'theme': 'auto',           # auto | light | dark
    'captures_dir': str(DEFAULT_CAPTURES_DIR),
    'video_device': '',        # id видеоустройства Qt, выбранного последним
    'audio_device': '',        # имя аудиоустройства; '-' — без звука
    'monitor_audio': True,     # слушать звук в просмотре
    'deinterlace': False,      # убирать «гребёнку» при записи (yadif)
    'capture_fps': 25,         # кадров/с при записи: 25 и 50 — PAL (Европа), 30 — NTSC. Адаптер умеет 5–60
    'crf': 18,                 # качество H.264: меньше — лучше и больше файл
    'preset': 'veryfast',      # скорость кодирования x264
    'player_volume': 80,
    # Улучшение записи
    'enh_deinterlace': False,  # нужен только чересстрочным записям; USB Video DVR отдаёт готовые кадры
    'enh_denoise': 'light',    # off | light | strong
    'enh_crop': True,
    'enh_upscale': True,
    'enh_sharpen': False,
    'enh_compare': True,       # исходник и результат рядом в одном ролике (…_compare.mkv)
    'enh_ai': 'off',           # ИИ-увеличение Video2X: off | fast (×2) | max (×4)
    'enh_encoder': '',         # '' — выбрать самому: NVENC, если есть, иначе процессор
}


def ensure_dirs() -> None:
    for folder in (TOOLS_DIR, LOG_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def setup_logging() -> None:
    handler = RotatingFileHandler(LOG_DIR / 'retrocam.log', maxBytes=1_000_000, backupCount=3, encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)

    def excepthook(kind, value, tb):
        log.critical('Необработанная ошибка', exc_info=(kind, value, tb))
        sys.__excepthook__(kind, value, tb)

    sys.excepthook = excepthook


def load_settings() -> dict:
    settings = dict(DEFAULTS)
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding='utf-8'))
        if isinstance(saved, dict):
            settings.update({key: value for key, value in saved.items() if key in DEFAULTS})
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        # Повреждённый файл не теряется: откладываем его в сторону и начинаем с настроек по умолчанию
        log.exception('settings.json не читается')
        try:
            SETTINGS_FILE.replace(SETTINGS_FILE.with_suffix('.broken'))
        except OSError:
            pass
    return settings


def save_settings(settings: dict) -> None:
    try:
        tmp = SETTINGS_FILE.with_suffix('.tmp')
        tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(SETTINGS_FILE)
    except OSError:
        log.exception('Не удалось сохранить настройки')
