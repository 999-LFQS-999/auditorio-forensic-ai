@echo off
title AUDITORIO V3.0 ULTRA - Laboratorio Forense Acustico y Semantico
color 0b
echo ===========================================================================
echo       SISTEMA "AUDITORIO V3.0 ULTRA" - EDICION FORENSE Y MULTINODO
echo   Autor: Luis Fernando Quispe Sullca
echo   DSP + GCC-PHAT Bleed Separator + PyAnnote 3.1 + Faster-Whisper + RAG
echo ===========================================================================
echo.

cd /d "%~dp0"

if exist ".venv\Scripts\activate.bat" (
    echo [0/2] Activando entorno virtual .venv...
    call ".venv\Scripts\activate.bat"
)

echo [1/2] Verificando entorno Python...
python --version
echo.

echo [2/2] Iniciando servidor FastAPI V3 ULTRA en http://localhost:8000 ...
echo       - Dashboard Principal: http://localhost:8000
echo       - Nodo Movil Remoto:   http://[IP_LOCAL]:8000/mobile
echo.

start http://localhost:8000
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

pause
