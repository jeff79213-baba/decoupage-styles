@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\*.exe" (
  for %%F in ("dist\*.exe") do start "" "%%F"
) else (
  start "" "..\..\.venv\Scripts\pythonw.exe" app.py
)
