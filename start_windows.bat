@echo off
cd /d "%~dp0"
echo Drivee Insight Studio v3
python -m pip install -r requirements.txt
python app.py
pause
