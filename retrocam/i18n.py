"""Тексты интерфейса на русском и английском. Язык меняется в «Настройках» (после перезапуска)."""

_language = 'ru'

STRINGS = {
    # Навигация
    'nav_capture': ('Захват', 'Capture'),
    'nav_player': ('Плеер', 'Player'),
    'nav_settings': ('Настройки', 'Settings'),

    # Захват
    'capture_title': ('Захват с кассеты', 'Capture from tape'),
    'adapter_found': ('Адаптер USB Video DVR подключён', 'USB Video DVR adapter connected'),
    'adapter_missing': ('Адаптер USB Video DVR не найден', 'USB Video DVR adapter not found'),
    'adapter_missing_hint': (
        'Подключите адаптер к USB, а камеру — к адаптеру (жёлтый штекер — видео, белый и красный — звук). '
        'Список обновится сам. Можно выбрать и другое видеоустройство.',
        'Plug the adapter into USB and the camcorder into the adapter (yellow — video, white and red — audio). '
        'The list updates by itself. You can also pick another video device.'),
    'video_device': ('Видео', 'Video'),
    'audio_device': ('Звук', 'Audio'),
    'no_audio': ('Без звука', 'No audio'),
    'no_video': ('Нет видеоустройств', 'No video devices'),
    'adapter_mark': ('{name}  (адаптер DVR)', '{name}  (DVR adapter)'),
    'refresh': ('Обновить', 'Refresh'),
    'preview_on': ('Включить просмотр', 'Start preview'),
    'preview_off': ('Выключить просмотр', 'Stop preview'),
    'monitor_audio': ('Слушать звук', 'Monitor audio'),
    'record_start': ('Начать запись', 'Start recording'),
    'record_stop': ('Остановить запись', 'Stop recording'),
    'record_starting': ('Запуск записи…', 'Starting…'),
    'record_stopping': ('Сохранение…', 'Saving…'),
    'open_folder': ('Папка с записями', 'Recordings folder'),
    'capture_hint': (
        'Вставьте кассету, переведите камеру в режим воспроизведения и нажмите на ней Play — картинка появится здесь. '
        'Перемотку и паузу делайте кнопками камеры: по композитному кабелю программа камерой не управляет.',
        'Insert a tape, switch the camcorder to playback mode and press Play on it — the picture appears here. '
        'Use the camcorder buttons to rewind and pause: over a composite cable the program cannot control the camera.'),
    'no_picture': ('Нет картинки', 'No picture'),
    'free_space': ('Свободно: {gb:.1f} ГБ (≈ {hours:.0f} ч записи)', 'Free: {gb:.1f} GB (≈ {hours:.0f} h of video)'),
    'rec_saved': ('Запись сохранена', 'Recording saved'),
    'rec_failed': ('Запись не удалась', 'Recording failed'),
    'rec_failed_hint': ('Подробности — в logs\\ffmpeg_last.log', 'Details are in logs\\ffmpeg_last.log'),
    'camera_error': ('Ошибка видеоустройства', 'Video device error'),
    'ffmpeg_missing': ('FFmpeg не установлен', 'FFmpeg is not installed'),
    'ffmpeg_missing_hint': ('Без него запись не работает. Скачайте его в «Настройках».',
                            'Recording needs it. Download it in Settings.'),
    'confirm_exit_title': ('Идёт запись', 'Recording in progress'),
    'confirm_exit_text': ('Остановить запись и выйти? Уже записанное сохранится.',
                          'Stop recording and quit? What is already recorded will be kept.'),

    # Плеер
    'player_title': ('Плеер записей', 'Recordings player'),
    'open_file': ('Открыть файл…', 'Open file…'),
    'no_files': ('Записей пока нет', 'No recordings yet'),
    'player_error': ('Файл не воспроизводится', 'Cannot play the file'),
    'video_files': ('Видео (*.mkv *.mp4 *.avi *.mov)', 'Video (*.mkv *.mp4 *.avi *.mov)'),
    'show_in_explorer': ('Показать в Проводнике', 'Show in Explorer'),

    # Улучшение
    'nav_enhance': ('Улучшение', 'Enhance'),
    'enhance_title': ('Улучшение записи', 'Enhance a recording'),
    'enhance_hint': (
        'Программа делает улучшенную копию рядом с исходным файлом, исходная запись не меняется. '
        'Чтобы подобрать настройки, включите «До и после рядом» и сравните результат в плеере.',
        'The program makes an enhanced copy next to the original, which stays untouched. '
        'To pick the settings, turn on “Before and after side by side” and compare in the player.'),
    'source_file': ('Исходная запись', 'Source recording'),
    'enh_deinterlace': ('Деинтерлейс, 50 кадров/с', 'Deinterlace, 50 fps'),
    'enh_deinterlace_desc': ('Только для чересстрочных записей. Адаптеру USB Video DVR не нужен — он отдаёт готовые кадры',
                             'Only for interlaced recordings. Not needed for USB Video DVR — it delivers finished frames'),
    'enh_compare': ('«До» и «после» рядом', 'Before and after side by side'),
    'enh_compare_desc': ('Слева исходник, справа результат — разницу видно сразу. Файл …_compare.mkv',
                         'Original on the left, result on the right. File …_compare.mkv'),
    'enh_denoise': ('Шумоподавление', 'Noise reduction'),
    'enh_denoise_desc': ('Меньше «снега» и ряби. Сильное может смазать мелкие детали',
                         'Less snow and grain. Strong may blur fine detail'),
    'denoise_off': ('Выключено', 'Off'),
    'denoise_light': ('Слабое', 'Light'),
    'denoise_strong': ('Сильное', 'Strong'),
    'enh_crop': ('Обрезать края', 'Crop edges'),
    'enh_crop_desc': ('Убирает дрожащую полосу внизу кадра и чёрные края по бокам',
                      'Removes the jittery strip at the bottom and black side borders'),
    'enh_upscale': ('Увеличить до 1440×1080', 'Upscale to 1440×1080'),
    'enh_upscale_desc': ('Чётче на большом экране, без выдуманных деталей',
                         'Sharper on a big screen, without invented detail'),
    'enh_sharpen': ('Чуть резче', 'Slightly sharper'),
    'enh_sharpen_desc': ('Лёгкое повышение резкости после увеличения', 'Light sharpening after upscaling'),
    'enh_encoder': ('Кодирование', 'Encoding'),
    'enh_encoder_desc': ('Видеокарта NVIDIA в разы быстрее процессора', 'An NVIDIA GPU is many times faster than the CPU'),
    'enc_hevc_nvenc': ('NVIDIA, H.265 (меньше файл)', 'NVIDIA, H.265 (smaller file)'),
    'enc_h264_nvenc': ('NVIDIA, H.264 (открывается везде)', 'NVIDIA, H.264 (plays everywhere)'),
    'enc_libx264': ('Процессор, H.264', 'CPU, H.264'),
    'nvenc_checking': ('Проверяю видеокарту…', 'Checking the GPU…'),
    'nvenc_missing': ('Видеокарта NVIDIA не найдена — кодирует процессор',
                      'No NVIDIA GPU found — the CPU will encode'),
    'enh_start': ('Улучшить', 'Enhance'),
    'enh_ai': ('ИИ-увеличение (Real-ESRGAN)', 'AI upscaling (Real-ESRGAN)'),
    'enh_ai_desc': ('Нейросеть на видеокарте убирает шум и артефакты сжатия и дорисовывает чёткость. '
                    'Результат — 1440×1080. Долго: несколько минут на минуту записи',
                    'A neural network on the GPU removes noise and compression artifacts and restores sharpness. '
                    'Output is 1440×1080. Slow: several minutes per minute of video'),
    'ai_off': ('Выключено', 'Off'),
    'ai_fast': ('Быстрое, ×2', 'Fast, ×2'),
    'ai_max': ('Максимальное, ×4 (очень долго)', 'Maximum, ×4 (very slow)'),
    'ai_gpu': ('Видеокарта для ИИ: {name}', 'GPU for AI: {name}'),
    'video2x_title': ('Загрузка Video2X', 'Downloading Video2X'),
    'video2x_text': (
        'Для ИИ-увеличения нужен Video2X с моделями Real-ESRGAN (бесплатная программа, GNU AGPL). '
        'Он скачается один раз в папку tools рядом с программой. Нужна видеокарта с Vulkan, например NVIDIA RTX.',
        'AI upscaling needs Video2X with Real-ESRGAN models (free software, GNU AGPL). '
        'It is downloaded once into the tools folder next to the program. Needs a Vulkan GPU such as NVIDIA RTX.'),
    'video2x_done': ('Video2X установлен', 'Video2X installed'),
    'vcredist_hint': (
        'Video2X не запустился: установите Microsoft Visual C++ Redistributable (x64) — {url}',
        'Video2X did not start: install Microsoft Visual C++ Redistributable (x64) — {url}'),
    'stage_probe': ('Анализ записи…', 'Analyzing…'),
    'stage_enhance': ('Обработка', 'Processing'),
    'stage_prepare': ('Подготовка', 'Preparing'),
    'stage_ai': ('ИИ-увеличение', 'AI upscaling'),
    'stage_finish': ('Сборка файла', 'Assembling'),
    'enh_cancel': ('Прервать', 'Cancel'),
    'enh_progress': ('{stage}: {percent:.0f}% · осталось ≈ {left}', '{stage}: {percent:.0f}% · ≈ {left} left'),
    'enh_done': ('Готово', 'Done'),
    'enh_failed': ('Улучшение не удалось', 'Enhancement failed'),
    'enh_failed_hint': ('Подробности — в logs\\ffmpeg_enhance_last.log', 'Details are in logs\\ffmpeg_enhance_last.log'),
    'enh_cancelled': ('Прервано', 'Cancelled'),
    'enh_no_source': ('Выберите запись', 'Choose a recording'),
    'confirm_exit_enhance': ('Идёт улучшение записи. Прервать и выйти? Недоделанный файл будет удалён.',
                             'A recording is being enhanced. Cancel and quit? The unfinished file will be deleted.'),

    # Настройки
    'settings_title': ('Настройки', 'Settings'),
    'language': ('Язык', 'Language'),
    'language_desc': ('Нужен перезапуск программы', 'Takes effect after restart'),
    'restart_needed': ('Перезапустите программу, чтобы сменить язык', 'Restart the program to change the language'),
    'theme': ('Тема', 'Theme'),
    'theme_desc': ('Светлая, тёмная или как в Windows', 'Light, dark or follow Windows'),
    'theme_auto': ('Как в Windows', 'Follow Windows'),
    'theme_light': ('Светлая', 'Light'),
    'theme_dark': ('Тёмная', 'Dark'),
    'captures_dir': ('Папка для записей', 'Recordings folder'),
    'choose': ('Выбрать…', 'Choose…'),
    'deinterlace': ('Убирать «гребёнку» (деинтерлейс)', 'Deinterlace'),
    'deinterlace_desc': ('Удобнее смотреть на ПК. Для архива оригинала лучше выключить',
                         'Nicer on a PC screen. Keep it off for an archival copy'),
    'capture_fps': ('Частота кадров при записи', 'Recording frame rate'),
    'capture_fps_desc': ('Для камер PAL (Европа, Россия) — 25 или 50, для NTSC — 30',
                         'PAL camcorders (Europe) — 25 or 50, NTSC — 30'),
    'fps_25': ('25 кадров/с — PAL (рекомендуется)', '25 fps — PAL (recommended)'),
    'fps_50': ('50 кадров/с — PAL, плавнее движение', '50 fps — PAL, smoother motion'),
    'fps_30': ('30 кадров/с — NTSC', '30 fps — NTSC'),
    'quality': ('Качество записи', 'Recording quality'),
    'quality_desc': ('MKV: видео H.264, звук FLAC без потерь', 'MKV: H.264 video, lossless FLAC audio'),
    'q_high': ('Высокое (≈ 3 ГБ/час)', 'High (≈ 3 GB/hour)'),
    'q_good': ('Хорошее (≈ 2 ГБ/час)', 'Good (≈ 2 GB/hour)'),
    'q_compact': ('Компактное (≈ 1 ГБ/час)', 'Compact (≈ 1 GB/hour)'),
    'ffmpeg': ('FFmpeg (видео и звук)', 'FFmpeg (video and audio)'),
    'ffmpeg_ok': ('Установлен: {path}', 'Installed: {path}'),
    'ffmpeg_none': ('Не установлен', 'Not installed'),
    'ffmpeg_download': ('Скачать', 'Download'),
    'ffmpeg_redownload': ('Скачать заново', 'Download again'),
    'about': ('О программе', 'About'),
    'about_desc': ('Версия {version} · {author} · GNU GPL v3', 'Version {version} · {author} · GNU GPL v3'),

    # Первый запуск
    'setup_title': ('Загрузка FFmpeg', 'Downloading FFmpeg'),
    'setup_text': (
        'Для записи видео и звука нужен FFmpeg (около 100–200 МБ). Он скачается один раз '
        'в папку tools рядом с программой.',
        'Recording video and audio needs FFmpeg (about 100–200 MB). It is downloaded once '
        'into the tools folder next to the program.'),
    'setup_download': ('Скачать', 'Download'),
    'setup_later': ('Позже', 'Later'),
    'setup_close': ('Готово', 'Done'),
    'setup_progress': ('Загружено {done:.0f} из {total:.0f} МБ', 'Downloaded {done:.0f} of {total:.0f} MB'),
    'setup_progress_unknown': ('Загружено {done:.0f} МБ', 'Downloaded {done:.0f} MB'),
    'setup_done': ('FFmpeg установлен', 'FFmpeg installed'),
    'setup_failed': ('Не удалось скачать FFmpeg: {error}', 'Could not download FFmpeg: {error}'),
}


def set_language(language: str) -> None:
    global _language
    _language = language if language in ('ru', 'en') else 'ru'


def language() -> str:
    return _language


def tr(key: str, **values) -> str:
    pair = STRINGS.get(key)
    if pair is None:
        return key
    text = pair[1] if _language == 'en' else pair[0]
    return text.format(**values) if values else text
