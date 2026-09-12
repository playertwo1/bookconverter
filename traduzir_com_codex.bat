@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if "%PY%"=="" set "PY=python"

echo ========================================================
echo     BILINGUAL BOOK MAKER - TRADUCAO COM CODEX CLI
echo ========================================================
echo.

set "BOOK_FILE=%~1"

if "%BOOK_FILE%"=="" (
    echo Abrindo janela para selecionar o livro/documento...
    for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.OpenFileDialog; $f.Filter = 'Livros e Documentos (*.epub;*.pdf;*.txt;*.md;*.srt)|*.epub;*.pdf;*.txt;*.md;*.srt|Todos (*.*)|*.*'; $f.Title = 'Selecione o livro para traduzir com Codex'; if ($f.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { $f.FileName }"`) do (
        set "BOOK_FILE=%%I"
    )
)

if "%BOOK_FILE%"=="" (
    echo [AVISO] Nenhum arquivo foi selecionado.
    echo Pressione qualquer tecla para sair...
    pause >nul
    exit /b 0
)

echo Arquivo selecionado: "%BOOK_FILE%"
echo Motor selecionado: Codex CLI (ChatGPT Plus)
echo.

echo Deseja fazer apenas um TESTE rapido (primeiros paragrafos)?
set /p TEST_CHOICE="Modo teste? (S/N, Padrao: S): "
if "%TEST_CHOICE%"=="" set "TEST_CHOICE=S"
if /i "%TEST_CHOICE%"=="S" (
    set "TEST_FLAG=--test"
) else (
    set "TEST_FLAG="
)

echo.
echo Deseja edicao bilingue ou apenas traducao?
set /p SINGLE_CHOICE="Apenas traducao (sem o original)? (S/N, Padrao: N): "
if /i "%SINGLE_CHOICE%"=="S" (
    set "SINGLE_FLAG=--single_translate"
) else (
    set "SINGLE_FLAG="
)

echo.
echo ========================================================
echo Iniciando traducao com Codex CLI...
echo ========================================================
echo.

"%PY%" "%~dp0make_book.py" --book_name "%BOOK_FILE%" --api_format codex --language pt-br %TEST_FLAG% %SINGLE_FLAG%

echo.
echo ========================================================
echo Processo finalizado!
echo ========================================================
pause
