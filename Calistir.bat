@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Derlemeden once denemek icin: Python ile dogrudan calistirir.
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY ( python --version >nul 2>nul && set "PY=python" )
if not defined PY ( echo Python bulunamadi. https://www.python.org/downloads/ & pause & exit /b 1 )
%PY% -m pip install -q -r requirements.txt
%PY% Sizouse.py
