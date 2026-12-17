@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY ( python --version >nul 2>nul && set "PY=python" )
if not defined PY ( echo Python bulunamadi. https://www.python.org/downloads/ & pause & exit /b 1 )
echo Sizouse sohbet sunucusu baslatiliyor (port 8765, anahtar: falcon)...
%PY% SohbetSunucu.py 8765 falcon
pause
