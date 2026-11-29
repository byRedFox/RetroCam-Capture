"""Страница «Улучшение»: улучшенная копия готовой записи, по желанию с ИИ-увеличением."""

from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (BodyLabel, CaptionLabel, CheckBox, ComboBox, FluentIcon as FIF, InfoBar,
                            InfoBarPosition, PrimaryPushButton, ProgressBar, PushButton, ScrollArea,
                            SubtitleLabel, SwitchButton)

from .config import save_settings
from .enhancer import ENCODERS, EnhanceJob, Enhancer, nvenc_available
from .ffmpeg_tools import ffmpeg_path
from .i18n import tr
from .ui_common import setting_card
from .ui_player import VIDEO_EXTENSIONS
from .ui_setup import SetupDialog
from .video2x_tools import VCREDIST_URL, download_video2x, list_gpus, pick_gpu, video2x_path

AI_LEVELS = ['off', 'fast', 'max']


def _clock(seconds: float) -> str:
    seconds = int(max(seconds, 0))
    return f'{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}'


class GpuCheck(QThread):
    """NVENC для кодирования и видеокарта для Video2X — проверяются в фоне, это занимает пару секунд."""
    checked = Signal(bool, object)   # есть ли NVENC; (номер, название) видеокарты для ИИ или None

    def run(self) -> None:
        ffmpeg = ffmpeg_path()
        nvenc = bool(ffmpeg) and nvenc_available(ffmpeg)
        video2x = video2x_path()
        self.checked.emit(nvenc, pick_gpu(list_gpus(video2x)) if video2x else None)


