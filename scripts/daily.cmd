@echo off
rem Ejecución diaria de nbavalue (la lanza el Programador de tareas; ver scripts\install_task.ps1)
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
python -m nbavalue daily >> data\daily.log 2>&1
