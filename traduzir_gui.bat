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
    echo [AVISO] Ambiente virtual nao encontrado. Usando python global...
    set "PY=pythonw"
)

start "" "%PY%" "%~dp0tradutor_gui.py"
