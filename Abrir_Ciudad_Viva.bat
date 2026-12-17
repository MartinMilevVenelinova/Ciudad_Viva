@echo off
setlocal
pushd "%~dp0"
set "PYTHONUTF8=1"
set "MODO_DEMO=1"
set "DEBUG=1"

if not exist ".venv\Scripts\python.exe" (
    echo Preparando el entorno local de Ciudad Viva...
    python -m venv .venv
    if errorlevel 1 goto problema
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import django,dotenv; assert django.VERSION[:2]==(5,2)" >nul 2>&1
if errorlevel 1 (
    "%PY%" -m pip install -r requirements-demo.txt
    if errorlevel 1 goto problema
)
echo Ciudad Viva - Demo local
echo Deja esta ventana abierta mientras utilizas el tablon.
echo Para cerrar el servidor, pulsa Ctrl+C.
"%PY%" manage.py demo
if errorlevel 1 goto problema
popd
exit /b 0

:problema
echo No se pudo abrir la demo. Revisa el mensaje anterior.
echo Necesitas Python 3.11 o 3.12 y acceso a Internet si faltan dependencias.
pause
popd
exit /b 1
