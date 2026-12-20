# Spec: limpar ou ajustar os workflows herdados de Docker e release PyPI

- Repositório: `playertwo1/bookconverter` (fork de `yihong0618/bilingual_book_maker`)
- Base analisada: `main` em `380d313538d438d86a05281f734c942d7787887b` (20/12/2026 11:51 BRT)
- Origem: auditoria de 19/12/2026 (item reapresentado de 05/12), aprovada por Rafael em 20/12/2026: "Sim, abrir PR com spec no bookconverter para limpar ou ajustar os workflows herdados de Docker e release PyPI".
- Tipo: apenas especificação. Este PR não altera nem apaga nenhum workflow. A implementação fica para outra pessoa, em outro PR, depois da decisão de Rafael sobre as opções abaixo.
- Testes: **NOT_RUN**. Nenhum workflow, teste ou build foi executado para esta spec; os dados vêm da leitura dos arquivos e do histórico de execuções do GitHub Actions (`gh run list` / `gh run view`).

## 1. Situação atual

Há 4 workflows em `.github/workflows/`:

| Arquivo | Nome no Actions | Dispara em | Situação observada |
|---|---|---|---|
| `make_test_ebook.yaml` | CI | push na `main`, PR para `main`, `workflow_dispatch` | Passa nos pushes recentes da `main` (último: 20/12 11:51 BRT, sucesso) |
| `docs.yaml` | Publish docs | push na `main` quando mudam `docs/**`, `mkdocs.yml`, READMEs, `tools/docs_to_wiki.py` ou o próprio arquivo; `workflow_dispatch` | Últimas 2 execuções (17/12) com sucesso |
| `docker.yaml` | Build and Publish Docker Image | push na `main`, push de **qualquer** tag (`"*"`), PR para `main`, `workflow_dispatch` | Falha em todo push na `main`; em PR passa (não publica) |
| `release.yaml` | Release PyPI | push de **qualquer** tag (`"*"`) | Falhou em todas as 3 tags existentes: `pc-1.0.0`, `pc-1.1.0` (07/12) e `v1.2.0` (17/12 18:11 BRT) |

O repositório é público e a CI roda normalmente; não há bloqueio de cobrança do Actions aqui.

### 1.1 `docker.yaml` (herdado)

- Publica três imagens no GitHub Container Registry: `ghcr.io/playertwo1/bookconverter` (`core`, `pdf` e `pdf-cuda`), com permissão `packages: write` (linhas 52, 143, 160 e 244).
- Fora de PR, os jobs de build enviam a imagem por digest e os jobs "Publish core (core, latest, basic)", "Publish pdf" e "Publish pdf-cuda" escrevem as tags no registro (linhas 153-258). Só depois disso roda o `smoke` (linhas 259-262).
- Na última execução em push na `main` (20/12 11:51 BRT, run 50639919382): "Publish core", "Publish pdf" e "Publish pdf-cuda" terminaram com **sucesso**, e então "Smoke pdf (amd64)", "Smoke pdf (arm64)" e "Smoke pdf-cuda (amd64)" falharam com `AssertionError: no translation in the EPUB` (passo `--to-epub`). Resultado: a cada push na `main`, imagens que não passam no próprio smoke são publicadas no registro, inclusive as tags móveis `latest`, `pdf` e `pdf-cuda`, e o workflow termina em falha.
- Na tag `v1.2.0` (17/12 18:11 BRT, run 50158596279) aconteceu o mesmo: as três publicações com sucesso e os smokes das imagens pdf com falha.
- Histórico de pushes na `main`: 33 falhas, 12 sucessos e 2 cancelados. O último sucesso foi em 26/09/2026; as falhas aparecem a partir de 07/12/2026 (antes de 17/12).
- Em PRs o workflow passa, porque em PR as imagens são só construídas, sem login nem push no registro, e o smoke não roda.
- Não foi possível listar os pacotes do registro com a credencial atual (falta o escopo `read:packages`), então a quantidade de imagens publicadas não foi conferida.

