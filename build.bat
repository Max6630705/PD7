@echo off
cd /d "%~dp0"
py -m pip install -U pyinstaller "yt-dlp[default]" tkinterdnd2
py make_version.py
py -m PyInstaller --onefile --noconsole --clean -y --icon app.ico --version-file version_info.txt --name PowerfulDownload --exclude-module mutagen --collect-all yt_dlp --collect-all yt_dlp_ejs --add-data "browser_extension;browser_extension" --add-data "firefox_extension;firefox_extension" powerful_download.py
rem Copy with the old name so that versions up to 5.0 can update
if exist dist\PowerfulDownload.exe copy /Y dist\PowerfulDownload.exe dist\PD7.exe
pause
