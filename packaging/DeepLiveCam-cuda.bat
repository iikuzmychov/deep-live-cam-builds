@echo off
rem With an older driver the app silently runs on the CPU
set "DRIVER=580"
for /f "tokens=1 delims=." %%V in ('nvidia-smi --query-gpu^=driver_version --format^=csv^,noheader 2^>nul ^| findstr /r "^[0-9][0-9]*\."') do set "DRIVER=%%V"
if %DRIVER% LSS 580 (
  echo [ERROR] Your NVIDIA driver is too old for CUDA 13: version %DRIVER%, needs 580 or newer.
  echo Download it from: https://www.nvidia.com/en-us/drivers/
  echo.
  pause
  exit /b 1
)
set "CUDA_BIN="
for /d %%D in ("C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.*") do if exist "%%D\bin\x64\cublas64_13.dll" set "CUDA_BIN=%%D\bin\x64"
if not defined CUDA_BIN (
  echo [ERROR] CUDA 13 is not installed. CUDA 12 is not supported.
  echo Download it from: https://developer.nvidia.com/cuda-13-2-0-download-archive
  echo.
  pause
  exit /b 1
)
set "CUDNN_BIN="
for /d %%D in ("C:\Program Files\NVIDIA\CUDNN\v9.*") do for /d %%A in ("%%D\bin\13*") do (
  if exist "%%A\cudnn64_9.dll" set "CUDNN_BIN=%%A"
  if exist "%%A\x64\cudnn64_9.dll" set "CUDNN_BIN=%%A\x64"
)
if not defined CUDNN_BIN (
  echo [ERROR] cuDNN 9 for CUDA 13 is not installed.
  echo Download it from: https://developer.nvidia.com/cudnn-downloads
  echo.
  pause
  exit /b 1
)
set "PATH=%CUDA_BIN%;%CUDNN_BIN%;%~dp0;%PATH%"
"%~dp0DeepLiveCam.exe" --execution-provider cuda %*
pause
