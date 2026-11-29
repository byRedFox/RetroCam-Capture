@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem Собираем в окружении проекта .venv; если его нет — создаём
if not exist ".venv\Scripts\python.exe" (
    echo === Создаю окружение .venv ===
    py -3.14 -m venv .venv || python -m venv .venv || goto :error
)
set PY=.venv\Scripts\python.exe

echo === RetroCam Capture: установка зависимостей ===
%PY% -m pip install --upgrade pip
%PY% -m pip install --upgrade -r requirements.txt || goto :error

echo === Сборка RetroCamCapture.exe ===
%PY% -m PyInstaller --noconfirm --clean RetroCamCapture.spec || goto :error

echo.
echo Готово: dist\RetroCamCapture.exe
pause
exit /b 0

:error
echo.
echo Сборка не удалась — смотрите сообщения выше.
pause
exit /b 1
