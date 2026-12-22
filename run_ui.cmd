@echo off
cd /d "%~dp0"
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace ui --host 127.0.0.1 --port 8765
exit /b %ERRORLEVEL%
