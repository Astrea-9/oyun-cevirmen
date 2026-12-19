@echo off
chcp 65001 >nul
title Oyun Cevirmen
cd /d "%~dp0"

set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Python bulunamadi.
  echo  https://www.python.org/downloads/ adresinden Python 3.10 veya ustunu kur.
  echo  Kurulumda "Add python.exe to PATH" kutusunu isaretlemeyi unutma.
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo.
  echo  Ilk calistirma: gerekli paketler kuruluyor. Bu birkac dakika surebilir...
  echo.
  %PY% -m venv .venv || goto :hata
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :hata
)

".venv\Scripts\python.exe" app.py
pause
exit /b 0

:hata
echo.
echo  Kurulum sirasinda bir hata oldu. Yukaridaki mesaji kontrol et.
if exist ".venv" rmdir /s /q ".venv"
pause
exit /b 1
