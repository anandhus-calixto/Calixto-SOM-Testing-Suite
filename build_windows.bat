@echo off
REM ------------------------------------------------------------------
REM Build the Windows exe of the Calixto SOM Testing Suite.
REM Double-click this file, or run it from a Command Prompt in this
REM folder. See BUILD.md for details.
REM
REM Output: dist\Calixto-SOM-Testing-Suite-v<version>.exe
REM ------------------------------------------------------------------
setlocal
cd /d "%~dp0"

REM Prefer the Python launcher (py -3), fall back to python on PATH
set "PY=python"
where py >nul 2>nul && set "PY=py -3"

%PY% --version >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.12 64-bit from python.org
    echo         and tick "Add python.exe to PATH" during setup.
    goto :fail
)

REM Separate build environment, so the build doesn't touch other Python projects
if not exist ".venv-build\Scripts\python.exe" (
    echo [1/4] Creating build environment .venv-build ...
    %PY% -m venv .venv-build
    if errorlevel 1 goto :fail
)
set "VPY=.venv-build\Scripts\python.exe"

echo [2/4] Installing packages ...
"%VPY%" -m pip install --upgrade pip
if errorlevel 1 goto :fail
"%VPY%" -m pip install -r requirements.txt -r requirements-build.txt
if errorlevel 1 goto :fail

echo [3/4] Building exe (takes a few minutes) ...
"%VPY%" -m PyInstaller --noconfirm --clean Calixto-SOM-Testing-Suite.spec
if errorlevel 1 goto :fail

echo [4/4] Adding the version to the file name ...
for /f "usebackq delims=" %%v in (`"%VPY%" -c "from app.version import APP_VERSION; print(APP_VERSION)"`) do set "VER=%%v"
copy /y "dist\Calixto-SOM-Testing-Suite.exe" "dist\Calixto-SOM-Testing-Suite-v%VER%.exe" >nul
if errorlevel 1 goto :fail

echo.
echo ============================================================
echo  BUILD OK
echo  dist\Calixto-SOM-Testing-Suite-v%VER%.exe
echo ============================================================
echo.
pause
exit /b 0

:fail
echo.
echo ============================================================
echo  BUILD FAILED - see the messages above
echo ============================================================
echo.
pause
exit /b 1
