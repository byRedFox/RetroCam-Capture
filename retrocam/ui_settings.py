"""Страница «Настройки»."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget
from qfluentwidgets import (ComboBox, FluentIcon as FIF, HyperlinkButton, InfoBar, InfoBarPosition, PushButton,
                            SubtitleLabel, SwitchButton, Theme, setTheme)

from . import AUTHOR, GITHUB_URL, VERSION
from .config import save_settings
from .ffmpeg_tools import ffmpeg_path
from .i18n import tr
from .ui_common import setting_card
from .ui_setup import SetupDialog

THEMES = {'auto': Theme.AUTO, 'light': Theme.LIGHT, 'dark': Theme.DARK}
QUALITY = ((16, 'q_high'), (18, 'q_good'), (22, 'q_compact'))
FRAME_RATES = [25, 50, 30]


def apply_theme(name: str) -> None:
    setTheme(THEMES.get(name, Theme.AUTO))


class SettingsPage(QWidget):
    capturesDirChanged = Signal()
    ffmpegInstalled = Signal()

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.setObjectName('settingsPage')
        self.settings = settings

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 24, 36, 24)
        layout.setSpacing(8)
        layout.addWidget(SubtitleLabel(tr('settings_title')))

        self.language_combo = ComboBox()
        for code, name in (('ru', 'Русский'), ('en', 'English')):
            self.language_combo.addItem(name, userData=code)
        self.language_combo.setCurrentIndex(1 if settings['language'] == 'en' else 0)
        self.language_combo.currentIndexChanged.connect(self._on_language)
        layout.addWidget(setting_card(FIF.LANGUAGE, tr('language'), tr('language_desc'), self.language_combo))

        self.theme_combo = ComboBox()
        for code in THEMES:
            self.theme_combo.addItem(tr(f'theme_{code}'), userData=code)
        self.theme_combo.setCurrentIndex(list(THEMES).index(settings['theme']) if settings['theme'] in THEMES else 0)
        self.theme_combo.currentIndexChanged.connect(self._on_theme)
        layout.addWidget(setting_card(FIF.BRUSH, tr('theme'), tr('theme_desc'), self.theme_combo))

        choose_button = PushButton(tr('choose'))
        choose_button.clicked.connect(self._choose_dir)
        self.dir_card = setting_card(FIF.FOLDER, tr('captures_dir'), settings['captures_dir'], choose_button)
        layout.addWidget(self.dir_card)

        self.quality_combo = ComboBox()
        for crf, key in QUALITY:
            self.quality_combo.addItem(tr(key), userData=crf)
        crfs = [crf for crf, _ in QUALITY]
        self.quality_combo.setCurrentIndex(crfs.index(settings['crf']) if settings['crf'] in crfs else 1)
        self.quality_combo.currentIndexChanged.connect(self._on_quality)
        layout.addWidget(setting_card(FIF.VIDEO, tr('quality'), tr('quality_desc'), self.quality_combo))

        self.fps_combo = ComboBox()
        for fps in FRAME_RATES:
            self.fps_combo.addItem(tr(f'fps_{fps}'), userData=fps)
        self.fps_combo.setCurrentIndex(FRAME_RATES.index(settings['capture_fps'])
                                       if settings['capture_fps'] in FRAME_RATES else 0)
        self.fps_combo.currentIndexChanged.connect(self._on_fps)
        layout.addWidget(setting_card(FIF.SPEED_HIGH, tr('capture_fps'), tr('capture_fps_desc'), self.fps_combo))

        self.deinterlace_switch = SwitchButton()
        self.deinterlace_switch.setChecked(bool(settings['deinterlace']))
        self.deinterlace_switch.checkedChanged.connect(self._on_deinterlace)
        layout.addWidget(setting_card(FIF.MEDIA, tr('deinterlace'), tr('deinterlace_desc'), self.deinterlace_switch))

        self.ffmpeg_button = PushButton(FIF.DOWNLOAD, tr('ffmpeg_download'))
        self.ffmpeg_button.clicked.connect(self._download_ffmpeg)
        self.ffmpeg_card = setting_card(FIF.APPLICATION, tr('ffmpeg'), '', self.ffmpeg_button)
        layout.addWidget(self.ffmpeg_card)
        self.refresh_ffmpeg()

        github = HyperlinkButton(GITHUB_URL, 'GitHub')
        layout.addWidget(setting_card(FIF.INFO, tr('about'), tr('about_desc', version=VERSION, author=AUTHOR), github))
        layout.addStretch(1)

    def _save(self) -> None:
        save_settings(self.settings)

    def _info(self, text: str) -> None:
        InfoBar.info(title='', content=text, orient=Qt.Orientation.Horizontal, isClosable=True,
                     position=InfoBarPosition.TOP_RIGHT, duration=5000, parent=self)

    def _on_language(self, index: int) -> None:
        self.settings['language'] = self.language_combo.itemData(index)
        self._save()
        self._info(tr('restart_needed'))

    def _on_theme(self, index: int) -> None:
        self.settings['theme'] = self.theme_combo.itemData(index)
        self._save()
        apply_theme(self.settings['theme'])

    def _choose_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr('captures_dir'), self.settings['captures_dir'])
        if folder:
            self.settings['captures_dir'] = folder
            self._save()
            self.dir_card.description_label.setText(folder)
            self.capturesDirChanged.emit()

    def _on_quality(self, index: int) -> None:
        self.settings['crf'] = int(self.quality_combo.itemData(index))
        self._save()

    def _on_fps(self, index: int) -> None:
        self.settings['capture_fps'] = int(self.fps_combo.itemData(index))
        self._save()

    def _on_deinterlace(self, checked: bool) -> None:
        self.settings['deinterlace'] = checked
        self._save()

    def refresh_ffmpeg(self) -> None:
        path = ffmpeg_path()
        self.ffmpeg_card.description_label.setText(tr('ffmpeg_ok', path=path) if path else tr('ffmpeg_none'))
        self.ffmpeg_button.setText(tr('ffmpeg_redownload') if path else tr('ffmpeg_download'))

    def _download_ffmpeg(self) -> None:
        dialog = SetupDialog(self.window())
        dialog.exec()
        self.refresh_ffmpeg()
        if dialog.installed:
            self.ffmpegInstalled.emit()
