@echo off
chcp 65001 >nul
setlocal
title AIS DSHI - install

cd /d "%~dp0"

echo ==========================================================
echo   АИС ДШИ - установка зависимостей
echo ==========================================================
echo.

where node >nul 2>nul
if errorlevel 1 (
    echo [ОШИБКА] Node.js не найден.
    echo Установите Node.js 20 или новее: https://nodejs.org
    echo.
    pause
    exit /b 1
)

node -e "const v=+process.versions.node.split('.')[0]; if(v<20){console.error('[ОШИБКА] Нужен Node.js 20+. Сейчас: '+process.version);process.exit(1)}"
if errorlevel 1 (
    echo.
    pause
    exit /b 1
)

echo [1/5] Версия Node.js:
node -v
echo.

echo [2/5] Зависимости бэкенда...
cd /d "%~dp0backend"
call npm install
if errorlevel 1 goto fail
echo.

echo [3/5] Зависимости фронтенда...
cd /d "%~dp0frontend"
call npm install
if errorlevel 1 goto fail
echo.

cd /d "%~dp0"
echo [4/5] Файл backend\.env...
if exist "backend\.env" (
    echo   Уже существует, оставляю как есть.
) else (
    copy "backend\.env.example" "backend\.env" >nul
    echo   Создан из backend\.env.example.
    echo   ВАЖНО: откройте backend\.env и проверьте DATABASE_URL.
)
echo.

echo [5/5] Генерация Prisma Client...
cd /d "%~dp0backend"
call npx prisma generate
if errorlevel 1 (
    echo   [ВНИМАНИЕ] Prisma Client не сгенерирован.
    echo   Проверьте DATABASE_URL в backend\.env, затем выполните:
    echo       cd backend
    echo       npx prisma generate
)
echo.

cd /d "%~dp0"
echo ==========================================================
echo   Готово. Дальше:
echo   1. Проверьте backend\.env (DATABASE_URL)
echo   2. Создайте базу:
echo        cd backend
echo        npx prisma db push
echo   3. Запустите проект: start.bat
echo ==========================================================
echo.
pause
exit /b 0

:fail
cd /d "%~dp0"
echo.
echo [ОШИБКА] Установка прервана. Смотрите сообщения выше.
echo.
pause
exit /b 1
