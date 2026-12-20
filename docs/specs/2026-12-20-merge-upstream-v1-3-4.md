# Spec: planejar o merge com o original yihong0618/bilingual_book_maker v1.3.4

**Repositório:** \`playertwo1/bookconverter\`  
**Original:** \`yihong0618/bilingual_book_maker\`  
**Tipo:** planejamento (sincronização com o original)  
**Estado:** SPEC (para outra pessoa executar; nenhum merge, código ou workflow foi alterado)  
**Origem:** auditoria do Revisor de PR de 19/12/2026 (item reapresentado de 05/12). Aprovado pelo Rafael em 20/12/2026 com as palavras exatas: «Sim, abrir PR com spec no bookconverter para planejar o merge com o original yihong0618/bilingual_book_maker v1.3.4».  
**Conferido em 20/12/2026:** \`main\` do bookconverter em \`380d313538d438d86a05281f734c942d7787887b\`; \`main\` do original em \`b9340ebcad5ddc3073015ee2bab437cd0729fa56\`; tag \`v1.3.4\` em \`b984177984421d10c1c6d12562c9548b89a167e6\`.  
**Testes:** NOT_RUN (nenhuma suíte de testes foi executada). A única execução foi uma simulação local de merge com \`git merge-tree --write-tree\`, que não altera a árvore de trabalho nem cria commits.

## Objetivo

Definir como trazer para o bookconverter as correções do original até a \`v1.3.4\` (e decidir se entram os 2 commits posteriores), sem perder as customizações do Rafael: GUI em Tk (\`tradutor_gui.py\`, \`book_maker/gui_*.py\`), comandos locais (\`traduzir*.bat\`, \`setup.bat\`), retomada segura, checkpoints JSONL e workflows ajustados.

## Situação atual (evidência)

- \`playertwo1/bookconverter\` é público e o GitHub **não** o marca como fork (\`fork: false\`), mas o histórico é comum: o ancestral em comum com o original é \`e4402b8\` ("feat: Datalab as a --to-epub engine… (#581)", 29/10/2026 20:02 UTC-7).
- Divergência medida com \`git rev-list --left-right --count\`:
  - \`origin/main...upstream/main\`: **81 à frente / 13 atrás**.
  - \`origin/main...v1.3.4\`: **81 à frente / 11 atrás**.
- **Mudança em relação à auditoria de 19/12:** ela registrou 68 commits à frente. Hoje, 20/12 entre 11:06 e 11:51 (horário de Brasília), entraram na \`main\` os PRs #34, #41, #42, #44 e #45 (e commits internos), levando o total a 81 (60 sem contar merges). A base do plano deve ser reconferida na hora de executar.
- PRs abertos que mexem na GUI: #43 (seletor de capítulos EPUB) e #46 (endpoint personalizado e estilo bilíngue). Os dois tocam \`book_maker/gui_commands.py\`, \`book_maker/gui_state.py\` e \`tradutor_gui.py\`, que o original não tem. Se forem mesclados antes, aumentam a distância, mas não mudam o mapa de conflitos abaixo.
- Última sincronização registrada: \`555753c\` (02/11/2026, "chore(merge): sincroniza com upstream v1.3.2"), cujo segundo pai é o próprio \`e4402b8\`.
- A última release do original é a \`v1.3.4\` (publicada em 06/12/2026 00:54, horário de Brasília; notas: "Bug fixes", citando #590 e #593). A \`v1.3.3\` é \`5e40cbc\`.

### Decisão de produto já aceita (não reaberta aqui)

A spec mesclada no PR #2 (\`docs/spec-retomada-segura-epub-pdf.md\`) diz: "Portar seletivamente de v1.3.4, em especial #590 e #593. Revisar patches e licença; **não mesclar o upstream inteiro**", e "Não inclui … sincronização geral do upstream". Parte disso já foi implementada no próprio PR #2: checkpoint atômico com \`book_maker/atomic.py\`, porte do #590 (lote truncado vai para a escada), retomada de bundle PDF → EPUB com outro provedor e estados "Pausado"/"Trecho incompleto" na fila da GUI. Esta spec **planeja** as opções e recomenda a que respeita essa decisão. Trocar para um merge completo exigiria uma decisão nova e explícita do Rafael.

## Mapa dos commits do original

| # | Commit | Data (autor) | Assunto | Arquivos principais | Já coberto no bookconverter? |
|---|---|---|---|---|---|
| 1 | \`eb4db4a\` | 21/11 | fix(epub): generate navigation for books with only an NCX | \`loader/epub_loader.py\`, \`loader/helper.py\`, \`tests/test_epub_generated_navigation.py\` | Não encontrado: \`resolve_ncx_toc\` e \`reading_start\` não existem no bookconverter |
| 2 | \`bf19b4a\` | 23/11 | fix(epub): trim the generated navigation's path handling | idem | Não encontrado |
| 3 | \`60bf21e\` | 23/11 | fix(epub): resolve the NCX of the book being rebuilt | idem | Não encontrado |
| 4 | \`a1cd56c\` | 23/11 | ci: run the 45-book EPUB corpus gate (#585) | \`.github/workflows/make_test_ebook.yaml\`, \`tests/epub3-samples-20230704.sha256\`, \`tests/test_corpus_epub_samples.py\` | Não (workflow) |
| 5 | \`046743e\` | 24/11 | fix(epub): keep bilingual navigation targets unique (#583) | \`loader/helper.py\`, \`tests/test_epub_anchor_targets.py\` | Não encontrado em \`helper.py\`; o bookconverter alterou \`pipeline/epub_bilingual_nav.py\` (PRs #4 e #27), então é preciso comparar o comportamento |
| 6 | \`47ebff8\` | 23/11 | fix(epub): generate navigation for books with only an NCX (#584, #586) | \`loader/helper.py\` | Não encontrado |
| 7 | \`fef72d0\` | 24/11 | fix(epub): write a book whose table of contents is empty (#588) | \`loader/epub_loader.py\`, \`loader/helper.py\` | Não encontrado |
| 8 | \`aed40c7\` | 24/11 | ci: verify the cached epubcheck zip on every run (#587) | \`.github/workflows/make_test_ebook.yaml\` | Não (workflow) |
| 9 | \`5e40cbc\` = **v1.3.3** | 25/11 | feat(prompt): the built-in prompt is prompt_template.json's pair; CI translates offline (#589) | 43 arquivos, incluindo \`prompt_template.json\`, \`translator/base_translator.py\`, \`docker.yaml\`, \`make_test_ebook.yaml\` | **Muda comportamento:** o prompt padrão passa de "accurate, faithful, and fluent" para "faithful and fluent", e a identidade de retomada ganha versão. O bookconverter mantém o texto antigo. A spec do PR #2 proíbe trocar o prompt padrão junto com a correção |
| 10 | \`86b8816\` | 26/11 | fix(openai): send a cut-off structured batch to the ladder, not the retry (#590) | \`translator/chatgptapi_translator.py\`, \`tests/test_chatgptapi_translator.py\` | **Sim, portado** no PR #2 (ver \`docs/spec-retomada-segura-epub-pdf.md\`, "Estado da implementação", item 2) |
| 11 | \`b984177\` = **v1.3.4** | 02/12 | fix: resume, refusals, keys and reuse on every route; --to-epub continues on another endpoint (#593) | **190 arquivos**, +17.059/−5.515: quase todo \`book_maker/\`, 3 workflows, docs en/zh, muitos testes | **Parcial:** retomada de bundle com outro endpoint, recusa de 4xx, checkpoint atômico e reexportação sem chave já foram portados no PR #2. O resto (retomada em TXT/SRT/PDF legado, \`compat.py\`, \`request_retry.py\`, \`files.py\`, \`zh_punctuation.py\`, reestruturação do \`cli.py\`, identidade de bundle v2) precisa de comparação item a item |
| 12 | \`9ea27d8\` | 08/12 | fix(epub): escape Rich markup in translation output (#595) | \`loader/epub_loader.py\`, \`tests/conftest.py\` e testes | **Não:** no bookconverter, \`epub_loader.py:2904\` ainda imprime \`[bold green]{t}[/bold green]\` sem \`escape(t)\` |
| 13 | \`b9340eb\` | 14/12 | fix(translator): refuse targets Caiyun and TranSmart cannot translate into (#597) | \`translator/caiyun_translator.py\`, \`translator/tencent_transmart_translator.py\`, docs machine-args, \`tests/test_language_tag_and_name.py\` | Não verificado em detalhe; os dois tradutores foram alterados pelo bookconverter no PR #31 |

Os commits 1 a 11 vão de \`e4402b8\` até a \`v1.3.4\`; os commits 12 e 13 são os 2 posteriores, na \`main\` do original.

### Alvo: tag \`v1.3.4\` ou \`main\` do original?

A simulação de merge deu **exatamente os mesmos 31 arquivos em conflito e os mesmos 91 trechos** mirando \`v1.3.4\` e mirando \`upstream/main\`. Os 2 commits posteriores não acrescentam conflito. Recomendação: usar a \`main\` do original (\`b9340eb\`) como referência de conteúdo, porque inclui a \`v1.3.4\` e mais duas correções pequenas (#595, que falta no bookconverter, e #597), mas **registrar na mensagem/PR que a base funcional é a v1.3.4**. Se o Rafael preferir ficar estritamente na tag, os dois commits podem ser avaliados depois, um a um.

## Arquivos tocados pelos dois lados

- O original alterou 204 arquivos desde \`e4402b8\` (202 até a \`v1.3.4\`); o bookconverter alterou 144.
- **74 arquivos** foram alterados pelos dois lados (73 até a \`v1.3.4\`; a diferença é \`tests/test_language_tag_and_name.py\`, tocado pelo #597).
- Desses 74, **31 dão conflito de conteúdo** e 43 são mesclados automaticamente. Os 43 mesclados automaticamente ainda precisam de revisão manual, porque a mescla textual pode juntar mudanças incompatíveis (por exemplo, \`translator/claude_batch.py\`, alterado hoje pelo PR #42, e \`endpoints.py\`).

Arquivos alterados pelos dois lados e mesclados automaticamente: \`.agents/skills/bbm-plan/references/providers.md\`, \`README-CN.md\`, \`book_maker/classifier.py\`, \`book_maker/codex_client.py\`, \`book_maker/endpoints.py\`, \`book_maker/pipeline/bundle.py\`, \`book_maker/pipeline/datalab.py\`, \`book_maker/pipeline/docling_parser.py\`, \`book_maker/pipeline/pdf_common.py\`, \`book_maker/pipeline/pdf_figures.py\`, \`book_maker/provider_loader.py\`, \`book_maker/session_context.py\`, \`book_maker/translator/capabilities.py\`, \`book_maker/translator/claude_batch.py\`, \`book_maker/translator/codex_translator.py\`, \`book_maker/translator/qwen_translator.py\`, \`tests/hermetic/sitecustomize.py\`, \`tests/test_batch_groups_and_markers.py\`, \`tests/test_bundle_pipeline.py\`, \`tests/test_cli.py\`, \`tests/test_cli_documentation.py\`, \`tests/test_codex_client.py\`, \`tests/test_corpus_epub_samples.py\`, \`tests/test_docling_adapter.py\`, \`tests/test_endpoints.py\`, \`tests/test_epubcheck.py\`, \`tests/test_flag_compat.py\`, \`tests/test_font_obfuscation.py\`, \`tests/test_integration.py\`, \`tests/test_language_tag_and_name.py\` (só contra a \`main\`), \`tests/test_legacy_cli.py\`, \`tests/test_loader_compat_guards.py\`, \`tests/test_pdf_figures.py\`, \`tests/test_pdf_ocr_engine.py\`, \`tests/test_pdf_to_epub_cli.py\`, \`tests/test_plan_auto.py\`, \`tests/test_prompt_capture_server.py\`, \`tests/test_structured_classify.py\`, \`tests/test_translate_with_backoff.py\`, \`tests/test_translation_identity_sidecar.py\`, \`tests/test_translation_metadata.py\`, \`tests/test_translation_plan.py\`, \`tools/docs_to_wiki.py\`.

## Mapa de conflitos prováveis (simulação \`git merge-tree\`, 20/12/2026)

31 arquivos, 91 trechos de conflito, iguais para \`v1.3.4\` e \`upstream/main\`. "Trecho" conta marcadores \`<<<<<<<\`; "linhas" soma as linhas dentro dos blocos de conflito, dos dois lados.

| Arquivo | Trechos | Linhas | Commits do bookconverter / do original no arquivo | Observação |
|---|---|---|---|---|
| \`book_maker/loader/epub_loader.py\` | 17 | 615 | 9 / 6 | Maior conflito. O bookconverter tem checkpoints delta JSONL (\`delta_path\`, PRs #35 e #37) e checkpoint atômico via \`atomic.py\`; o original tem navegação NCX, \`--resume\` com modo do progresso e checkpoints atômicos via \`files.py\` |
| \`book_maker/pipeline/translate.py\` | 11 | 261 | 3 / 2 | Retomada de bundle PDF → EPUB portada no PR #2; identidade de bundle v2 do #593 |
| \`book_maker/loader/pdf_loader.py\` | 8 | 175 | 4 / 1 | Checkpoints JSONL do PDF (PR #38) |
| \`book_maker/translator/chatgptapi_translator.py\` | 8 | 145 | 2 / 3 | #590 já portado; risco de duplicar a lógica da escada |
| \`book_maker/cli.py\` | 5 | 329 | 10 / 1 | O original reestruturou o \`cli.py\` no #593 (3.850 → 2.138 linhas, movendo endpoint/chaves para \`endpoints.py\` e compatibilidade para \`compat.py\`); o bookconverter tem 3.860 linhas com opções próprias (ex.: \`--effort\`) |
| \`book_maker/pipeline/epub_export.py\` | 5 | 428 | 4 / 1 | Exportação bilíngue e tipografia do bookconverter (PR #4) |
| \`book_maker/loader/md_loader.py\` | 4 | 57 | 2 / 1 | |
| \`.github/workflows/make_test_ebook.yaml\` | 4 | 45 | 1 / 4 | Workflow; ver seção de escopo \`workflow\` |
| \`book_maker/loader/srt_loader.py\` | 3 | 97 | 3 / 1 | |
| \`.github/workflows/docker.yaml\` | 3 | 38 | 1 / 2 | Workflow |
| \`book_maker/translator/base_translator.py\` | 2 | 109 | 2 / 2 | \`IncompleteTranslation\` do PR #2; \`BUILTIN_PROMPT\` do #589 |
| \`.github/workflows/release.yaml\` | 1 | 32 | 2 / 1 | Workflow |
| \`README.md\` | 1 | 747 | 13 / 2 | O bookconverter reescreveu o README em português (manual PowerShell, GUI); o bloco em conflito vai da linha 89 à 835 |
| \`book_maker/loader/base_loader.py\` | 1 | 143 | 3 / 1 | |
| \`book_maker/pipeline/messages.py\` | 1 | 13 | 2 / 1 | |
| \`book_maker/pipeline/preflight.py\` | 1 | 35 | 3 / 1 | |
| \`book_maker/pipeline/reading_edition.py\` | 1 | 5 | 2 / 1 | |
| \`book_maker/pipeline/to_epub.py\` | 1 | 11 | 1 / 1 | |
| \`book_maker/translator/caiyun_translator.py\` | 1 | 33 | 2 / 2 | #597 |
| \`book_maker/translator/deepl_translator.py\` | 1 | 36 | 3 / 1 | |
| \`book_maker/translator/gemini_translator.py\` | 1 | 41 | 2 / 2 | |
| \`book_maker/translator/tencent_transmart_translator.py\` | 1 | 15 | 2 / 2 | #597 |
| \`docs/en/cmd.md\` | 1 | 6 | 5 / 2 | |
| \`tests/test_chatgptapi_translator.py\` | 1 | 300 | 5 / 2 | |
| \`tests/test_claude_message_batches.py\` | 1 | 413 | 1 / 2 | |
| \`tests/test_epub_loader_correctness.py\` | 2 | 25 | 3 / 2 | |
| \`tests/test_epub_nav.py\` | 1 | 7 | 2 / 1 | |
| \`tests/test_pdf_loader.py\` | 1 | 667 | 4 / 1 | |
| \`tests/test_reading_edition_parallel.py\` | 1 | 6 | 1 / 1 | |
| \`tests/test_srt_loader.py\` | 1 | 196 | 2 / 1 | |
| \`tools/pdf_to_book.py\` | 1 | 358 | 1 / 1 | |

Sem conflito direto, mas relevantes:
- O original **adiciona** 30 arquivos que o bookconverter não tem (\`compat.py\`, \`files.py\`, \`request_retry.py\`, \`prompt_options.py\`, \`zh_punctuation.py\`, \`loader/plain_progress.py\`, \`pipeline/cli.py\`, \`pipeline/pdf_furniture.py\`, \`translator/contributions.py\`, \`tests/conftest.py\` etc.). Entram limpos, mas \`files.py\` duplica o papel de \`book_maker/atomic.py\` do bookconverter.
- O original **apaga** \`tests/test_qwen_rate_limit.py\`, que o bookconverter não alterou.
- Os arquivos exclusivos do bookconverter (GUI, \`.bat\`, \`pdf_epub_job.py\`, \`run_status.py\`, \`atomic.py\`, \`cli_metadata.py\`) não são tocados pelo original. O risco para eles é indireto: a GUI chama \`make_book.py\` com \`--resume\` e \`--plan-dry-run\` (\`book_maker/gui_commands.py:101,165,262-265\`) e \`python -m book_maker.pipeline.pdf_convert\`, e importa \`parse_prompt_arg\` de \`book_maker.cli\` (\`gui_state.py:33\`). Mudanças de flags, de formato de checkpoint ou da estrutura do \`cli.py\` podem quebrar a GUI sem conflito de texto.

## Estratégias

### A. Merge completo com revisão (não recomendado agora)
\`git merge upstream/main\` numa branch própria, resolvendo os 31 arquivos e revisando os 43 mesclados automaticamente. Traz tudo, inclusive a troca do prompt padrão (#589) e a reestruturação do \`cli.py\` (#593). Custo alto (91 trechos, vários com centenas de linhas), risco de perder checkpoints JSONL, retomada segura e comportamento da GUI, e contraria a decisão aceita no PR #2 ("não mesclar o upstream inteiro").

### B. Porte seletivo das correções relevantes, mantendo as customizações (recomendado)
Comparar cada commit do original com o que o bookconverter já tem e trazer só o que falta, adaptado ao código atual:
1. Navegação EPUB (#583, #584, #586, #588 e os 3 commits de NCX anteriores): avaliar se \`pipeline/epub_nav.py\`/\`epub_bilingual_nav.py\` do bookconverter já resolvem os mesmos casos; portar o que faltar, com os testes \`test_epub_generated_navigation.py\` e \`test_epub_anchor_targets.py\`.
2. #595: aplicar \`escape()\` na saída Rich da tradução em \`epub_loader.py\` (falta hoje).
3. #597: recusar destinos que Caiyun e TranSmart não traduzem, se ainda não houver tratamento equivalente.
4. #593: listar item a item o que o PR #2 já portou e o que falta (retomada em TXT/SRT/PDF legado, recusas antes da extração, verificação do arquivo exportado), sem trazer a reestruturação do \`cli.py\` nem a identidade v2 sem necessidade.
5. #590: já portado; só conferir equivalência.
6. #589: **não** trocar o prompt padrão sem decisão do Rafael.
7. CI (#585, #587) e workflows: tratar junto com a spec de limpeza dos workflows herdados, não aqui.

Cada item vira um commit pequeno, com teste próprio, numa branch de trabalho revisada antes de qualquer PR de código.

## Escopo \`workflow\`

Os commits do original \`a1cd56c\` (#585), \`aed40c7\` (#587), \`5e40cbc\` (#589) e \`b984177\` (#593) alteram \`.github/workflows/docker.yaml\`, \`make_test_ebook.yaml\` e \`release.yaml\`. O bookconverter também alterou esses três (PR #5, "ci: harden workflows…") e \`docs.yaml\`. Os três workflows dão conflito (8 trechos somados).

- Um push que cria ou altera arquivos em \`.github/workflows/\` exige o escopo \`workflow\` no token OAuth (ou a permissão "Workflows" num token fine-grained). Sem ele, o push do merge ou de qualquer porte que mexa em workflow é recusado pelo GitHub.
- O token usado nesta verificação tem os escopos \`delete_repo, gist, read:org, repo\`, **sem \`workflow\`**. Portanto, pela credencial atual, sincronizar pela API ou enviar um merge que altere workflows falharia. Qualquer mudança de escopo ou de credencial depende do Rafael.
- Relação com a spec de limpeza dos workflows herdados (Docker e release PyPI), também aprovada em 20/12: as duas mexem nos mesmos arquivos de workflow. A ordem recomendada é decidir primeiro a limpeza dos workflows e só depois trazer mudanças de CI do original, para não resolver os mesmos conflitos duas vezes. Hoje, no bookconverter, o workflow "CI" passa em push na \`main\` (\`380d313\`) e "Build and Publish Docker Image" falha em push na \`main\`.

## Critérios de aceite

1. Existe uma lista item a item dos 13 commits do original, cada um marcado como "já coberto", "portar", "não portar" (com motivo) ou "depende de decisão", conferida contra o código do bookconverter.
2. As customizações do bookconverter continuam funcionando: GUI (\`tradutor_gui.py\`, \`gui_commands.py\`, \`gui_dialogs.py\`, \`gui_state.py\`), \`traduzir*.bat\`, \`setup.bat\`, checkpoints JSONL do EPUB e do PDF, retomada segura do PR #2 e estados da fila.
3. O prompt padrão não muda sem decisão explícita do Rafael.
4. Checkpoints e bundles já existentes continuam retomáveis, ou há instrução clara de recuperação, sem apagar progresso.
5. Nenhuma mudança em \`.github/workflows/\` entra sem alinhar com a spec de limpeza dos workflows e sem credencial com escopo \`workflow\` autorizada pelo Rafael.
6. Nada é enviado, mesclado ou publicado sem aprovação explícita do Rafael.

## Plano de validação

Estado: **NOT_RUN**. Nada abaixo foi executado; só a simulação \`git merge-tree\` foi feita.

1. Reconferir a divergência (\`git fetch upstream --tags\`; \`git rev-list --left-right --count origin/main...upstream/main\`) e repetir \`git merge-tree --write-tree origin/main upstream/main\` para atualizar o mapa de conflitos, já que a \`main\` mudou hoje e os PRs #43 e #46 estão abertos.
2. Rodar a suíte Python do bookconverter antes de qualquer mudança, para ter a linha de base (\`pytest\`, com provedores falsos, sem chaves nem cobrança).
3. Para cada porte: teste que falha antes e passa depois (navegação NCX, sumário vazio, âncoras bilíngues duplicadas, marcação Rich na saída, destino recusado por Caiyun/TranSmart).
4. Rodar de novo a suíte inteira e os testes da GUI (\`tests/test_gui_*.py\`), e conferir que \`make_book.py --help\` mantém \`--resume\` e \`--plan-dry-run\` usados pela GUI.
5. Conferir os workflows resultantes e o resultado de "CI" e "Build and Publish Docker Image" no PR.
6. Teste manual no Windows com um EPUB e um PDF sintéticos pelo fluxo real da GUI: PENDING_HUMAN.

## Fora do escopo

Implementar o merge ou os portes, alterar código ou workflows, mudar credenciais ou escopos, mesclar PRs e publicar releases.
