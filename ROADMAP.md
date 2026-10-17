# ROADMAP — bookconverter (fork)

Marcos do fork. O motor de tradução e seu roadmap pertencem ao upstream [yihong0618/bilingual_book_maker](https://github.com/yihong0618/bilingual_book_maker). Datas e conteúdo vêm do `git log`.

Estados: PLANNED, IN_PROGRESS, BLOCKED, DONE.

| Marco | Resultado verificável | Estado | Gate |
|---|---|---|---|
| F1 — Fork para Windows | GUI Tkinter, `traduzir.bat`/`setup.bat`, pt-br, créditos e sincronização com upstream (2026-09-12) | DONE | commits `1bc6685` e anteriores |
| F2 — Codex/Antigravity e retomada | `traduzir_com_codex.bat`, `traduzir_com_antigravity.bat`, skill `bbm-plan`, checkpoint/backup/`--resume` (2026-09-12) | DONE | commits `b8f1d20`, `71469ab`, `1bc6685` |
| F3 — GUI v2 e portabilidade | venv portátil, GUI robusta, fila de livros com pausar/retomar, manual PowerShell (2026-09-24 a 26) | DONE | `tests/test_gui_queue.py`, `tests/test_windows_translation_launchers.py` |
| B1–B5 — Bot de Telegram | Front-end de chat para o motor (`bot/ROADMAP.md`, Fases 1–5) | PLANNED | gate de cada fase em `bot/ROADMAP.md` |

## Marco ativo — B1 (Bot de Telegram, Fase 1)

| ID | Item | Estado | Evidência exigida |
|---|---|---|---|
| B1 | Esqueleto do bot: `bot/telegram_bot.py`, `requirements-bot.txt`, `.env.example`, `setup_bot.bat`, `/start`, receber arquivo em `books/`, trava por `chat_id` | PLANNED (aguarda Rafael decidir quando começar) | bot responde só ao `chat_id` configurado e salva o arquivo recebido; teste automatizado da trava |

Detalhe das fases, decisões e reaproveitamento de código: [`bot/ROADMAP.md`](bot/ROADMAP.md).
