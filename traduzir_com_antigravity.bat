@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================================
echo   BILINGUAL BOOK MAKER - TRADUCAO COM ANTIGRAVITY CLI
echo ========================================================
echo.

set "BOOK_FILE=%~1"

if "%BOOK_FILE%"=="" (
    echo Abrindo janela para selecionar o livro/documento...
    for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.OpenFileDialog; $f.Filter = 'Livros e Documentos (*.epub;*.pdf;*.txt;*.md;*.srt)|*.epub;*.pdf;*.txt;*.md;*.srt|Todos (*.*)|*.*'; $f.Title = 'Selecione o livro para traduzir com Antigravity'; if ($f.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { $f.FileName }"`) do (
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
echo Motor selecionado: Antigravity CLI (Agent com skill bbm-plan)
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
    echo.
    set /p RESUME_CHOICE="Deseja continuar de onde parou (--resume)? (S/N, Padrao: S): "
    if "!RESUME_CHOICE!"=="" set "RESUME_CHOICE=S"
    if /i "!RESUME_CHOICE!"=="S" (
        set "RESUME_FLAG=--resume"
        echo [OK] O Antigravity continuara a partir do progresso salvo!
    ) else (
        echo [SEGURANCA] Criando copia de backup do checkpoint .bak...
        copy /y "%CHECKPOINT_FILE%" "%CHECKPOINT_FILE%.bak" >nul 2>&1
        echo [OK] Iniciando traducao do comeco.
    )
    echo.
)

if "!RESUME_FLAG!"=="" (
    echo Deseja fazer apenas um TESTE rapido, smoke test?
    set /p TEST_CHOICE="Modo teste? S/N, padrao S: "
    if "!TEST_CHOICE!"=="" set "TEST_CHOICE=S"

    if /i "!TEST_CHOICE!"=="S" (
        set "PROMPT_MSG=Por favor, use a skill bbm-plan para testar a traducao do livro '!BOOK_FILE!' para portugues brasileiro, idioma pt-br, usando --test."
    ) else (
        set "PROMPT_MSG=Por favor, use a skill bbm-plan para traduzir o livro completo '!BOOK_FILE!' para portugues brasileiro, idioma pt-br, em modo plano."
    )
) else (
    set "PROMPT_MSG=Por favor, use a skill bbm-plan para continuar a traducao de onde parou do livro '!BOOK_FILE!' para portugues brasileiro, idioma pt-br, usando o checkpoint salvo com --resume."
)

echo.
echo ========================================================
echo Iniciando sessao com Antigravity CLI...
echo ========================================================
echo.

where agy >nul 2>&1
if errorlevel 1 (
    echo [ERRO] Comando agy do Antigravity nao encontrado no PATH.
    pause
    exit /b 1
)

agy --prompt-interactive "%PROMPT_MSG%"
set "AGY_EXIT=%ERRORLEVEL%"
if not "%AGY_EXIT%"=="0" echo [ERRO] Antigravity encerrou com codigo %AGY_EXIT%.

echo.
echo ========================================================
echo Sessao encerrada.
echo ========================================================
pause
exit /b %AGY_EXIT%
