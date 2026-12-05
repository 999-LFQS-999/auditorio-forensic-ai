@echo off
title AUDITORIO V3.0 ULTRA - Modo Defensa Tecnica en Consola
color 0e
echo ===========================================================================
echo    SISTEMA AUDITORIO V3.0 ULTRA - DEMOSTRADOR CIENTIFICO EN CONSOLA
echo    Autor: Luis Fernando Quispe Sullca
echo ===========================================================================
echo.

cd /d "%~dp0"

if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
)

python -u demo_defensa_v2.py

pause
