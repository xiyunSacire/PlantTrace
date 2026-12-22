@echo off
setlocal
cd /d "%~dp0"
for %%W in (cnc_demo cnc_demo_02 cnc_demo_03 robot_demo robot_demo_02 robot_demo_03 compressor_demo compressor_demo_02 compressor_demo_03 conveyor_demo conveyor_demo_02 conveyor_demo_03 aoi_demo aoi_demo_02 aoi_demo_03 ai4i_2020) do (
  "C:\Tools\Anaconda3\envs\hbpu-ai\python.exe" -m planttrace calibrate --workspace %%W
  if errorlevel 1 exit /b 1
)
exit /b 0
