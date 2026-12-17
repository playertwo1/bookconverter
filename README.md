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
<summary>📋 Ver todos os argumentos avançados da CLI</summary>

| Argumento | Descrição |
|---|---|
| `--source_lang` | Idioma de origem do texto (padrão: `auto`) |
| `--key` / `--api_key` | Chave de API (use vírgula para rotacionar múltiplas chaves) |
| `--api_base` | URL base personalizada do endpoint compatível |
| `--provider` | Nome de um provedor configurado em `bbm_providers.json` ou `~/.bbm/providers.json` |
| `--model_list` | Lista de modelos separados por vírgula para rotação |
| `--reasoning_effort` | Alias de `--effort` (`low`, `medium`, `high`, `xhigh`, `max`) |
| `--test_num` | Quantidade de unidades/parágrafos traduzidos no modo `--test` (padrão: `10`) |
| `--prompt` | Prompt personalizado ou caminho para arquivo de template (`user`, `system`, `style`) |
| `--temperature` | Temperatura de amostragem do modelo (padrão: `1.0`) |
| `--interval` | Pausa em segundos entre requisições (ex.: rota `gemini`) |
| `--proxy` | URL de proxy HTTP/HTTPS para as requisições |
| `--quiet` | Oculta barras de progresso e pré-visualizações de parágrafos |
| `--extra_body` | Campos JSON extras adicionados ao corpo de cada requisição |
| `--extra_headers` | Cabeçalhos HTTP extras em formato JSON |
| `--use_context` | Envia parágrafos anteriores como contexto (`window` ou `session`) |
| `--context_paragraph_limit` | Limite de parágrafos de histórico no modo `window` |
| `--context-compact-at` | Orçamento estimado de tokens para compactação de histórico no modo `session` |
| `--no-context-compact` | Desativa o relatório de handoff ao rolar a janela no modo `session` |
| `--glossary` / `--terminology` | Arquivo de glossário (`termo -> tradução`) aplicado à tradução |
| `--glossary-auto` | Controla aprendizado automático de termos no modo sessão (`on` ou `off`) |
| `--accumulated_num` | Orçamento de tokens/caracteres acumulados por requisição (EPUB e SRT) |
| `--max-batch-units` | Número máximo de unidades agrupadas por requisição no modo plan do EPUB |
| `--batch_size` | Número de linhas/parágrafos por lote (TXT, Markdown e PDF texto) |
| `--block_size` | Mescla parágrafos em blocos delimitados para tradução |
| `--sentence_mode` | Traduz parágrafos de EPUB frase por frase (incompatível com modo plan) |
| `--parallel-workers` | Número de workers paralelos para capítulos EPUB ou lotes Markdown |
| `--batch` | Submete trabalho para a ChatGPT Batch API |
| `--batch-use` | Consome resultado de um lote enviado anteriormente com `--batch` |
| `--no_disclosure` | Omite a linha de crédito de tradução por IA no EPUB (também desativa `--translation-metadata`) |
| `--translation-metadata` | Grava `bbm_translation_metadata.json` dentro do EPUB traduzido |
| `--translate-tags` | Tags HTML/EPUB traduzidas no modo clássico (padrão: `p`) |
| `--exclude-translate-tags` | Tags ancestrais EPUB excluídas da tradução (padrão: `sup,code`) |
| `--allow_navigable_strings` | Inclui strings navegáveis soltas no EPUB fora de tags |
| `--only_filelist` | Lista separada por vírgula dos arquivos internos do EPUB a traduzir |
| `--exclude_filelist` | Lista separada por vírgula dos arquivos internos do EPUB a ignorar |
| `--translation_style` | CSS personalizado aplicado aos blocos traduzidos no EPUB |
| `--translation_color` | Atalho de cor CSS para o texto traduzido no EPUB |
| `--retranslate` | Retraduz um intervalo específico de um EPUB já gerado |
| `--plan-dry-run` | Gera e imprime o plano do EPUB (`<livro>_plan.json`) sem traduzir |
| `--plan-classify` | Estratégia de classificação do modo plan (`auto`, `none`, `all`, `model`, `agent`) |
| `--classify-base-url` | Endpoint personalizado para o modelo classificador (`--classify-model`) |
| `--classify-key` | Chave de API dedicada para `--classify-base-url` |
| `--classify-min-confidence` | Limite mínimo de confiança (0 a 1) para classificadores compatíveis com Jev |
| `--plan-min-coverage` | Cobertura mínima exigida no plano EPUB (0 a 1; padrão: `0.5`) |
| `--pdf_layout` | Layout adicional para saída PDF (`none`, `top-bottom`, `side-by-side`, `all`) |
| `--pdf-ocr` | Ativa OCR em páginas de PDF sem camada de texto no fluxo `--to-epub` |
| `--ocr-replace-layer` | Substitui a camada de texto existente do PDF pelo resultado do OCR |
| `--ocr-engine` | Motor de OCR para `--to-epub --pdf-ocr` (`auto`, `ocrmac`, `rapidocr`, `easyocr`, `tesseract`) |
| `--ocr-lang` | Idiomas de leitura do OCR separados por vírgula |
| `--no-formula-images` | Mantém fórmulas como placeholders em vez de recortar imagens no `--to-epub` |
| `--pdf-image-dpi` | Resolução em DPI das figuras extraídas no `--to-epub` (padrão: `200`) |
| `--img-model` | Modelo de visão para revisar papéis de layout de páginas no `--to-epub` |
| `--img-base-url` | Endpoint dedicado para `--img-model` |
| `--img-key` | Chave de API dedicada para `--img-base-url` |
| `--device` | Dispositivo de execução dos modelos locais de PDF (`auto`, `cpu`, `cuda`, `mps`, `xpu`) |
| `--pages` | Seleção de páginas do PDF a extrair no `--to-epub` (ex.: `12-30` ou `1,3,5-7`) |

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

## 📄 Licença

Distribuído sob a licença **MIT**, originalmente outorgada por [yihong0618](https://github.com/yihong0618). Consulte o arquivo [LICENSE](LICENSE) para obter detalhes.

---
<div align="center">
Desenvolvido com carinho para leitura fluida de livros estrangeiros em Português Brasileiro 🇧🇷<br>
Agradecimento especial a <a href="https://github.com/yihong0618">@yihong0618</a> pelo projeto original.
</div>
