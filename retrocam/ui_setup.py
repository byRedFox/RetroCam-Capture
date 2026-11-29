"""Окно загрузки FFmpeg при первом запуске (и по кнопке в «Настройках»)."""

import logging

from PySide6.QtCore import QThread, Signal
from qfluentwidgets import BodyLabel, CaptionLabel, MessageBoxBase, ProgressBar, SubtitleLabel

from .ffmpeg_tools import DownloadCancelled, download_ffmpeg
from .i18n import tr

log = logging.getLogger('retrocam.setup')


class DownloadThread(QThread):
    progressed = Signal(float, float)   # скачано МБ, всего МБ (0 — неизвестно)
    done = Signal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cancelled = False

    def run(self) -> None:
        try:
            download_ffmpeg(self.progressed.emit, lambda: self.cancelled)
            self.done.emit(True, '')
        except DownloadCancelled:
            self.done.emit(False, '')
        except Exception as error:  # noqa: BLE001
            log.exception('FFmpeg не скачался')
            self.done.emit(False, str(error))


class SetupDialog(MessageBoxBase):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.installed = False
        self._thread: DownloadThread | None = None

        self.viewLayout.addWidget(SubtitleLabel(tr('setup_title')))
        text = BodyLabel(tr('setup_text'))
        text.setWordWrap(True)
        self.viewLayout.addWidget(text)
        self.progress = ProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.hide()
        self.viewLayout.addWidget(self.progress)
        self.status = CaptionLabel('')
        self.status.setWordWrap(True)
        self.viewLayout.addWidget(self.status)

        self.yesButton.setText(tr('setup_download'))
        self.cancelButton.setText(tr('setup_later'))
        self.cancelButton.clicked.connect(self._cancel_download)
        self.widget.setMinimumWidth(480)

    def validate(self) -> bool:
        """«Скачать» не закрывает окно, пока FFmpeg не установлен; после — кнопка «Готово» закрывает."""
        if self.installed:
            return True
        if self._thread is None or not self._thread.isRunning():
            self._start_download()
        return False

    def _start_download(self) -> None:
        self.yesButton.setEnabled(False)
        self.progress.show()
        self.progress.setValue(0)
        self.status.setText('')
        self._thread = DownloadThread(self)
        self._thread.progressed.connect(self._on_progress)
        self._thread.done.connect(self._on_done)
        self._thread.start()

    def _on_progress(self, done_mb: float, total_mb: float) -> None:
        if total_mb > 0:
            self.progress.setValue(int(done_mb * 100 / total_mb))
            self.status.setText(tr('setup_progress', done=done_mb, total=total_mb))
        else:
            self.status.setText(tr('setup_progress_unknown', done=done_mb))

    def _on_done(self, ok: bool, error: str) -> None:
        self.yesButton.setEnabled(True)
        if ok:
            self.installed = True
            self.progress.setValue(100)
            self.status.setText(tr('setup_done'))
            self.yesButton.setText(tr('setup_close'))
            self.cancelButton.hide()
        elif error:
            self.status.setText(tr('setup_failed', error=error))

    def _cancel_download(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.cancelled = True
            self._thread.wait(5000)
