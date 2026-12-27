# Changelog

Todas as alterações notáveis deste projeto e deste fork serão documentadas neste arquivo.

O formato é baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/).

---

## [Planejado / Roadmap]
- **Bot de Telegram**: Interface de tradução remota via chat móvel (detalhado em [`bot/ROADMAP.md`](./bot/ROADMAP.md)).
- Notificações nativas do Windows Toast ao concluir a fila de livros.

---

## [pc-1.3.0] - 2026-12-27

### Adicionado
- Campo de proxy (HTTP, HTTPS, SOCKS5 e SOCKS5h) no painel de endpoint personalizado, com validação antes de iniciar (#66, #68).
- Suporte a proxies SOCKS também no executável do Windows (#68).

### Alterado
- Os controles de tags HTML só ficam disponíveis quando a fila tem EPUB (#65, #68).
- Melhorias de validação nos diálogos, incluindo a retradução guiada (#62).

### Infraestrutura
- Download do Pandoc verificado por SHA-256 no CI e atestação de proveniência atualizada para a v4 (#62, #69).

---

## [pc-1.2.0] - 2026-12-24

### Adicionado
- **App portátil para Windows** (`BookConverter.exe`, sem precisar instalar Python). A rota de PDF exige `docling` e não vem no pacote.
- Diálogo de retradução guiada de EPUB, com confirmação antes de descartar e bloqueio nos motores que não suportam.
- Editor de glossário em tabela, seletor de capítulos com filtro e rolagem, prévia do plano sem custo e controles de ajuste avançado.
- Controles de glossário, prompt, Batch API e prévia de amostra na própria janela; preferências salvas.

### Alterado
- Os títulos (`<title>`) do EPUB são capturados e preservados.
- Inspeção de capítulos fora da thread da interface, com cache.
- Progresso de tradução gravado em JSONL incremental.

### Corrigido
- Confirmação antes de descartar edições não salvas (prompt, glossário, capítulos, PDF) e ao remover itens da fila.
- Com um perfil de provedor selecionado, as opções de motor não são mais enviadas junto.
- Saída de erro e retomada das rotas PDF/SRT, tempos limite HTTP e encerramento dos processos da fila.

---

## [Novembro de 2026]

### Adicionado
- **Sincronização com Upstream (v1.3.0 a v1.3.2) & Créditos a @yihong0618**:
  - Incorporação completa dos novos recursos do projeto original [bilingual_book_maker](https://github.com/yihong0618/bilingual_book_maker):
    - **Conversão de PDF para EPUB Fluido (`--to-epub`)**: Gera EPUBs reflowable com capítulos e TOC a partir de PDFs, com suporte a modelos locais (Docling) ou conversão em nuvem via Datalab API (`--pdf-parser datalab`).
    - **Anthropic Message Batches (`--batch-api`)**: Suporte a envios assíncronos em lote para Claude com 50% de desconto no custo de tokens.
    - **Classificador Jev via Cloudflare AI Gateway (`--classify-model jev`)**: Classificação rápida de tags EPUB no modo plan.
    - **Flag `--no-thinking`**: Controle para desligar raciocínio demorado em modelos compatíveis.
    - **Correções de Robustez em Textos Longos**: Fim de quebras falsas por enumerações numéricas `(1)...(2)`, proteção de tags `<sup>`/`<sub>`, autocerramento de tags `<br/>` no EPUB e descarte de code fences espúrios.
- **Seleção Dinâmica de Modelo e Esforço de Raciocínio (Reasoning Effort)**:
  - Adicionada a flag CLI `--effort` / `--reasoning_effort` (`low`, `medium`, `high`, `xhigh`, `max`) no núcleo `make_book.py`.
  - Conectada à rota OpenAI (injetando `reasoning_effort` no `extra_body`) e à rota Codex CLI (injetando `model_reasoning_effort` no daemon do Codex app-server).
  - Controle na GUI (`traduzir_gui.bat`): novos menus suspensos dinâmicos para escolher o modelo e o esforço de raciocínio adaptados a cada motor de IA.
  - Controle nos scripts de terminal: menus interativos numerados em `traduzir.bat`, `traduzir_com_codex.bat` e `traduzir_com_antigravity.bat`.
- **Sincronização Direta com o Google Drive (Pasta `Livros`)**:
  - Upload automático do livro traduzido final diretamente para o Google Drive (pasta `1OVIEEYK-Gl8xNkkU-4sOo-Rwd09UGLm2`) via integração nativa com o `gdrive` CLI.
  - Checkbox na interface gráfica para ativar/desativar upload automático por padrão.
  - Botão `☁️ Enviar para Google Drive` na aba de livros concluídos para reenvio sob demanda de qualquer item do histórico.
  - Prompt interativo pós-tradução no terminal (`traduzir.bat` e `traduzir_com_codex.bat`).

---

## [Outubro de 2026]

### Adicionado
- **Persistência Automática da Fila de Tradução**:
  - A fila de livros agora é mantida mesmo ao fechar e reabrir o aplicativo (salva automaticamente em `.gui_queue.json`).
  - Se o usuário fechar o aplicativo durante uma tradução em andamento, o livro é recarregado com status `⏸ pausado` e seus checkpoints (`.temp.bin`) são preservados para continuar com `⏵ CONTINUAR FILA` (--resume).
  - Atualizações instantâneas de estado ao adicionar livros, remover, limpar ou reordenar na lista.
- **Nova Aba "Livros Concluídos" com Gerenciamento e Histórico**:
  - Interface organizada em abas com `ttk.Notebook`:
    - **📖 Fila de Tradução**: exibe livros pendentes, em andamento ou pausados.
    - **✅ Livros Concluídos**: exibe todos os livros já traduzidos com data/hora de conclusão.
  - Ao terminar a tradução com sucesso, o livro é automaticamente movido da fila ativa para a aba de concluídos.
  - O histórico de livros finalizados é persistido em `.gui_completed.json`.
  - Ações rápidas na aba de Concluídos:
    - `📁 Abrir Pasta`: abre o Explorador de Arquivos do Windows com o arquivo traduzido selecionado.
    - `📖 Abrir Arquivo`: abre o livro imediatamente no leitor de e-books ou aplicativo padrão.
    - `Remover do Histórico` e `Limpar Histórico` (mantendo os livros no disco sem apagá-los).
- **Fechamento Seguro do Aplicativo (`WM_DELETE_WINDOW`)**:
  - Diálogo de confirmação se o aplicativo for fechado enquanto uma tradução estiver em andamento.
  - Envio de sinal de pausa graciosa para salvar o progresso atual antes do encerramento.
- **Limpeza Automática Pós-Tradução com Segurança**:
  - Nova funcionalidade para apagar o arquivo do livro original antigo e todos os documentos intermediários/temporários após a conclusão bem-sucedida da tradução, deixando apenas o livro traduzido na pasta.
  - Funções implementadas: `find_translated_book`, `get_artifacts_to_cleanup` e `cleanup_translation_artifacts`.
  - Arquivos removidos na limpeza:
    - Livro original (`book.epub`, `book.pdf`, etc.);
    - Arquivos de progresso e checkpoint (`.{nome}.temp.bin` e `.{nome}.temp.bin.bak`);
    - Arquivos intermediários de montagem (`{nome}_bilingual_temp.*`);
    - Planos e ledgers gerados (`{nome}_plan.json`, `.{nome}_plan.json`, etc.);
    - Metadados de lote (`batch_files/{nome}*`).
  - **Mecanismos de Segurança Máxima**:
    - A limpeza só é executada se o processo finalizar com código `0` (sucesso).
    - O livro traduzido é estritamente validado: precisa existir fisicamente no disco e possuir tamanho maior que zero bytes (`> 0 bytes`).
    - Nenhuma exclusão ocorre se o processo for pausado, cancelado ou falhar.
    - Imunidade inviolável para todas as saídas traduzidas finais (`{nome}_bilingual.*`, `{nome}_fix.*`, variações em PDF, etc.).
  - **Opção Configurável na Interface Gráfica**:
    - Novo checkbox adicionado nas configurações da interface:
      > `☑ Apagar livro original e arquivos temporários ao concluir (manter só o traduzido)`
    - Ativado por padrão (`value=True`), com possibilidade de ser desmarcado caso o usuário queira reter os arquivos originais.
- **Memória do Último Diretório Selecionado na GUI**:
  - Ao clicar em "+ Adicionar Livros..." e navegar até uma pasta no computador, o caminho escolhido é salvo na sessão e persistido no arquivo `.gui_last_dir.txt`.
  - Nas próximas vezes em que o botão for clicado, o seletor de arquivos abrirá diretamente na mesma pasta em que o usuário estava, eliminando a necessidade de navegar novamente a partir de `test_books`.
- **Exibição Inteligente na Fila**:
  - Ao concluir a tradução e limpar o livro original, a lista da interface gráfica é atualizada de forma thread-safe para exibir o nome do livro traduzido resultante (ex.: `✔ livro_bilingual.epub (concluído)`).
  - Capacidade de retomar a fila (`Continuar Fila`) ignorando com segurança livros já concluídos e excluídos.
- **Testes Automatizados**:
  - Adição de testes unitários em [tests/test_gui_queue.py](tests/test_gui_queue.py) cobrindo localização de livro traduzido, listagem de artefatos de limpeza, exclusão segura, recusa de limpeza quando o arquivo não existe ou é inválido, persistência de pasta e verificação estática da interface.

### Alterado
- **Opção "Apenas tradução (não bilíngue)" Marcada por Padrão**:
  - O checkbox `Apenas tradução (não bilíngue)` (`self.single_var`) agora inicia ativado (`value=True`) por padrão na interface gráfica, gerando o livro traduzido diretamente. O usuário ainda pode desmarcar a opção caso deseje uma edição bilíngue lado a lado.

### Removido
- **Modo Teste na Interface Gráfica**:
  - Removido o checkbox `"Modo Teste (traduz apenas 10 parágrafos...)"` e a variável `self.test_var` da interface visual [tradutor_gui.py](tradutor_gui.py).
  - A interface gráfica agora realiza sempre a tradução completa dos livros adicionados à fila, evitando paradas parciais indesejadas.

---

## [Versão Anterior - Setembro de 2026]

### Adicionado
- Interface gráfica baseada em Tkinter (`tradutor_gui.py` e `traduzir_gui.bat`).
- Fila de tradução de múltiplos livros em sequência.
- Leitura de porcentagem e barra de progresso em tempo real a partir da saída do tqdm.
- Suporte a pausa graciosa (`CTRL_BREAK_EVENT`) e retomada a partir de checkpoints salvos (`--resume`).
- Suporte nativo ao idioma Português Brasileiro (`pt-br`).
- Integração com Codex CLI, Antigravity CLI (`bbm-plan`), Gemini, OpenAI, Claude e Google Tradutor gratuito.
- Scripts facilitadores de inicialização rápida para Windows (`traduzir.bat`, `traduzir_com_codex.bat`, `traduzir_com_antigravity.bat`).
- Guia passo a passo completo [`COMO_USAR.md`](COMO_USAR.md).
