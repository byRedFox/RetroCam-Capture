"""Главное окно в стиле Windows 11."""

from PySide6.QtCore import QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QIcon
from qfluentwidgets import FluentIcon as FIF, FluentWindow, MessageBox, NavigationItemPosition

from . import APP_NAME, VERSION
from .ffmpeg_tools import ffmpeg_path
from .i18n import tr
from .ui_capture import CapturePage
from .ui_enhance import EnhancePage
from .ui_player import PlayerPage
from .ui_settings import SettingsPage
from .ui_setup import SetupDialog


class MainWindow(FluentWindow):
    def __init__(self, settings: dict, icon_path: str | None = None):
        super().__init__()
        self.settings = settings
        self.setWindowTitle(f'{APP_NAME} {VERSION}')
        if icon_path:
            self.setWindowIcon(QIcon(icon_path))
        self.resize(1180, 800)
        self.setMinimumSize(900, 620)
        self._center_on_screen()

        self.capture_page = CapturePage(settings, self)
        self.player_page = PlayerPage(settings, self)
        self.enhance_page = EnhancePage(settings, self)
        self.settings_page = SettingsPage(settings, self)
        self.addSubInterface(self.capture_page, FIF.VIDEO, tr('nav_capture'))
        self.addSubInterface(self.player_page, FIF.PLAY, tr('nav_player'))
        self.addSubInterface(self.enhance_page, FIF.PHOTO, tr('nav_enhance'))
        self.addSubInterface(self.settings_page, FIF.SETTING, tr('nav_settings'), NavigationItemPosition.BOTTOM)

        self.capture_page.captureSaved.connect(self.player_page.refresh_files)
        self.capture_page.captureSaved.connect(self.enhance_page.refresh_files)
        self.enhance_page.enhanced.connect(self._show_enhanced)
        self.settings_page.capturesDirChanged.connect(self.player_page.refresh_files)
        self.settings_page.capturesDirChanged.connect(self.enhance_page.refresh_files)
        self.settings_page.capturesDirChanged.connect(self.capture_page.refresh_space)
        self.settings_page.ffmpegInstalled.connect(self.capture_page.rescan)
        self.settings_page.ffmpegInstalled.connect(self.enhance_page.recheck_gpu)
        # Плеер и просмотр камеры не играют звук одновременно
        self.stackedWidget.currentChanged.connect(self._on_page_changed)

        QTimer.singleShot(400, self._first_run)

    def _center_on_screen(self) -> None:
        """По центру экрана, где курсор. На маленьких экранах или при масштабе 150% окно уменьшается,
        чтобы не уходить под панель задач."""
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        width = min(self.width(), int(area.width() * 0.9))
        height = min(self.height(), int(area.height() * 0.9))
        self.setMinimumSize(min(self.minimumWidth(), width), min(self.minimumHeight(), height))
        self.resize(width, height)
        self.move(area.x() + (area.width() - width) // 2, area.y() + (area.height() - height) // 2)

    def _first_run(self) -> None:
        if ffmpeg_path() is not None:
            return
        dialog = SetupDialog(self)
        dialog.exec()
        self.settings_page.refresh_ffmpeg()
        if dialog.installed:
            self.capture_page.rescan()
            self.enhance_page.recheck_gpu()

    def _show_enhanced(self, path: str) -> None:
        """Готовую копию сразу открываем в плеере — так проще сравнить с исходной записью."""
        self.player_page.refresh_files()
        self.switchTo(self.player_page)
        self.player_page.play_file(path)

    def _on_page_changed(self, _index: int) -> None:
        if self.stackedWidget.currentWidget() is not self.player_page:
            self.player_page.stop()

    def closeEvent(self, event) -> None:
        if self.capture_page.is_recording():
            box = MessageBox(tr('confirm_exit_title'), tr('confirm_exit_text'), self)
            if not box.exec():
                event.ignore()
                return
        elif self.enhance_page.is_running():
            box = MessageBox(tr('nav_enhance'), tr('confirm_exit_enhance'), self)
            if not box.exec():
                event.ignore()
                return
        self.player_page.stop()
        self.enhance_page.shutdown()
        self.capture_page.shutdown()
        super().closeEvent(event)
