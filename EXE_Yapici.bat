@echo off
title Revs Novel Studio v0.7 Master Edition - EXE Derleyici
cls

echo ======================================================================
echo    REVS NOVEL STUDIO v0.7 MASTER EDITION - HIZLI EXE DERLEYICI
echo ======================================================================
echo.

cd /d "%~dp0"

echo [1/4] Python kontrol ediliyor...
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

echo [HATA] Sisteminizde calisabilir bir Python 3 surumu bulunamadi!
pause
exit /b 1

:FOUND
echo [OK] Python bulundu: %PY_CMD%
echo.
echo [2/4] Gerekli derleme ve kazima paketleri kontrol ediliyor...
%PY_CMD% -m pip install --upgrade --quiet --no-warn-script-location --disable-pip-version-check pyinstaller pywebview certifi requests cloudscraper beautifulsoup4 curl_cffi

echo.
echo [3/4] Gecici derleme dosyalari temizleniyor...
if exist "build" rmdir /s /q "build" >nul 2>&1
if exist "release" rmdir /s /q "release" >nul 2>&1

echo.
echo [4/4] Revs_Novel_Studio.exe optimize edilerek derleniyor...
%PY_CMD% -W ignore -m PyInstaller Revs_Novel_Studio.spec --clean --noconfirm --distpath "release"

if exist "release\Revs_Novel_Studio.exe" (
    copy /Y "release\Revs_Novel_Studio.exe" "%USERPROFILE%\Desktop\Revs_Novel_Studio.exe" >nul 2>&1
    if exist "%USERPROFILE%\Desktop\bağlı drive" (
        copy /Y "release\Revs_Novel_Studio.exe" "%USERPROFILE%\Desktop\bağlı drive\Revs_Novel_Studio.exe" >nul 2>&1
    )
    if exist "%USERPROFILE%\Desktop\Drive" (
        copy /Y "release\Revs_Novel_Studio.exe" "%USERPROFILE%\Desktop\Drive\Revs_Novel_Studio.exe" >nul 2>&1
    )
    echo.
    echo ======================================================================
    echo  [BASARILI] Revs_Novel_Studio.exe Masaustunuze ve Bagli Drive'a kopyalandi!
    echo ======================================================================
) else (
    echo.
    echo [HATA] Derleme tamamlanamadi!
)
pause
