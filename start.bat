@echo off
chcp 65001 >nul
setlocal
title AIS DSHI - start

cd /d "%~dp0"

if not exist "backend\node_modules" goto nodeps
if not exist "frontend\node_modules" goto nodeps

if not exist "backend\.env" (
    echo [ВНИМАНИЕ] Не найден backend\.env
    echo Скопируйте backend\.env.example в backend\.env и укажите DATABASE_URL.
    echo.
)
if not exist "backend\src\generated\prisma" (
    echo [ВНИМАНИЕ] Prisma Client не сгенерирован.
    echo Запустите install.bat или команду "npx prisma generate" в папке backend.
    echo.
)

echo Запускаю бэкенд и фронтенд в отдельных окнах...
start "AIS DSHI - Backend" /D "%~dp0backend" cmd /k npm run dev
start "AIS DSHI - Frontend" /D "%~dp0frontend" cmd /k npm run dev

echo.
echo   Бэкенд:   http://localhost:5000
echo   Фронтенд: http://localhost:5173
echo.
echo Открываю браузер...
timeout /t 4 /nobreak >nul
start "" http://localhost:5173
exit /b 0

:nodeps
echo [ОШИБКА] Зависимости не установлены.
echo Сначала запустите install.bat
echo.
pause
exit /b 1
