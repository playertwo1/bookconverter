<div align="center">

![Bilingual Book Maker Banner](docs/img/hero_banner.png)

# 📚 Bilingual Book Maker — AI Edition
### Tradução Literária de Livros e Documentos com Inteligência Artificial Avançada

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg?style=flat-square&logo=python)](https://www.python.org/)
[![Plataforma](https://img.shields.io/badge/Plataforma-Windows-0078D6.svg?style=flat-square&logo=windows)](https://www.microsoft.com/)
[![Upstream](https://img.shields.io/badge/Upstream-yihong0618%2Fbilingual__book__maker-orange.svg?style=flat-square&logo=github)](https://github.com/yihong0618/bilingual_book_maker)
[![Wiki Oficial](https://img.shields.io/badge/Wiki-Documenta%C3%A7%C3%A3o%20Oficial-purple.svg?style=flat-square&logo=gitbook)](https://github.com/yihong0618/bilingual_book_maker/wiki)
[![Codex CLI](https://img.shields.io/badge/OpenAI-Codex%20CLI-10a37f.svg?style=flat-square&logo=openai)](https://developers.openai.com/codex/cli)
[![Google Drive](https://img.shields.io/badge/Nuvem-Google%20Drive%20Sync-34A853.svg?style=flat-square&logo=googledrive)](https://drive.google.com/)
[![Licença](https://img.shields.io/badge/Licen%C3%A7a-MIT-green.svg?style=flat-square)](LICENSE)

*Traduza livros inteiros (EPUB, PDF, TXT, MD, SRT) mantendo o formato original intacto, com controle total de **modelos**, **níveis de esforço de raciocínio (reasoning effort)**, **conversão de PDF para EPUB fluido**, **fila persistente de trabalhos**, **limpeza inteligente de disco** e **envio automático para o Google Drive**.*

---

</div>

## 📌 Sobre este Fork & Créditos ao Criador Original

Este projeto ([playertwo1/bookconverter](https://github.com/playertwo1/bookconverter)) é um fork mantido e aprimorado a partir do extraordinário trabalho original [**bilingual_book_maker**](https://github.com/yihong0618/bilingual_book_maker), criado e arquitetado por [**@yihong0618**](https://github.com/yihong0618) com a colaboração da comunidade de código aberto.

> ### 👑 Reconhecimento & Créditos
> - **Motor Central & Algoritmos:** A lógica de parsing de EPUB/PDF/Markdown/SRT, os algoritmos de particionamento greedy, o modo plan, a extração de PDFs via Docling/Datalab e a engenharia de prompts são criações originais de [yihong0618](https://github.com/yihong0618).
> - **Documentação Aprofundada:** Conheça também a [Wiki Oficial do Upstream](https://github.com/yihong0618/bilingual_book_maker/wiki) para guias aprofundados sobre benchmarks de modelos e formatos de extração.
> - **O que este Fork adiciona:**
>   1. Interface gráfica completa em Tkinter para Windows com fila reordenável e persistente (`tradutor_gui.py` / `traduzir_gui.bat`);
>   2. Seleção simplificada de modelos e níveis de esforço de raciocínio (`--effort low|medium|high|max`);
>   3. Sincronização automática e reenvio em um clique com o Google Drive (pasta `Livros`);
>   4. Limpeza inteligente pós-tradução sem retenção de arquivos intermediários ou duplicados;
>   5. Scripts de inicialização interativos facilitados para Windows (`traduzir.bat`, `traduzir_com_codex.bat`, `traduzir_com_antigravity.bat`).

---

## 🌟 Principais Recursos Desta Versão

<div align="center">

![Arquitetura do Tradutor](docs/img/architecture.svg)

</div>

### 1. 🖥️ Interface Gráfica Completa para Windows (`traduzir_gui.bat`)
* **Fila de múltiplos livros:** Adicione vários livros de uma vez e acompanhe a tradução em sequência.
* **Barra de progresso em tempo real:** Mostra a porcentagem exata de conclusão de cada livro e tempo restante estimado.
* **Pausar e Retomar:** Pause a fila a qualquer momento sem perder os checkpoints intermediários salvos.
* **Fila Persistente:** Se fechar o aplicativo ou desligar o PC, a fila é restaurada automaticamente ao reabrir (`.gui_queue.json`).
* **Aba de Livros Concluídos:** Histórico de livros finalizados com botões diretos para *Abrir Pasta*, *Abrir Arquivo* no leitor de e-books e *Enviar para o Google Drive*.
* **Memória de diretório:** Lembra a última pasta utilizada ao adicionar livros.

### 2. 🧠 Seleção de Modelo & Esforço de Raciocínio (`Reasoning Effort`)
* **Escolha de Modelos:** Alterne facilmente entre modelos de ponta (`gpt-6-luna`, `gemini-2.5-pro`, `claude-sonnet-5`) ou versões ultra econômicas (`gpt-5-mini`, `gemini-2.5-flash`, `o3-mini`).
* **Nível de Esforço de Raciocínio (`--effort`):**
  * `max`: Máxima reflexão textual, ideal para passagens poéticas, metafóricas e termos complexos.
  * `high` (padrão): Alta fidelidade literária com análise de estilo e tom.
  * `medium`: Equilíbrio refinado entre velocidade, custo e qualidade.
  * `low`: Tradução rápida e direta para documentos operacionais.

### 3. 📄 PDFs para EPUBs Fluidos e Reflowable (`--to-epub`)
* **Leitura perfeita em e-readers:** Converte arquivos PDF em EPUBs reflowable com capítulos e índice estrutural (TOC), sem ficar preso ao layout rígido de página fixa.
* **Fórmulas e Figuras:** Recorte automático de equações matemáticas como imagens e alinhamento preciso de legendas.
* **Nuvem ou Local:** Suporte a extração local via **Docling** ou em nuvem sem instalar modelos pesados via **Datalab API** (`--pdf-parser datalab`).

### 4. 💰 Economia de 50% com Claude Batch API (`--batch-api`)
* Redução de até metade do custo em tokens para livros grandes em formato Markdown ou EPUB através do processamento assíncrono em lote da Anthropic.

### 5. ☁️ Sincronização Automática com o Google Drive
* **Upload Direto:** Ao concluir a tradução de qualquer livro (na GUI ou no terminal), o arquivo traduzido é enviado automaticamente para a sua pasta na nuvem (**pasta `Livros`**).
* **Reenvio com 1 Clique:** Na aba de livros concluídos da interface gráfica, envie qualquer livro anterior para o Drive clicando em `☁️ Enviar para Google Drive`.
* **Zero Configuração Extra:** Utiliza o utilitário integrado `gdrive` do sistema.

### 6. 🧹 Limpeza Automática Segura
* **Zero Lixo Residual:** Ao finalizar um livro com sucesso e validar a integridade do arquivo traduzido no disco, o sistema apaga com segurança os arquivos temporários, checkpoints intermediários (`.temp.bin`, `.bak`, `_plan.json`) e o livro original antigo, mantendo **apenas o livro traduzido pronto**.

### 7. ⚡ Múltiplos Motores de IA
* **Codex CLI (ChatGPT Plus):** Traduz sem custos adicionais de tokens de API, utilizando sua assinatura do ChatGPT Plus diretamente no computador.
* **Antigravity CLI (`agy`):** Integração autônoma com o agente de tradução literária sob demanda (`bbm-plan`).
* **Google Gemini API:** Suporte nativo aos modelos `gemini-2.5-flash` e `gemini-2.5-pro`.
* **OpenAI API:** Compatível com `gpt-6-luna`, `gpt-5-mini`, `o3-mini`, `gpt-4o` e modelos de raciocínio.
* **Google Tradutor (Web):** 100% gratuito e sem necessidade de chave de API.

---

## 🚀 Instalação Rápida no Windows (Passo a Passo)

> **Sem instalar Python:** baixe o `BookConverter-pc-1.2.0-Windows-x64.zip` na [página de releases](https://github.com/playertwo1/bookconverter/releases), extraia e abra `BookConverter.exe`. O pacote traduz EPUB, TXT, SRT e Markdown; a conversão de PDF exige a instalação abaixo. Preferências e chaves ficam em `_internal\` dentro da pasta extraída.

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

```text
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
| `--to-epub` | Transforma PDFs em EPUBs fluidos com TOC e capítulos (novo no upstream!) |
| `--pdf-parser` | Motor de PDF: `datalab` (nuvem, sem GPU) ou `docling` (local) |
| `--batch-api` | Envio em lote com 50% de desconto na Anthropic (Claude) |
| `--classify-model` | Classificador de tags do modo plan (`agent`, `jev` ou nome de modelo) |
| `--no-thinking` | Desativa reasoning em modelos pensantes que suportam a flag |
| `--language` | Idioma de destino (padrão: `pt-br`) |
| `--single_translate` | Gera apenas o livro traduzido (sem manter o parágrafo original lado a lado) |
| `--resume` | Retoma o trabalho exatamente de onde parou em caso de interrupção |
| `--test` | Traduz apenas os primeiros parágrafos para smoke test rápido |

<details>
<summary>Referência completa das demais opções da CLI (detalhes em <code>docs/en/cmd.md</code>)</summary>

* **Endpoint, credenciais e modelo:** `--api_base`, `--key`, `--api_key`, `--provider`, `--model_list`, `--source_lang`, `--interval`, `--proxy`, `--reasoning_effort`, `--temperature`, `--extra_body`, `--extra_headers`
* **Contexto, prompts e glossário:** `--prompt`, `--use_context`, `--context_paragraph_limit`, `--context-compact-at`, `--no-context-compact`, `--glossary`, `--glossary-auto`, `--terminology`
* **Lotes, concorrência e retomada:** `--accumulated_num`, `--batch_size`, `--block_size`, `--max-batch-units`, `--parallel-workers`, `--batch`, `--batch-use`, `--retranslate`, `--test_num`, `--quiet`
* **EPUB, filtros e modo plan:** `--translate-tags`, `--exclude-translate-tags`, `--allow_navigable_strings`, `--only_filelist`, `--exclude_filelist`, `--sentence_mode`, `--plan-classify`, `--plan-dry-run`, `--plan-min-coverage`, `--classify-base-url`, `--classify-key`, `--classify-min-confidence`, `--translation_color`, `--translation_style`, `--translation-metadata`, `--no_disclosure`
* **PDF, OCR e imagens:** `--pages`, `--device`, `--pdf_layout`, `--pdf-ocr`, `--ocr-engine`, `--ocr-lang`, `--ocr-replace-layer`, `--pdf-image-dpi`, `--no-formula-images`, `--img-model`, `--img-base-url`, `--img-key`

</details>

---

## ☁️ Google Drive: Sincronização em Nuvem

O tradutor possui integração nativa com o **Google Drive** via `gdrive` CLI para salvar automaticamente os livros traduzidos diretamente na sua pasta na nuvem.

* **Pasta padrão de destino:** `Livros` (ID: `1OVIEEYK-Gl8xNkkU-4sOo-Rwd09UGLm2`)
* **Na GUI:** A opção vem marcada por padrão, e cada livro traduzido conta com o botão `☁️ Enviar para Google Drive` na aba de concluídos.
* **No terminal:** Após a conclusão, o script pergunta se deseja fazer o envio com um simples Enter.

---

## 🗺️ Roadmap de Evolução da Interface Gráfica & BATs

Consulte o arquivo [`ROADMAP.md`](ROADMAP.md) para acompanhar os próximos lançamentos planejados para a interface visual e os scripts bat, incluindo:
1. **Opções visuais de PDF para EPUB (`--to-epub` e seletor Datalab/Docling);**
2. **Ativação da Anthropic Batch API (`--batch-api`) com indicador de economia;**
3. **Seleção de classificador de tags EPUB (Jev / Agent / LLM);**
4. **Notificações nativas do Windows Toast ao concluir a fila.**

---

## 🔄 Como Sincronizar com o Projeto Upstream

Para incorporar futuras novidades do repositório original do autor:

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

## 🧾 Referência de opções de linha de comando

Lista de todas as opções longas aceitas pela CLI. Para a descrição de cada uma, rode `python -m book_maker.cli --help`.

```text
--accumulated_num
--allow_navigable_strings
--api_base
--api_key
--batch
--batch-use
--batch_size
--block_size
--classify-base-url
--classify-key
--classify-min-confidence
--context-compact-at
--context_paragraph_limit
--device
--exclude-translate-tags
--exclude_filelist
--extra_body
--extra_headers
--glossary
--glossary-auto
--img-base-url
--img-key
--img-model
--interval
--key
--max-batch-units
--model_list
--no-context-compact
--no-formula-images
--no_disclosure
--ocr-engine
--ocr-lang
--ocr-replace-layer
--only_filelist
--pages
--parallel-workers
--pdf-image-dpi
--pdf-ocr
--pdf_layout
--plan-classify
--plan-dry-run
--plan-min-coverage
--prompt
--provider
--proxy
--quiet
--reasoning_effort
--retranslate
--sentence_mode
--source_lang
--temperature
--terminology
--test_num
--translate-tags
--translation-metadata
--translation_color
--translation_style
--use_context
```

## 📄 Licença

Distribuído sob a licença **MIT**, originalmente outorgada por [yihong0618](https://github.com/yihong0618). Consulte o arquivo [LICENSE](LICENSE) para obter detalhes.

---
<div align="center">
Desenvolvido com carinho para leitura fluida de livros estrangeiros em Português Brasileiro 🇧🇷<br>
Agradecimento especial a <a href="https://github.com/yihong0618">@yihong0618</a> pelo projeto original.
</div>
