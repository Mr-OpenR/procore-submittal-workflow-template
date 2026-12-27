@echo off
setlocal
cd /d "%~dp0"
title PMW - Keep this window open
if exist runtime\python.exe (
    runtime\python.exe -B server.py
) else (
    py -3 -B server.py
)
if errorlevel 1 pause
