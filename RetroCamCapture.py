"""RetroCam Capture — точка входа. Запуск из исходников: python RetroCamCapture.py"""

import ctypes
import logging
import os
import sys

from retrocam import APP_ID, APP_NAME, VERSION
from retrocam.config import DATA_DIR, ensure_dirs, load_settings, setup_logging
from retrocam.i18n import set_language


def resource(name: str) -> str | None:
    """Файл, вшитый в .exe (PyInstaller распаковывает их в sys._MEIPASS), или лежащий рядом со скриптом."""
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, name)
    return path if os.path.exists(path) else None


def main() -> int:
    ensure_dirs()
    setup_logging()
    logging.getLogger('retrocam').info('%s %s, данные в %s', APP_NAME, VERSION, DATA_DIR)
    settings = load_settings()
    set_language(settings['language'])

    # Свой значок на панели задач, а не значок Python
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f'byRedFox.{APP_ID}')
    except (AttributeError, OSError):
        pass

    from PySide6.QtWidgets import QApplication
    from retrocam.main_window import MainWindow
    from retrocam.ui_settings import apply_theme

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    apply_theme(settings['theme'])

    window = MainWindow(settings, resource('icon.ico'))
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
