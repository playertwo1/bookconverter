@echo off
setlocal
cd /d "%~dp0"

set "PY="
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if "%PY%"=="" if exist "%USERPROFILE%\projetos\bookconverter\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\projetos\bookconverter\.venv\Scripts\python.exe"
if "%PY%"=="" if exist "%USERPROFILE%\Downloads\bilingual_book_maker\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\Downloads\bilingual_book_maker\.venv\Scripts\python.exe"

if "%PY%"=="" (
    echo [AVISO] Ambiente virtual nao encontrado. Usando python global...
    set "PY=python"
)

echo Iniciando a interface grafica...
"%PY%" "%~dp0tradutor_gui.py"
set "GUI_EXIT=%ERRORLEVEL%"
if not "%GUI_EXIT%"=="0" echo [ERRO] A interface terminou com codigo %GUI_EXIT%.
echo.
echo Pressione qualquer tecla para fechar esta janela...
pause >nul
exit /b %GUI_EXIT%
