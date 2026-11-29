@echo off
rem RetroCam Capture - build RetroCamCapture.exe
rem ASCII only and no labels: cmd.exe misreads UTF-8 and LF line endings in .bat files
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" echo === Creating .venv ===
if not exist ".venv\Scripts\python.exe" py -3.14 -m venv .venv
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if not exist ".venv\Scripts\python.exe" (echo ERROR: could not create .venv & pause & exit /b 1)

echo === Installing dependencies ===
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install --upgrade -r requirements.txt || (echo ERROR: pip install failed & pause & exit /b 1)

echo === Building RetroCamCapture.exe ===
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean RetroCamCapture.spec || (echo ERROR: build failed, see messages above & pause & exit /b 1)

echo.
echo Done: dist\RetroCamCapture.exe
pause
