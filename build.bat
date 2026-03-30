@echo off
setlocal

echo Installing / upgrading build dependencies...
py -m pip install --upgrade pystray Pillow pywin32
py -m pip install "pefile==2023.2.7"
py -m pip install "pyinstaller==6.15.0"

echo.
echo Building CodexUsageTray.exe ...
py -m PyInstaller ^
    --onefile ^
    --windowed ^
    --name CodexUsageTray ^
    --hidden-import pystray._win32 ^
    --hidden-import PIL._imaging ^
    --hidden-import PIL.ImageFont ^
    --hidden-import PIL.ImageDraw ^
    --collect-all pystray ^
    main.py

echo.
if exist dist\CodexUsageTray.exe (
    echo Build succeeded: dist\CodexUsageTray.exe
) else (
    echo Build FAILED - check output above.
)

endlocal
pause
