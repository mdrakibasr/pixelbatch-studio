@echo off
title PixelBatch Studio
start "" /B python "%~dp0app.py"
timeout /t 2 /nobreak >nul
start msedge --app=http://127.0.0.1:8207 --window-size=1400,880
