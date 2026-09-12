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

echo Deseja fazer apenas um TESTE rapido (smoke test)?
set /p TEST_CHOICE="Modo teste? (S/N, Padrao: S): "
if "%TEST_CHOICE%"=="" set "TEST_CHOICE=S"

if /i "%TEST_CHOICE%"=="S" (
    set "PROMPT_MSG=Por favor, use a skill bbm-plan para testar a traducao do livro '%BOOK_FILE%' para portugues brasileiro (pt-br) no modo teste (--test)."
) else (
    set "PROMPT_MSG=Por favor, use a skill bbm-plan para traduzir o livro completo '%BOOK_FILE%' para portugues brasileiro (pt-br) em modo plano."
)

echo.
echo ========================================================
echo Iniciando sessao com Antigravity CLI...
echo ========================================================
echo.

agy chat "%PROMPT_MSG%"

echo.
echo ========================================================
echo Sessao encerrada.
echo ========================================================
pause
