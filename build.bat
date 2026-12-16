@echo off
rem ===========================================================
rem  build.bat - Build Lite Wearable HAP (one click)
rem
rem  NOTE: This file must stay ASCII-only. Chinese comments in a
rem        .bat break under GBK console encoding. All the
rem        explanation lives in tools/build_lite.py and README 11.
rem
rem  Why not use the IDE Build menu:
rem    The IDE auto-signs (Automatically generate signature), but
rem    the watch cannot connect to the IDE (no USB/ADB), so auto
rem    signing always fails. This script only builds; sign later
rem    with tools/pack_hap.py once you have the AGC .cer + .p7b.
rem
rem  Why force JDK 8:
rem    Gradle 6.9.4 cannot parse JDK 17+ class files
rem    (Unsupported class file major version 61).
rem ===========================================================

setlocal

set DEVECO=D:\Program Files\Huawei\DevEco Studio
if not exist "%DEVECO%\tools\openjdk\bin\java.exe" (
    echo [X] DevEco Studio not found at: %DEVECO%
    echo     Edit the DEVECO variable in this file.
    exit /b 1
)

set JAVA_HOME=%DEVECO%\tools\openjdk
set PATH=%JAVA_HOME%\bin;%PATH%

cd /d "%~dp0"

set PY=C:\Users\wangq\.workbuddy\binaries\python\versions\3.13.12\python.exe
if not exist "%PY%" set PY=python

echo.
echo [1/3] Static check + preview page
"%PY%" -X utf8 tools\preview.py --check-only
if errorlevel 1 (
    echo.
    echo     Check failed. Fix the issues above first.
    exit /b 1
)
"%PY%" -X utf8 tools\preview.py >nul
echo       preview.html updated

echo.
echo [2/3] Clean previous output
call gradlew.bat clean --offline
if errorlevel 1 goto :fail

echo.
echo [3/3] Build debug HAP
call gradlew.bat :entry:assembleDebug --offline
if errorlevel 1 goto :fail

echo.
echo ===========================================================
echo  BUILD OK. Output:
echo    %CD%\entry\build\outputs\hap\debug\entry-debug-lite-unsigned.hap
echo.
echo  Next step (needs AGC .cer + .p7b):
echo    "%PY%" -X utf8 tools\pack_hap.py --sign --cer signing\fit2media.cer --profile signing\fit2media.p7b
echo.
echo  Then copy that HAP to /sdcard/haps/ on the phone and
echo  install it with the Huawei app debugging assistant.
echo ===========================================================
goto :eof

:fail
echo.
echo [X] Build failed. See the error above.
echo     Common causes are documented in README section 11.
exit /b 1
