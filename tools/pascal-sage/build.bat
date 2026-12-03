@echo off
REM Build pascal_sage DP4A kernel for Pascal sm_61.
REM Uses VS 2026 Community vcvars64 pinned to the v143 (14.44) toolset +
REM the comfyui-cuda python. CUDA 12.4 nvcc rejects the default v145
REM (14.52) toolset; v143 is the VS2022-era compiler shipped inside VS2026.
setlocal
set "VSDEV=D:\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
set "PYEXE=D:\py-envs\comfyui-cuda\Scripts\python.exe"
set "TORCH_CUDA_ARCH_LIST=6.1"
set "DISTUTILS_USE_SDK=1"
set "CUDA_PATH=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4"
set "PATH=%CUDA_PATH%\bin;%PATH%"

call "%VSDEV%" -vcvars_ver=14.44 >nul 2>&1
if errorlevel 1 (
  echo VCVARS_FAILED
  exit /b 1
)

cd /d "%~dp0"
"%PYEXE%" setup.py build_ext --inplace
echo BUILD_EXIT=%errorlevel%
endlocal