@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\鑫鴻排單v0.exe" (
  start "" "dist\鑫鴻排單v0.exe"
) else (
  start "" "..\..\.venv\Scripts\pythonw.exe" app.py
)
