"""Страница «Плеер»: просмотр сохранённых записей."""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QListWidgetItem, QVBoxLayout, QWidget
from qfluentwidgets import (CaptionLabel, FluentIcon as FIF, InfoBar, InfoBarPosition, ListWidget, PushButton,
                            Slider, SubtitleLabel, ToolButton)

from .config import save_settings
from .i18n import tr
from .ui_common import FrameView, show_in_explorer

VIDEO_EXTENSIONS = ('.mkv', '.mp4', '.avi', '.mov')


def _clock(ms: int) -> str:
    seconds = max(ms, 0) // 1000
    return f'{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}'


class PlayerPage(QWidget):
    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.setObjectName('playerPage')
        self.settings = settings
        self.current_path = ''

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(int(settings['player_volume']) / 100)
        self.player.setAudioOutput(self.audio)
        self.sink = QVideoSink(self)
        self.player.setVideoOutput(self.sink)
        self.sink.videoFrameChanged.connect(lambda frame: self.view.set_image(frame.toImage()))
        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(self._on_error)

        self._build_ui()
        self.refresh_files()

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(36, 24, 36, 24)
        layout.setSpacing(16)

        side = QVBoxLayout()
        side.addWidget(SubtitleLabel(tr('player_title')))
        self.files = ListWidget()
        self.files.setMinimumWidth(280)
        self.files.itemDoubleClicked.connect(lambda item: self.play_file(item.data(Qt.ItemDataRole.UserRole)))
        side.addWidget(self.files, 1)
        buttons = QHBoxLayout()
        open_button = PushButton(FIF.FOLDER, tr('open_file'))
        open_button.clicked.connect(self._choose_file)
        buttons.addWidget(open_button)
        refresh_button = ToolButton(FIF.SYNC)
        refresh_button.setToolTip(tr('refresh'))
        refresh_button.clicked.connect(self.refresh_files)
        buttons.addWidget(refresh_button)
        explorer_button = ToolButton(FIF.FOLDER)
        explorer_button.setToolTip(tr('show_in_explorer'))
        explorer_button.clicked.connect(self._show_current)
        buttons.addWidget(explorer_button)
        side.addLayout(buttons)
        layout.addLayout(side)

        main = QVBoxLayout()
        self.view = FrameView()
        self.view.force_aspect = None  # у файлов — их собственные пропорции
        main.addWidget(self.view, 1)
        self.title_label = CaptionLabel('')
        main.addWidget(self.title_label)

        controls = QHBoxLayout()
        self.play_button = ToolButton(FIF.PLAY)
        self.play_button.clicked.connect(self.toggle_play)
        controls.addWidget(self.play_button)
        self.position_slider = Slider(Qt.Orientation.Horizontal)
        self.position_slider.setRange(0, 0)
        self.position_slider.sliderMoved.connect(self.player.setPosition)
        controls.addWidget(self.position_slider, 1)
        self.time_label = CaptionLabel('0:00:00 / 0:00:00')
        controls.addWidget(self.time_label)
        controls.addSpacing(12)
        volume_icon = ToolButton(FIF.VOLUME)
        volume_icon.setEnabled(False)
        controls.addWidget(volume_icon)
        self.volume_slider = Slider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(int(self.settings['player_volume']))
        self.volume_slider.setFixedWidth(120)
        self.volume_slider.valueChanged.connect(self._on_volume)
        controls.addWidget(self.volume_slider)
        main.addLayout(controls)
        layout.addLayout(main, 1)

    def refresh_files(self, *_args) -> None:
        self.files.clear()
        folder = Path(self.settings['captures_dir'])
        paths = []
        if folder.is_dir():
            paths = sorted((p for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXTENSIONS),
                           key=lambda p: p.stat().st_mtime, reverse=True)
        for path in paths:
            size_mb = path.stat().st_size / 1_048_576
            item = QListWidgetItem(f'{path.name}\n{size_mb:,.0f} МБ'.replace(',', ' '))
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.files.addItem(item)
        if not paths:
            placeholder = QListWidgetItem(tr('no_files'))
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.files.addItem(placeholder)

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr('open_file'), self.settings['captures_dir'], tr('video_files'))
        if path:
            self.play_file(path)

    def play_file(self, path: str | None) -> None:
        if not path:
            return
        self.current_path = path
        self.title_label.setText(path)
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

    def toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        elif self.player.source().isEmpty():
            item = self.files.currentItem() or self.files.item(0)
            if item is not None:
                self.play_file(item.data(Qt.ItemDataRole.UserRole))
        else:
            self.player.play()

    def stop(self) -> None:
        self.player.stop()

    def _show_current(self) -> None:
        item = self.files.currentItem()
        path = item.data(Qt.ItemDataRole.UserRole) if item is not None else self.current_path
        if path:
            show_in_explorer(path)

    def _on_position(self, position: int) -> None:
        if not self.position_slider.isSliderDown():
            self.position_slider.setValue(position)
        self.time_label.setText(f'{_clock(position)} / {_clock(self.player.duration())}')

    def _on_duration(self, duration: int) -> None:
        self.position_slider.setRange(0, max(duration, 0))

    def _on_state(self, state) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_button.setIcon(FIF.PAUSE if playing else FIF.PLAY)

    def _on_volume(self, value: int) -> None:
        self.audio.setVolume(value / 100)
        self.settings['player_volume'] = value
        save_settings(self.settings)

    def _on_error(self, _error, text: str) -> None:
        InfoBar.error(title=tr('player_error'), content=text, orient=Qt.Orientation.Vertical, isClosable=True,
                      position=InfoBarPosition.TOP_RIGHT, duration=8000, parent=self)
