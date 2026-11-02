# Como Usar o bilingual_book_maker no Windows

O projeto foi baixado e configurado com um ambiente virtual Python (`.venv`) contendo todas as dependências instaladas.

---

## 1. Onde está o projeto
- **Repositório:** `playertwo1/bookconverter`
- **Pasta local:** `%USERPROFILE%\projetos\bookconverter` (ou onde você clonou)
- **Ambiente Virtual:** `.venv` local na pasta do projeto

---

## 2. Formas Fáceis de Executar (1 Clique)

### 🤖 Opção A: Traduzir Direto com Antigravity CLI
Dê dois cliques ou arraste o seu livro sobre:
👉 **`traduzir_com_antigravity.bat`**
- Inicia automaticamente o agente do Antigravity no terminal com a skill `bbm-plan`.
- Inspeciona o livro, descarta ruídos estruturais e traduz com máxima inteligência literária.

### ⚡ Opção B: Traduzir Direto com Codex CLI
Dê dois cliques ou arraste o seu livro sobre:
👉 **`traduzir_com_codex.bat`**
- Conecta diretamente ao Codex CLI (usando sua assinatura do ChatGPT Plus no computador).
- Traduz os parágrafos de forma rápida e bilíngue em português brasileiro.

### 🖱️ Opção C: Janela Visual (Aplicativo Gráfico)
Dê dois cliques no arquivo:
👉 **`traduzir_gui.bat`**
- Abre uma interface gráfica completa para quem prefere selecionar opções e acompanhar o progresso com o mouse.
- Suporta fila de múltiplos livros com barra de porcentagem por livro e pausa/retomada.
- Memoriza automaticamente a última pasta utilizada ao adicionar livros.
- Limpa automaticamente os arquivos temporários e o livro original ao concluir com sucesso (mantendo apenas o traduzido).
- Envia automaticamente o livro traduzido para a sua pasta do Google Drive ('Livros').

### 📋 Opção D: Menu Interativo no Terminal
Dê dois cliques no arquivo:
👉 **`traduzir.bat`**
- Apresenta um menu numerado para escolher qualquer motor (Codex, Antigravity, Gemini, Google Grátis, OpenAI), o modelo desejado e o nível de esforço de raciocínio (reasoning effort).



---

## 3. Como Executar Manualmente via Linha de Comando

Abra o terminal (PowerShell) na pasta:
```powershell
cd $HOME\projetos\bookconverter
.\.venv\Scripts\python.exe make_book.py [opções]
```

---

## 4. Exemplos Práticos de Uso

### 3.1. Tradução Gratuita (Google Tradutor - sem precisar de API Key)
Ideal para testar sem gastar créditos:
```powershell
.\.venv\Scripts\python.exe make_book.py --book_name "caminho\do\seu_livro.epub" --api_format google --language "Portuguese"
```

### 3.2. Tradução com Google Gemini
```powershell
.\.venv\Scripts\python.exe make_book.py --book_name "caminho\do\seu_livro.epub" --api_format gemini --key "SUA_CHAVE_GEMINI" --language "Portuguese"
```

### 3.3. Tradução com OpenAI (ChatGPT)
```powershell
.\.venv\Scripts\python.exe make_book.py --book_name "caminho\do\seu_livro.epub" --api_format openai --key "sk-..." --language "Portuguese"
```

### 3.4. Tradução com Claude (Anthropic)
```powershell
.\.venv\Scripts\python.exe make_book.py --book_name "caminho\do\seu_livro.epub" --model claude-3-5-sonnet-20241022 --key "sk-ant-..." --language "Portuguese"
```

### 3.5. Tradução com Ollama (Local)
Se você tiver o Ollama rodando localmente no seu PC:
```powershell
.\.venv\Scripts\python.exe make_book.py --book_name "caminho\do\seu_livro.epub" --provider ollama --language "Portuguese"
```

---

## 5. Português Brasileiro (PT-BR)

Você tem duas formas de garantir que o livro seja traduzido especificamente para o Português do Brasil:

### 1. Usando a opção de idioma direta:
Adicionamos suporte nativo a `pt-br` no projeto. Basta passar:
```powershell
--language "pt-br"
```

### 2. Forçando o estilo e vocabulário brasileiro via `--prompt` (Recomendado para IAs):
Com IAs como Gemini, ChatGPT ou Claude, você pode instruir o modelo a usar a norma culta e natural brasileira:
```powershell
--prompt "Traduza o seguinte texto para português brasileiro (pt-BR) de forma fluida, natural e fiel ao contexto literário: '{text}'"
```

---

## 6. Parâmetros Mais Úteis

- `--language "pt-br"`: Define o idioma para Português Brasileiro (ou `"pt"` / `"Portuguese"`).
- `--resume`: Continua uma tradução interrompida exatamente de onde parou usando o checkpoint salvo.
- `--test`: Traduz apenas os primeiros parágrafos (ótimo para testar antes de processar o livro inteiro).
- `--single_translate`: Gera apenas o livro traduzido (sem manter o original bilíngue).
- `--translation_style "font-style: italic; color: #555555;"`: Formatação CSS personalizada da tradução no EPUB.
- `--use_context session`: Mantém coerência narrativa entre capítulos e parágrafos.

---

## 7. Como Funciona a Proteção e Retomada (--resume)

Se uma tradução for interrompida (por exemplo, cota do Codex esgotada por 5 horas, queda de energia ou `Ctrl+C`):
- O sistema grava a cada parágrafo um arquivo oculto de checkpoint: `.{nome_do_livro}.temp.bin` na pasta do livro.
- **Detecção Automática:** Ao rodar `traduzir_com_codex.bat`, `traduzir.bat` ou abrir o arquivo na interface gráfica (`traduzir_gui.bat`), o script avisa que encontrou o progresso anterior e pergunta se deseja continuar (`--resume`). Basta dar **Enter**!
- O livro continuará diretamente de onde parou (ex: se estava em 80%, começará a partir dos 81% sem retrabalho nem gasto de créditos).
- Se você optar por recomeçar do zero, o sistema cria automaticamente uma cópia de segurança `.{nome_do_livro}.temp.bin.bak` para evitar perdas acidentais.

---

## 8. Créditos e Sincronização com o Repositório Original

Este projeto é baseado no repositório de código aberto [**yihong0618/bilingual_book_maker**](https://github.com/yihong0618/bilingual_book_maker) desenvolvido por [@yihong0618](https://github.com/yihong0618).

Para puxar novas melhorias e atualizações criadas pelo autor original:

```powershell
# 1. Obter as novidades do projeto oficial
git fetch upstream

# 2. Mesclar na sua branch principal
git checkout main
git merge upstream/main

# 3. Atualizar o seu repositório no GitHub
git push origin main
```


