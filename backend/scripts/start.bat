@echo off
chcp 65001 >nul
title 宝宝成长记
cd /d "%~dp0.."

set PYCMD=.venv\Scripts\python.exe
if not exist "%PYCMD%" set PYCMD=python
if not exist "%PYCMD%" set PYCMD=py -3

set PYTHONIOENCODING=utf-8
"%PYCMD%" -m app.main

echo.
echo 服务已停止。
pause
