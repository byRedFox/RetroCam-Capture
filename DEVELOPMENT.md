# Разработка

## Окружение

- Windows 11, Python 3.14 (x64), VS Code с расширением **Python** (Microsoft).
- Окружение проекта — `.venv` в папке проекта (в git не попадает):

```bat
py -3.14 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

- В VS Code: Ctrl+Shift+P → **Python: Select Interpreter** → `.venv`. Новые терминалы VS Code сами включают окружение (в начале строки — `(.venv)`).
- Запуск из исходников: `python RetroCamCapture.py` (или F5). При первом запуске FFmpeg скачивается в `tools\ffmpeg` внутри папки проекта — она в `.gitignore`.

## Как устроена программа

```
Камера JVC ──композит──▶ USB Video DVR ──USB──▶ Windows (UVC-камера + USB-звук)
                                                    │
                     ┌──────────── просмотр ────────┤──────────── запись ────────────┐
                     ▼                                                                ▼
        Qt Multimedia (QCamera + QAudioInput)                   ffmpeg -f dshow (отдельный процесс)
        кадры → QVideoSink → FrameView, звук → колонки          ├─▶ MKV: H.264 (libx264) + FLAC
                                                                └─▶ stdout: кадры 640×480 RGB → FrameView
```

- **Почему два движка.** Qt удобен для живого просмотра со звуком и без задержки. Для записи нужен FFmpeg: он надёжнее держит синхронизацию звука (`aresample=async=1`), умеет деинтерлейс и пишет MKV, который не портится при сбое.
- **Устройство открывает только кто-то один.** Поэтому перед записью программа останавливает просмотр Qt, ждёт 0,7 с и запускает ffmpeg. Во время записи картинку даёт сам ffmpeg вторым выходом (`split` в `-filter_complex`).
- **Как программа находит адаптер.** У Qt у камеры есть путь устройства (`\\?\usb#vid_18ec&pid_5555&mi_00#…`), у DirectShow — «Alternative name» с тем же куском. По нему видео в Qt и в ffmpeg сопоставляются (`ffmpeg_tools.instance_key`). Список проверенных адаптеров — `ADAPTER_IDS`.
- **Звук.** Адаптер — отдельное аудиоустройство Windows. DirectShow обрезает имена аудиоустройств до 31 символа, поэтому сравнение идёт по началу имени (`match_audio`). Если устройства с «USB» в имени нет, по умолчанию запись идёт без звука, чтобы не записать микрофон ноутбука.
- **Остановка записи.** ffmpeg получает `q` в stdin и дописывает файл сам; если за 10 с не вышел — завершается принудительно.
- **Если адаптер не принимает размер кадра** (`Could not set video options`), запись перезапускается без `-video_size`/`-framerate`.

## Известные ограничения

- Во время записи звук не выводится в колонки (картинка — выводится).
- Программа не управляет камерой: по композитному кабелю нет команд Play/Rewind.
- Видео с кассеты всегда показывается в 4:3.

## Публикация в GitHub через VS Code (первый раз)

1. Открыть папку проекта в VS Code: «Файл» → «Открыть папку».
2. Слева «Система управления версиями» (Ctrl+Shift+G) → **Publish to GitHub** → войти в аккаунт `byRedFox` → выбрать **public repository**, имя `RetroCam-Capture`.
3. VS Code сам создаст репозиторий, сделает первый коммит и отправит файлы.
4. На странице репозитория: **Add file** → **Create new file** → имя `LICENSE` → **Choose a license template** → **GNU General Public License v3.0** → **Commit**. Потом в VS Code — **Sync Changes**.
5. Готовый `.exe` выкладывается через **Releases** (см. [RELEASING.md](RELEASING.md)).

## История разработки

### 2026-11-29 — 0.1.0, начало проекта

- Выбрано название **RetroCam Capture**: программа подходит не только для MiniDV, но и для любых камер с аналоговым выходом.
- Стек: Python 3.14, PySide6 + PySide6-Fluent-Widgets (как в Backlog Roulette), Qt Multimedia для просмотра, FFmpeg для записи, PyInstaller для одного `.exe`.
- Формат записи: MKV, H.264 (CRF 18, preset veryfast) + FLAC. Деинтерлейс по умолчанию выключен, чересстрочность сохраняется (`+ildct+ilme`).
- Данные программы — рядом с `.exe`, если там нельзя писать — в `%LOCALAPPDATA%\RetroCamCapture`.
- FFmpeg скачивается при первом запуске: сначала сборка BtbN (GitHub), если не вышло — gyan.dev.
- Страницы: «Захват», «Плеер», «Настройки»; окно загрузки FFmpeg при первом запуске.
- Документация: README, RELEASING, DEVELOPMENT.
- Не проверено: работа с настоящим адаптером `VID_18EC&PID_5555`, сборка `.exe` на Python 3.14.

### 2026-11-29 — первая проверка на железе

- Запуск и просмотр картинки с адаптера работают.
- Запись падала: `Option thread_queue_size … cannot be applied to input url video=…`. Новые сборки FFmpeg не принимают `-thread_queue_size` у входа dshow — параметр убран.
- Звук в просмотре не слышен: в списке «Звук» было выбрано не устройство адаптера, а «Headset (Mi Portable BT Speaker 16W)» — микрофон Bluetooth-колонки. Звук адаптера Windows называет **«Microphone (2- USB2.0 MIC)»**: теперь он помечен в списке «(адаптер DVR)» и выбирается сам (`ADAPTER_AUDIO_NAMES`).
- Название оставлено **RetroCam Capture**: программа не привязана к одному формату, поддерживаемые кассеты (VHS, VHS-C, S-VHS, Video8, Hi8) перечислены в README.
- Добавлено окружение `.venv`; `build.bat` создаёт его сам, если его нет.
- Проверено: просмотр, звук адаптера и запись в MKV работают.

### 2026-11-29 — выпуск 0.1.0

- Версия отмечена в `RELEASING.md` как вышедшая, в README — ссылка на последний релиз.
- Текст релиза — `release-notes\v0.1.0.md`. Релиз создаётся из терминала VS Code через GitHub CLI (`gh release create`), `.exe` прикрепляется к нему.
- `build.bat` не запускался: `'ython' is not recognized`, `'�орка' is not recognized`. Причина — файл был в UTF-8 с переводами строк LF, а `cmd.exe` такие `.bat` читает со сдвигом. Теперь `build.bat` только латиницей, без меток `goto`, с переводами строк CRLF; `.gitattributes` закрепляет CRLF для `*.bat`.
