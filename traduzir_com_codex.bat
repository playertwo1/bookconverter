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
echo Escolha o modelo para o Codex:
echo   [1] gpt-6-luna (Padrao - Qualidade maxima)
echo   [2] gpt-5-mini (Rapido e economico)
echo   [3] o3-mini (Raciocinio rapido)
echo   [4] Digitar outro modelo
set /p MODEL_OPT="Opcao de modelo [1-4] (Padrao: 1): "
if "!MODEL_OPT!"=="2" (
    set "MODEL_NAME=gpt-5-mini"
) else if "!MODEL_OPT!"=="3" (
    set "MODEL_NAME=o3-mini"
) else if "!MODEL_OPT!"=="4" (
    set /p MODEL_NAME="Digite o identificador do modelo: "
) else (
    set "MODEL_NAME=gpt-6-luna"
)
if "!MODEL_NAME!"=="" set "MODEL_NAME=gpt-6-luna"

echo.
echo Escolha o esforco de raciocinio (reasoning effort):
echo   [1] max (Padrao)
echo   [2] high
echo   [3] medium
echo   [4] low
set /p EFFORT_OPT="Opcao de esforco [1-4] (Padrao: 1): "
if "!EFFORT_OPT!"=="2" (
    set "REASONING_EFFORT=high"
) else if "!EFFORT_OPT!"=="3" (
    set "REASONING_EFFORT=medium"
) else if "!EFFORT_OPT!"=="4" (
    set "REASONING_EFFORT=low"
) else (
    set "REASONING_EFFORT=max"
)
if "!REASONING_EFFORT!"=="" set "REASONING_EFFORT=max"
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

"%PY%" "%~dp0make_book.py" --book_name "%BOOK_FILE%" --api_format codex --model !MODEL_NAME! --effort !REASONING_EFFORT! --language pt-br %RESUME_FLAG% %TEST_FLAG% %SINGLE_FLAG%
set "TRANSLATE_EXIT=!ERRORLEVEL!"
if not "!TRANSLATE_EXIT!"=="0" echo [ERRO] Traducao/Codex terminou com codigo !TRANSLATE_EXIT!.

if "!TRANSLATE_EXIT!"=="0" (
    echo.
    echo Deseja enviar o livro traduzido para o Google Drive (pasta 'Livros')?
    set /p GDRIVE_CHOICE="Enviar para o Google Drive? (S/N, Padrao: S): "
    if "!GDRIVE_CHOICE!"=="" set "GDRIVE_CHOICE=S"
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
