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
echo Escolha o modelo para o Antigravity:
echo   [1] gemini-3.8-flash-high (Padrao - Rapido e eficiente)
echo   [2] gemini-4-argon-high (Mais inteligente)
echo   [3] claude-sonnet-5-5-high (Claude Sonnet 5.5)
echo   [4] Digitar outro modelo
set /p MODEL_OPT="Opcao de modelo [1-4] (Padrao: 1): "
if "!MODEL_OPT!"=="2" (
    set "MODEL_NAME=gemini-4-argon-high"
) else if "!MODEL_OPT!"=="3" (
    set "MODEL_NAME=claude-sonnet-5-5-high"
) else if "!MODEL_OPT!"=="4" (
    set /p MODEL_NAME="Digite o identificador do modelo: "
) else (
    set "MODEL_NAME=gemini-3.8-flash-high"
)
if "!MODEL_NAME!"=="" set "MODEL_NAME=gemini-3.8-flash-high"

echo.
echo Escolha o esforco de raciocinio (reasoning effort):
echo   [1] medium (Padrao)
echo   [2] low
echo   [3] high
echo   [4] max
set /p EFFORT_OPT="Opcao de esforco [1-4] (Padrao: 1): "
if "!EFFORT_OPT!"=="2" (
    set "REASONING_EFFORT=low"
) else if "!EFFORT_OPT!"=="3" (
    set "REASONING_EFFORT=high"
) else if "!EFFORT_OPT!"=="4" (
    set "REASONING_EFFORT=max"
) else (
    set "REASONING_EFFORT=medium"
)
if "!REASONING_EFFORT!"=="" set "REASONING_EFFORT=medium"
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

agy --model !MODEL_NAME! --effort !REASONING_EFFORT! --prompt-interactive "%PROMPT_MSG%"
set "AGY_EXIT=%ERRORLEVEL%"
if not "%AGY_EXIT%"=="0" echo [ERRO] Antigravity encerrou com codigo %AGY_EXIT%.

echo.
echo ========================================================
echo Sessao encerrada.
echo ========================================================
pause
exit /b %AGY_EXIT%
