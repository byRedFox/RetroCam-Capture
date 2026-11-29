"""Запись через ffmpeg: один процесс пишет MKV (H.264 + FLAC) и параллельно отдаёт кадры для просмотра."""

import logging
import re
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from PySide6.QtGui import QImage

from . import APP_NAME
from .config import LOG_DIR

log = logging.getLogger('retrocam.recorder')

PREVIEW_W, PREVIEW_H = 640, 480  # кадр просмотра во время записи (4:3, квадратные пиксели)
FRAME_BYTES = PREVIEW_W * PREVIEW_H * 3
_TIME_RE = re.compile(r'time=(\d+:\d\d:\d\d)')


@dataclass
class CaptureJob:
    ffmpeg: str
    video: str                         # имя видеоустройства DirectShow
    audio: str | None                  # имя аудиоустройства DirectShow или None — без звука
    output: str                        # путь к .mkv
    size: tuple[int, int] | None = None
    fps: int | None = None             # частота, которую просим у адаптера
    rate: int | None = None            # частота кадров в файле (фильтр fps) — остаётся и при повторе без -framerate
    deinterlace: bool = False
    crf: int = 18
    preset: str = 'veryfast'


def build_arguments(job: CaptureJob) -> list[str]:
    source = f'video={job.video}' + (f':audio={job.audio}' if job.audio else '')
    # -thread_queue_size не ставим: новые сборки FFmpeg не принимают его у входа dshow и не открывают устройство
    args = ['-hide_banner', '-y', '-f', 'dshow', '-rtbufsize', '512M']
    if job.size:
        args += ['-video_size', f'{job.size[0]}x{job.size[1]}']
    if job.fps:
        args += ['-framerate', str(job.fps)]
    if job.audio:
        args += ['-audio_buffer_size', '50']  # мс: меньше задержка и рассинхрон звука
    args += ['-i', source]

    # Кадры делятся на два потока: [rec] — в файл, [prev] — маленькой картинкой в программу.
    # fps=… в [rec]: драйвер USB Video DVR при любой частоте помечает поток как 60 кадров/с, хотя кадров
    # приходит 25. Без выравнивания файл тоже помечен как 60, и плееры и «Улучшение» дублируют кадры
    record_filter = 'yadif=mode=send_frame,' if job.deinterlace else ''
    if job.rate:
        record_filter += f'fps={job.rate},'
    graph = (f'[0:v]split=2[rv][pv];[rv]{record_filter}scale=out_range=tv,format=yuv420p[rec];'
             f'[pv]scale={PREVIEW_W}:{PREVIEW_H},format=rgb24[prev]')
    if job.audio:
        graph += ';[0:a]aresample=async=1[aud]'  # подтягивает звук, если адаптер «плывёт»
    args += ['-filter_complex', graph]

    args += ['-map', '[rec]']
    if job.audio:
        args += ['-map', '[aud]', '-c:a', 'flac']
    args += ['-c:v', 'libx264', '-preset', job.preset, '-crf', str(job.crf), '-aspect', '4:3']
    # Флаги чересстрочности (+ildct+ilme) не ставим: адаптеры вроде USB Video DVR отдают уже готовые
    # кадры MJPEG 640×480, и с этими флагами файл ложно помечался чересстрочным
    args += ['-metadata', f'encoder={APP_NAME}', job.output]

    args += ['-map', '[prev]', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    return args


class Recorder(QObject):
    started = Signal()                 # пошли первые кадры
    progress = Signal(str)             # записанное время, ЧЧ:ММ:СС
    frameReady = Signal(QImage)
    stopped = Signal(bool, str, str)   # получилось ли, путь к файлу, хвост журнала ffmpeg

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._job: CaptureJob | None = None
        self._buffer = bytearray()
        self._log: list[str] = []
        self._has_frames = False
        self._retried = False

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.state() != QProcess.ProcessState.NotRunning

    def start(self, job: CaptureJob) -> None:
        self._retried = False
        self._launch(job)

    def stop(self) -> None:
        """Мягкая остановка: ffmpeg получает «q», дописывает файл и выходит сам."""
        proc = self._proc
        if proc is None or not self.is_running():
            return
        proc.write(b'q')
        QTimer.singleShot(10_000, lambda: self._kill_if_stuck(proc))

    def stop_and_wait(self, timeout_ms: int = 10_000) -> None:
        proc = self._proc
        if proc is None:
            return
        self.stop()
        if not proc.waitForFinished(timeout_ms):
            proc.kill()
            proc.waitForFinished(2000)

    def _kill_if_stuck(self, proc: QProcess) -> None:
        if proc is self._proc and self.is_running():
            log.warning('ffmpeg не остановился за 10 секунд — завершаем принудительно')
            proc.kill()

    def _launch(self, job: CaptureJob) -> None:
        self._job = job
        self._buffer.clear()
        self._log.clear()
        self._has_frames = False
        args = build_arguments(job)
        log.info('ffmpeg %s', ' '.join(args))

        proc = QProcess(self)
        proc.setProgram(job.ffmpeg)
        proc.setArguments(args)
        proc.readyReadStandardOutput.connect(self._read_frames)
        proc.readyReadStandardError.connect(self._read_log)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc = proc
        proc.start()

    def _read_frames(self) -> None:
        if self._proc is None:
            return
        self._buffer += self._proc.readAllStandardOutput().data()
        count = len(self._buffer) // FRAME_BYTES
        if not count:
            return
        if not self._has_frames:
            self._has_frames = True
            self.started.emit()
        # Показываем только самый свежий кадр, если их накопилось несколько
        last = (count - 1) * FRAME_BYTES
        frame = bytes(self._buffer[last:last + FRAME_BYTES])
        del self._buffer[:count * FRAME_BYTES]
        image = QImage(frame, PREVIEW_W, PREVIEW_H, PREVIEW_W * 3, QImage.Format.Format_RGB888).copy()
        self.frameReady.emit(image)

    def _read_log(self) -> None:
        if self._proc is None:
            return
        text = self._proc.readAllStandardError().data().decode('utf-8', errors='replace')
        for line in re.split(r'[\r\n]+', text):
            if not line.strip():
                continue
            self._log.append(line)
            match = _TIME_RE.search(line)
            if match:
                self.progress.emit(match.group(1))
        del self._log[:-400]

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            log.error('ffmpeg не запустился: %s', self._job.ffmpeg if self._job else '?')
            self._finish(False, 'FFmpeg не запустился')

    def _on_finished(self, exit_code: int, _status) -> None:
        full_log = '\n'.join(self._log)
        self._write_log(full_log)
        job = self._job
        # Некоторые адаптеры не принимают явный размер кадра — тогда пробуем ещё раз «как есть»
        if (job and not self._has_frames and not self._retried and (job.size or job.fps)
                and 'Could not set video options' in full_log):
            log.info('Адаптер не принял %s@%s — повтор без размера кадра, частота в файле %s', job.size, job.fps, job.rate)
            self._retried = True
            self._drop_process()
            self._launch(replace(job, size=None, fps=None))
            return
        output = Path(job.output) if job else None
        ok = bool(self._has_frames and output and output.is_file() and output.stat().st_size > 0)
        log.info('ffmpeg завершился с кодом %s, файл %s', exit_code, 'есть' if ok else 'не записан')
        self._finish(ok, '\n'.join(self._log[-12:]))

    def _finish(self, ok: bool, details: str) -> None:
        output = self._job.output if self._job else ''
        self._drop_process()
        self.stopped.emit(ok, output, details)

    def _drop_process(self) -> None:
        if self._proc is not None:
            self._proc.deleteLater()
            self._proc = None

    @staticmethod
    def _write_log(text: str) -> None:
        try:
            (LOG_DIR / 'ffmpeg_last.log').write_text(text, encoding='utf-8')
        except OSError:
            pass
