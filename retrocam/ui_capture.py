"""Страница «Захват»: адаптер, просмотр картинки с камеры и запись в файл."""

import logging
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtMultimedia import (QAudioInput, QAudioOutput, QCamera, QCameraDevice, QMediaCaptureSession,
                                  QMediaDevices, QVideoSink)
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (BodyLabel, CaptionLabel, CardWidget, ComboBox, FluentIcon as FIF, IconWidget,
                            InfoBar, InfoBarPosition, PrimaryPushButton, PushButton, StrongBodyLabel,
                            SubtitleLabel, SwitchButton, ToolButton)

from .config import save_settings
from .ffmpeg_tools import (ffmpeg_path, is_adapter_audio, is_adapter_id, list_dshow_devices, match_audio,
                           match_video)
from .i18n import tr
from .recorder import CaptureJob, Recorder
from .ui_common import FrameView, open_folder

log = logging.getLogger('retrocam.capture')

NO_AUDIO = '-'
GB_PER_HOUR = 2.5  # с запасом: H.264 CRF 18 + FLAC для SD-видео


def qt_device_id(device: QCameraDevice) -> str:
    return device.id().data().decode('utf-8', errors='ignore')


def pick_format(device: QCameraDevice):
    """Формат кадра поближе к PAL 720×576. USB Video DVR умеет только MJPEG 640×480 — тогда он и будет."""
    best, best_key = None, None
    for fmt in device.videoFormats():
        size = fmt.resolution()
        key = (abs(size.width() - 720) + abs(size.height() - 576), -fmt.maxFrameRate())
        if best_key is None or key < best_key:
            best, best_key = fmt, key
    return best


def capture_fps(fmt, wanted: int) -> int | None:
    """Частота записи из настроек, если формат её допускает. Наибольшую не берём: адаптер разрешает
    до 60 кадров/с, а камера PAL даёт 50 полей — на 60 по кадру бежит тёмная полоса."""
    if fmt is None or fmt.maxFrameRate() <= 0:
        return wanted or None
    low, high = fmt.minFrameRate(), fmt.maxFrameRate()
    if low - 0.01 <= wanted <= high + 0.01:
        return wanted
    return round(high)


class DshowScan(QThread):
    """Список устройств ffmpeg собирается в фоне — это занимает до секунды."""
    found = Signal(object)

    def run(self) -> None:
        path = ffmpeg_path()
        self.found.emit(list_dshow_devices(path) if path else [])


