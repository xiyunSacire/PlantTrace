@echo off
cd /d "%~dp0"
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m unittest discover -s tests -v
exit /b %ERRORLEVEL%
