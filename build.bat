@echo off
cd /d "%~dp0"
py -m pip install -U pyinstaller "yt-dlp[default]" tkinterdnd2
py -m PyInstaller --onefile --noconsole --clean -y --icon pd7.ico --name PD7 --exclude-module mutagen --collect-all yt_dlp --collect-all yt_dlp_ejs --add-data "pd7_extension;pd7_extension" --add-data "pd7_firefox;pd7_firefox" pd7.py
pause
