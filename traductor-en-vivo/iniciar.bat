@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Traductor en vivo

rem Windows abre los archivos de un ZIP sin extraer en una carpeta temporal.
echo "%~dp0" | find /i "\AppData\Local\Temp\" >nul && goto dentro_del_zip

rem Ruta corta: con rutas largas la instalacion de Python falla.
set "VENV=%LOCALAPPDATA%\TraductorEnVivo\venv"
fc /b requirements.txt "%VENV%\instalado.txt" >nul 2>&1 && goto abrir

echo Primera vez: instalando. Puede tardar varios minutos...
set "PY="
for %%V in (3.13 3.12 3.11) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1 && set "PY=python"
)
if not defined PY goto sin_python
%PY% -m venv --clear "%VENV%" || goto error
"%VENV%\Scripts\python.exe" -m pip install -r requirements.txt || goto error
copy /y requirements.txt "%VENV%\instalado.txt" >nul || goto error

:abrir
"%VENV%\Scripts\python.exe" app.py || goto error
exit /b 0

:dentro_del_zip
echo.
echo Abriste este archivo desde dentro del ZIP y asi no funciona.
echo.
echo 1. Cierra esta ventana.
echo 2. Haz clic derecho en el ZIP y elige "Extraer todo".
echo 3. Entra en la carpeta extraida y abre iniciar.bat desde ahi.
echo.
pause
exit /b 1

:sin_python
echo.
echo No encontre Python 3.11 o superior.
echo Instalalo desde https://www.python.org/downloads/ y vuelve a abrir este archivo.
pause
exit /b 1

:error
echo.
echo Algo fallo. Haz una captura de esta ventana y enviamela.
pause
exit /b 1
