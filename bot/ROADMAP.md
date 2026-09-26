# Roadmap — Bot de Telegram para o Bookconverter

> Front-end de chat para o motor de tradução já existente (`make_book.py`).
> O bot roda localmente (PC do Rafael, ou qualquer máquina onde o repo for
> clonado) e reaproveita 100% do motor de tradução e da lógica de fila já
> validada na GUI v2 (`tradutor_gui.py`).

## Decisões já tomadas (27/09/2026)

- **Interface:** bot de Telegram, não app de celular nativo — mais simples,
  reaproveita o motor existente sem reescrever nada pesado.
- **Portabilidade:** o bot vive numa pasta própria `bot/` no repositório,
  com seu próprio `requirements-bot.txt` e um script de setup, para ser
  instalável em qualquer máquina que clone o repo.
- **Pastas de trabalho:** `books/` para os livros recebidos/baixados,
  `book_trad/` para as traduções prontas. Ambas com conteúdo no
  `.gitignore` (livros podem ter direitos autorais; só a estrutura da
  pasta é versionada via `.gitkeep`).
- **Idioma:** fixo em `pt-br` por enquanto (língua nativa do Rafael) — o
  teclado inline não pergunta idioma, só o motor de tradução.
- **Sem arquivo bilíngue:** usa a flag `--single_translate` que já existe
  no `make_book.py` — produz só a tradução, sem o texto original ao lado.
- **Segurança:** o bot só responde ao `chat_id` do Rafael (evita que
  terceiros descubram o bot e gastem a cota de API dele). Token do bot e
  chaves de API ficam em `.env`, nunca commitado.
- **Serviço persistente (MVP):** `.bat` + Agendador de Tarefas do Windows
  (nativo, sem instalar nada), disparando no logon. Upgrade futuro opcional
  para serviço Windows de verdade via NSSM (ferramenta de terceiros — só
  com autorização explícita, é instalação de software).

## Fases

### Fase 1 — Esqueleto do bot
- Pasta `bot/` no repo: `telegram_bot.py`, `requirements-bot.txt`, `.env.example`
- `setup_bot.bat`: cria venv próprio do bot, instala dependências, copia
  `.env.example` → `.env` se não existir
- Comandos básicos: `/start` (confirma que o bot está de pé), recebe um
  arquivo (epub/pdf/txt/md/srt) e salva em `books/`
- Trava de segurança: só responde ao `chat_id` configurado no `.env`

### Fase 2 — Escolha de motor via teclado inline
- Ao receber um livro, o bot pergunta com botões: Codex CLI / OpenAI /
  Gemini / Antigravity / Google Grátis (idioma já fixo em pt-br, não pergunta)
- Reaproveita `build_translate_command()` (já existe em `tradutor_gui.py`,
  função pura testada) — extrai para um módulo compartilhado se fizer
  sentido, para não duplicar lógica entre GUI e bot
- Monta o comando com `--single_translate` sempre ativo

### Fase 3 — Fila e progresso
- Reaproveita a estrutura de fila da GUI v2 (`book_queue`, status por
  livro) — um livro por vez, múltiplos livros enfileirados se o Rafael
  mandar vários antes do anterior terminar
- Progresso: reaproveita `parse_progress_percent()` (lê a saída tqdm do
  `make_book.py`) e edita a mensagem do Telegram periodicamente
  (`edit_message_text`) com algo como "Livro 1/3 — 45%"
- Botões inline de Pausar/Cancelar durante a tradução, reaproveitando o
  mecanismo de `CTRL_BREAK_EVENT` já implementado na GUI

### Fase 4 — Entrega do resultado
- Ao terminar, o bot envia o arquivo de saída (de `book_trad/`) de volta
  como documento no chat
- Em caso de erro, envia a mensagem relevante sem vazar chave de API

### Fase 5 — Robustez / instalação em outra máquina
- README: seção "Como criar e configurar o bot" — passo a passo de criar
  o bot no @BotFather, pegar o token, descobrir o próprio `chat_id`,
  preencher o `.env`, rodar `setup_bot.bat`
- `.bat` de execução como serviço persistente (Agendador de Tarefas do
  Windows) já pronto no repositório
- Documentar o upgrade opcional para NSSM (serviço Windows real, restart
  automático em crash) como próximo passo, não obrigatório

## Reaproveitamento de código (evitar duplicação)

Funções já escritas e testadas em `tradutor_gui.py` que o bot deve
importar/reaproveitar em vez de reescrever:
- `build_translate_command()` — monta a linha de comando do `make_book.py`
- `parse_progress_percent()` — extrai % da barra tqdm
- `checkpoint_path_for()` — localiza o `.temp.bin` de um livro

Se a duplicação entre GUI e bot ficar grande, extrair essas funções para
um módulo comum (ex. `book_maker_gui_common.py` ou dentro do próprio
`book_maker/`) na Fase 2, antes de crescer mais.

## Fora de escopo por enquanto

- App de celular nativo (Android/iOS)
- Múltiplos idiomas de destino via bot (fixo pt-br)
- Hospedagem em nuvem (o bot roda na máquina local do Rafael)
- Autenticação multiusuário (só o `chat_id` do Rafael)

## Status

Roadmap acordado em 27/09/2026. Nenhum código do bot escrito ainda —
próximo passo é a Fase 1, a combinar quando o Rafael quiser começar.
