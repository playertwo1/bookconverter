<div align="center">

![Bilingual Book Maker Banner](docs/img/hero_banner.png)

# 📚 Bilingual Book Maker — AI Edition
### Tradução Literária de Livros e Documentos com Inteligência Artificial Avançada

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg?style=flat-square&logo=python)](https://www.python.org/)
[![Plataforma](https://img.shields.io/badge/Plataforma-Windows-0078D6.svg?style=flat-square&logo=windows)](https://www.microsoft.com/)
[![Codex CLI](https://img.shields.io/badge/OpenAI-Codex%20CLI-10a37f.svg?style=flat-square&logo=openai)](https://developers.openai.com/codex/cli)
[![Antigravity](https://img.shields.io/badge/Google-Antigravity%20CLI-4285F4.svg?style=flat-square&logo=google)](https://deepmind.google/)
[![Google Drive](https://img.shields.io/badge/Nuvem-Google%20Drive%20Sync-34A853.svg?style=flat-square&logo=googledrive)](https://drive.google.com/)
[![Licença](https://img.shields.io/badge/Licen%C3%A7a-MIT-green.svg?style=flat-square)](LICENSE)

*Traduza livros inteiros (EPUB, PDF, TXT, MD, SRT) mantendo o formato original intacto, com controle total de **modelos**, **níveis de esforço de raciocínio (reasoning effort)**, **fila persistente de trabalhos**, **limpeza inteligente de disco** e **envio automático para o Google Drive**.*

---

</div>

## 📌 Sobre este Fork & Créditos

Este repositório ([playertwo1/bookconverter](https://github.com/playertwo1/bookconverter)) é uma edição aprimorada baseada no projeto original [**bilingual_book_maker**](https://github.com/yihong0618/bilingual_book_maker) de [@yihong0618](https://github.com/yihong0618).

Todos os créditos fundamentais pelo motor de tradução e engenharia de prompts pertencem a [yihong0618](https://github.com/yihong0618) e seus colaboradores.

---

## 🌟 Principais Recursos Desta Versão

<div align="center">

![Arquitetura do Tradutor](docs/img/architecture.svg)

</div>

### 1. 🖥️ Interface Gráfica Completa para Windows (`traduzir_gui.bat`)
* **Fila de múltiplos livros:** Adicione vários livros de uma vez e acompanhe a tradução em sequência.
* **Barra de progresso em tempo real:** Mostra a porcentagem exata de conclusão de cada livro e tempo estimado.
* **Pausar e Retomar:** Pause a fila a qualquer momento sem perder o progresso salvo.
* **Fila Persistente:** Se fechar o aplicativo ou desligar o PC, a fila é restaurada automaticamente ao reabrir (`.gui_queue.json`).
* **Aba de Livros Concluídos:** Histórico de livros traduzidos com botões diretos para *Abrir Pasta*, *Abrir Arquivo* no leitor de e-books e *Enviar para o Google Drive*.
* **Memória de diretório:** Lembra a última pasta utilizada ao adicionar livros.

### 2. 🧠 Seleção de Modelo & Esforço de Raciocínio (`Reasoning Effort`)
* **Escolha de Modelos:** Alterne facilmente entre modelos de alta capacidade (como `gpt-6-luna`, `gemini-4-argon`, `claude-sonnet-5`) ou modelos ultra rápidos e econômicos (`gpt-5-mini`, `gemini-3.8-flash`, `o3-mini`).
* **Nível de Esforço de Raciocínio (`--effort`):**
  * `max`: Máxima reflexão textual, ideal para passagens poéticas, metafóricas e termos complexos.
  * `high` (padrão): Alta fidelidade literária com análise de estilo e tom.
  * `medium`: Equilíbrio refinado entre velocidade, custo e qualidade.
  * `low`: Tradução rápida e direta para documentos operacionais.

### 3. ☁️ Sincronização Automática com o Google Drive
* **Upload Direto:** Ao concluir a tradução de qualquer livro (na GUI ou no terminal), o arquivo traduzido é enviado automaticamente para a sua pasta na nuvem (**pasta `Livros`**).
* **Reenvio com 1 Clique:** Na aba de livros concluídos da interface gráfica, envie qualquer livro anterior para o Drive clicando em `☁️ Enviar para Google Drive`.
* **Zero Configuração Extra:** Utiliza o utilitário integrado `gdrive` do sistema.

### 4. 🧹 Limpeza Automática Segura
* **Zero Lixo Residual:** Ao finalizar um livro com sucesso e validar a integridade do arquivo traduzido no disco, o sistema apaga com segurança os arquivos temporários, checkpoints intermediários (`.temp.bin`, `.bak`, `_plan.json`) e o livro original antigo, mantendo **apenas o livro traduzido pronto**.

### 5. ⚡ Múltiplos Motores de IA
* **Codex CLI (ChatGPT Plus):** Traduz sem custos adicionais de tokens de API, utilizando sua assinatura do ChatGPT Plus diretamente no computador.
* **Antigravity CLI (`agy`):** Integração autônoma com o agente de tradução literária sob demanda (`bbm-plan`).
* **Google Gemini API:** Suporte nativo aos modelos `gemini-2.5-flash` e `gemini-2.5-pro`.
* **OpenAI API:** Compatível com `gpt-6-luna`, `gpt-5-mini`, `o3-mini`, `gpt-4o` e modelos de raciocínio.
* **Google Tradutor (Web):** 100% gratuito e sem necessidade de chave de API.

---

## 🚀 Instalação Rápida no Windows (Passo a Passo)

### 1. Pré-requisitos
1. **Python 3.10 ou superior:** [python.org/downloads](https://www.python.org/downloads/)  
   *(⚠️ Na tela de instalação, certifique-se de marcar **"Add python.exe to PATH"** e **"tcl/tk and IDLE"**)*.
2. **Git para Windows:** [git-scm.com/download/win](https://git-scm.com/download/win).
3. *(Opcional)* **Codex CLI:** [developers.openai.com/codex/cli](https://developers.openai.com/codex/cli) para traduzir com o plano do ChatGPT Plus.

### 2. Clonar o Repositório
Abra o **PowerShell** e execute:
```powershell
mkdir $env:USERPROFILE\projetos -Force
cd $env:USERPROFILE\projetos
git clone https://github.com/playertwo1/bookconverter.git
cd bookconverter
```

### 3. Configurar o Ambiente Virtual
Execute o assistente automático:
```powershell
.\setup.bat
```
> O script cria o ambiente virtual `.venv` e instala todas as dependências travadas com segurança. Isso só precisa ser feito uma vez!

---

## 📖 Como Utilizar

Você pode usar o tradutor de 4 formas diferentes, conforme a sua preferência:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        FORMAS DE TRADUÇÃO                              │
├──────────────────────────┬─────────────────────────────────────────────┤
│ 1. traduzir_gui.bat      │ Interface gráfica com fila e progresso (★)  │
│ 2. traduzir.bat          │ Menu interativo completo no terminal        │
│ 3. traduzir_com_codex.bat│ Atalho rápido para ChatGPT Plus (Codex CLI) │
│ 4. traduzir_com_antigrav.│ Sessão autônoma com o agente Antigravity    │
└──────────────────────────┴─────────────────────────────────────────────┘
```

### 🖱️ Opção 1: Interface Gráfica (Recomendado)
Dê duplo clique em **`traduzir_gui.bat`** ou execute pelo terminal:
```powershell
.\traduzir_gui.bat
```
1. Clique em **`+ Adicionar Livros`** e escolha um ou mais arquivos (`.epub`, `.pdf`, `.txt`, `.md`, `.srt`).
2. Selecione a **Ferramenta de IA**, o **Modelo** e o **Esforço de Raciocínio**.
3. Clique em **`▶ INICIAR FILA DE TRADUÇÃO`** e acompanhe a barra de progresso em tempo real!

---

### ⌨️ Opção 2: Menu Interativo no Terminal
Dê duplo clique em **`traduzir.bat`**:
1. Uma janela de seleção de arquivo se abrirá para escolher o livro.
2. Escolha o motor desejado:
   ```text
   Escolha a ferramenta de conversao:
     [1] Codex CLI (Usa sua assinatura do ChatGPT/Codex no PC)
     [2] Antigravity CLI (Inicia sessao automatica com a skill bbm-plan)
     [3] Google Gemini API (requer chave)
     [4] Google Tradutor (100% Gratis / Sem chave)
     [5] OpenAI API (requer chave sk-...)
   ```
3. Escolha o **Modelo** e o **Esforço de Raciocínio** no menu numerado.
4. Ao término, confirme o envio para a pasta de livros do seu Google Drive!

---

### ⚡ Opção 3 e 4: Atalhos Rápidos com Arrastar e Soltar
* **`traduzir_com_codex.bat`**: Arraste qualquer livro sobre este arquivo para iniciar a tradução via ChatGPT Plus.
* **`traduzir_com_antigravity.bat`**: Arraste qualquer livro para acionar o agente interativo via `agy --prompt-interactive` com a skill `bbm-plan`.

---

### 💻 Opção Avançada: Linha de Comando (CLI Direta)
Você também pode acionar o script Python diretamente com argumentos detalhados:
```powershell
.\.venv\Scripts\python.exe make_book.py `
  --book_name "meu_livro.epub" `
  --api_format codex `
  --model gpt-6-luna `
  --effort high `
  --language pt-br `
  --single_translate
```

#### Principais Argumentos:
| Argumento | Descrição |
|---|---|
| `--book_name` | Caminho do livro (`.epub`, `.pdf`, `.txt`, `.md`, `.srt`) |
| `--api_format` | Motor de tradução: `codex`, `openai`, `gemini`, `google`, `anthropic`, `groq`, `xai`, `qwen` |
| `--model` / `-m` | Identificador do modelo (ex.: `gpt-6-luna`, `gpt-5-mini`, `gemini-2.5-flash`) |
| `--effort` | Esforço de raciocínio para modelos compatíveis: `low`, `medium`, `high`, `max` |
| `--language` | Idioma de destino (padrão: `pt-br`) |
| `--single_translate` | Gera apenas o livro traduzido (sem manter o parágrafo original lado a lado) |
| `--resume` | Retoma o trabalho exatamente de onde parou em caso de interrupção |
| `--test` | Traduz apenas os primeiros parágrafos para smoke test rápido |

---

## ☁️ Google Drive: Sincronização em Nuvem

O tradutor possui integração nativa com o **Google Drive** via `gdrive` CLI para salvar automaticamente os livros traduzidos diretamente na sua pasta na nuvem.

* **Pasta padrão de destino:** `Livros` (ID: `1OVIEEYK-Gl8xNkkU-4sOo-Rwd09UGLm2`)
* **Na GUI:** A opção vem marcada por padrão, e cada livro traduzido conta com o botão `☁️ Enviar para Google Drive` na aba de concluídos.
* **No terminal:** Após a conclusão, o script pergunta se deseja fazer o envio com um simples Enter.

> **Primeira utilização fora do Antigravity:** Caso execute em uma máquina limpa e seja solicitado login, basta executar uma única vez `gdrive auth login` no PowerShell para autorizar a sua conta do Google no navegador.

---

## 🔄 Como Sincronizar com o Projeto Upstream

Para incorporar atualizações e novos recursos desenvolvidos no repositório original do autor:

```bash
# 1. Adicionar o remote upstream oficial (se ainda não existir):
git remote add upstream https://github.com/yihong0618/bilingual_book_maker.git

# 2. Buscar as novidades do autor original:
git fetch upstream

# 3. Mesclar as novidades mantendo as customizações locais:
git checkout main
git merge upstream/main

# 4. Enviar a versão mesclada para o seu repositório:
git push origin main
```

---

## 📄 Licença

Distribuído sob a licença **MIT**. Consulte o arquivo [LICENSE](LICENSE) para obter detalhes.

---
<div align="center">
Desenvolvido com carinho para leitura fluida de livros estrangeiros em Português Brasileiro 🇧🇷
</div>
