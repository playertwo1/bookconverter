@echo off
echo ========================================================
echo Configurando o ambiente virtual para bilingual_book_maker
echo ========================================================
python -m venv .venv
if %errorlevel% neq 0 (
    echo [ERRO] Python nao encontrado ou falha ao criar .venv.
    pause
    exit /b %errorlevel%
)
echo Instalando dependencias...
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
echo ========================================================
echo Instalacao concluida com sucesso!
echo ========================================================
pause
