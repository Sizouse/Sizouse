@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Sizouse - Derleme

echo ============================================
echo   SIZOUSE  -  TEK DOSYA KURULUM OLUSTUR
echo ============================================
echo.

if not exist "requirements.txt" goto :zip
if not exist "Sizouse.py" goto :zip
if not exist "sizouse\assets\sizouse.ico" goto :zip

set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY ( python --version >nul 2>nul && set "PY=python" )
if not defined PY (
  echo [HATA] Python bulunamadi.
  echo Python 3.10 veya uzeri kurun: https://www.python.org/downloads/
  echo Kurulumda "Add python.exe to PATH" kutusunu isaretlemeyi unutmayin.
  start https://www.python.org/downloads/
  pause
  exit /b 1
)
echo Python bulundu: %PY%
echo.

echo [1/5] Sanal ortam hazirlaniyor...
%PY% -m venv .venv_build
if errorlevel 1 goto :hata
call .venv_build\Scripts\activate.bat

echo [2/5] Gerekli paketler kuruluyor (internet gerekir)...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :hata

echo [3/5] Program derleniyor (gecici)...
if exist build_tmp rmdir /s /q build_tmp
pyinstaller --noconfirm --clean --onefile --windowed --name Sizouse ^
  --distpath build_tmp\app --workpath build_tmp\w1 ^
  --icon "%CD%\sizouse\assets\sizouse.ico" ^
  --add-data "%CD%\sizouse\assets;sizouse\assets" ^
  --add-data "%CD%\sizouse\catalog.json;sizouse" ^
  Sizouse.py
if errorlevel 1 goto :hata

echo [4/5] Kurulum dosyasi hazirlaniyor...
if not exist dist mkdir dist
if exist build_payload rmdir /s /q build_payload
mkdir build_payload
copy /y build_tmp\app\Sizouse.exe build_payload\ >nul
copy /y build_tmp\app\Sizouse.exe dist\Sizouse.exe >nul
copy /y sizouse\assets\sizouse.ico build_payload\ >nul
copy /y sizouse\assets\logo_s.png build_payload\ >nul
pyinstaller --noconfirm --clean --onefile --windowed --uac-admin --name SizouseKurulum ^
  --distpath dist --workpath build_tmp\w2 ^
  --icon "%CD%\sizouse\assets\sizouse.ico" ^
  --add-data "%CD%\build_payload;." ^
  installer\installer.py
if errorlevel 1 goto :hata

echo [5/5] Temizlik...
rmdir /s /q build_payload 2>nul
rmdir /s /q build_tmp 2>nul
rmdir /s /q build 2>nul
del /q *.spec 2>nul

echo.
echo ============================================
echo   TAMAMLANDI
echo   KURULUM: dist\SizouseKurulum.exe
echo   GUNCELLEME: dist\Sizouse.exe
echo   (Program, ikon ve logolar bu dosyanin icinde.
echo    Arkadaslarina sadece bunu gonder.)
echo ============================================
explorer dist
pause
exit /b 0

:zip
echo [HATA] Proje dosyalari bulunamadi.
echo Bu dosyayi ZIP'in icinden calistirmis olabilirsiniz.
echo.
echo Cozum: ZIP'e sag tiklayin - "Tumunu ayikla" (Extract All) deyin,
echo        sonra acilan KLASORUN icindeki Derle.bat dosyasini calistirin.
echo.
echo Su an bulundugu klasor: %CD%
pause
exit /b 1

:hata
echo.
echo [HATA] Derleme basarisiz oldu. Yukaridaki mesajlari kontrol edin.
pause
exit /b 1
