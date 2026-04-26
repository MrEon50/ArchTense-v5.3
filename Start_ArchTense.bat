@echo off
title ArchTense v5.3 - The Anchored Subject
color 0b

echo =======================================================
echo     Uruchamianie Serwera Architektury ArchTense
echo =======================================================
echo.

:: Sprawdzanie czy Python jest zainstalowany
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [BLAD]: Python nie jest zainstalowany lub nie ma go w PATH!
    echo Zainstaluj Pythona ze strony python.org i sprobuj ponownie.
    pause
    exit
)

echo Czyszczenie "procesow-widmo" zajmujacych port 8000...
for /f "tokens=5" %%a in ('netstat -a -n -o ^| findstr :8000') do (
    if not "%%a"=="0" taskkill /PID %%a /F >nul 2>&1
)
echo Port zrestartowany.

echo Ladowanie rownan rozniczkowych CLA i pamieci Engram...
start "ArchTense Server Core" cmd /k "python api_server.py"

echo.
echo Czekam 3 sekundy na inicjalizacje...
timeout /t 3 /nobreak >nul

echo Otwieranie przegladarki z interfejsem webowym...
start http://localhost:8000

exit
