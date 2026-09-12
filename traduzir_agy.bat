@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================================
echo        BILINGUAL BOOK MAKER - ANTIGRAVITY CLI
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

echo Livro selecionado: "%BOOK_FILE%"
echo.
echo Iniciando sessao com o Antigravity CLI usando a skill bbm-plan...
agy chat "Por favor, use a skill bbm-plan para traduzir o livro '%BOOK_FILE%' para portugues brasileiro (pt-br)."

echo.
pause
