@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Editor Digicam

if not exist "main.py" goto sin_extraer
if exist ".venv-win\listo.txt" goto abrir

echo.
echo  Primera vez: se va a instalar lo necesario.
echo  Tarda unos minutos y necesita internet. No cierres esta ventana.
echo.

set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) and sys.maxsize > 2**32 else 1)" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto instalar
python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) and sys.maxsize > 2**32 else 1)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto instalar
goto sin_python

:instalar
if exist ".venv-win" rmdir /s /q ".venv-win"
%PY% -m venv ".venv-win"
if errorlevel 1 goto fallo
".venv-win\Scripts\python.exe" -m pip install --disable-pip-version-check --only-binary=:all: -r requirements.txt
if errorlevel 1 goto fallo
".venv-win\Scripts\python.exe" -c "import PySide6.QtWidgets, cv2, numpy, PIL, piexif, tifffile"
if errorlevel 1 goto fallo
echo ok> ".venv-win\listo.txt"

:abrir
if not exist ".venv-win\Scripts\pythonw.exe" goto reparar
start "" ".venv-win\Scripts\pythonw.exe" "main.py" %*
exit /b 0

:reparar
del ".venv-win\listo.txt" >nul 2>&1
echo  La instalacion estaba incompleta. Vuelve a abrir este archivo para repararla.
pause
exit /b 1

:sin_extraer
echo.
echo  Faltan archivos. Si abriste esto dentro de un ZIP, primero haz clic derecho
echo  en el ZIP, elige "Extraer todo" y abre abrir.bat desde la carpeta extraida.
echo.
pause
exit /b 1

:sin_python
echo.
echo  No se encontro Python 3.10 o mas nuevo, de 64 bits.
echo  1. Se abrira la pagina de descarga. Instala Python desde ahi.
echo  2. En la primera pantalla marca la casilla "Add python.exe to PATH".
echo  3. Al terminar, vuelve a hacer doble clic en abrir.bat.
echo.
pause
start "" "https://www.python.org/downloads/windows/"
exit /b 1

:fallo
echo.
echo  No se pudo terminar la instalacion. Revisa tu internet y vuelve a intentar.
echo  Si se repite, guarda una foto del texto que aparece arriba.
echo.
pause
exit /b 1
