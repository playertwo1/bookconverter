# AGENTS.md — bookconverter

Regras para qualquer agente (Claude, Codex, Antigravity). Curto de propósito; detalhes nas fontes abaixo.

## Fontes de verdade
- `STATE.md` — onde paramos e a próxima ação. **Comece por aqui.**
- `ROADMAP.md` — marcos do fork; bot de Telegram em `bot/ROADMAP.md`.
- `PROJECT.md` — problema, MVP e fora de escopo.
- `README.md` (nota do fork + manual Windows/PowerShell) e `COMO_USAR.md` — uso. `docs/` — documentação do upstream.

## Este repositório é um fork
- Base: [yihong0618/bilingual_book_maker](https://github.com/yihong0618/bilingual_book_maker) (licença em `LICENSE`). Atualizações chegam por `git merge upstream/main` (passo a passo na nota do `README.md`).
- Mudanças próprias ficam de preferência em arquivos do fork (`tradutor_gui.py`, `*.bat`, `COMO_USAR.md`, `bot/`, `.agents/skills/`). Evite reescrever arquivos do upstream: isso gera conflito no próximo merge.
- Alguns testes leem o `README.md`, `README-CN.md` e `docs/cmd.md` (`tests/test_cli_documentation.py`, `tests/test_windows_translation_launchers.py`). Ao mexer nesses arquivos, rode os testes.

## Comandos
- Instalar: `setup.bat` (Windows) ou `pip install -r requirements.txt`.
- Rodar: `traduzir_gui.bat`, `traduzir.bat`, `traduzir_com_codex.bat`, `traduzir_com_antigravity.bat` ou `python make_book.py --book_name <livro> ...`.
- Verificar (igual ao CI `make_test_ebook.yaml`): `black . --check` e `pytest -q`.

## Regras
1. Leia o pedido e o trecho mínimo do código afetado; preserve alterações existentes.
2. Não invente comandos, flags, modelos ou resultados: confirme no código e nos testes.
3. Teste de regressão antes de mudar comportamento.
4. Chaves de API e tokens só em `.env` ou variáveis de ambiente; nunca no Git. Livros e traduções (`books/`) não são versionados.
5. Ao encerrar sessão relevante, atualize `STATE.md` e `CHANGELOG.md` (`## X.Y.Z — AAAA-MM-DD`).

## Git
- `CLAUDE.md` só importa este arquivo (`@AGENTS.md`).
- Nunca force push nem reescreva histórico (o fork recebe merges do upstream).
