# PROJECT — bookconverter

Contrato de visão. Atualize quando o projeto nasce e quando a visão muda; o resto (marcos, estado) fica em `ROADMAP.md` e `STATE.md`. Resumo da nota do fork no `README.md`, do `COMO_USAR.md` e do `bot/ROADMAP.md`.

## Problema
Traduzir livros (epub, pdf, txt, md, srt) para português brasileiro com IA, no Windows, sem precisar dominar a linha de comando do `bilingual_book_maker`.

## Para quem
Uso pessoal de Rafael, em qualquer computador Windows onde o repositório for clonado.

## MVP — até três fluxos que entregam valor
1. Traduzir um livro com 1 clique ou arrastando o arquivo sobre um `.bat` (Codex CLI, Antigravity CLI ou API).
2. Interface gráfica (`traduzir_gui.bat` / `tradutor_gui.py`) com fila de vários livros, porcentagem por livro e pausar/continuar.
3. Retomar uma tradução interrompida (detecção de checkpoint, backup e `--resume`).

## Fora do MVP (escrito para não voltar escondido)
- App de celular nativo; hospedagem em nuvem; multiusuário (também fora do bot, `bot/ROADMAP.md`).
- Reescrever o motor de tradução do upstream.

## Restrições
- Plataforma/ambiente: Python 3.10+, Windows (scripts `.bat`, Tkinter); motor `make_book.py` / `book_maker/` do upstream.
- Dados sensíveis e privacidade: chaves de API e tokens só em `.env`; livros podem ter direitos autorais e não são versionados.
- Custos, licenças, integrações obrigatórias: fork de [yihong0618/bilingual_book_maker](https://github.com/yihong0618/bilingual_book_maker) (`LICENSE`, `disclaimer.md`); rotas Codex/Antigravity usam as assinaturas do próprio usuário.

## Como saberemos que funcionou
Um livro de teste traduzido de ponta a ponta pela GUI e pelos `.bat`, e `pytest -q` e `black . --check` verdes (CI `make_test_ebook.yaml`).

## Autoridade de produto
Rafael.

## Alternativas consideradas
Para o acesso remoto, bot de Telegram em vez de app de celular nativo (decisão de 27/09/2026 em `bot/ROADMAP.md`).
