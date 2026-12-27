@echo off
chcp 65001 >nul
title 宝宝成长记 - 首次安装
echo ================================================
echo   宝宝成长记 · 首次安装（仅需运行一次）
echo ================================================
echo.

cd /d "%~dp0.."

set PYCMD=python
where python >nul 2>nul || set PYCMD=py -3
%PYCMD% --version >nul 2>nul || (
  echo [错误] 没有找到 Python，请先安装 Python 3.10 以上版本：
  echo        https://www.python.org/downloads/ 安装时勾选 Add to PATH
  echo.
  pause
  exit /b 1
)

if not exist .venv (
  echo 正在创建独立运行环境...
  %PYCMD% -m venv .venv || (
    echo [错误] 创建运行环境失败
    pause
    exit /b 1
  )
)

set PIP_CMD=.venv\Scripts\python.exe -m pip
echo 正在安装依赖（走清华镜像，首次约1-3分钟）...
%PIP_CMD% install -q -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple || (
  echo 镜像安装失败，改用官方源重试...
  %PIP_CMD% install -q -r requirements.txt || (
    echo [错误] 依赖安装失败，请检查网络后重试
    pause
    exit /b 1
  )
)

echo.
echo 安装完成！以后双击 start.bat 即可使用。
echo.
pause
