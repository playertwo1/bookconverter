@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
if "%PY%"=="" if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if "%PY%"=="" if exist "%USERPROFILE%\projetos\bookconverter\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\projetos\bookconverter\.venv\Scripts\python.exe"
if "%PY%"=="" set "PY=python"

echo ========================================================
echo        BILINGUAL BOOK MAKER - TRADUTOR COM IA
echo ========================================================
echo.

set "BOOK_FILE=%~1"

if "%BOOK_FILE%"=="" (
    echo Abrindo janela para selecionar o livro/documento...
    for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.OpenFileDialog; $f.Filter = 'Livros e Documentos (*.epub;*.pdf;*.txt;*.md;*.srt)|*.epub;*.pdf;*.txt;*.md;*.srt|Todos (*.*)|*.*'; $f.Title = 'Selecione o livro para traduzir'; if ($f.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { $f.FileName }"`) do (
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
echo.
echo Escolha a ferramenta de conversao:
echo   [1] Codex CLI (Usa sua assinatura do ChatGPT/Codex no PC)
echo   [2] Antigravity CLI (Inicia sessao automatica no Antigravity com a skill bbm-plan)
echo   [3] Google Gemini API (requer chave)
echo   [4] Google Tradutor (100%% Gratis / Sem chave)
echo   [5] OpenAI API (requer chave sk-...)
echo.
set /p ENGINE_CHOICE="Opcao [1-5] (Padrao: 1): "
if "%ENGINE_CHOICE%"=="" set "ENGINE_CHOICE=1"

set "API_FORMAT=codex"
set "EXTRA_ARGS="

if "%ENGINE_CHOICE%"=="1" (
    set "API_FORMAT=codex"
    echo.
    echo Escolha o modelo para o Codex:
    echo   [1] gpt-6.2-sol (Padrao - Mais recente)
    echo   [2] gpt-6.2-astra
    echo   [3] gpt-6.1-sol
    echo   [4] gpt-6.1-terra
    echo   [5] gpt-6-luna
    echo   [6] gpt-5-mini (Rapido e economico)
    echo   [7] o3-mini (Raciocinio rapido)
    echo   [8] Digitar outro modelo
    set /p MODEL_OPT="Opcao de modelo [1-8] (Padrao: 1): "
    if "!MODEL_OPT!"=="2" (
        set "MODEL_NAME=gpt-6.2-astra"
    ) else if "!MODEL_OPT!"=="3" (
        set "MODEL_NAME=gpt-6.1-sol"
    ) else if "!MODEL_OPT!"=="4" (
        set "MODEL_NAME=gpt-6.1-terra"
    ) else if "!MODEL_OPT!"=="5" (
        set "MODEL_NAME=gpt-6-luna"
    ) else if "!MODEL_OPT!"=="6" (
        set "MODEL_NAME=gpt-5-mini"
    ) else if "!MODEL_OPT!"=="7" (
        set "MODEL_NAME=o3-mini"
    ) else if "!MODEL_OPT!"=="8" (
        set /p MODEL_NAME="Digite o identificador do modelo: "
    ) else (
        set "MODEL_NAME=gpt-6.2-sol"
    )
    if "!MODEL_NAME!"=="" set "MODEL_NAME=gpt-6.2-sol"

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

    set "EXTRA_ARGS=--model !MODEL_NAME! --effort !REASONING_EFFORT!"
)
if "%ENGINE_CHOICE%"=="2" (
    echo.
    echo ========================================================
    echo Configurando Antigravity CLI com a skill bbm-plan...
    echo ========================================================
    where agy >nul 2>&1
    if errorlevel 1 (
        echo [ERRO] Comando agy do Antigravity nao encontrado no PATH.
        pause
        exit /b 1
    )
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
    echo Iniciando o Antigravity com modelo !MODEL_NAME! e esforco !REASONING_EFFORT!...
    agy --model !MODEL_NAME! --effort !REASONING_EFFORT! --prompt-interactive "Por favor, use a skill bbm-plan para traduzir o livro '!BOOK_FILE!' para portugues brasileiro, idioma pt-br."
    set "AGY_EXIT=!ERRORLEVEL!"
    if not "!AGY_EXIT!"=="0" echo [ERRO] Antigravity encerrou com codigo !AGY_EXIT!.
    pause
    exit /b !AGY_EXIT!
)
if "%ENGINE_CHOICE%"=="3" (
    set "API_FORMAT=gemini"
    set "GEMINI_KEY=%GEMINI_API_KEY%"
    if "!GEMINI_KEY!"=="" (
        set /p GEMINI_KEY="Digite sua Gemini API Key: "
    )
    echo.
    echo Escolha o modelo Gemini:
    echo   [1] gemini-2.5-flash (Padrao - Rapido)
    echo   [2] gemini-2.5-pro (Mais avancado)
    echo   [3] Digitar outro modelo
    set /p MODEL_OPT="Opcao de modelo [1-3] (Padrao: 1): "
    if "!MODEL_OPT!"=="2" (
        set "MODEL_NAME=gemini-2.5-pro"
    ) else if "!MODEL_OPT!"=="3" (
        set /p MODEL_NAME="Digite o identificador do modelo: "
    ) else (
        set "MODEL_NAME=gemini-2.5-flash"
    )
    if "!MODEL_NAME!"=="" set "MODEL_NAME=gemini-2.5-flash"
    set "EXTRA_ARGS=--key !GEMINI_KEY! --model !MODEL_NAME!"
)
if "%ENGINE_CHOICE%"=="4" (
    set "API_FORMAT=google"
    echo [INFO] Motor Google Tradutor gratuito selecionado (sem modelo/esforco).
)
if "%ENGINE_CHOICE%"=="5" (
    set "API_FORMAT=openai"
    set "OPENAI_KEY=%OPENAI_API_KEY%"
    if "!OPENAI_KEY!"=="" (
        set /p OPENAI_KEY="Digite sua OpenAI API Key: "
    )
    echo.
    echo Escolha o modelo OpenAI:
    echo   [1] gpt-6-luna (Padrao - Qualidade maxima)
    echo   [2] gpt-5-mini (Rapido e economico)
    echo   [3] o3-mini (Raciocinio rapido)
    echo   [4] gpt-4o
    echo   [5] Digitar outro modelo
    set /p MODEL_OPT="Opcao de modelo [1-5] (Padrao: 1): "
    if "!MODEL_OPT!"=="2" (
        set "MODEL_NAME=gpt-5-mini"
    ) else if "!MODEL_OPT!"=="3" (
        set "MODEL_NAME=o3-mini"
    ) else if "!MODEL_OPT!"=="4" (
        set "MODEL_NAME=gpt-4o"
    ) else if "!MODEL_OPT!"=="5" (
        set /p MODEL_NAME="Digite o identificador do modelo: "
    ) else (
        set "MODEL_NAME=gpt-6-luna"
    )
    if "!MODEL_NAME!"=="" set "MODEL_NAME=gpt-6-luna"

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

    set "EXTRA_ARGS=--key !OPENAI_KEY! --model !MODEL_NAME! --effort !REASONING_EFFORT!"
)

for %%F in ("%BOOK_FILE%") do (
    set "BOOK_DIR=%%~dpF"
    set "BOOK_NAME=%%~nF"
    set "BOOK_EXT=%%~xF"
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
    echo Deseja fazer apenas um TESTE rapido, primeiros 10 paragrafos?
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

set "BATCH_FLAGS="
if "!TEST_FLAG!"=="" if /i "!BOOK_EXT!"==".epub" (
    if "%API_FORMAT%"=="codex" (
        set "BATCH_FLAGS=--accumulated_num 2400 --max-batch-units 32"
    ) else if "%API_FORMAT%"=="openai" (
        set "BATCH_FLAGS=--max-batch-units 32 --parallel-workers 4"
    ) else if "%API_FORMAT%"=="gemini" (
        set "BATCH_FLAGS=--max-batch-units 32 --parallel-workers 4"
    )
)

echo.
echo ========================================================
echo Iniciando traducao...
echo ========================================================
echo.

"%PY%" "%~dp0make_book.py" --book_name "%BOOK_FILE%" --api_format %API_FORMAT% --language pt-br %EXTRA_ARGS% %RESUME_FLAG% %TEST_FLAG% %SINGLE_FLAG% !BATCH_FLAGS!
set "TRANSLATE_EXIT=!ERRORLEVEL!"
if not "!TRANSLATE_EXIT!"=="0" echo [ERRO] Traducao terminou com codigo !TRANSLATE_EXIT!.

if "!TRANSLATE_EXIT!"=="0" (
    echo.
    echo Deseja enviar o livro traduzido para o Google Drive?
    set "GDRIVE_CHOICE="
    set /p GDRIVE_CHOICE="Enviar para o Google Drive? (S/N, Padrao: N): "
    if "!GDRIVE_CHOICE!"=="" set "GDRIVE_CHOICE=N"
    if /i "!GDRIVE_CHOICE!"=="S" (
        "%PY%" -c "from tradutor_gui import upload_to_gdrive, find_translated_book; b = find_translated_book(r'!BOOK_FILE!'); upload_to_gdrive(b) if b else print('[AVISO] Livro traduzido nao localizado no disco.')"
    )
)

echo.
echo ========================================================
echo Processo finalizado!
echo ========================================================
pause
exit /b !TRANSLATE_EXIT!
