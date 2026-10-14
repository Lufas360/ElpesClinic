@echo off
rem Windows launcher (cmd or PowerShell: .\dev). macOS and Linux: ./dev.sh
where node >nul 2>nul || (echo Node.js 20.19+ is required: https://nodejs.org/ & exit /b 1)
node "%~dp0scripts\dev\dev.mjs" %*
