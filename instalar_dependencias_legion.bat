@echo off
title AUDITORIO V3.0 ULTRA - Instalador Lenovo Legion 5 15IRX10 (RTX 5050 CUDA 12.8 Blackwell)
color 0a
echo ===========================================================================
echo    INSTALADOR DE ALTO RENDIMIENTO PARA LENOVO LEGION 5 15IRX10
echo    Intel Core i7-14700HX + NVIDIA RTX 5050 (8GB VRAM, Blackwell sm_120)
echo ===========================================================================
echo.

cd /d "%~dp0"

echo [1/6] Detectando Python y preparando entorno virtual (.venv)...
if not exist ".venv\Scripts\python.exe" (
    py -3.11 --version >nul 2>&1
    if %errorlevel%==0 (
        echo Creando .venv con Python 3.11...
        py -3.11 -m venv .venv
    ) else (
        echo Python 3.11 launcher no detectado, intentando con python predeterminado...
        python -m venv .venv
    )
)

if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] No se pudo crear el entorno virtual .venv. Verifica que Python 3.11 x64 este instalado.
    pause
    exit /b 1
)

call ".venv\Scripts\activate.bat"
python --version

echo.
echo [2/6] Actualizando pip, wheel y setuptools...
python -m pip install --upgrade pip setuptools wheel
if %errorlevel% neq 0 goto :error

echo.
echo [3/6] Instalando PyTorch + TorchAudio CUDA 12.8 (requerido para RTX 5050 Blackwell sm_120)...
python -m pip install --upgrade torch torchaudio --index-url https://download.pytorch.org/whl/cu128
if %errorlevel% neq 0 goto :error

echo.
echo [4/6] Instalando dependencias IA y cientificas (requirements_cuda12.txt)...
python -m pip install -r requirements_cuda12.txt
if %errorlevel% neq 0 goto :error

echo.
echo [5/6] Verificando aceleracion CUDA 12.8 y kernel sm_120 en RTX 5050...
python -c "import torch; avail=torch.cuda.is_available(); print('PyTorch:', torch.__version__, '| CUDA:', avail); print('GPU:', torch.cuda.get_device_name(0) if avail else 'CPU'); print('Compute Capability:', torch.cuda.get_device_capability(0) if avail else 'N/A'); print('VRAM (GB):', round(torch.cuda.get_device_properties(0).total_memory/(1024**3), 2) if avail else 0); print('Kernel sm_120 test:', round((torch.randn(64,64,device='cuda') @ torch.randn(64,64,device='cuda')).sum().item(), 4) if avail else 'SKIP')"
if %errorlevel% neq 0 goto :error

echo.
echo [6/6] Ejecutando pruebas unitarias y auditoria integral de modelos...
python -u tests/test_hungarian_and_dsp.py
if %errorlevel% neq 0 goto :error
python -u scripts/auditoria_salud_sistema.py
if %errorlevel% neq 0 goto :error

echo.
echo ===========================================================================
echo INSTALACION COMPLETADA CON EXITO EN LENOVO LEGION 5 15IRX10
echo Para activar el motor semantico LLM local con Ollama ejecuta:
echo   ollama pull qwen2.5:7b-instruct
echo   ollama pull llama3.2:3b-instruct
echo Despues inicia el sistema haciendo doble clic en: iniciar_sistema.bat
echo ===========================================================================
pause
exit /b 0

:error
echo.
echo [ERROR] Ocurrio un fallo en uno de los pasos de instalacion.
echo Revisa los mensajes anteriores y consulta README_MIGRACION_LEGION_5.md.
pause
exit /b 1