### 1.2 `release.yaml` (herdado)

- Roda em qualquer tag, monta `sdist`/wheel do pacote `bbook-maker` (o nome do pacote do projeto original, `pyproject.toml:2`), gera checksums, cria atestação de proveniência e tenta publicar no PyPI com `pypa/gh-action-pypi-publish@release/v1` (trusted publishing via OIDC, com `secrets.PYPI_API_TOKEN` como alternativa).
- Na tag `v1.2.0`: `##[error]Trusted publishing exchange failure`, que indica configuração de trusted publisher ausente ou diferente neste fork. O `bookconverter` não é dono do pacote do projeto original no PyPI e não há indício de que publique lá.
- Efeito colateral: qualquer tag nova do fork, inclusive as tags próprias `pc-*` usadas nas releases do GitHub ("BookConvert PC 1.0.0" e "1.1.0"), dispara esse workflow e falha.

### 1.3 `docs.yaml`

- Não publica no GitHub Pages. O repositório tem `has_pages: false` e a API de Pages responde 404. O workflow valida a documentação com `mkdocs build --strict` e, se existir a wiki do repositório, sincroniza as páginas para `<repo>.wiki.git`.
- Nas duas últimas execuções (17/12), o log mostra `playertwo1/bookconverter has no wiki yet; create its first page to publish the docs there.`, e os passos de checkout da wiki, geração e push foram pulados. Ou seja, hoje ele funciona só como verificação da documentação.
- `mkdocs.yml` aponta por padrão para o site e o repositório do projeto original (`yihong0618.github.io/bilingual_book_maker`), o que só importa se a wiki ou um site forem publicados.

## 2. Proposta

### 2.1 Manter

- **`make_test_ebook.yaml` (CI): manter como está.** É a verificação que passa e protege `main` e PRs.
- **`docs.yaml`: manter como verificação da documentação**, salvo decisão contrária de Rafael. Ele passa, não publica nada hoje e pega links e navegação quebrados com `--strict`. Se Rafael não usa nem pretende usar a wiki, pode ser renomeado para deixar claro que é só checagem, ou restrito a `workflow_dispatch`; isso é opcional e não faz parte do problema principal.

### 2.2 Desativar, remover ou restringir

**`docker.yaml`** (objetivo: parar de publicar imagens e de falhar em todo push na `main`):

- Opção A (recomendada, reversível): restringir os gatilhos a `workflow_dispatch` apenas, removendo `push` (`main` e tags) e `pull_request`. O arquivo fica no repositório para uso manual futuro, mas nada roda nem publica sozinho.
- Opção B: remover o arquivo (e, se ninguém usa, avaliar o `Dockerfile` em outro PR).
- Opção C: desativar o workflow pela interface do GitHub (Actions → workflow → Disable workflow). Não mexe em arquivo e é reversível, mas não fica registrado no código.
- Não recomendado como solução isolada: só corrigir o smoke. Isso mantém a publicação automática de imagens do fork no registro, que não parece ser um objetivo do `bookconverter`. Se Rafael quiser continuar publicando imagens, aí sim o smoke precisa ser corrigido e a publicação deveria acontecer só depois do smoke passar ou só em tags de release.

**`release.yaml`** (objetivo: não tentar publicar no PyPI do projeto original a cada tag):

- Opção A (recomendada): restringir a `workflow_dispatch`, para guardar o passo de build, checksums e proveniência caso um dia seja útil gerar artefatos manualmente.
- Opção B: remover o arquivo.
- Opção C: desativar pela interface do GitHub.
- Não é objetivo desta spec configurar publicação no PyPI. Se Rafael quiser publicar um pacote próprio, isso seria outro trabalho, com nome de pacote próprio e configuração de trusted publishing.

## 3. Aviso importante: escopo `workflow`

Qualquer commit que crie, altere ou apague arquivo em `.github/workflows/` só é aceito pelo GitHub se quem der push tiver o escopo **`workflow`** no token (ou a permissão equivalente em GitHub App/SSH conforme o caso).

