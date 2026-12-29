@echo off
setlocal
wsl.exe --cd ~ --exec /bin/bash -ilc "exec ~/.local/bin/hub"
if errorlevel 1 (
  echo Check Ubuntu, WSL 2 and README.md.
  pause
  exit /b 1
)
