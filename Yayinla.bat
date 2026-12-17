@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Sizouse - GitHub Release yayinla

set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY ( python --version >nul 2>nul && set "PY=python" )
if not defined PY ( echo [HATA] Python bulunamadi. & pause & exit /b 1 )

for /f "delims=" %%v in ('%PY% tools\surum.py') do set "VER=%%v"
echo Yayinlanacak surum: v%VER%
echo.

if not exist "SURUM_NOTLARI_%VER%.txt" ( echo [HATA] SURUM_NOTLARI_%VER%.txt yok. Surum notlarini yazin. & pause & exit /b 1 )
if not exist "dist\Sizouse.exe" goto :derle
if not exist "dist\SizouseKurulum.exe" goto :derle
where gh >nul 2>nul || ( echo [HATA] GitHub CLI bulunamadi: https://cli.github.com/ ^(kurup 'gh auth login' calistirin^) & pause & exit /b 1 )
gh auth status >nul 2>nul || ( echo [HATA] GitHub'a giris yapilmamis. Terminalde: gh auth login & pause & exit /b 1 )

echo Bu surum GitHub Releases uzerinde HERKESE ACIK yayinlanacak:
echo   Sizouse/Sizouse  v%VER%   (Sizouse.exe + SizouseKurulum.exe)
set /p OK="Devam edilsin mi? (E/H): "
if /i not "%OK%"=="E" exit /b 0

gh release create "v%VER%" "dist\Sizouse.exe" "dist\SizouseKurulum.exe" --repo Sizouse/Sizouse --title "Sizouse v%VER%" --notes-file "SURUM_NOTLARI_%VER%.txt" --target main --latest
if errorlevel 1 ( echo [HATA] Yayinlanamadi. & pause & exit /b 1 )
echo.
echo YAYINLANDI: https://github.com/Sizouse/Sizouse/releases/tag/v%VER%
pause
exit /b 0

:derle
echo [HATA] dist\Sizouse.exe ve dist\SizouseKurulum.exe yok. Once Derle.bat calistirin.
pause
exit /b 1
