@echo off
title Revs Novel Studio v0.6 Master Edition - Baslatici
cls

echo ======================================================================
echo    REVS NOVEL STUDIO v0.6 MASTER EDITION - BASLATICI
echo ======================================================================
echo.

cd /d "%~dp0"

echo [1/2] Python kontrol ediliyor...
set PY_CMD=

py -3 -c "import sys; print(sys.version)" >nul 2>&1
if not errorlevel 1 (
    set PY_CMD=py -3
    goto FOUND
)

python -c "import sys; print(sys.version)" >nul 2>&1
if not errorlevel 1 (
    set PY_CMD=python
    goto FOUND
)

for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-*") do (
    if exist "%%D\python.exe" (
        "%%D\python.exe" -c "import sys; print(sys.version)" >nul 2>&1
        if not errorlevel 1 (
            set PY_CMD="%%D\python.exe"
            goto FOUND
        )
    )
)

for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%D\python.exe" (
        "%%D\python.exe" -c "import sys; print(sys.version)" >nul 2>&1
        if not errorlevel 1 (
            set PY_CMD="%%D\python.exe"
            goto FOUND
        )
    )
)

for /d %%D in ("%ProgramFiles%\Python3*") do (
    if exist "%%D\python.exe" (
        "%%D\python.exe" -c "import sys; print(sys.version)" >nul 2>&1
        if not errorlevel 1 (
            set PY_CMD="%%D\python.exe"
            goto FOUND
        )
    )
)

echo [HATA] Sisteminizde calisabilir bir Python 3 surumu bulunamadi!
pause
exit /b 1

:FOUND
echo [OK] Python bulundu: %PY_CMD%
echo.

echo [2/2] Gerekli modern kutuphaneler ve Cloudflare/Kazima motorlari kontrol ediliyor...
%PY_CMD% -c "import webview, requests, cloudscraper" >nul 2>&1
if errorlevel 1 (
    echo [BILGI] Gerekli kutuphaneler yukleniyor, lutfen bekleyin...
    %PY_CMD% -m pip install --quiet --no-warn-script-location --disable-pip-version-check --trusted-host pypi.org --trusted-host files.pythonhosted.org pywebview certifi requests cloudscraper beautifulsoup4 curl_cffi
) else (
    echo [OK] Tum kutuphaneler hazir.
)

echo.
echo Revs Novel Studio v0.6 baslatiliyor, lutfen bekleyin...
%PY_CMD% main.py
if errorlevel 1 (
    echo.
    echo [HATA] Uygulama beklenmedik bir sekilde sonlandi.
    pause
)