class EnhancePage(QWidget):
    enhanced = Signal(str)

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.setObjectName('enhancePage')
        self.settings = settings
        self.has_nvenc = False
        self.ai_gpu: tuple[int, str] | None = None

        self.enhancer = Enhancer(self)
        self.enhancer.stage.connect(self._on_stage)
        self.enhancer.progress.connect(self._on_progress)
        self.enhancer.finished.connect(self._on_finished)
        self._stage = ''

        self._build_ui()
        self.refresh_files()
        self._check = GpuCheck(self)
        self._check.checked.connect(self._on_gpu_checked)
        self.recheck_gpu()

    # ---------- интерфейс ----------

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = ScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet('QScrollArea { background: transparent; border: none; }')
        body = QWidget()
        body.setObjectName('enhanceBody')
        body.setStyleSheet('#enhanceBody { background: transparent; }')
        scroll.setWidget(body)
        outer.addWidget(scroll)

        layout = QVBoxLayout(body)
        layout.setContentsMargins(36, 24, 36, 24)
        layout.setSpacing(8)
        layout.addWidget(SubtitleLabel(tr('enhance_title')))
        hint = CaptionLabel(tr('enhance_hint'))
        hint.setWordWrap(True)
        layout.addWidget(hint)

        source = QHBoxLayout()
        source.addWidget(BodyLabel(tr('source_file')))
        self.source_combo = ComboBox()
        self.source_combo.setMinimumWidth(420)
        source.addWidget(self.source_combo, 1)
        choose_button = PushButton(FIF.FOLDER, tr('open_file'))
        choose_button.clicked.connect(self._choose_file)
        source.addWidget(choose_button)
        layout.addLayout(source)

        self.ai_combo = ComboBox()
        for level in AI_LEVELS:
            self.ai_combo.addItem(tr(f'ai_{level}'), userData=level)
        saved = self.settings['enh_ai']
        self.ai_combo.setCurrentIndex(AI_LEVELS.index(saved) if saved in AI_LEVELS else 0)
        self.ai_combo.currentIndexChanged.connect(self._on_ai)
        # Значок «робот» есть не во всех версиях QFluentWidgets
        self.ai_card = setting_card(getattr(FIF, 'ROBOT', FIF.ZOOM_IN), tr('enh_ai'), tr('enh_ai_desc'), self.ai_combo)
        layout.addWidget(self.ai_card)

        self.deinterlace_switch = self._switch('enh_deinterlace')
        layout.addWidget(setting_card(FIF.MEDIA, tr('enh_deinterlace'), tr('enh_deinterlace_desc'),
                                      self.deinterlace_switch))

        self.denoise_combo = ComboBox()
        levels = ['off', 'light', 'strong']
        for level in levels:
            self.denoise_combo.addItem(tr(f'denoise_{level}'), userData=level)
        saved = self.settings['enh_denoise']
        self.denoise_combo.setCurrentIndex(levels.index(saved) if saved in levels else 1)
        self.denoise_combo.currentIndexChanged.connect(
            lambda index: self._save('enh_denoise', self.denoise_combo.itemData(index)))
        layout.addWidget(setting_card(FIF.BRUSH, tr('enh_denoise'), tr('enh_denoise_desc'), self.denoise_combo))

        self.crop_switch = self._switch('enh_crop')
        layout.addWidget(setting_card(FIF.CUT, tr('enh_crop'), tr('enh_crop_desc'), self.crop_switch))

        self.upscale_switch = self._switch('enh_upscale')
        layout.addWidget(setting_card(FIF.ZOOM_IN, tr('enh_upscale'), tr('enh_upscale_desc'), self.upscale_switch))

        self.sharpen_switch = self._switch('enh_sharpen')
        layout.addWidget(setting_card(FIF.PHOTO, tr('enh_sharpen'), tr('enh_sharpen_desc'), self.sharpen_switch))

        self.encoder_combo = ComboBox()
        self.encoder_combo.currentIndexChanged.connect(self._on_encoder)
        self.encoder_card = setting_card(FIF.SPEED_HIGH, tr('enh_encoder'), tr('nvenc_checking'), self.encoder_combo)
        layout.addWidget(self.encoder_card)
        self._fill_encoders()

        controls = QHBoxLayout()
        self.compare_check = CheckBox(tr('enh_compare'))
        self.compare_check.setToolTip(tr('enh_compare_desc'))
        self.compare_check.setChecked(bool(self.settings['enh_compare']))
        self.compare_check.toggled.connect(lambda checked: self._save('enh_compare', checked))
        controls.addWidget(self.compare_check)
        controls.addStretch(1)
        self.cancel_button = PushButton(FIF.CLOSE, tr('enh_cancel'))
        self.cancel_button.clicked.connect(self.enhancer.cancel)
        self.cancel_button.hide()
        controls.addWidget(self.cancel_button)
        self.start_button = PrimaryPushButton(FIF.PLAY, tr('enh_start'))
        self.start_button.setMinimumWidth(160)
        self.start_button.clicked.connect(self.start)
        controls.addWidget(self.start_button)
        layout.addLayout(controls)

        self.progress = ProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = CaptionLabel('')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch(1)
        self._update_upscale_switch()

    def _switch(self, key: str) -> SwitchButton:
        switch = SwitchButton()
        switch.setChecked(bool(self.settings[key]))
        switch.checkedChanged.connect(lambda checked: self._save(key, checked))
        return switch

    def _save(self, key: str, value) -> None:
        self.settings[key] = value
        save_settings(self.settings)

    def _info(self, kind: str, title: str, text: str, duration: int = 6000) -> None:
        getattr(InfoBar, kind)(title=title, content=text, orient=Qt.Orientation.Vertical, isClosable=True,
                               position=InfoBarPosition.TOP_RIGHT, duration=duration, parent=self)

    def _ai_level(self) -> str:
        return self.ai_combo.itemData(self.ai_combo.currentIndex()) or 'off'

    def _update_upscale_switch(self) -> None:
        # С ИИ результат всегда 1440×1080 — отдельное увеличение не нужно
        self.upscale_switch.setEnabled(self._ai_level() == 'off')

    # ---------- ИИ ----------

    def _on_ai(self, index: int) -> None:
        level = self.ai_combo.itemData(index)
        if level != 'off' and video2x_path() is None:
            dialog = SetupDialog(self.window(), tr('video2x_title'), tr('video2x_text'), tr('video2x_done'),
                                 download_video2x)
            dialog.exec()
            if not dialog.installed:
                self.ai_combo.blockSignals(True)
                self.ai_combo.setCurrentIndex(0)
                self.ai_combo.blockSignals(False)
                level = 'off'
            else:
                self.recheck_gpu()
        self._save('enh_ai', level)
        self._update_upscale_switch()

    # ---------- файлы ----------

    def refresh_files(self, *_args) -> None:
        current = self.source_combo.itemData(self.source_combo.currentIndex()) if self.source_combo.count() else None
        folder = Path(self.settings['captures_dir'])
        paths = []
        if folder.is_dir():
            paths = sorted((p for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXTENSIONS),
                           key=lambda p: p.stat().st_mtime, reverse=True)
        # Сначала исходные записи, улучшенные копии и сравнения — в конце списка
        paths.sort(key=lambda p: any(mark in p.stem for mark in ('_enhanced', '_test', '_compare')))
        self.source_combo.clear()
        for path in paths:
            self.source_combo.addItem(path.name, userData=str(path))
        if current and current not in [str(p) for p in paths] and Path(current).is_file():
            self.source_combo.addItem(Path(current).name, userData=current)
        if current:
            index = self.source_combo.findData(current)
            if index >= 0:
                self.source_combo.setCurrentIndex(index)

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr('open_file'), self.settings['captures_dir'], tr('video_files'))
        if not path:
            return
        path = str(Path(path))
        index = self.source_combo.findData(path)
        if index < 0:
            self.source_combo.addItem(Path(path).name, userData=path)
            index = self.source_combo.count() - 1
        self.source_combo.setCurrentIndex(index)

    # ---------- видеокарта ----------

    def recheck_gpu(self) -> None:
        if not self._check.isRunning():
            self._check.start()

    def _on_gpu_checked(self, nvenc: bool, gpu) -> None:
        self.has_nvenc = nvenc
        self.ai_gpu = gpu
        self._fill_encoders()
        self.encoder_card.description_label.setText(tr('enh_encoder_desc') if nvenc else tr('nvenc_missing'))
        text = tr('enh_ai_desc')
        if gpu is not None:
            text += '\n' + tr('ai_gpu', name=gpu[1])
        self.ai_card.description_label.setText(text)

    def _fill_encoders(self) -> None:
        names = [name for name in ENCODERS if self.has_nvenc or not name.endswith('_nvenc')]
        saved = self.settings['enh_encoder']
        target = saved if saved in names else names[0]
        self.encoder_combo.blockSignals(True)
        self.encoder_combo.clear()
        for name in names:
            self.encoder_combo.addItem(tr(f'enc_{name}'), userData=name)
        self.encoder_combo.setCurrentIndex(names.index(target))
        self.encoder_combo.blockSignals(False)

    def _on_encoder(self, index: int) -> None:
        if index >= 0:
            self._save('enh_encoder', self.encoder_combo.itemData(index))

    # ---------- обработка ----------

    def _output_path(self, source: Path, compare: bool) -> Path:
        if compare:
            # Сравнение — черновик для подбора настроек, его можно перезаписывать
            return source.with_name(f'{source.stem}_compare.mkv')
        output = source.with_name(f'{source.stem}_enhanced.mkv')
        number = 2
        while output.exists():
            output = source.with_name(f'{source.stem}_enhanced-{number}.mkv')
            number += 1
        return output

    def start(self) -> None:
        ffmpeg = ffmpeg_path()
        if not ffmpeg:
            self._info('warning', tr('ffmpeg_missing'), tr('ffmpeg_missing_hint'))
            return
        source = self.source_combo.itemData(self.source_combo.currentIndex()) if self.source_combo.count() else None
        if not source or not Path(source).is_file():
            self._info('warning', tr('enh_no_source'), '')
            return
        ai = self._ai_level()
        compare = self.compare_check.isChecked()
        source_path = Path(source)
        job = EnhanceJob(
            ffmpeg=ffmpeg, source=str(source_path), output=str(self._output_path(source_path, compare)),
            deinterlace=self.deinterlace_switch.isChecked(),
            denoise=self.denoise_combo.itemData(self.denoise_combo.currentIndex()),
            crop=self.crop_switch.isChecked(), upscale=self.upscale_switch.isChecked(),
            sharpen=self.sharpen_switch.isChecked(),
            encoder=self.encoder_combo.itemData(self.encoder_combo.currentIndex()),
            compare=compare, ai=ai,
            video2x=video2x_path() if ai != 'off' else None,
            gpu=self.ai_gpu[0] if self.ai_gpu else None)
        self._set_running(True)
        self.enhancer.start(job)

    def _set_running(self, running: bool) -> None:
        for widget in (self.start_button, self.source_combo, self.ai_combo):
            widget.setEnabled(not running)
        self.cancel_button.setVisible(running)
        self.progress.setVisible(running)
        self.progress.setValue(0)
        if running:
            self.status.setText('')

    def _on_stage(self, stage: str) -> None:
        self._stage = tr(f'stage_{stage}')
        self.status.setText(self._stage)

    def _on_progress(self, fraction: float, left: float) -> None:
        self.progress.setValue(int(fraction * 1000))
        self.status.setText(tr('enh_progress', stage=self._stage, percent=fraction * 100,
                               left=_clock(left) if left >= 0 else '…'))

    def _on_finished(self, ok: bool, path: str, details: str) -> None:
        self._set_running(False)
        if ok:
            self.status.setText(f'{tr("enh_done")}: {path}')
            self._info('success', tr('enh_done'), path)
            self.refresh_files()
            self.enhanced.emit(path)
        elif details == 'vcredist':
            text = tr('vcredist_hint', url=VCREDIST_URL)
            self.status.setText(text)
            self._info('error', tr('enh_failed'), text, 20000)
        elif details:
            self.status.setText(f'{tr("enh_failed")}: {details}')
            self._info('error', tr('enh_failed'), f'{details}\n{tr("enh_failed_hint")}', 15000)
        else:
            self.status.setText(tr('enh_cancelled'))

    def is_running(self) -> bool:
        return self.enhancer.is_running()

    def shutdown(self) -> None:
        self.enhancer.cancel_and_wait()
        if self._check.isRunning():
            self._check.wait(5000)
