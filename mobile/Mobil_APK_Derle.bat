@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
title Revs Novel Mobile - Otomatik APK Derleyici

set "NO_PAUSE=0"
for %%A in (%*) do (
    if /I "%%~A"=="--no-pause" set "NO_PAUSE=1"
    if /I "%%~A"=="/nopause" set "NO_PAUSE=1"
)

echo ============================================================================
echo   REVS NOVEL STUDIO MOBILE - OTOMATIK APK GUNCELLEME VE DERLEME ARACI
echo ============================================================================
echo.

cd /d "%~dp0"

echo [1/4] Eski artiklar temizleniyor ve tum guncel varliklar kopyalaniyor...
if not exist "www" mkdir "www"
if not exist "www\lib" mkdir "www\lib"

for %%F in ("starter_data.json" "lotm_cover.jpg" "app_icon.png" "sw (1).js") do (
    if exist "www\%%~F" del /F /Q "www\%%~F" >nul 2>&1
    if exist "android\app\src\main\assets\public\%%~F" del /F /Q "android\app\src\main\assets\public\%%~F" >nul 2>&1
)

for %%F in (index.html style.css app.js sw.js manifest.json icon.png icon-192.png icon-512.png icon.svg favicon.ico) do (
    if exist "%%F" copy /Y "%%F" "www\%%F" >nul
)
if exist "lib" (
    xcopy /E /I /Y "lib\*" "www\lib\" >nul
)

if exist "android\app\src\main\assets\public" (
    if not exist "android\app\src\main\assets\public\lib" mkdir "android\app\src\main\assets\public\lib"
    for %%F in (index.html style.css app.js sw.js manifest.json icon.png icon-192.png icon-512.png icon.svg favicon.ico) do (
        if exist "%%F" copy /Y "%%F" "android\app\src\main\assets\public\%%F" >nul
    )
    if exist "lib" (
        xcopy /E /I /Y "lib\*" "android\app\src\main\assets\public\lib\" >nul
    )
    copy /Y "capacitor.config.json" "android\app\src\main\assets\capacitor.config.json" >nul
)

echo [2/4] Android Gradle ile APK derleniyor...
cd android
call gradlew.bat assembleDebug
if errorlevel 1 (
    echo [!] Gradle derlemesi sirasinda hata olustu!
    cd ..
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)
cd ..

echo [3/4] Yeni APK dosyalari ana dizine kopyalaniyor...
if exist "android\app\build\outputs\apk\debug\app-debug.apk" (
    copy /Y "android\app\build\outputs\apk\debug\app-debug.apk" "RevsNovel.apk" >nul
    copy /Y "android\app\build\outputs\apk\debug\app-debug.apk" "..\RevsNovel-Mobile.apk" >nul
    echo [4/4] BASARILI! RevsNovel-Mobile.apk basariyla guncellendi.
) else (
    echo [!] app-debug.apk bulunamadi!
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)
echo.
if "%NO_PAUSE%"=="0" pause
endlocal
exit /b 0
