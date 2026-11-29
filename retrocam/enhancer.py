"""Улучшение готовой записи: фильтры FFmpeg, ИИ-увеличение Video2X (Real-ESRGAN) и кодирование NVENC.

Сначала ffprobe считает настоящую частоту кадров: драйвер USB Video DVR помечает поток как 60 кадров/с,
даже когда кадров 25 или 50, и без этого кадры дублируются.

Без ИИ — один проход ffmpeg. С ИИ — три:
1. ffmpeg: ровная частота, деинтерлейс, обрезка, шумоподавление → промежуточный файл почти без потерь;
2. Video2X: Real-ESRGAN на видеокарте → увеличенный файл;
3. ffmpeg: 1440×1080, резкость, звук из исходника, NVENC, по желанию «до/после» рядом.
"""

import logging
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Signal

from . import APP_NAME
from .config import LOG_DIR
from .ffmpeg_tools import CREATE_NO_WINDOW, ffprobe_path
from .video2x_tools import DLL_NOT_FOUND

log = logging.getLogger('retrocam.enhancer')

DENOISE = {
    'off': '',
    'light': 'hqdn3d=3:2:4:3',
    'strong': 'hqdn3d=6:4.5:9:6.75',
}

ENCODERS = {
    # NVIDIA: кодирует видеокарта, процессор почти свободен
    'hevc_nvenc': ['-c:v', 'hevc_nvenc', '-preset', 'p6', '-tune', 'hq', '-rc', 'vbr', '-cq', '20', '-b:v', '0',
                   '-profile:v', 'main'],
    'h264_nvenc': ['-c:v', 'h264_nvenc', '-preset', 'p6', '-tune', 'hq', '-rc', 'vbr', '-cq', '20', '-b:v', '0',
                   '-profile:v', 'high'],
    # Процессор: медленнее, но работает на любом ПК
    'libx264': ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18'],
}

# Модели Real-ESRGAN из комплекта Video2X: (модель, во сколько раз увеличивает)
AI_MODELS = {
    'fast': ('realesr-animevideov3', 2),
    'max': ('realesrgan-plus', 4),
}

FINAL_SIZE = '1440:1080'
COMPARE_HALF = 'scale=960:720:flags=lanczos:out_range=tv,setsar=1,format=yuv420p'
STANDARD_RATES = (25, 30, 50, 60)

_TIME_RE = re.compile(r'time=(\d+):(\d\d):(\d\d(?:\.\d+)?)')
_FRAME_RE = re.compile(r'frame=\s*(\d+)')
_PERCENT_RE = re.compile(r'(\d{1,3}(?:\.\d+)?)\s*%')
_PACKETS_RE = re.compile(r'nb_read_packets=(\d+)')
_PROBE_DURATION_RE = re.compile(r'duration=([\d.]+)')
# Строки, которые не сохраняем в журнал: они повторяются на каждом кадре и вытесняют полезное
_NOISE_RE = re.compile(r'deprecated pixel format|frame=\d+/\d+')


def _seconds(match: re.Match) -> float:
    return int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))


