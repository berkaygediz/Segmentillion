@echo off

call ".\.venv\Scripts\activate.bat"

python -m segmentillion.main %*

if %errorlevel% neq 0 (
    echo Error: %errorlevel%
    pause
)

exit
