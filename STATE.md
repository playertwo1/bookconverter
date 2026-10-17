# STATE — ponto de retomada

Qualquer agente deve conseguir retomar só com este arquivo + a seção ativa do `ROADMAP.md`, sem a conversa anterior. Curto: o que não for estado atual sai daqui.

**Atualizado:** 2026-10-17 · **Marco ativo:** B1 — esqueleto do bot de Telegram · **Estado:** PLANNED (aguardando Rafael)

## O que funciona hoje (confirmado no código)
- Motor do upstream (`make_book.py`, `book_maker/`), sincronizado pela última vez em 2026-09-24 (merge de `upstream/main`).
- GUI `tradutor_gui.py` (fila de livros, progresso, pausar/retomar) e launchers `traduzir*.bat`, `setup.bat`.
- Rotas Codex CLI e Antigravity CLI (`agy --prompt-interactive`, skill `.agents/skills/bbm-plan`); rota OpenAI com modelo padrão `gpt-6-luna` e `reasoning_effort=high`.
- Retomada: detecção de checkpoint, backup e `--resume` nos scripts e na GUI.

## Última atividade
- ID / commit: `8c79114` (2026-09-26) — manual completo de instalação/uso via PowerShell no README; antes, `bd5a792` (roadmap do bot).
- Resultado real: documentação; código do bot ainda não escrito.
- Testes executados: NOT_RUN nesta sessão de padronização (2026-10-17, só documentação).
- Evidência: `git log`.

## Próxima ação
- B1 — combinar com Rafael o início da Fase 1 do bot (`bot/ROADMAP.md` → Fase 1).

## Bloqueios e aprovações humanas
- O início do bot depende de Rafael ("a combinar quando o Rafael quiser começar", `bot/ROADMAP.md`).
- Serviço Windows via NSSM só com autorização explícita (instalação de software).

## Divergências entre roadmap e implementação
- `README.md` linha ~607 usa chaves duplas como documentação legítima de chaves literais no prompt; o verificador do ideias_standard acusa isso como placeholder. O texto é do upstream e não foi alterado para não gerar conflito de merge.
- O pacote usa versão por SCM (`[tool.pdm.version] source = "scm"`) e o repositório não tem tags; os números do `CHANGELOG.md` (0.x.y) são do fork, atribuídos na padronização com as datas dos commits.
