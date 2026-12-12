@echo off
REM el niño le ensena su voz al robot (30 "oye robot" + 20 de otras cosas). El robot debe estar encendido y en reposo.
chcp 65001 >nul
cd /d "%~dp0"
python capturar_placa.py --quien nino --nino
pause