class CapturePage(QWidget):
    captureSaved = Signal(str)

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.setObjectName('capturePage')
        self.settings = settings
        self.dshow_devices = []
        self._cameras: list[QCameraDevice] = []
        self._scan: DshowScan | None = None
        self._scan_again = False
        self._resume_preview = False
        self.camera: QCamera | None = None
        self.audio_input: QAudioInput | None = None
        self._camera_id = ''
        self._camera_format = None

        self.session = QMediaCaptureSession(self)
        self.sink = QVideoSink(self)
        self.session.setVideoOutput(self.sink)
        self.sink.videoFrameChanged.connect(self._on_preview_frame)
        self.monitor_output = QAudioOutput(self)
        self.media_devices = QMediaDevices(self)
        self.media_devices.videoInputsChanged.connect(self._on_devices_changed)
        self.media_devices.audioInputsChanged.connect(self._on_devices_changed)

        self.recorder = Recorder(self)
        self.recorder.frameReady.connect(lambda image: self.view.set_image(image))
        self.recorder.progress.connect(lambda text: self.time_label.setText(text))
        self.recorder.stopped.connect(self._on_record_stopped)

        self._build_ui()
        self._refill_devices()
        self.refresh_space()
        self.rescan()
        QTimer.singleShot(800, self._autostart_preview)

    # ---------- интерфейс ----------

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 24, 36, 24)
        layout.setSpacing(12)
        layout.addWidget(SubtitleLabel(tr('capture_title')))

        status_card = CardWidget()
        status_layout = QHBoxLayout(status_card)
        status_layout.setContentsMargins(16, 12, 16, 12)
        self.status_icon = IconWidget(FIF.INFO)
        self.status_icon.setFixedSize(24, 24)
        status_layout.addWidget(self.status_icon)
        status_texts = QVBoxLayout()
        status_texts.setSpacing(2)
        self.status_label = StrongBodyLabel()
        self.status_hint = CaptionLabel()
        self.status_hint.setWordWrap(True)
        status_texts.addWidget(self.status_label)
        status_texts.addWidget(self.status_hint)
        status_layout.addLayout(status_texts, 1)
        layout.addWidget(status_card)

        devices = QHBoxLayout()
        devices.addWidget(BodyLabel(tr('video_device')))
        self.video_combo = ComboBox()
        self.video_combo.setMinimumWidth(280)
        self.video_combo.currentIndexChanged.connect(self._on_video_selected)
        devices.addWidget(self.video_combo)
        devices.addSpacing(16)
        devices.addWidget(BodyLabel(tr('audio_device')))
        self.audio_combo = ComboBox()
        self.audio_combo.setMinimumWidth(280)
        self.audio_combo.currentIndexChanged.connect(self._on_audio_selected)
        devices.addWidget(self.audio_combo)
        self.refresh_button = ToolButton(FIF.SYNC)
        self.refresh_button.setToolTip(tr('refresh'))
        self.refresh_button.clicked.connect(self._on_devices_changed)
        devices.addWidget(self.refresh_button)
        devices.addStretch(1)
        layout.addLayout(devices)

        self.view = FrameView(tr('no_picture'))
        layout.addWidget(self.view, 1)

        controls = QHBoxLayout()
        self.preview_button = PushButton(FIF.CAMERA, tr('preview_on'))
        self.preview_button.clicked.connect(self.toggle_preview)
        controls.addWidget(self.preview_button)
        self.monitor_switch = SwitchButton()
        self.monitor_switch.setOnText(tr('monitor_audio'))
        self.monitor_switch.setOffText(tr('monitor_audio'))
        self.monitor_switch.setChecked(bool(self.settings['monitor_audio']))
        self.monitor_switch.checkedChanged.connect(self._on_monitor_changed)
        controls.addWidget(self.monitor_switch)
        controls.addStretch(1)
        self.space_label = CaptionLabel()
        controls.addWidget(self.space_label)
        controls.addSpacing(12)
        self.time_label = StrongBodyLabel('00:00:00')
        controls.addWidget(self.time_label)
        self.record_button = PrimaryPushButton(FIF.VIDEO, tr('record_start'))
        self.record_button.setMinimumWidth(190)
        self.record_button.clicked.connect(self.toggle_record)
        controls.addWidget(self.record_button)
        folder_button = PushButton(FIF.FOLDER, tr('open_folder'))
        folder_button.clicked.connect(lambda: open_folder(self.settings['captures_dir']))
        controls.addWidget(folder_button)
        layout.addLayout(controls)

        hint = CaptionLabel(tr('capture_hint'))
        hint.setWordWrap(True)
        layout.addWidget(hint)

    def _info(self, kind: str, title: str, text: str, duration: int = 5000) -> None:
        getattr(InfoBar, kind)(title=title, content=text, orient=Qt.Orientation.Vertical, isClosable=True,
                               position=InfoBarPosition.TOP_RIGHT, duration=duration, parent=self)

    # ---------- устройства ----------

    def _refill_devices(self) -> None:
        current_id = self._selected_camera_id() or self.settings['video_device']
        self._cameras = list(QMediaDevices.videoInputs())
        self.video_combo.blockSignals(True)
        self.video_combo.clear()
        selected, adapter_index = -1, -1
        for index, device in enumerate(self._cameras):
            device_id = qt_device_id(device)
            adapter = is_adapter_id(device_id)
            name = tr('adapter_mark', name=device.description()) if adapter else device.description()
            self.video_combo.addItem(name, userData=device_id)
            if device_id == current_id:
                selected = index
            if adapter and adapter_index < 0:
                adapter_index = index
        if not self._cameras:
            self.video_combo.addItem(tr('no_video'), userData='')
        self.video_combo.setCurrentIndex(max(selected if selected >= 0 else adapter_index, 0))
        self.video_combo.setEnabled(bool(self._cameras) and not self.recorder.is_running())
        self.video_combo.blockSignals(False)

        saved_audio = self._selected_audio_raw() or self.settings['audio_device']
        audio_names = [device.description() for device in QMediaDevices.audioInputs()]
        self.audio_combo.blockSignals(True)
        self.audio_combo.clear()
        self.audio_combo.addItem(tr('no_audio'), userData=NO_AUDIO)
        for name in audio_names:
            label = tr('adapter_mark', name=name) if is_adapter_audio(name) else name
            self.audio_combo.addItem(label, userData=name)
        if saved_audio in audio_names or saved_audio == NO_AUDIO:
            target = saved_audio
        else:
            # Сначала звук адаптера («… USB2.0 MIC»), потом любое USB-устройство.
            # Чужой микрофон по умолчанию не берём — лучше без звука, чем запись с ноутбука или колонки
            target = next((name for name in audio_names if is_adapter_audio(name)),
                          next((name for name in audio_names if 'usb' in name.lower()), NO_AUDIO))
        self.audio_combo.setCurrentIndex(([NO_AUDIO] + audio_names).index(target))
        self.audio_combo.blockSignals(False)
        self._update_status()

    def _selected_camera_id(self) -> str:
        index = self.video_combo.currentIndex()
        return self.video_combo.itemData(index) or '' if index >= 0 else ''

    def _selected_camera(self) -> QCameraDevice | None:
        index = self.video_combo.currentIndex()
        return self._cameras[index] if 0 <= index < len(self._cameras) else None

    def _selected_audio_raw(self) -> str:
        index = self.audio_combo.currentIndex()
        return self.audio_combo.itemData(index) or '' if index >= 0 else ''

    def _selected_audio(self) -> str | None:
        name = self._selected_audio_raw()
        return None if name in ('', NO_AUDIO) else name

    def rescan(self) -> None:
        if self._scan is not None and self._scan.isRunning():
            self._scan_again = True
            return
        self._scan = DshowScan(self)
        self._scan.found.connect(self._on_scan_done)
        self._scan.start()

    def _on_scan_done(self, devices) -> None:
        self.dshow_devices = devices
        self._update_status()
        if self._scan_again:
            self._scan_again = False
            QTimer.singleShot(0, self.rescan)

    def _on_devices_changed(self, *_args) -> None:
        if self.recorder.is_running():
            return  # во время записи список не трогаем
        self._refill_devices()
        self.rescan()
        if self.camera is not None and self._selected_camera_id() != self._camera_id:
            self.start_preview()  # выбранное устройство пропало или сменилось
        elif self.camera is None:
            self._autostart_preview()

    def _update_status(self) -> None:
        adapter = next((d for d in self._cameras if is_adapter_id(qt_device_id(d))), None)
        if adapter is not None or any(d.is_adapter for d in self.dshow_devices):
            self.status_icon.setIcon(FIF.ACCEPT)
            self.status_label.setText(tr('adapter_found'))
            name = adapter.description() if adapter is not None else 'USB2.0 PC CAMERA'
            self.status_hint.setText(f'{name} · USB\\VID_18EC&PID_5555')
        else:
            self.status_icon.setIcon(FIF.INFO)
            self.status_label.setText(tr('adapter_missing'))
            self.status_hint.setText(tr('adapter_missing_hint'))

    def refresh_space(self) -> None:
        folder = Path(self.settings['captures_dir'])
        while not folder.exists() and folder.parent != folder:
            folder = folder.parent
        try:
            free_gb = shutil.disk_usage(folder).free / 1e9
        except OSError:
            self.space_label.setText('')
            return
        self.space_label.setText(tr('free_space', gb=free_gb, hours=free_gb / GB_PER_HOUR))

    def _on_video_selected(self, _index: int) -> None:
        self.settings['video_device'] = self._selected_camera_id()
        save_settings(self.settings)
        if self.camera is not None:
            self.start_preview()

    def _on_audio_selected(self, _index: int) -> None:
        self.settings['audio_device'] = self._selected_audio_raw()
        save_settings(self.settings)
        self._apply_monitor()

    def _on_monitor_changed(self, checked: bool) -> None:
        self.settings['monitor_audio'] = checked
        save_settings(self.settings)
        self._apply_monitor()

    # ---------- просмотр ----------

    def _autostart_preview(self) -> None:
        device = self._selected_camera()
        if device is not None and self.camera is None and not self.recorder.is_running() \
                and is_adapter_id(qt_device_id(device)):
            self.start_preview()

    def toggle_preview(self) -> None:
        if self.camera is not None:
            self.stop_preview()
        else:
            self.start_preview()

    def start_preview(self) -> None:
        if self.recorder.is_running():
            return
        self.stop_preview()
        device = self._selected_camera()
        if device is None:
            return
        self.camera = QCamera(device, self)
        self._camera_id = qt_device_id(device)
        self._camera_format = pick_format(device)
        if self._camera_format is not None:
            self.camera.setCameraFormat(self._camera_format)
        self.camera.errorOccurred.connect(self._on_camera_error)
        self.session.setCamera(self.camera)
        self._apply_monitor()
        self.camera.start()
        self.preview_button.setText(tr('preview_off'))
        log.info('Просмотр: %s', device.description())

    def stop_preview(self) -> None:
        if self.camera is not None:
            self.camera.stop()
            self.session.setCamera(None)
            self.camera.deleteLater()
            self.camera = None
        self._release_audio()
        self.view.clear()
        self.preview_button.setText(tr('preview_on'))

    def _apply_monitor(self) -> None:
        self._release_audio()
        name = self._selected_audio()
        if self.camera is None or not name or not self.monitor_switch.isChecked():
            return
        device = next((d for d in QMediaDevices.audioInputs() if d.description() == name), None)
        if device is None:
            return
        self.audio_input = QAudioInput(device, self)
        self.session.setAudioInput(self.audio_input)
        self.session.setAudioOutput(self.monitor_output)

    def _release_audio(self) -> None:
        self.session.setAudioInput(None)
        self.session.setAudioOutput(None)
        if self.audio_input is not None:
            self.audio_input.deleteLater()
            self.audio_input = None

    def _on_preview_frame(self, frame) -> None:
        if not self.recorder.is_running():
            self.view.set_image(frame.toImage())

    def _on_camera_error(self, _error, text: str) -> None:
        log.warning('Ошибка камеры: %s', text)
        self._info('error', tr('camera_error'), text)

    # ---------- запись ----------

    def toggle_record(self) -> None:
        if self.recorder.is_running():
            self.record_button.setEnabled(False)
            self.record_button.setText(tr('record_stopping'))
            self.recorder.stop()
        else:
            self.start_record()

    def start_record(self) -> None:
        ffmpeg = ffmpeg_path()
        if not ffmpeg:
            self._info('warning', tr('ffmpeg_missing'), tr('ffmpeg_missing_hint'))
            return
        device = self._selected_camera()
        if device is None:
            return
        dshow_video = match_video(self.dshow_devices, qt_device_id(device), device.description())
        audio_name = self._selected_audio()
        dshow_audio = match_audio(self.dshow_devices, audio_name) if audio_name else None

        fmt = self._camera_format or pick_format(device)
        size = (fmt.resolution().width(), fmt.resolution().height()) if fmt is not None else None
        fps = capture_fps(fmt, int(self.settings['capture_fps']))

        folder = Path(self.settings['captures_dir'])
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self._info('error', tr('rec_failed'), str(error))
            return
        output = folder / f'Tape_{datetime.now():%Y-%m-%d_%H-%M-%S}.mkv'
        job = CaptureJob(
            ffmpeg=ffmpeg,
            video=dshow_video.input_name if dshow_video else device.description(),
            audio=(dshow_audio.input_name if dshow_audio else audio_name) if audio_name else None,
            output=str(output), size=size, fps=fps, rate=fps or int(self.settings['capture_fps']),
            deinterlace=bool(self.settings['deinterlace']),
            crf=int(self.settings['crf']), preset=str(self.settings['preset']))

        self._resume_preview = self.camera is not None
        self.stop_preview()  # устройство может открыть только одна программа — отдаём его ffmpeg
        self._set_recording_ui(True)
        self.record_button.setEnabled(False)
        self.record_button.setText(tr('record_starting'))
        QTimer.singleShot(700, lambda: self._launch(job))  # даём Windows отпустить устройство

    def _launch(self, job: CaptureJob) -> None:
        self.recorder.start(job)
        if self.recorder.is_running():  # если ffmpeg не запустился, интерфейс уже вернул _on_record_stopped
            self.record_button.setEnabled(True)
            self.record_button.setText(tr('record_stop'))

    def _set_recording_ui(self, recording: bool) -> None:
        for widget in (self.video_combo, self.audio_combo, self.refresh_button, self.preview_button):
            widget.setEnabled(not recording)
        if not recording:
            self.video_combo.setEnabled(bool(self._cameras))
        self.time_label.setText('00:00:00')
        self.record_button.setEnabled(True)
        self.record_button.setText(tr('record_stop') if recording else tr('record_start'))

    def _on_record_stopped(self, ok: bool, path: str, details: str) -> None:
        self._set_recording_ui(False)
        self.view.clear()
        if ok:
            self._info('success', tr('rec_saved'), path, 8000)
            self.captureSaved.emit(path)
        else:
            last_line = details.strip().splitlines()[-1] if details.strip() else ''
            self._info('error', tr('rec_failed'), f'{last_line}\n{tr("rec_failed_hint")}', 15000)
        self.refresh_space()
        if self._resume_preview:
            QTimer.singleShot(700, self.start_preview)

    # ---------- выход ----------

    def is_recording(self) -> bool:
        return self.recorder.is_running()

    def shutdown(self) -> None:
        self.recorder.stop_and_wait()
        self.stop_preview()
        if self._scan is not None and self._scan.isRunning():
            self._scan.wait(3000)
