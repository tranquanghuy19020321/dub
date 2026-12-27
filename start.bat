@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || python -m venv .venv || goto fail
)
if not exist .venv\ready (
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
  echo ok> .venv\ready
)
if not exist .venv\gpu-checked (
  .venv\Scripts\python.exe -m app.gpu_setup
  echo ok> .venv\gpu-checked
)
.venv\Scripts\python.exe -m app.main
:fail
pause