A credencial `gh` usada hoje na máquina tem os escopos `delete_repo`, `gist`, `read:org` e `repo`, **sem `workflow`**. Por isso o PR de implementação precisa ser enviado por alguém com esse escopo (por exemplo, depois de `gh auth refresh -s workflow`, feito pelo próprio Rafael), ou a desativação pode ser feita pela interface (Opção C), que não exige push.

Este PR de spec só adiciona um arquivo em `docs/specs/` e não mexe em workflows.

## 4. Critérios de aceite

1. Depois da mudança, um push na `main` não dispara "Build and Publish Docker Image" nem publica imagem no GHCR.
2. Depois da mudança, criar ou enviar uma tag (por exemplo, `pc-*` ou `v*`) não dispara "Release PyPI" nem "Build and Publish Docker Image".
3. "CI" continua rodando e passando em push na `main` e em PRs para `main`.
4. "Publish docs" continua funcionando como hoje, a menos que Rafael decida outra coisa.
5. Se a opção escolhida for restringir a `workflow_dispatch`, a execução manual continua possível pela aba Actions.
6. Nenhum outro arquivo além dos workflows escolhidos é alterado, exceto documentação que cite esses workflows, se houver.
7. O PR de implementação é enviado por credencial com escopo `workflow`, ou a desativação é feita pela interface.

## 5. Plano de verificação

1. Antes: registrar o estado atual com `gh run list -R playertwo1/bookconverter --limit 20` (já mostra Docker em falha nos pushes da `main`).
2. No PR de implementação: conferir o diff e confirmar que só `.github/workflows/docker.yaml` e/ou `.github/workflows/release.yaml` mudaram, e que os gatilhos restantes são só `workflow_dispatch` (ou que os arquivos foram removidos).
3. Validar a sintaxe dos workflows alterados (por exemplo, `actionlint`, se disponível). **NOT_RUN** nesta spec.
4. Depois do merge na `main` (com autorização de Rafael): observar o próximo push na `main` e confirmar com `gh run list` que só "CI" (e "Publish docs", se os caminhos mudaram) rodou, sem "Build and Publish Docker Image".
5. Se uma tag for criada depois (decisão de Rafael), confirmar que nem "Release PyPI" nem "Build and Publish Docker Image" rodaram.
6. Opcional: conferir no GHCR que as tags `latest`, `pdf` e `pdf-cuda` deixaram de ser atualizadas, e decidir se imagens já publicadas devem ser apagadas (decisão separada de Rafael).

## 6. Riscos

- **Perda de publicação de imagens:** se alguém usa as imagens do GHCR do fork, a publicação automática para. Mitigação: opção `workflow_dispatch`, que permite publicar manualmente.
- **Imagens já publicadas e não validadas:** as imagens publicadas antes da falha do smoke continuam no registro com as tags móveis, embora não tenham passado no smoke. Limpeza é decisão separada.
- **Volta de workflows do original:** um merge futuro com `yihong0618/bilingual_book_maker` (há spec separada para planejar esse merge) pode trazer de volta os gatilhos originais de `docker.yaml` e `release.yaml`. O plano de merge deve tratar esses arquivos explicitamente.
- **Escopo `workflow`:** sem ele, o push do PR de implementação é recusado pelo GitHub.
- **Tags próprias:** enquanto `release.yaml` e `docker.yaml` reagirem a qualquer tag, cada release `pc-*` nova gera execuções com falha.
- **`docs.yaml`:** se a wiki for criada no futuro, ele passa a escrever nela; isso é comportamento herdado e deve ser confirmado com Rafael se ele quiser usar a wiki.

## 7. Decisões pendentes para Rafael

1. `docker.yaml`: restringir a `workflow_dispatch` (recomendado), remover ou desativar pela interface.
2. `release.yaml`: restringir a `workflow_dispatch` (recomendado), remover ou desativar pela interface.
3. `docs.yaml`: manter como está (recomendado) ou ajustar.
4. Quem fará o push da implementação, já que é preciso escopo `workflow`.
