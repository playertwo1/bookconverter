@echo off
setlocal
cd /d "%~dp0"

set "PY="
if exist "%~dp0.venv\Scripts\pythonw.exe" set "PY=%~dp0.venv\Scripts\pythonw.exe"
if "%PY%"=="" if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if "%PY%"=="" if exist "%USERPROFILE%\projetos\bookconverter\.venv\Scripts\pythonw.exe" set "PY=%USERPROFILE%\projetos\bookconverter\.venv\Scripts\pythonw.exe"
if "%PY%"=="" if exist "%USERPROFILE%\projetos\bookconverter\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\projetos\bookconverter\.venv\Scripts\python.exe"
if "%PY%"=="" if exist "%USERPROFILE%\Downloads\bilingual_book_maker\.venv\Scripts\pythonw.exe" set "PY=%USERPROFILE%\Downloads\bilingual_book_maker\.venv\Scripts\pythonw.exe"
if "%PY%"=="" if exist "%USERPROFILE%\Downloads\bilingual_book_maker\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\Downloads\bilingual_book_maker\.venv\Scripts\python.exe"
if "%PY%"=="" if exist "C:\Users\fael\Downloads\bilingual_book_maker\.venv\Scripts\pythonw.exe" set "PY=C:\Users\fael\Downloads\bilingual_book_maker\.venv\Scripts\pythonw.exe"
if "%PY%"=="" if exist "C:\Users\fael\Downloads\bilingual_book_maker\.venv\Scripts\python.exe" set "PY=C:\Users\fael\Downloads\bilingual_book_maker\.venv\Scripts\python.exe"

if "%PY%"=="" (
    echo [AVISO] Ambiente virtual .venv nao encontrado em "%~dp0".
    echo         Rode setup.bat para cria-lo. Tentando o python global...
    where pythonw >nul 2>nul && (set "PY=pythonw") || (set "PY=python")
    pause
)

rem Checa se o Python e o tkinter funcionam antes de abrir a janela sem console
set "PYCHK=%PY:pythonw=python%"
"%PYCHK%" -c "import tkinter" >nul 2>nul
if errorlevel 1 (
    echo [ERRO] Nao foi possivel executar "%PYCHK%" com tkinter.
    echo        Reinstale o Python marcando "tcl/tk and IDLE" e rode setup.bat.
    pause
    exit /b 1
)

start "" "%PY%" "%~dp0tradutor_gui.py"
