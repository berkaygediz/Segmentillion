@echo off

if exist ".\dist\Segmentillion\Segmentillion.exe" (
    ".\dist\Segmentillion\Segmentillion.exe" %*
    exit /b %errorlevel%
)
for %%F in (".\dist\Segmentillion-*-portable.exe") do (
    "%%~fF" %*
    exit /b %errorlevel%
)
if exist ".\Segmentillion.exe" (
    ".\Segmentillion.exe" %*
    exit /b %errorlevel%
)
echo Segmentillion executable not found.
pause
exit /b 1
