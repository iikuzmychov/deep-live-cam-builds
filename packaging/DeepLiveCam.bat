@echo off
set PATH=%~dp0;%PATH%
start "" "%~dp0DeepLiveCam.exe" --execution-provider __PROVIDER__ %*
