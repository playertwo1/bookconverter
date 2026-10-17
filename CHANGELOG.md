# Changelog — bookconverter (fork)

Mudanças próprias deste fork, mais recente primeiro, com cabeçalhos `## X.Y.Z — AAAA-MM-DD` (ideias_standard). O fork não tinha changelog nem tags: as entradas foram reconstruídas do `git log` e os números 0.x.y foram atribuídos na padronização (2026-10-17) com as datas dos commits. Mudanças do motor estão no histórico do upstream [yihong0618/bilingual_book_maker](https://github.com/yihong0618/bilingual_book_maker).

## 0.3.0 — 2026-09-26

### Adicionado
- GUI: fila de vários livros, progresso por livro e pausar/retomar (`d8e4fc8`).
- Roadmap do bot de Telegram em `bot/ROADMAP.md` (`bd5a792`).
- README: manual completo de instalação e uso via PowerShell (`8c79114`).

### Alterado
- Modelo padrão da rota OpenAI de `gpt-5.6-luna` para `gpt-6-luna` (`3b1f8e7`) e `reasoning_effort=high` por padrão (`62bbd10`).

### Corrigido
- Windows: Antigravity chamado com `agy --prompt-interactive`; path do teste de provider (`492facb`).

## 0.2.0 — 2026-09-25

### Corrigido
- Caminhos de venv portáveis nos `.bat` e `COMO_USAR.md` atualizado (`4f83af3`, 2026-09-24).
- `traduzir_gui` mais robusto, mostrando erros (`6c7e702`).

### Adicionado
- README: passo a passo de instalação no Windows (`036e5af`).
- Merge de `upstream/main` (`53c5c96`, 2026-09-24).

## 0.1.0 — 2026-09-12

### Adicionado
- Interface gráfica e utilitários de tradução em pt-br (GUI Tkinter, `traduzir.bat`, `setup.bat`).
- Créditos ao projeto original e instruções de sincronização com o upstream.
- Integração com Antigravity CLI (`agy`) e skill `bbm-plan`; launchers `traduzir_com_antigravity.bat` e `traduzir_com_codex.bat`.
- Detecção automática de checkpoint, backup de segurança e `--resume` em todos os scripts e na GUI.