def nvenc_available(ffmpeg: str) -> bool:
    """Проверка не по списку кодеков, а пробным кодированием: так видно, есть ли видеокарта NVIDIA и драйвер."""
    try:
        result = subprocess.run(
            [ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=black:s=256x256:d=0.2',
             '-c:v', 'hevc_nvenc', '-f', 'null', '-'],
            capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return False
    ok = result.returncode == 0
    if not ok:
        log.info('NVENC недоступен: %s', result.stderr.decode('utf-8', errors='replace').strip()[-300:])
    return ok


def snap_rate(packets: int, duration: float) -> int | None:
    """Настоящая частота кадров по числу кадров и длительности, округлённая до стандартной."""
    if packets <= 0 or duration <= 0:
        return None
    rate = packets / duration
    best = min(STANDARD_RATES, key=lambda r: abs(r - rate))
    return best if abs(best - rate) / best < 0.15 else max(round(rate), 1)


@dataclass
class EnhanceJob:
    ffmpeg: str
    source: str
    output: str
    deinterlace: bool = False     # bwdif, удвоение частоты — только для чересстрочных записей
    denoise: str = 'light'        # off | light | strong
    crop: bool = True             # убрать шум переключения головок внизу и чёрные края по бокам
    upscale: bool = True          # 1440×1080 (4:3, квадратные пиксели); с ИИ — всегда
    sharpen: bool = False
    encoder: str = 'hevc_nvenc'
    compare: bool = False         # слева исходник, справа результат (каждая половина 960×720)
    ai: str = 'off'               # off | fast | max
    video2x: str | None = None
    gpu: int | None = None        # номер видеокарты для Video2X


def _rate_filter(rate: int | None) -> list[str]:
    # start_time=0: у адаптера первый кадр приходит позже звука — дублируем его, чтобы видео тоже шло с нуля
    return [f'fps={rate}:start_time=0'] if rate else []


def pre_filters(job: EnhanceJob, rate: int | None) -> list[str]:
    filters = _rate_filter(rate)
    if job.deinterlace:
        # Только кадры, помеченные как чересстрочные: готовые кадры не испортятся
        filters.append('bwdif=mode=send_field:parity=auto:deint=interlaced')
    if job.crop:
        filters.append('crop=iw-16:ih-12:8:0')
    if DENOISE.get(job.denoise):
        filters.append(DENOISE[job.denoise])
    return filters


def post_filters(job: EnhanceJob) -> list[str]:
    # out_range=tv: адаптер отдаёт кадры в «полном» диапазоне яркости (yuvj), а видео принято хранить
    # в обычном — иначе часть плееров показывает его блёклым или с провалами в тенях
    filters = []
    if job.upscale or job.ai != 'off':
        filters += [f'scale={FINAL_SIZE}:flags=lanczos:out_range=tv', 'setsar=1']
    else:
        filters.append('scale=out_range=tv')
    if job.sharpen:
        filters.append('unsharp=5:5:0.5:5:5:0')
    filters.append('format=yuv420p')
    return filters


def _left_half(rate: int | None) -> str:
    return ','.join(_rate_filter(rate) + [COMPARE_HALF])


def _finish_args(job: EnhanceJob) -> list[str]:
    args = list(ENCODERS.get(job.encoder, ENCODERS['libx264']))
    if not job.compare and not job.upscale and job.ai == 'off':
        args += ['-aspect', '4:3']
    return args + ['-c:a', 'copy', '-metadata', f'encoder={APP_NAME}', job.output]


def single_pass_args(job: EnhanceJob, rate: int | None) -> list[str]:
    chain = ','.join(pre_filters(job, rate) + post_filters(job))
    args = ['-hide_banner', '-y', '-i', job.source]
    if job.compare:
        graph = (f'[0:v]split=2[orig][proc];[orig]{_left_half(rate)}[left];'
                 f'[proc]{chain},{COMPARE_HALF}[right];[left][right]hstack=inputs=2[out]')
        args += ['-filter_complex', graph, '-map', '[out]', '-map', '0:a?']
    else:
        args += ['-map', '0:v:0', '-map', '0:a?', '-vf', chain]
    return args + _finish_args(job)


def prepare_args(job: EnhanceJob, rate: int | None, prepared: str) -> list[str]:
    chain = ','.join(pre_filters(job, rate) + ['scale=out_range=tv', 'format=yuv420p'])
    # CRF 10 — почти без потерь: модели нужен исходник без новых артефактов сжатия
    return ['-hide_banner', '-y', '-i', job.source, '-map', '0:v:0', '-vf', chain, '-an',
            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '10', prepared]


def ai_args(job: EnhanceJob, prepared: str, upscaled: str) -> list[str]:
    model, scale = AI_MODELS[job.ai]
    args = ['-i', prepared, '-o', upscaled, '-p', 'realesrgan', '-s', str(scale), '--realesrgan-model', model,
            '-c', 'libx264', '-e', 'crf=12', '-e', 'preset=veryfast']
    if job.gpu is not None:
        args += ['-g', str(job.gpu)]
    return args


def assemble_args(job: EnhanceJob, rate: int | None, upscaled: str) -> list[str]:
    chain = ','.join(post_filters(job))
    args = ['-hide_banner', '-y', '-i', job.source, '-i', upscaled]
    if job.compare:
        graph = f'[0:v]{_left_half(rate)}[left];[1:v]{chain},{COMPARE_HALF}[right];[left][right]hstack=inputs=2[out]'
        args += ['-filter_complex', graph, '-map', '[out]']
    else:
        args += ['-map', '1:v:0', '-vf', chain]
    return args + ['-map', '0:a?'] + _finish_args(job)


@dataclass
class Step:
    stage: str      # probe | enhance | prepare | ai | finish — для подписи в интерфейсе
    program: str
    args: list[str]
    weight: float   # доля общего прогресса
    output: str = ''  # файл, который шаг должен создать


class Enhancer(QObject):
    stage = Signal(str)
    progress = Signal(float, float)      # доля 0..1, осталось секунд (-1 — пока неизвестно)
    finished = Signal(bool, str, str)    # получилось ли, путь к файлу, причина ошибки

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._job: EnhanceJob | None = None
        self._steps: list[Step] = []
        self._step: Step | None = None
        self._base = 0.0
        self._log: list[str] = []
        self._output_text: list[str] = []
        self._duration = 0.0
        self._rate: int | None = None
        self._frames = 0
        self._tmp: Path | None = None
        self._started = 0.0
        self._cancelled = False

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.state() != QProcess.ProcessState.NotRunning

    def start(self, job: EnhanceJob) -> None:
        self._job = job
        self._step = None
        self._log.clear()
        self._base = 0.0
        self._duration = 0.0
        self._rate = None
        self._tmp = None
        self._cancelled = False
        self._started = time.monotonic()
        probe = ffprobe_path(job.ffmpeg)
        if probe:
            self._steps = [Step('probe', probe, ['-v', 'error', '-select_streams', 'v:0', '-count_packets',
                                                 '-show_entries', 'stream=nb_read_packets:format=duration',
                                                 '-of', 'default=noprint_wrappers=1', job.source], 0.0)]
        else:
            self._steps = []
            self._plan()
        self._run_next()

    def cancel(self) -> None:
        """Прервать и удалить недоделанные файлы."""
        if self.is_running():
            self._cancelled = True
            self._proc.kill()

    def cancel_and_wait(self) -> None:
        proc = self._proc
        if proc is not None and self.is_running():
            self.cancel()
            proc.waitForFinished(5000)

    # ---------- план ----------

    def _plan(self) -> None:
        job = self._job
        if job.ai == 'off' or not job.video2x:
            self._steps.append(Step('enhance', job.ffmpeg, single_pass_args(job, self._rate), 1.0))
            return
        self._tmp = Path(tempfile.mkdtemp(prefix='retrocam-', dir=Path(job.output).parent))
        prepared, upscaled = str(self._tmp / 'prepared.mkv'), str(self._tmp / 'upscaled.mkv')
        self._steps += [
            Step('prepare', job.ffmpeg, prepare_args(job, self._rate, prepared), 0.05, prepared),
            Step('ai', job.video2x, ai_args(job, prepared, upscaled), 0.9, upscaled),
            Step('finish', job.ffmpeg, assemble_args(job, self._rate, upscaled), 0.05, job.output),
        ]

    def _on_probe_done(self) -> None:
        text = '\n'.join(self._output_text)
        packets, duration = _PACKETS_RE.search(text), _PROBE_DURATION_RE.search(text)
        if packets and duration:
            self._duration = float(duration.group(1))
            self._rate = snap_rate(int(packets.group(1)), self._duration)
        log.info('Запись: %.1f с, настоящая частота %s кадров/с', self._duration, self._rate)
        self._plan()

    # ---------- выполнение ----------

    def _run_next(self) -> None:
        if self._step is not None:
            self._base += self._step.weight
        if not self._steps:
            self._finish(True, '')
            return
        step = self._steps.pop(0)
        self._step = step
        self._frames = 0
        self._output_text = []
        self.stage.emit(step.stage)
        log.info('%s %s', Path(step.program).name, ' '.join(step.args))
        self._log.append(f'===== {Path(step.program).name} {" ".join(step.args)}')

        proc = QProcess(self)
        proc.setProgram(step.program)
        proc.setArguments(step.args)
        proc.setWorkingDirectory(str(Path(step.program).parent))  # Video2X ищет папку models рядом с собой
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.readyReadStandardOutput.connect(self._read)
        proc.finished.connect(self._on_step_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc = proc
        proc.start()

    def _read(self) -> None:
        if self._proc is None or self._step is None:
            return
        text = self._proc.readAllStandardOutput().data().decode('utf-8', errors='replace')
        fraction = None
        for line in re.split(r'[\r\n]+', text):
            if not line.strip():
                continue
            if not _NOISE_RE.search(line):
                self._log.append(line)
            self._output_text.append(line)
            frames = _FRAME_RE.search(line)
            if frames:
                self._frames = int(frames.group(1))
            if self._step.stage == 'ai':
                percents = _PERCENT_RE.findall(line)
                if percents:
                    fraction = float(percents[-1]) / 100
            else:
                current = _TIME_RE.search(line)
                if current and self._duration:
                    fraction = _seconds(current) / self._duration
        del self._log[:-2000]
        del self._output_text[:-50]
        if fraction is not None:
            self._emit_progress(min(max(fraction, 0.0), 1.0))

    def _emit_progress(self, step_fraction: float) -> None:
        total = self._base + self._step.weight * step_fraction
        elapsed = time.monotonic() - self._started
        left = elapsed * (1 - total) / total if total > 0.01 else -1.0
        self.progress.emit(total, left)

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            name = Path(self._step.program).name if self._step else '?'
            self._log.append(f'===== {name} не запустился')
            self._write_log()
            self._finish(False, f'{name} не запустился')

    def _step_succeeded(self, step: Step, exit_code: int) -> bool:
        if exit_code == 0:
            return True
        # Video2X может завершиться с ошибкой уже при выходе — после «Video processed successfully» и записи
        # файла. Если файл готов и Video2X сам сообщил об успехе — продолжаем
        made = step.output and Path(step.output).is_file() and Path(step.output).stat().st_size > 0
        reported = any('processed successfully' in line for line in self._output_text)
        if step.stage == 'ai' and made and reported:
            log.warning('Video2X завершился с кодом %s, но файл готов — продолжаем', exit_code)
            return True
        return False

    def _on_step_finished(self, exit_code: int, status) -> None:
        step = self._step
        crashed = status == QProcess.ExitStatus.CrashExit
        self._log.append(f'===== {Path(step.program).name}: код завершения {exit_code}'
                         f'{" (аварийно)" if crashed else ""}')
        self._write_log()
        if self._proc is not None:
            self._proc.deleteLater()
            self._proc = None
        if self._cancelled:
            self._finish(False, '')
            return
        if not self._step_succeeded(step, exit_code):
            if step.stage == 'ai' and exit_code in DLL_NOT_FOUND:
                self._finish(False, 'vcredist')
            else:
                name = Path(step.program).name
                last = next((line for line in reversed(self._log) if not line.startswith('=====')), '')
                self._finish(False, f'{name}, код {exit_code}: {last}')
            return
        if step.stage == 'probe':
            self._on_probe_done()
        elif step.stage in ('enhance', 'finish') and self._frames == 0:
            # ffmpeg мог «успешно» записать один звук, без единого кадра видео
            self._finish(False, 'В результате нет ни одного кадра видео')
            return
        self._run_next()

    def _finish(self, ok: bool, details: str) -> None:
        job, self._step = self._job, None
        if self._proc is not None:
            self._proc.deleteLater()
            self._proc = None
        if self._tmp is not None:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None
        output = Path(job.output) if job else None
        if not ok and output is not None:
            output.unlink(missing_ok=True)
        log.info('Улучшение: %s %s', 'готово' if ok else 'не удалось', details)
        self._log.append(f'===== {"Готово" if ok else "Не удалось"} {details}')
        self._write_log()
        self.finished.emit(ok, str(output) if output else '', details)

    def _write_log(self) -> None:
        try:
            (LOG_DIR / 'ffmpeg_enhance_last.log').write_text('\n'.join(self._log), encoding='utf-8')
        except OSError:
            pass
