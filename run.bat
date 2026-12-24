@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv || (echo Python topilmadi. python.org saytidan 3.11 yoki yangisini o'rnating. & pause & exit /b 1)
)
.venv\Scripts\python -m pip install -q -r requirements.txt || (echo Kutubxonalar o'rnatilmadi. Internetni tekshiring. & pause & exit /b 1)
.venv\Scripts\python -m bot.app
pause
