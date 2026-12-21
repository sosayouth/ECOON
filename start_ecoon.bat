@echo off
cd /d "%~dp0"
echo ECO:ON V0.7 - local verification
echo Open http://127.0.0.1:8765 after startup
python server.py
pause
