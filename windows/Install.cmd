@echo off
setlocal
wsl.exe --cd "%~dp0." --exec /bin/bash ./install.sh
if errorlevel 1 (
  echo Check Ubuntu, WSL 2 and README.md.
  pause
  exit /b 1
)
pause
