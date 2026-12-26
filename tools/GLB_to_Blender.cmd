@echo off
setlocal
set "BL=%ProgramFiles%\Blender Foundation\Blender 5.3\blender.exe"
if not exist "%BL%" set "BL=blender.exe"
if "%~1"=="" (
 echo Drag one local GLB from ComfyUI onto this file.
 pause
 exit /b 2
)
if /I not "%~x1"==".glb" exit /b 2
"%BL%" -b --factory-startup --disable-autoexec --python-exit-code 1 -P "%~dp0check_glb.py" -- "%~f1"
if errorlevel 1 (
 echo Import failed.
 pause
 exit /b 1
)
echo Saved to the Blender_Check folder beside the input file.
