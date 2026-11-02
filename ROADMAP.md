# Roadmap do Projeto

Planejamento estratégico de recursos, melhorias e evolução para o **Bookconverter / Bilingual Book Maker**.

---

## 👑 Reconhecimento & Créditos

Este repositório ([playertwo1/bookconverter](https://github.com/playertwo1/bookconverter)) é um fork mantido ativamente a partir do projeto original [**bilingual_book_maker**](https://github.com/yihong0618/bilingual_book_maker), criado e arquitetado por [**@yihong0618**](https://github.com/yihong0618).

Todas as capacidades centrais de particionamento de texto, algoritmos de leitura de EPUB/PDF, prompts literários, integração de batch da Anthropic e conversão de PDF para EPUB via Docling/Datalab foram idealizadas e desenvolvidas por [yihong0618](https://github.com/yihong0618) e seus colaboradores de código aberto. A documentação completa de arquitetura upstream pode ser consultada na [Wiki Oficial do Projeto](https://github.com/yihong0618/bilingual_book_maker/wiki).

---

## 🗺️ Roadmap da Interface Gráfica (`traduzir_gui.bat`) & Scripts Windows

Abaixo está o planejamento de etapas para expor visualmente na GUI e nos scripts de lote as novas funcionalidades do motor central upstream:

### 📑 Fase 1: Suporte Completo a PDF para EPUB Fluido (`--to-epub`)
* **Objetivo:** Permitir que usuários convertam livros técnicos, artigos e manuais em PDF diretamente para EPUBs reflowable responsivos através de cliques na interface.
* **Planejamento na GUI (`tradutor_gui.py`):**
  - **Detecção Automática:** Ao adicionar um arquivo com extensão `.pdf` à fila, exibir automaticamente opções contextuais de PDF.
  - **Checkbox:** `☑ Gerar EPUB fluido com capítulos e TOC (--to-epub)` (marcado por padrão para PDFs).
  - **Combobox de Motor de PDF:**
    - `Datalab API (Nuvem / Sem necessidade de GPU / Leve)` (`--pdf-parser datalab`, usando `DATALAB_API_KEY`);
    - `Docling Local (Modelos locais no PC)` (`--pdf-parser docling`).
  - **Opção de OCR:** Checkbox `☑ Ativar OCR para páginas escaneadas (--pdf-ocr)`.
* **Planejamento nos Scripts BAT (`traduzir.bat`):**
  - Prompt interativo ao selecionar um arquivo `.pdf`: perguntar se deseja gerar EPUB fluido (`--to-epub`) e qual o parser preferido.

---

### 🏷️ Fase 2: Seleção de Classificador de Tags EPUB (Modo Plan)
* **Objetivo:** Oferecer escolha de classificador inteligente de tags para filtrar cabeçalhos, notas e números de página antes da tradução de EPUBs.
* **Planejamento na GUI:**
  - Novo seletor na aba de Configurações:
    - `Automático (Padrão)`
    - `Jev Classifier (Cloudflare AI Gateway rápido)` (`--classify-model jev`)
    - `Agente Interativo (Antigravity / Codex)` (`--plan-classify agent`)
  - Slider ou campo numérico de confiança mínima (`--classify-min-confidence`, padrão `0.95`).

---

### 💰 Fase 3: Economia de 50% via Anthropic Batch API (`--batch-api`)
* **Objetivo:** Permitir que traduções volumosas com Claude utilizem a fila assíncrona da Anthropic com 50% de desconto no custo de tokens.
* **Planejamento na GUI:**
  - Quando a ferramenta selecionada for `Claude (Anthropic API Key)`:
    - Exibir o checkbox: `☑ Usar Message Batches da Anthropic (50% de desconto / Entrega assíncrona)`.
  - Exibição de status específico na barra de progresso: `Aguardando processamento do lote na nuvem...`.

---

### 🧠 Fase 4: Controle de Raciocínio (`--no-thinking`)
* **Objetivo:** Permitir que o usuário opte por desativar o raciocínio longo em modelos compatíveis quando desejar apenas tradução direta e veloz.
* **Planejamento na GUI:**
  - Adicionar a opção `Desativar raciocínio (Fast / No-Thinking)` no menu de Esforço de Raciocínio, enviando a flag `--no-thinking`.

---

### 🔔 Fase 5: Notificações do Windows & Ações Pós-Fila
* **Objetivo:** Proporcionar uma experiência desktop fluida durante traduções de longa duração.
* **Planejamento:**
  - Notificação nativa via Windows Toast ao concluir a fila de livros.
  - Checkbox opcional: `[ ] Suspender computador ao terminar a fila`.

---

## 📌 Histórico de Entregas Realizadas

### ✅ Envio Automático para Google Drive (Pasta `Livros`)
- Integração direta via utilitário `gdrive` CLI para upload seguro na nuvem por ID de pasta (`1OVIEEYK-Gl8xNkkU-4sOo-Rwd09UGLm2`).
- Checkbox nativo na GUI (`traduzir_gui.bat`) e botão manual na aba de livros concluídos.
- Confirmação de envio ao término da tradução no terminal (`traduzir.bat` e `traduzir_com_codex.bat`).
- **Status:** Concluído (Novembro de 2026).

### ✅ Seleção Dinâmica de Modelo e Esforço de Raciocínio (`Reasoning Effort`)
- Flag CLI `--effort` (`low`, `medium`, `high`, `max`) adicionada ao motor central.
- Comboboxes dinâmicos de modelo e esforço na interface visual (`tradutor_gui.py`).
- Menus numéricos interativos nos launchers `.bat` do Windows.
- **Status:** Concluído (Novembro de 2026).

### ✅ Fila Persistente e Limpeza Segura
- Preservação da fila entre reinicializações do app (`.gui_queue.json`).
- Aba dedicada de Livros Concluídos (`.gui_completed.json`).
- Limpeza automática de arquivos intermediários e livro antigo pós-tradução mantendo apenas o arquivo pronto.
- **Status:** Concluído (Outubro/Novembro de 2026).

---

## 📱 Outras Frentes

### Bot de Telegram como Front-end Alternativo
- **Objetivo:** Permitir enviar arquivos diretamente pelo Telegram no celular para serem processados na máquina local.
- **Documento detalhado:** Consulte [`bot/ROADMAP.md`](./bot/ROADMAP.md).
- **Status:** Planejado para implementação futura.
