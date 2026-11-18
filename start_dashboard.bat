@echo off
cd /d "C:\Users\Lubab\OneDrive\Desktop\pioneers-leadgen"
echo Starting dashboard...
start "" python -m dashboard.app
timeout /t 4 /nobreak >nul
start "" http://127.0.0.1:5000
exit