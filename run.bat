@echo off
setlocal

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
".venv\Scripts\python.exe" mebelorg_app\manage.py migrate
".venv\Scripts\python.exe" mebelorg_app\manage.py load_import_data
".venv\Scripts\python.exe" mebelorg_app\manage.py runserver 127.0.0.1:8000
