# Como Usar o bilingual_book_maker no Windows

O projeto foi baixado e configurado com um ambiente virtual Python (`.venv`) contendo todas as dependências instaladas.

---

## 1. Onde está o projeto
- **Pasta:** `C:\Users\fael\Downloads\bilingual_book_maker`
- **Ambiente Virtual:** `C:\Users\fael\Downloads\bilingual_book_maker\.venv`

---

## 2. Formas Fáceis de Executar (1 Clique)

### 🖱️ Opção 1: Janela Visual (Aplicativo Gráfico)
Dê dois cliques no arquivo:
👉 **`traduzir_gui.bat`**
- Abre uma interface visual amigável com botão para escolher o livro, menu para selecionar o motor (Codex CLI, Antigravity CLI, Gemini, Tradutor Grátis, OpenAI, Claude), caixas de seleção de opções e console de log em tempo real.

### ⚡ Opção 2: Script Interativo no Terminal
Dê dois cliques no arquivo:
👉 **`traduzir.bat`**
- Abre uma janela nativa do Windows Explorer para você escolher o arquivo com o mouse (ou basta **arrastar e soltar** o livro `.epub` sobre o `.bat`!).
- Permite escolher entre Codex CLI, Antigravity CLI, Gemini, Google Tradutor ou OpenAI.

### 🤖 Opção 3: Tradução Direta com Antigravity CLI (`agy`)
Dê dois cliques no arquivo:
👉 **`traduzir_agy.bat`**
- Permite selecionar ou arrastar o livro para iniciar diretamente o agente do Antigravity com a skill nativa `bbm-plan`!

Ou execute no terminal ou no chat do Antigravity:
```powershell
agy chat "Por favor, use a skill bbm-plan para traduzir o livro test_books/animal_farm.epub para português brasileiro."
```
> O Antigravity utiliza a skill `.agents/skills/bbm-plan` inclusa no projeto para inspecionar a estrutura do livro, gerar o plano de tradução, descartar cabeçalhos/rodapés indesejados e traduzir com qualidade literária.


---

## 3. Como Executar Manualmente via Linha de Comando

Abra o terminal (PowerShell) na pasta:
```powershell
cd C:\Users\fael\Downloads\bilingual_book_maker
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
- `--test`: Traduz apenas os primeiros parágrafos (ótimo para testar antes de processar o livro inteiro).
- `--single_translate`: Gera apenas o livro traduzido (sem manter o original bilíngue).
- `--translation_style "font-style: italic; color: #555555;"`: Formatação CSS personalizada da tradução no EPUB.
- `--use_context session`: Mantém coerência narrativa entre capítulos e parágrafos.

---

## 7. Créditos e Sincronização com o Repositório Original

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


