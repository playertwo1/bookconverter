@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
if "%PY%"=="" if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if "%PY%"=="" if exist "%USERPROFILE%\projetos\bookconverter\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\projetos\bookconverter\.venv\Scripts\python.exe"
if "%PY%"=="" if exist "%USERPROFILE%\Downloads\bilingual_book_maker\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\Downloads\bilingual_book_maker\.venv\Scripts\python.exe"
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

for %%F in ("%BOOK_FILE%") do (
    set "BOOK_DIR=%%~dpF"
    set "BOOK_NAME=%%~nF"
)
set "CHECKPOINT_FILE=%BOOK_DIR%.%BOOK_NAME%.temp.bin"
set "RESUME_FLAG="

if exist "%CHECKPOINT_FILE%" (
    echo ========================================================
    echo   [!] PROGRESSO ANTERIOR ENCONTRADO!
    echo   Arquivo de checkpoint: ".%BOOK_NAME%.temp.bin"
    echo ========================================================
    echo Foi detectada uma traducao anterior deste livro salva no disco.
    echo Continuando de onde parou, nenhuma parte traduzida sera perdida.
    echo.
    set /p RESUME_CHOICE="Deseja continuar de onde parou (--resume)? (S/N, Padrao: S): "
    if "!RESUME_CHOICE!"=="" set "RESUME_CHOICE=S"
    if /i "!RESUME_CHOICE!"=="S" (
        set "RESUME_FLAG=--resume"
        echo [OK] O processo continuara de onde foi interrompido!
    ) else (
        echo [SEGURANCA] Criando copia de backup do checkpoint .bak...
        copy /y "%CHECKPOINT_FILE%" "%CHECKPOINT_FILE%.bak" >nul 2>&1
        echo [OK] Iniciando traducao do comeco.
    )
    echo.
)

if "!RESUME_FLAG!"=="" (
    echo Deseja fazer apenas um TESTE rapido, primeiros paragrafos?
    set /p TEST_CHOICE="Modo teste? S/N, padrao S: "
    if "!TEST_CHOICE!"=="" set "TEST_CHOICE=S"
    if /i "!TEST_CHOICE!"=="S" (
        set "TEST_FLAG=--test"
    ) else (
        set "TEST_FLAG="
    )
    echo.
) else (
    set "TEST_FLAG="
)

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

"%PY%" "%~dp0make_book.py" --book_name "%BOOK_FILE%" --api_format codex --language pt-br %RESUME_FLAG% %TEST_FLAG% %SINGLE_FLAG%
set "TRANSLATE_EXIT=!ERRORLEVEL!"
if not "!TRANSLATE_EXIT!"=="0" echo [ERRO] Traducao/Codex terminou com codigo !TRANSLATE_EXIT!.

echo.
echo ========================================================
echo Processo finalizado!
echo ========================================================
pause
exit /b !TRANSLATE_EXIT!
