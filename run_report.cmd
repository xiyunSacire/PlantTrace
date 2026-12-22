@echo off
setlocal
cd /d "%~dp0"
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace cnc_demo --out "%~dp0exports\report\cnc.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace cnc_demo_02 --out "%~dp0exports\report\cnc_demo_02.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace cnc_demo_03 --out "%~dp0exports\report\cnc_demo_03.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace robot_demo --out "%~dp0exports\report\robot.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace robot_demo_02 --out "%~dp0exports\report\robot_demo_02.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace robot_demo_03 --out "%~dp0exports\report\robot_demo_03.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace compressor_demo --out "%~dp0exports\report\compressor.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace compressor_demo_02 --out "%~dp0exports\report\compressor_demo_02.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace compressor_demo_03 --out "%~dp0exports\report\compressor_demo_03.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace conveyor_demo --out "%~dp0exports\report\conveyor.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace conveyor_demo_02 --out "%~dp0exports\report\conveyor_demo_02.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace conveyor_demo_03 --out "%~dp0exports\report\conveyor_demo_03.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace aoi_demo --out "%~dp0exports\report\aoi.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace aoi_demo_02 --out "%~dp0exports\report\aoi_demo_02.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace aoi_demo_03 --out "%~dp0exports\report\aoi_demo_03.html"
if errorlevel 1 exit /b 1
"C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace report --workspace ai4i_2020 --out "%~dp0exports\report\ai4i.html"
exit /b %ERRORLEVEL%
