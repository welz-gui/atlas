# Roadmap de Implementação — Atlas

Documento vivo. Consolida o **roadmap estratégico** do plano (§9 e §10 de
[`PLANO_DE_IMPLEMENTACAO_v2.md`](PLANO_DE_IMPLEMENTACAO_v2.md)) com o **estado
real do código** e o **caminho de execução** de cada estágio.

- Última atualização: **2026-12-28**
- Base avaliada: `master` em `c437ecc`, espelhada em
  [`welz-gui/atlas`](https://github.com/welz-gui/atlas). O diagnóstico dos
  estágios foi levantado em `7dc50d2` e continua valendo, com as exceções
  registradas abaixo: o **Estágio 6 deixou de ser "nada construído"**, e uma
  auditoria do código levou à série de correções de
  [2026-12-28](#auditoria-do-código-e-correções--2026-12-28).
- **A Fase D está encerrada, exceto pelo D3** — que nunca foi de engenharia.
  Ver o registro adiante.
- Suíte: **725 casos de backend** (eram 199 em `7dc50d2`) e **117 de
  frontend** (14 arquivos: telas de login, conta e usuários, componentes,
  cliente HTTP, datas e fila offline). Dos de backend, 27 só rodam na CI porque
  exigem serviço real: 13 de RLS (Postgres) e 14 de integração (MinIO e
  clamd). Os demais rodam com
  `backend/.venv/Scripts/python -m pytest tests/ -q`.
- **Cinco portões** rodam a cada push e a cada PR
  (`.github/workflows/ci.yml`): suíte de backend, migrations construídas e
  revertidas em Postgres, ciclo de backup e restauração, integração com S3 e
  clamd, e testes e build do frontend.
- Documentos irmãos: [`REVISAO_ADERENCIA_PLANO_v2.md`](REVISAO_ADERENCIA_PLANO_v2.md)
  (diagnóstico do embrião e backlog das Fases A–C)

---

## Como ler este documento

Há **dois eixos**, e confundi-los já custou tempo neste projeto:

| Eixo | O que é | Onde vive |
|---|---|---|
| **Estágios 0–7** | Recorte de **produto e negócio**. Cada um tem um portão comercial. | §9 e §10 do plano |
| **Fases A, B, C, D…** | Recorte de **execução técnica**. Blocos de trabalho de engenharia. | Este documento e a §6 da revisão |

Uma fase técnica pode atravessar estágios, e foi o que aconteceu: a Fase C
entregou peças dos Estágios 2 e 4 enquanto o Estágio 0 sequer começou. Isso não
foi erro de execução — foi consequência de o backlog ter nascido de uma revisão
de código, não de casos reais. Mas precisa estar escrito, porque muda o que
significa "estar pronto".

Cada estágio abaixo traz a mesma estrutura:

1. **Objetivo** — o que o estágio entrega ao cliente
2. **Já existe** — o que está no código hoje, com caminho de arquivo
3. **Falta** — o recorte pendente
4. **Como implementar** — desenho concreto, não intenção
5. **Ferramentas** — o que usar e o que evitar
6. **Observações** — as armadilhas específicas deste estágio
7. **Portão de saída** — critério do §10 do plano
8. **Métricas** — o que instrumentar (§11)

Os estágios distantes (5 a 7) trazem as oito seções, mas com menos densidade:
detalhar implementação a três portões de distância é ficção com aparência de
planejamento. O que está escrito lá é o que já é decidível hoje.

---

## Como trabalhar — worktrees e sincronia

Vale para **toda** alteração deste repositório, inclusive documentação e
correção de uma linha.

### A regra

Nada é desenvolvido em `master`. Cada frente de trabalho nasce em uma **worktree
própria**, com branch própria, e só chega em `master` por **Pull Request
analisado e aprovado**. `master` local existe para uma coisa: ser cópia fiel de
`origin/master`.

O repositório remoto é a fonte da verdade:
[`github.com/welz-gui/atlas`](https://github.com/welz-gui/atlas). Trabalho que
existe só na máquina não existe.

### Abrir uma frente

```bash
git fetch origin
git switch master && git pull --ff-only
git worktree add worktrees/<slug> -b feat/<slug> origin/master
```

O `--ff-only` é proposital: se ele falhar, é porque `master` local divergiu do
remoto, e isso precisa ser resolvido antes — nunca contornado com merge cego.

Convenção de nomes, seguindo os commits já existentes:
`feat/<slug>`, `fix/<slug>`, `docs/<slug>`, `chore/<slug>`. O `<slug>` da
worktree e o da branch são o mesmo, para que `git worktree list` seja legível.

### Manter em dia

Uma worktree que fica dias sem ver `origin/master` produz merge doloroso e, pior,
constrói em cima de premissa vencida. Antes de cada sessão de trabalho:

```bash
git fetch origin
git rebase origin/master        # dentro da worktree
```

Rebase, não merge, enquanto a branch não foi publicada — o histórico de `master`
é linear e os commits são narrativos; um emaranhado de merges o inutiliza. Depois
de a branch estar no remoto e sob revisão, pare de reescrever: aí é merge.

### Toda worktree termina em PR — sem exceção

`master` não recebe commit direto e não recebe merge local. **Toda** worktree
gera um Pull Request em [`welz-gui/atlas`](https://github.com/welz-gui/atlas),
que é onde a análise acontece e onde ela fica registrada. Inclusive
documentação. Inclusive correção de uma linha.

A razão é a mesma que sustenta os invariantes técnicos: o que não passa por
revisão registrada entra sem que ninguém tenha dito que podia entrar. Este
próprio repositório já provou o custo disso — o catálogo semente nasceu com duas
citações legais conflitantes que sobreviveram até uma revisão de código
encontrá-las.

```bash
git push -u origin feat/<slug>     # publica no primeiro commit útil, não no último
gh pr create --base master --fill  # abra o PR cedo, ainda em rascunho se preciso
```

**Publique a branch no primeiro commit útil.** Uma worktree com trabalho não
commitado, ou commitado e não empurrado, é um ponto único de falha que nenhum
backup cobre — e é exatamente o estado em que `worktrees/estagio-0` se encontra
agora.

#### O que o PR precisa carregar

| Item | Por quê |
|---|---|
| **Seção do plano** que a mudança atende (§x.y) | O plano é a referência comum; mudança sem seção é escopo não pactuado |
| **Invariantes tocados** (I1–I14) e como continuam válidos | São a única coisa que a revisão não pode deixar passar |
| **Testes**, com a contagem antes e depois | A suíte só cresce; ver **D0** |
| **Divergência do plano**, se houver, com a razão | O padrão da tabela da Fase C. Divergir é permitido; divergir em silêncio, não |
| **O que ficou de fora** e por quê | Escopo reduzido é decisão legítima; escopo reduzido não declarado é dívida oculta |

#### O que barra um PR na análise

1. Quebra de invariante I1–I14, ainda que o produto peça o contrário;
2. citação legal (`source.article`) preenchida sem conferência do texto oficial;
3. dado simulado alimentando métrica de acurácia;
4. teste removido ou enfraquecido sem justificativa explícita;
5. CI vermelha — qualquer um dos três jobs;
6. commit direto em `master` dentro da branch — indica rebase malfeito;
7. chamada de API no frontend feita com `fetch` cru em vez do helper
   `request()` de `lib/api.ts` — perde o `Authorization` e engole a falha de
   rede, que é o mecanismo do I13;
8. arquivo de rascunho ou depuração na raiz do repositório;
9. mudança de código de produção dentro de um PR que se apresenta como de
   teste. Não é o tamanho que importa: três linhas em `update_project` já
   bastaram para criar `AnalysisRun` a cada renomeação de projeto — ver o
   registro em [#28](https://github.com/welz-gui/atlas/pull/28).

> **A CI é necessária e não é suficiente.** Em 2026-08-10, os 25 PRs
> automáticos abertos contra `master` foram revisados um a um. Todos os treze
> que tocavam `backend/app` passavam nos 199 testes — inclusive um que
> transformava um `404` em `200`, porque nenhum teste cobria aquele caminho. E
> os dois mais perigosos do lote eram de frontend, onde não há teste algum:
> reescreviam `lib/api.ts` com `fetch` cru, devolvendo `[]` e `null` no catch —
> exatamente o defeito que a Fase A removeu. Suíte verde não é revisão; é o
> piso a partir do qual a revisão começa.

#### Na hora de mesclar

**Releia o diff imediatamente antes do merge.** A branch pode ter mudado depois
da revisão — quem abriu o PR pode ter respondido ao comentário, e o que entra é
o que está na branch agora, não o que você leu ontem.

Isso não é zelo teórico. Em **2026-08-12**, ao mesclar o lote de PRs
automáticos, dezesseis foram mesclados por script sem releitura. **Quatro
haviam mudado** desde a revisão: o autor tinha implementado exatamente as
sugestões dos comentários. Os quatro melhoraram — o que é sorte, não método. A
mesma cegueira teria mesclado um diff pior com a mesma facilidade.

E um defeito passou:

| Commit | O que a mensagem diz | O que o commit faz |
|---|---|---|
| `2691e96` | "materializa as páginas antes do join" | **Nada** — commit vazio. O PR havia sido esvaziado pelo autor, que concordou que a mudança não valia; o script mesclou assim mesmo |
| `0237c1f` | "restringe métodos e headers em produção" | Acrescenta `expose_headers`. Não restringe nada — o assunto foi escrito a partir do diff **original** do PR, que havia sido substituído |

Os dois ficam onde estão. Reescrever `master` já publicado custa mais que dois
assuntos imprecisos, e contrariaria a própria regra de não reescrever histórico
publicado. Ficam **registrados aqui**, que é o tratamento que este projeto dá ao
que não pode ser desfeito: o erro não some, fica legível.

Do episódio saem duas regras:

1. reler o diff imediatamente antes do merge;
2. **escrever o assunto do squash a partir do diff que está sendo mesclado**,
   nunca a partir da leitura anterior nem do título do PR.

#### Depois do merge

```bash
git switch master && git pull --ff-only
git worktree remove worktrees/<slug>
git branch -d feat/<slug>
git fetch --prune
```

Worktree cuja branch já foi mesclada e continua no disco é fonte de retrabalho:
alguém volta nela, edita, e constrói sobre código que `master` já superou.

### Sincronia — o que precisa ser verdade sempre

| Invariante de processo | Como verificar |
|---|---|
| `master` local == `origin/master` | `git status` diz *up to date*, sem commits à frente |
| Nenhum commit nasce em `master` | `git log origin/master..master` vazio |
| Toda worktree tem branch publicada | `git worktree list` cruzado com `git branch -vv` (sem `[gone]` nem branch sem upstream) |
| **Toda worktree ativa tem PR aberto** | `gh pr list --state open` cobre toda branch de `git worktree list` |
| Nenhuma worktree com trabalho solto ao fim do dia | `git -C worktrees/<slug> status --short` limpo, ou commit + push |
| Nenhuma worktree sobrevive ao merge da sua branch | `gh pr list --state merged` sem correspondência em `git worktree list` |
| `worktrees/` fora do versionamento | está no `.gitignore` |

Essas cinco linhas são o equivalente de processo aos invariantes técnicos: se uma
delas falhar, pare e conserte antes de continuar a construir.

### Estado atual das worktrees

| Worktree | Branch | PR | Situação |
|---|---|---|---|
| `worktrees/w-u` | `docs/roadmap-estado-atual` | — | 🟨 A frente que trouxe esta atualização. |

Manter esta tabela atualizada é parte de abrir e de fechar uma frente.

> **Duas vezes neste projeto uma frente de trabalho apareceu não commitada no
> working tree do `master`** — o coletor regulatório em 12/08 e a hierarquia de
> jurisdição em 13/08. Nas duas, o `master` local ficou impedido de avançar até
> alguém mover o trabalho para uma worktree, e nas duas o trabalho existia
> apenas em disco, sem backup que o cobrisse.
>
> Não é repreensão a ninguém: é a razão de a primeira linha da tabela de
> sincronia ser "nenhum commit nasce em `master`". O custo aparece depois, e
> recai sobre quem for atualizar o repositório.

---

## Estado atual em uma página

**Backend** (FastAPI + SQLAlchemy 2.0 + Alembic, 725 testes; RLS ativa, MFA
por TOTP, log em JSON com correlação e sondas de vida e prontidão):

```
app/
├── ai/            provider (none|anthropic), retrieval (RAG lexical),
│                  schemas (structured outputs), service (grounding + proveniência)
├── api/v1/        auth, projects, regulatory, catalog, protocol, documents,
│                  jobs, plan, daily_log, ai, portal, metrics, privacy, health
├── core/          config, database, security (argon2id + matriz de permissões),
│                  mfa, tenant, secrets, logging
├── models/        20 tabelas — ver abaixo
├── regulatory/    catalog (Rule, RuleState, motor puro), importer, data/*.yaml
├── services/      storage, antivirus, retention, privacy, metrics, pdf_parser,
│                  regulatory_engine, pdf_report_generator, report_builder,
│                  project_versions, daily_log_signature
└── workers/       queue (inline|redis), tasks, worker
```

**Tabelas**: `organizations`, `users`, `mfa_recovery_codes`, `projects`,
`project_clients`, `project_versions`,
`documents`, `regulatory_documents`, `regulatory_rules`,
`rule_validation_events`, `analysis_runs`, `validation_records`,
`protocol_processes`, `protocol_requirements`, `protocol_events`,
`ai_interactions`, `job_records`, `eap_items`, `task_items`, `daily_logs`.

**Frontend** (Next.js 16 App Router + React 19 + TypeScript + Tailwind +
TanStack Query): `/login`, `/`, `/projects`, `/approvals`, `/catalog`,
`/protocol`, `/documents`, `/plan`, `/daily-log`, `/ai`, `/portal`, `/users` e
`/account`. PWA com service worker e fila offline. 117 testes em 14 arquivos;
das telas, só login, conta e usuários têm cobertura própria.

**Acesso** — o papel `client` fica restrito ao portal e vê só as obras a que foi
vinculado. O catálogo regulatório é um só para todas as organizações, e só o
papel `curator` o altera (concedido no servidor, por `grant_curator.py`).

**Mapa dos estágios:**

| Estágio | Situação | Bloqueado por |
|---|---|---|
| 0 — Concierge | ⬜ Não iniciado | — |
| 1 — Copiloto de Aprovação | 🟨 Código completo, não liberável | **Só o catálogo não conferido** — a RLS foi ativada no D1 |
| 2 — Núcleo operacional | 🟨 ~60% construído | Uso em obra real; fotos e inspeções |
| 3 — Custos e campo nativo | ⬜ Nada | Portão 2 |
| 4 — Copiloto de IA | 🟨 ~30% construído | Portão 3 |
| 5 — BIM | ⬜ Nada | Portão 4 → 5 |
| 6 — Expansão regulatória | 🟨 **Coletor construído**, fora de ordem | Portão 5 → 6 — atravessado, ver abaixo |
| 7 — Preditiva | ⬜ Nada | Portão 6 → 7 — **não existe no plano**, ver adiante |

> ### O Estágio 6 foi construído antes do portão
>
> Entre 12 e 14 de agosto de 2026, quatro entregas de Estágio 6 entraram em
> `master`: o coletor de normas (#40), a conformidade com `robots.txt` (#41), a
> correção da allowlist (#42) e a hierarquia de jurisdição com escopo nacional
> (#43). São **quatro portões à frente** do estágio corrente.
>
> Fica registrado sem julgamento e sem apagar: o código é bom, respeita os
> invariantes — o coletor não publica nada, e toda norma nova entra como
> `descoberto` —, e a hierarquia de jurisdição resolve um problema real, o de
> normas nacionais copiadas município a município. Mas o §15.15 do plano
> condiciona desenvolvimento ao Portão 0, e este documento lista *"não pular o
> Estágio 0 de novo"* como último item do que não fazer.
>
> **O que isso custa, concretamente:** o coletor descobre normas que ninguém
> conferiu, e conferir é justamente o que está parado. Um catálogo maior com a
> mesma taxa de validação (zero) não aproxima o Portão 0 → 1 — aumenta a fila
> do D3.
>
> A decisão de seguir assim é legítima e é de quem toca o produto. O papel
> deste parágrafo é impedir que, daqui a seis meses, a pergunta "como fomos
> parar no Estágio 6 sem passar pelo 0" precise de arqueologia.

> **Os portões do plano param em 5 → 6.** O §10 define seis portões (0→1 a
> 5→6) e nada além. Os Estágios 6 e 7 não têm critério de saída escrito. Este
> documento propõe um para cada, marcado como **proposta** — decisão de negócio,
> não de engenharia, e que ninguém precisa tomar hoje.

---

## Invariantes — valem em toda fase, sem exceção

Qualquer implementação futura que quebre um destes itens deve ser rejeitada em
revisão de código, ainda que o produto peça o contrário. Todos têm teste.

| # | Invariante | Onde é sustentado |
|---|---|---|
| I1 | Ausência de dado nunca vira veredicto | `regulatory/catalog.py` → `nao_verificavel` |
| I2 | O sistema não inventa medidas | `services/pdf_parser.py` devolve `null` + aviso |
| I3 | Regras são dado, não código | tabela `regulatory_rules` |
| I4 | Fonte legal única — motor, assistente e IA leem o mesmo catálogo | `regulatory/catalog.py` |
| I5 | Nenhuma alteração silenciosa | `ProjectVersion` imutável; §14.15 do plano |
| I6 | Análises são append-only | `AnalysisRun` + `ValidationRecord` |
| I7 | Regra não validada não vai ao cliente | `is_publishable` (§7.5) |
| I8 | A IA propõe; quem publica é gente | `ai/service.py` → `rascunho_extraido_por_ia` |
| I9 | A IA não cita a lei; aponta para o catálogo | contrato pede `rule_key`, conferido |
| I10 | Ausência de verificação não é aprovação | `antivirus.py` → `nao_verificado` |
| I11 | Expurgo apaga o arquivo, nunca o registro | `retention.py` |
| I12 | Isolamento entre organizações responde 404 | `api/deps.py` |
| I13 | Falha de rede não vira dado | `lib/api.ts` lança `ApiError` |
| I14 | Registro offline não é registro salvo | `lib/offline.ts` → *pendente* |

> **Nota sobre I5 nos módulos futuros.** O §14.15 do plano diz "nenhuma
> alteração silenciosa em orçamento, cronograma ou quantitativos". Hoje o
> invariante existe só para parâmetros de projeto. Ao construir os Estágios 3 e
> 5, ele precisa ser **estendido**, não reinventado: o padrão de
> `ProjectVersion` (linha imutável + hash + motivo + autor) é o modelo a copiar.

---

# Estágio 0 — Concierge

> **Situação: não iniciado. É o gargalo real do projeto.**

### Objetivo

Prestar pré-análise **manual** paga, com projetos reais, para validar disposição
a pagar, extrair as regras que de fato importam e medir a taxa de acerto humana
antes de automatizar.

### Já existe

Nada de operação. Do lado técnico, porém, o Estágio 0 hoje tem uma vantagem que
não tinha no plano original: **a ferramenta de apoio já está pronta**. Um
analista pode cadastrar o empreendimento, versionar parâmetros, rodar o motor,
registrar o protocolo e vincular cada exigência do órgão à regra que deveria
tê-la previsto (`GET /projects/{id}/prediction-accuracy`).

### Falta

Tudo o que é operação: selecionar projetos, cobrar, acompanhar protocolo,
comparar análise contra exigências reais, estruturar as regras usadas.

> ### Registro: a worktree `estagio-0` e o seed que publicava regra
>
> **Resolvido em [#22](https://github.com/welz-gui/atlas/pull/22)** — fica
> registrado porque a armadilha é fácil de rearmar, e porque o padrão vale para
> qualquer script futuro que toque o catálogo.
>
> O commit `a3955a0` trouxe dois scripts de apoio ao Estágio 0. O arquivo de
> semente do catálogo ficou intacto — segue em `0.1.0-em-validacao`, com
> `article: null`. O problema estava no código, o que é pior: um dicionário
> dentro de um script escapa da leitura que um diff de YAML receberia.
>
> `backend/stage0_concierge_seed.py`, na versão original, fazia três coisas ao
> rodar:
>
> 1. escrevia sete números de artigo — `Art. 45`, `Anexo II`, `Art. 48`,
>    `Art. 32`, `Art. 50`, `Art. 88`, `Art. 56` — a partir de um dicionário
>    fixo no código, sem que nenhum texto legal tivesse sido aberto;
> 2. promovia as sete regras a `VIGENTE`, com `validated_by_id` preenchido e
>    `effective_from` em `2026-01-01`;
> 3. gravava um `RuleValidationEvent` por regra, com a nota *"Conferido com
>    &lt;documento&gt; (&lt;artigo&gt;) durante o Estágio 0"*.
>
> O passo 3 era o mais grave. Os dois primeiros produzem dado errado; o terceiro
> produz **trilha de auditoria afirmando que uma pessoa nomeada conferiu a
> lei** — e a trilha é justamente o que o sistema oferece a quem perguntar de
> onde veio um número. Com regra em `vigente` e validador registrado,
> `is_publishable` viraria verdadeiro: laudo e portal do cliente sairiam com
> aquelas citações. Seriam I7 e o §7.5 caindo juntos, por uma porta que o
> próprio §7.5 tranca na interface.
>
> Aquele `Art. 45` é, ainda por cima, exatamente a citação que a Fase A apagou:
> o protótipo divergia entre Plano Diretor Art. 45 e Código de Edificações
> Art. 42, e **nenhum dos dois** havia sido lido no texto oficial.
>
> **A regra que fica.** Nenhum script publica regra — nem seed, nem migration,
> nem fixture. Promover a `vigente` é ato humano, feito na tela `/catalog` por
> quem conferiu o texto legal, e o `RuleValidationEvent` resultante só tem valor
> porque registra uma pessoa que de fato conferiu. Script que grava esse evento
> está forjando trilha de auditoria, qualquer que seja a intenção.
>
> **E a que vale para métrica.** O mesmo script afirmava `was_predicted` a
> partir de um dicionário. Hoje o valor é derivado das `ValidationRecord` da
> análise que o próprio script rodou. A diferença importa: recall afirmado mede
> a nossa expectativa; recall derivado mede o motor. Nenhum dos dois substitui
> exigência que o órgão de fato emitiu — os cenários seguem sendo demonstração
> declarada.
>
> Com o seed corrigido, rodá-lo produz **zero laudo publicável em cinco**, e é
> esse o resultado certo enquanto **D3** não acontecer.
>
> `backend/stage0_report.py` nunca teve o problema: apenas lê, e consolida as
> métricas do §11. É aproveitável em **D5**.

### Decisões que precisam de dono antes de começar

O Estágio 0 é o gargalo declarado e é, hoje, o estágio menos especificado deste
documento. As linhas abaixo não são de engenharia — mas nenhuma linha de código
resolve a falta delas, e sem elas o Portão 0 → 1 vira conversa.

| Decisão | Situação | Sugestão para confirmar ou recusar |
|---|---|---|
| **Quem executa a análise** | ⬜ a definir | Um responsável técnico com habilitação; é a assinatura dele que vai no laudo |
| **Quem confere a lei** | ⬜ a definir | Conferência do texto legal e assessoria jurídica são papéis distintos do de analista — o §13 do plano prevê "especialista normativo" |
| **Preço por análise** | ⬜ a definir | Disposição a pagar é o objetivo declarado do estágio (§9); análise gratuita não mede nada |
| **Janela de execução** | ⬜ a definir | O ciclo é limitado pelo órgão, não por nós: da entrada do protocolo à primeira notificação |
| **Quantos projetos** | 5 a 10 | Definido no plano; abaixo de 5, nenhuma taxa é significativa |
| **Tipologias** | unifamiliar e geminado | As duas do catálogo semente |
| **Município** | Lajeado/RS | §14.2 |

### Como implementar

1. **Selecionar 5 a 10 projetos reais em Lajeado**, de tipologia repetitiva
   (residencial unifamiliar e geminado — as duas do catálogo semente).
2. **Usar o próprio Atlas como ferramenta de trabalho do analista.** Isso muda o
   Estágio 0 em relação ao plano: em vez de planilha, cada análise manual já
   nasce como `AnalysisRun` versionado. O corpus sai estruturado de graça.
3. **Conferir e publicar as regras conforme forem sendo usadas.** A tela
   `/catalog` já exige documento e artigo para publicar. Cada regra publicada
   aqui é uma regra que o Estágio 1 poderá entregar ao cliente.
4. **Registrar toda exigência que o órgão emitir** em
   `POST /protocols/{id}/requirements`, com `linked_rule_key` quando houver
   regra correspondente e `was_predicted` conforme o Atlas tenha ou não
   apontado antes. É isto que transforma recall em medição.
5. **Medir**: tempo por análise, ciclos de notificação, dias até alvará,
   falsos negativos críticos.

### Ferramentas

O Atlas em si. Nada a construir. Se algo faltar durante a operação, isso vira
backlog — e será backlog **derivado de caso real**, que é o ponto do estágio.

### Observações

- **Este estágio não pode ser pulado de novo.** O plano condiciona o
  desenvolvimento a ele (§15.15) e a razão é concreta: as 7 regras hoje no
  catálogo não vieram de nenhum projeto real. A mecânica está madura; o
  conteúdo é suposição.
- **Falso negativo crítico é a métrica que importa.** Precisão alta com um
  bloqueio não detectado é pior que precisão média sem nenhum: o cliente
  protocola confiando e é notificado.
- Não construa mais nada de produto durante este estágio. Se sobrar capacidade
  técnica, use na **Fase D** (dívidas de liberação), descrita adiante.

### Portão de saída (§10 — Portão 0 → 1)

O plano diz: "projetos pagos, recorrência, taxa mínima de previsão e dor
confirmada". *Mínima* precisa de número, senão o portão é atravessado por
convicção. Os valores abaixo são **proposta**, a confirmar ou substituir por
quem decide — mas alguma versão deles precisa existir **antes** do primeiro
projeto, não depois, ou a régua será desenhada em volta do resultado obtido.

| Critério | Proposta | Por quê |
|---|---|---|
| Projetos pagos concluídos | ≥ 5 | Piso do plano; abaixo disso nenhuma taxa é significativa |
| Clientes que voltam com um segundo projeto | ≥ 2 | Recorrência é o sinal de dor real, não a satisfação declarada |
| **Falsos negativos críticos** | **0** | Um bloqueio não detectado derruba o estágio inteiro, qualquer que seja a precisão |
| Recall de bloqueios | ≥ 80% | Das exigências que o órgão emitiu, quantas o Atlas apontou antes |
| Regras publicadas (`vigente`, com artigo e validador) | ≥ 15 | Sete regras não sustentam automação de duas tipologias |
| Exigências do órgão sem regra correspondente | tendência de queda | Se cada projeto novo revela exigência inédita, o domínio ainda não está mapeado |

Todos saem de **`GET /api/v1/metrics`** (D5), que traz uma seção `gate_0_to_1`
comparando o medido contra os limiares acima. Dois comportamentos dali importam
mais que os números:

- **critério não medido é `null`, nunca falso e nunca verdadeiro.** Basta um
  para que `overall` seja `null` — portão não se atravessa por falta de dado;
- **`was_predicted` é derivado da análise**, não informado por quem cadastra a
  exigência. Recall que aceita a palavra de quem preenche mede boa vontade.

O recorte por projeto continua em `GET /projects/{id}/prediction-accuracy`.

### Métricas (§11 — Aprovação)

Ciclos de notificação · dias até alvará · recall de bloqueios · precisão ·
cobertura · não verificáveis · **falsos negativos críticos**.

---

# Estágio 1 — Copiloto de Aprovação + Núcleo Documental

> **Situação: código completo. Não liberável até o catálogo ser conferido.**

### Objetivo

Organizações, usuários, empreendimento, documentos, versões, linha de base,
biblioteca regulatória de Lajeado, regras, checklist, relatório, tramitação,
validação humana, portal básico e QR Code.

### Já existe

| Item do plano | Onde |
|---|---|
| Organizações, usuários, papéis, permissões (§8.1) | `core/security.py`, `api/deps.py` |
| Segundo fator, troca e redefinição de senha, gestão de usuários na tela | `core/mfa.py`, `endpoints/auth.py`, `/account`, `/users` |
| Cadastro de empreendimento completo (§8.2) | `models/domain.py::Project` |
| Gestão documental com versão, hash, QR, bloqueio de obsoleto (§8.3) | `endpoints/documents.py` |
| Pré-análise legal com evidência, fonte, não verificáveis (§8.4) | `services/regulatory_engine.py` |
| Tramitação: protocolo, exigências, prazos, histórico (§8.5) | `endpoints/protocol.py` |
| Controle de versões e linha de base oficial (§8.6, §3.2) | `services/project_versions.py` |
| Catálogo regulatório com estados e vigência (§7.3, §7.4) | `regulatory/catalog.py` |
| Validação humana com responsável identificado (§7.5), pelo papel `curator` | `endpoints/catalog.py` |
| Relatório com ressalvas legais (§12) | `services/pdf_report_generator.py` |
| Portal do cliente (§8.22 — básico), cada cliente só com as suas obras | `endpoints/portal.py` |

### Falta

Um item, e **não é código**:

1. **Conferir o catálogo contra a legislação publicada de Lajeado.** As 7 regras
   estão em `em_validacao` com `source.article: null`. Enquanto isso durar, todo
   laudo sai marcado como uso interno e o portal do cliente omite o resumo de
   conformidade — o sistema já se comporta corretamente; o que falta é o ato
   humano.
2. ~~**Ativar a RLS.**~~ ✅ Feita no D1 (`core/tenant.py`); corrigida em
   dezembro para valer em todas as transações (#373). Exige conectar com papel
   sem `BYPASSRLS` — ver [`OPERACAO.md`](OPERACAO.md).
3. ~~**MFA** (§8.1, §12)~~ ✅ Feito no D2 (`core/mfa.py`), com tela em
   `/account`.

### Como implementar (o que resta)

Nada de código. O ato pendente é o da conferência, na tela `/catalog`, por quem
tiver o papel `curator` e o segundo fator ativo.

### Ferramentas

`pyotp` (TOTP) · Postgres 15+ com PostGIS · Alembic · `pytest` com fixture
Postgres real para os testes de RLS (`testcontainers` ou serviço no CI).

### Observações

- **Não relaxe o `is_publishable` para "destravar" o portal.** A tentação vai
  aparecer na primeira demonstração comercial. O comportamento atual é o
  produto funcionando: ele se recusa a entregar número não conferido.
- O `prediction-accuracy` já existe e devolve `null` quando não há vínculo, em
  vez de estimar. Mantenha assim — recall inventado é pior que recall ausente.
- A migration de RLS falha fechado por desenho: sem `SET LOCAL`, nega tudo.
  Isso vai parecer bug na primeira execução. Não é.

### Portão de saída (§10 — Portão 1 → 2)

Clientes ativos, relatórios aceitos, motor com cobertura mínima e tempo de
análise reduzido.

---

# Estágio 2 — Núcleo operacional

> **Situação: ~60% construído, à frente do cronograma do plano.**

### Objetivo

EAP, tarefas, pendências, diário, fotos, inspeções, PWA, painel diário, portal
do cliente e **uso em obra real**.

### Já existe

| Item | Onde | Observação |
|---|---|---|
| EAP (§8.8) | `models::EAPItem`, `/plan` | Estrutura básica: código, nome, progresso, pai |
| Tarefas (§8.13) | `models::TaskItem`, Kanban em `/plan` | Sem dependências nem recorrência |
| Pendências | `ProtocolRequirement` | Vem da tramitação |
| Diário (§8.12) | `models::DailyLog`, `/daily-log` | Texto, clima, efetivo, ocorrências |
| PWA (§6.2) | `public/sw.js`, `lib/offline.ts` | Fila offline para diário e tarefas; cada pessoa só envia os próprios registros |
| Portal do cliente (§8.22) | `endpoints/portal.py` | Andamento, documentos, tramitação; o cliente vê só as obras vinculadas |

### Falta

| Item | Recorte |
|---|---|
| **Fotos e mídia (§8.14)** | Captura, compressão, classificação por ambiente/serviço, anotação, vínculo com diário e tarefa |
| **Inspeções e qualidade (§8.15)** | Checklists, critérios, tolerâncias, não conformidade, reinspeção, bloqueio controlado |
| **Áudio no diário (§3.7)** | O plano prevê áudio offline; hoje só texto |
| **Painel diário** | Visão de "o que importa hoje" por obra |
| **EAP completa (§8.8)** | Predecessoras, critérios de conclusão, entregáveis, responsáveis |
| **Tarefas completas (§8.13)** | Dependências, evidências, aprovação, recorrência, escalonamento |
| ~~Assinatura do diário (§8.12)~~ | ✅ Feita no D4 — hash do conteúdo, identidade e conferência na leitura |

### Como implementar

**Fotos e mídia** — é onde o storage abstraído da Fase C paga:

```python
class MediaAsset(Base):
    __tablename__ = "media_assets"
    id, organization_id, project_id
    storage_key, storage_backend        # reusa app/services/storage.py
    kind                                # foto | audio | video
    captured_at                         # do EXIF, não do upload
    latitude, longitude                 # do EXIF quando houver
    eap_item_id, task_id, daily_log_id  # vínculos opcionais
    ambiente, servico                   # classificação
    hash_sha256, size_bytes
    antivirus_status                    # mesmo contrato dos documentos
```

Compressão **no cliente** antes do upload (`browser-image-compression` ou
`canvas` puro): uma foto de 12 MP em rede de canteiro não sobe. Guarde a
original e uma miniatura; o portal do cliente serve a miniatura.

**Atenção ao EXIF:** `captured_at` deve vir do metadado da foto, não do momento
do upload — uma foto tirada offline às 9h e enviada às 18h precisa constar como
9h no diário. E **remova GPS antes de servir ao cliente** se a política de
privacidade da obra exigir; guarde no registro interno.

**Inspeções** — o modelo mental é o do catálogo regulatório, e vale reaproveitar
o vocabulário:

```python
class InspectionTemplate(Base):    # checklist versionado, como regra
    id, organization_id, name, version, state   # rascunho | vigente | revogada
class InspectionCriterion(Base):
    template_id, description, tolerance, evidence_required, severity
class Inspection(Base):
    project_id, template_id, template_version, eap_item_id
    inspector_id, performed_at, result           # conforme | nao_conforme | nao_verificavel
class InspectionFinding(Base):
    inspection_id, criterion_id, result, notes, media_asset_ids
    corrected_at, reinspection_id                # cadeia de reinspeção
```

Note o `nao_verificavel` e o `template_version`: são os mesmos princípios I1 e
I5 aplicados à qualidade. Uma inspeção precisa dizer **qual versão do checklist**
foi aplicada, senão a comparação entre inspeções de meses diferentes mente.

**Áudio offline:** `MediaRecorder` grava para IndexedDB; a fila de
`lib/offline.ts` ganha o tipo `media`, com envio por `multipart` e o mesmo
`client_token` de idempotência. Transcrição **não** entra aqui — é Estágio 4.

### Ferramentas

`browser-image-compression` ou canvas · `exifr` (leitura de EXIF no cliente) ·
`MediaRecorder` API · `Pillow` no backend para miniaturas · TanStack Query
(adotado no D8; ver *Busca de dados no frontend*).

### Observações

- **Este estágio só termina com obra real usando diariamente.** Código pronto
  não fecha o Estágio 2; adesão de campo fecha. O plano é explícito no Portão
  2 → 3.
- **Não construa quantitativos nem orçamento aqui**, por mais que a EAP peça.
  É Estágio 3 e depende de portão.
- A fila offline hoje cobre diário e tarefas. Ao adicionar mídia, o volume muda
  de ordem de grandeza — considere limite de tamanho da fila e política de
  descarte **explícita e visível** ao usuário, nunca silenciosa (I14).

### Portão de saída (§10 — Portão 2 → 3)

Obras usando diariamente, adesão de campo, informações úteis e baixa dependência
de planilhas.

### Métricas (§11 — Gestão)

Tempo de diário · adesão · tarefas concluídas · uso de versão vigente ·
planilhas paralelas.

---

# Estágio 3 — Custos, planejamento e campo nativo

> **Situação: nada construído. É o maior estágio do plano.**

### Objetivo

Quantitativos, orçamento, cronograma, compras, fornecedores, financeiro,
contratos, medições, incorporação, app nativo e engine de sincronização.

### Já existe

Nada dos módulos. A base que eles vão usar existe: multiempresa, versionamento,
linha de base, EAP, workers e storage.

### Falta

Módulos §8.9 a §8.11, §8.16 a §8.21, §8.23, §8.26 e §8.27, mais o grafo de
propagação de impacto (§8.7) e o app nativo (§6.3).

> **Três módulos que o §9 do plano não aloca em estágio nenhum** e que este
> roadmap traz para cá, com a razão:
>
> - **§8.7 — Grafo de propagação de impacto.** O §14.12 o chama de módulo
>   central e o §9 só o cita no Estágio 5. Construí-lo lá significaria montar
>   orçamento, cronograma e contratos sem o mecanismo que os mantém coerentes
>   entre si, e depois costurá-lo por cima. Nasce aqui.
> - **§8.23 — Alterações e aditivos.** É a face contratual do grafo: a mesma
>   alteração que propaga impacto técnico vira aditivo de prazo e preço.
>   Separá-los produz dois fluxos de aprovação para o mesmo fato.
> - **§8.27 — Entrega e pós-obra.** Depende de inspeções (§8.15, Estágio 2) e
>   de contratos e medições (§8.20). Entra no **fim** do Estágio 3, e é o
>   candidato natural a ser cortado se o estágio inchar — nenhuma obra chega à
>   entrega antes de o restante estar em uso.
>
> Isso torna o Estágio 3 ainda maior do que o plano já previa. É um custo
> reconhecido, não descoberto depois: o Estágio 3 é o candidato a ser
> subdividido em 3a (quantitativos → orçamento → cronograma → grafo) e 3b
> (suprimentos, contratos, financeiro, incorporação, pós-obra), com portão
> intermediário. Decidir isso ao entrar no estágio, com o Portão 2 já medido.

### Como implementar

**Ordem sugerida** — cada um habilita o seguinte:

```
Quantitativos (§8.9)
    └── Orçamento (§8.10)
            ├── Cronograma (§8.11) ─── físico-financeiro
            ├── Grafo de impacto (§8.7) ── Alterações e aditivos (§8.23)
            ├── Compras (§8.16) ── Fornecedores (§8.17) ── Estoque (§8.18)
            └── Contratos e medições (§8.20) ── Financeiro (§8.19)
                    ├── Incorporação (§8.26)
                    └── Entrega e pós-obra (§8.27)
```

**Quantitativos** — o ponto de atenção é a proveniência, e ela repete o padrão
já usado na extração de PDF:

```python
class Quantity(Base):
    project_version_id                  # SEMPRE amarrado à versão, nunca ao projeto
    eap_item_id, description, unit, amount
    origin        # manual | planilha | ifc | pdf_assistido
    evidence      # memória de cálculo, referência à prancha, elemento IFC
    loss_percent
    validated_by_id, validated_at
```

Um quantitativo sem origem declarada é um número órfão. `origin` não deve ter
valor padrão que esconda ignorância — se veio de planilha, diga planilha.

**Orçamento** — insumos, composições, BDI, curva ABC. Base de preços: SINAPI
como referência inicial (dado público, atualizado mensalmente pela Caixa). Trate
a base de preços **como o catálogo regulatório**: dado versionado com vigência,
não constante em código. A mesma lição, o mesmo modelo.

**Cronograma** — Gantt, CPM, caminho crítico. Implementar CPM próprio é viável e
previsível (grafo acíclico dirigido + passagem para frente/para trás); o que
custa é a interface. Não escreva um Gantt do zero.

**Grafo de propagação de impacto (§8.7)** — este é o módulo que o plano chama de
central (§14.12), e ele nasce **aqui**, não depois:

```
Nós:    elemento de projeto · quantitativo · item de orçamento · atividade
        · compra · contrato · medição · fluxo de caixa
Arestas: automatica | proposta | manual
Fluxo:   detectar alteração → localizar dependências → marcar impactos
         → gerar proposta → calcular deltas → aprovar item a item
         → publicar nova versão
```

**"Aprovar item a item" é o coração e não pode ser abreviado.** Uma alteração de
projeto que recalcule orçamento sozinha viola o §14.15 e o invariante I5. O grafo
propõe; a pessoa aprova; a aprovação publica uma versão nova. Modele a proposta
como entidade (`ImpactProposal`) com estados, exatamente como `RegulatoryRule`.

**App nativo (§6.3)** — só depois de o uso de campo estar validado (Portão 2).
Antes de escrever sincronização artesanal, avaliar **PowerSync**, **ElectricSQL**
ou **WatermelonDB**, como o plano manda em §6.3. Sincronização bidirecional com
resolução de conflito é um problema resolvido; reimplementá-lo consome um
trimestre e produz bugs sutis de perda de dado.

### Ferramentas

**Backend:** `networkx` (grafo de impacto e CPM) · `pandas` (importação de
planilha) · SINAPI como base de preços.
**Frontend:** `frappe-gantt` ou `dhtmlx-gantt` (avaliar licença) · TanStack Table
para planilhas densas · `handsontable` só se a edição tipo-planilha for exigida
(licença comercial).
**Mobile:** Flutter ou React Native/Expo + PowerSync/ElectricSQL/WatermelonDB.

### Observações

- **Este é o estágio onde o produto vira ERP** — e o §2 do plano avisa que
  competir como "mais um ERP de obra" não é a estratégia. Construa o mínimo que
  sustenta a continuidade da linha de base, não a paridade de features.
- **Incorporação (§8.26) foi incluída para atender a Delta** (§14.13). Confirme
  que a demanda continua de pé antes de investir: VGV, patrimônio de afetação,
  distratos e RET são um subsistema inteiro.
- **Não deixe orçamento e cronograma referenciarem o projeto**; devem
  referenciar a **linha de base oficial** (§3.2). É a diferença entre um
  orçamento auditável e um orçamento que ninguém sabe de qual versão saiu.

### Portão de saída (§10 — Portão 3 → 4)

Dados estruturados suficientes, uso recorrente e custo operacional controlado.

### Métricas (§11 — Custos)

Desvio · compras emergenciais · custo comprometido · margem · previsão final.

---

# Estágio 4 — Copiloto de IA

> **Situação: ~30% construído. A infraestrutura está pronta; falta a aplicação.**

### Objetivo

Transcrição, reuniões, RAG, assistente, priorização, comparação de revisões,
extração de tarefas e relatórios.

### Já existe

| Item | Onde |
|---|---|
| Camada multi-provider (§6.8) | `ai/provider.py` — `none` \| `anthropic` |
| Structured outputs validados por Pydantic | `ai/schemas.py` |
| RAG sobre o catálogo | `ai/retrieval.py` (lexical) |
| Cache por hash | `ai/service.py` |
| Registro de proveniência | tabela `ai_interactions` |
| Assistente normativo | `POST /ai/chat` |
| Rascunho de regra por IA | `POST /ai/rule-drafts` (§7.8 Nível 2, parcial) |

### Falta

| Item | Recorte |
|---|---|
| **Transcrição e reuniões (§8.24)** | Gravação, transcrição, resumo, decisões, tarefas, ata |
| **Extração de tarefas** | De ata, de e-mail, de notificação do órgão |
| **Comparação de revisões** | Diff entre versões de projeto e entre pranchas |
| **Priorização / copiloto diário (§8.25)** | Prioridades, atrasos, riscos, recomendações |
| **Roteamento por tarefa (§6.8)** | Modelo barato para classificação, caro para extração |
| **pgvector** | Hoje a recuperação é lexical |
| **OCR** | PDF digitalizado não é extraível |

### Como implementar

**Transcrição** — trabalho de fila, nunca de request. Adicione o tipo em
`workers/tasks.py`:

```python
@register(JobType.TRANSCRICAO)
def transcribe(db, record):
    # áudio vem do storage (MediaAsset), resultado é append-only
```

Provedor: **Whisper** local (`faster-whisper`, roda em CPU aceitavelmente para
português) ou API. A transcrição bruta é dado; o resumo é interpretação. Guarde
os dois separados, com a transcrição imutável — uma ata revisada não pode apagar
o que foi dito.

**Extração de tarefas de ata** — reusa exatamente o padrão de
`extract_rule_drafts`: structured output Pydantic, saída em estado de rascunho,
pessoa aprova. Uma tarefa criada por IA que já nasce atribuída a alguém com
prazo é uma tarefa que ninguém aceitou.

**Comparação de revisões** — dois níveis:
1. **Paramétrico**: já é trivial hoje, `ProjectVersion` guarda tudo. Um diff de
   campos com `content_hash` para provar que a versão não mudou.
2. **Gráfico**: sobreposição de pranchas. `PDF.js` para render, `OpenCV` para
   alinhamento e diferença. Sem promessa de detecção semântica — mostre a
   diferença visual e deixe a leitura com o técnico.

**Roteamento por tarefa (§6.8)** — hoje `AI_MODEL` é uma constante única.
Evolua para mapa por finalidade:

```python
AI_MODELS = {
    "consulta_normativa": "claude-opus-5",     # precisa raciocinar sobre o catálogo
    "classificacao_documento": "claude-haiku-4-5",   # barato, alto volume
    "extracao_de_regra": "claude-opus-5",       # o erro aqui é caro
    "resumo_de_ata": "claude-sonnet-5",
}
```

Meça custo por análise e por obra (§11 — IA) desde a primeira chamada;
`ai_interactions` já guarda tokens de entrada e saída.

**pgvector** — só quando a busca lexical errar de forma medível. O gatilho: taxa
de consultas com `retrieved_rule_keys` vazio mas com regra pertinente no
catálogo. A interface `retrieve()` não muda; troque o corpo.

**OCR** — `ocrmypdf` (que embrulha o Tesseract) como worker. A saída precisa ser
marcada com `origin: ocr` e confiança; texto de OCR alimentando extração de
parâmetro sem essa marca reintroduz o problema que a Fase A resolveu.

### Ferramentas

`faster-whisper` ou API de transcrição · `ocrmypdf` + Tesseract (`por`) ·
`pgvector` + `sentence-transformers` (ou embeddings de API) · `OpenCV` para
sobreposição · `PDF.js` no cliente.

### Observações

- **Os invariantes I8 e I9 valem para todo recurso novo de IA.** Uma tarefa
  extraída de ata nasce como proposta; um resumo de reunião não vira decisão.
- **`ai_interactions` cresce rápido.** Defina retenção para o corpo das
  respostas (`response_json`) mantendo a proveniência — mesmo padrão do §6.6:
  expurga o conteúdo, preserva o registro.
- **Custo é métrica de produto, não de infraestrutura.** Uma análise que custa
  mais que a margem do serviço não é um problema técnico.

### Portão de saída (§10 — Portão 4 → 5)

Demanda real por BIM, disponibilidade de IFC e dados consistentes.

### Métricas (§11 — IA)

Taxa de aceitação · custo por obra · custo por análise · correções humanas ·
tempo economizado.

---

# Estágio 5 — BIM e propagação avançada

> **Situação: nada construído.**

### Objetivo

IFC, visualizador, quantitativos, elementos, grafo de impacto, integração com
orçamento e cronograma, revisão automática proposta.

### Já existe

Nada de BIM. A base que este estágio consome, porém, é toda anterior: storage
abstraído, workers com fila nomeada, `ProjectVersion` como âncora de
proveniência e — se o Estágio 3 tiver sido feito como descrito — o grafo de
impacto com o nó de elemento de projeto já previsto.

### Falta

| Item | Recorte |
|---|---|
| **Extração IFC (§3.6)** | Elementos, GUID estável, quantitativos com semântica |
| **Visualizador** | Conversão para formato de streaming e render no cliente |
| **Vínculo elemento ↔ quantitativo** | Origem `ifc` com validação humana obrigatória |
| **Grafo de impacto a partir do modelo** | O nó de elemento passa a ser origem de aresta |
| **Revisão automática proposta** | Diff entre revisões de modelo → proposta, nunca publicação |
| **DXF (§6.9)** | Caminho aberto via `ezdxf`; DWG segue adiado |

### Como implementar

**Extração IFC** — `IfcOpenShell` em worker. O IFC é o formato preferencial do
§3.6 justamente porque traz o quantitativo com semântica: parede é parede, com
área e material. Extraia elementos para tabela própria (`bim_elements`), com
GUID do IFC como chave estável entre revisões — é o que permite dizer "esta
parede mudou" em vez de "algo mudou".

**Visualizador** — `xeokit` ou `IFC.js` no cliente. Converta para formato de
streaming (xeokit XKT) em worker; não sirva IFC bruto ao navegador.

**Grafo de impacto avançado** — se o grafo do Estágio 3 foi construído
corretamente, aqui é só acrescentar o nó `elemento de projeto` como origem das
arestas. Se não foi, este é o estágio em que a dívida cobra.

**DWG fica adiado** (§6.9) até haver demanda paga e licença adequada. `ezdxf`
cobre DXF, que é o caminho aberto.

### Ferramentas

`IfcOpenShell` · `xeokit` (converter XKT) ou `IFC.js` · `ezdxf` (DXF) ·
`Shapely`, `GDAL`, `PostGIS` para geometria.

### Observações

- **Não prometa quantitativo automático confiável.** Um IFC mal modelado produz
  quantitativo errado com aparência de precisão. Marque `origin: ifc` e exija
  validação humana, como todo o resto (I8).
- Processamento de IFC é pesado: worker dedicado, fila própria
  (`--queue bim`), e limite de tamanho explícito.

### Portão de saída (§10 — Portão 5 → 6)

Método regulatório validado, custo por município conhecido e rede de validação
possível.

### Métricas

O §11 não tem grupo para BIM. Instrumente, no mínimo: obras com IFC disponível ·
taxa de extração bem-sucedida · quantitativos de origem `ifc` corrigidos na
validação humana (é a medida de confiança do modelo) · tempo e custo de
processamento por modelo.

---

# Estágio 6 — Expansão regulatória

> **Situação: coletor construído; monitor e rede de validadores, não.**
> Construído fora de ordem — ver a nota no mapa dos estágios.

### Objetivo

Novos municípios, coleta automática, monitoramento, rede de validadores,
acessibilidade aprofundada, PPCI e novas tipologias.

### Já existe

O **catálogo** (§7.2) e o **validador técnico** (§7.5), da Fase B, e o
**extrator** parcial (§7.8 Nível 2), da Fase C. Em agosto de 2026 entrou também
o **coletor**:

| O que entrou | Onde |
|---|---|
| Descoberta em índices oficiais, com allowlist por fonte | `regulatory/discovery.py` |
| Conformidade com `robots.txt` e intervalo entre buscas | `regulatory/robots.py` |
| Hierarquia territorial `BR` → `BR-UF` → `BR-UF-IBGE` | `regulatory/jurisdiction.py` |
| Catálogo nacional, com a acessibilidade fora de Lajeado | `regulatory/data/br_nacional.yaml` |
| Trabalho em fila e disparo pela tela `/catalog` | `JobType.DESCOBERTA_REGULATORIA` |

Três propriedades que a revisão desses PRs deixou travadas em teste, e que
qualquer evolução do coletor precisa preservar:

- **o coletor não publica nada.** Norma descoberta entra como `descoberto` e
  continua dependendo de conferência humana (I8);
- **`robots.txt` só é `robots.txt` se vier como `text/plain`.** O portal de
  Lajeado devolve 200 com HTML nesse caminho, e um parser ingênuo liberaria
  tudo por acidente;
- **allowlist se justifica por evidência, não por convenção.** Em Lajeado o
  host sem `www` tem certificado autoassinado e ficou de fora; no
  `leismunicipais.com.br` é a versão sem `www` que os índices usam. O
  procedimento para um município novo está em [`OPERACAO.md`](OPERACAO.md).

### Falta

| Componente (§7.2) | Recorte |
|---|---|
| **Coletor — o que falta dele** | Feito para prefeitura e portal de legislação em Lajeado. Faltam Câmara, diário oficial, geosserviços e Bombeiros, e o segundo município |
| **Monitor regulatório** | Detectar novas leis, alterações, revogações, links quebrados. `RegulatorySource` com `last_hash` ainda não existe |
| **PPCI** | Corpo de Bombeiros — norma estadual, lógica distinta do plano diretor |
| **Acessibilidade aprofundada** | NBR 9050 além da verificação documental atual |
| **Rede de validadores (§7.9)** | Revisão dupla, remuneração por regra, biblioteca certificada |

### Como implementar

**Coletor** — trabalho agendado por município:

```python
class RegulatorySource(Base):
    jurisdiction, kind        # prefeitura | camara | diario_oficial | geosservico
    url, selector             # como localizar o conteúdo na página
    last_checked_at, last_hash
    state                     # ativa | indisponivel | quebrada
```

O `last_hash` é o mecanismo do monitor: mudou o hash, a fonte mudou. **Fonte
indisponível é estado, não erro** — `RegulatoryDocumentState` já prevê
`indisponivel` (§7.3). Um link quebrado precisa aparecer na fila de trabalho de
alguém, não sumir em log.

**Monitor** — quando uma fonte muda, as regras derivadas dela viram
**potencialmente afetadas**. O §7.2 é explícito: marcar, suspender quando
necessário, encaminhar para revisão. Isso significa uma transição nova em
`ALLOWED_TRANSITIONS` (`vigente → suspensa` já existe) disparada por evento, com
`RuleValidationEvent` registrando que foi o monitor, não uma pessoa.

**Suspensão preventiva é decisão de produto com consequência:** uma regra
suspensa sai do motor e derruba a publicabilidade dos laudos que a usam. É o
comportamento correto — mas avise o cliente antes que ele descubra pelo laudo.

**Novo município** — o custo por município é a métrica que decide se o negócio
escala (§11 — Regulação). Instrumente desde o primeiro: tempo de cadastro, tempo
de manutenção, regras vigentes, cobertura.

### Ferramentas

`httpx` + `selectolax` ou `BeautifulSoup` (coleta) · `playwright` só para portais
que exigem JavaScript (custo alto, use por exceção) · agendamento pelos workers
já existentes (`--queue regulatorio`) · `difflib` / hash por seção para detectar
o que mudou dentro de um documento.

### Observações

- **Respeite `robots.txt` e termos de uso dos portais públicos.** Dado público
  não é dado de coleta irrestrita; ritmo agressivo derruba acesso e queima a
  fonte.
- **O coletor não publica nada.** Ele descobre e baixa; o extrator propõe; a
  pessoa valida (I8). O Nível 3 do §7.8 é "monitoramento autônomo", não
  "publicação autônoma".
- **PPCI é outro domínio.** Norma estadual do Corpo de Bombeiros, com lógica de
  saídas, carga de incêndio e compartimentação que não cabe no formato de regra
  paramétrica atual. Espere estender o schema de `check`.

### Portão de saída — **proposta** (o §10 não define Portão 6 → 7)

Os critérios "método regulatório validado, custo por município conhecido e rede
de validação possível" são o Portão **5 → 6**, isto é, a condição de *entrar*
neste estágio — não de sair dele. O plano termina ali. Proposta de critério de
saída, a confirmar por quem decide:

- mais de um município em operação, com clientes pagantes em cada;
- custo de manutenção por município **decrescente** a cada novo — se cada
  município custa o mesmo que o primeiro, não há plataforma, há serviço
  replicado à mão;
- monitor detectando alteração normativa antes do cliente reportar;
- rede de validadores operante, com revisão dupla e remuneração definida (§7.9);
- volume de obras acompanhadas suficiente para o Estágio 7 — que é o portão
  real, já que sem dado longitudinal a preditiva não sai do lugar.

### Métricas (§11 — Regulação)

Tempo de cadastro · tempo de manutenção · regras vigentes · alterações
detectadas · regras suspensas · cobertura por município.

---

# Estágio 7 — Inteligência preditiva

> **Situação: nada construído. Depende de volume de dado que ainda não existe.**

### Objetivo

Previsão de atraso, custo final, produtividade, risco, visão computacional,
tendências e benchmarking.

### Já existe

Nada. E, diferentemente dos outros estágios, aqui a base **também** não existe:
o insumo é histórico longitudinal — cronograma planejado versus executado,
orçamento versus realizado — que só passa a ser gravado nos Estágios 2 e 3.

### Falta

| Item | Recorte |
|---|---|
| **Dataset** | O pré-requisito real; ver abaixo |
| **Benchmarking** | Comparação entre obras da mesma organização |
| **Tendências** | Séries por obra, por tipologia, por equipe |
| **Previsão de atraso** | Com intervalo de confiança e base amostral declarada |
| **Previsão de custo final** | Idem, ancorada na linha de base |
| **Produtividade e risco** | Derivam de §8.21 e das inspeções |
| **Visão computacional** | A mais cara; último item, se algum |

### Como implementar

Não comece por modelo. Comece por **dataset**: previsão de atraso exige
cronograma real versus executado em dezenas de obras; custo final exige
orçamento versus realizado com a mesma granularidade. Se os Estágios 2 e 3
gravarem esses dados com proveniência, o Estágio 7 é análise; se não, é
adivinhação com aparência estatística.

**Ordem sensata:** benchmarking (compara o que já se tem) → tendências →
previsão de atraso → custo final → visão computacional (a mais cara e a de menor
retorno inicial).

### Observações

- **Previsão é afirmação sobre o futuro e cai sob o mesmo regime dos
  invariantes.** Uma previsão precisa expor intervalo de confiança e base
  amostral. "Atraso previsto: 18 dias" sem dizer "com base em 4 obras" é o
  mesmo defeito do laudo que afirma validade oficial.
- **Benchmarking entre organizações é dado sensível.** Isolamento por tenant
  (I12) e LGPD (§12) valem aqui com força maior: agregado anonimizado, nunca
  comparação nominal sem consentimento explícito.

### Ferramentas

`pandas` e `scikit-learn` bastam para tudo até "previsão de custo final" —
regressão sobre dado próprio, com intervalo, supera modelo sofisticado sobre
amostra pequena. Deixe qualquer coisa mais pesada para depois de a amostra
existir. Visão computacional, se chegar a existir, é worker dedicado e fila
própria, como o BIM.

### Portão de saída

Não se aplica: é o último estágio do plano. O que existe aqui é **critério de
entrada**, e ele é numérico por natureza — sem dezenas de obras com ciclo
completo gravado, não há o que prever. Enquanto a amostra não existir, o Estágio
7 não começa, ainda que haja demanda comercial por ele.

### Métricas

O §11 não tem grupo de predição. O mínimo: erro médio da previsão contra o
realizado · **cobertura do intervalo de confiança** (com que frequência o
realizado cai dentro do intervalo declarado) · tamanho da amostra por previsão ·
taxa de previsões exibidas sem base amostral suficiente — que deveria ser zero.

---

# Operação e infraestrutura — o eixo transversal

O §12 do plano lista quatorze itens de segurança e operação. Este documento
tratava só de três (RLS, MFA, retenção); os demais não pertencem a estágio
nenhum e por isso não tinham dono. Ficam registrados aqui, com o momento em que
deixam de ser adiáveis.

| Item (§12) | Situação | Quando deixa de ser adiável |
|---|---|---|
| RLS | ✅ Ativa; cobre as tabelas com trabalho de cliente, menos `users` | — |
| MFA | ✅ TOTP com códigos de recuperação e tela em `/account` | — |
| Criptografia em repouso | Depende do provedor | Antes do primeiro dado de cliente real (Estágio 0) |
| Backups | ✅ `ops/backup.py` — banco e documentos, com manifesto | — |
| Restauração testada | ✅ Exercitada **a cada push** pelo job `backup` da CI | — |
| Logs e auditoria | Parcial: proveniência e log estruturado; sem trilha de ações administrativas | Estágio 1 liberado |
| Retenção | ✅ Documentos, IA e trabalhos — todas desligadas por padrão, e o prazo é decisão pendente | — |
| LGPD | 🟨 Inventário, retenção e anonimização feitos ([`LGPD.md`](LGPD.md)). Faltam papel, base legal, contrato e política | Estágio 0 |
| Gestão de segredos | 🟨 `repr` redigido, `.env` fora da imagem, backend `file` compatível com cofre externo, e `SECRET_KEY` rotaciona sem derrubar sessão nem destruir MFA (`SECRET_KEY_PREVIOUS`). Falta o cofre em si | Acompanha a escolha do provedor |
| Antivírus | ✅ `services/antivirus.py`, com `clamav` na composição de produção | — |
| Segregação | ✅ Na aplicação e por RLS | — |
| Limites por plano | Inexistente | Estágio 2, quando houver mais de um cliente ativo |
| Deploy e ambientes | 🟨 Imagem e composição de produção prontas, com `migrate` e `worker` separados. Falta **escolher o provedor** | Estágio 0, se o analista não trabalhar na máquina do desenvolvedor |
| Observabilidade | 🟨 Log em JSON com correlação, e sondas de vida e prontidão. Faltam métricas, rastreamento e alerta | Acompanham a escolha do provedor |
| **Custo de infraestrutura** | ⬜ Não medido | Portão 3 → 4 pede "custo operacional controlado" |

Nada disso é feature, e é justamente por isso que some do roadmap. Do que o
**Estágio 0** exige de fato, porque manipula projeto de cliente pagante, o
backup com restauração testada está feito; o cofre de segredos e o destino de
deploy seguem esperando a escolha do provedor.

---

# Fases de execução — registro

### Fase A — Correções de risco ✅ (2026-08-06)

Seis bloqueadores de risco legal: dados fabricados no extrator, afirmação de
validade oficial no laudo, citações legais conflitantes, upload sem sanitização,
mocks no frontend, ausência de README. Suíte: 8 → 51.

### Fase B — Núcleo do Estágio 1 ✅ (2026-08-06)

Autenticação argon2id, multiempresa com 404 entre tenants, Postgres + Alembic,
catálogo em banco com estados, `ProjectVersion` imutável, linha de base oficial,
validação humana, cadastro completo, tramitação com recall. Suíte: 51 → 110.

### Fase C — Consolidação ✅ (2026-08-07)

Storage abstraído com retenção e antivírus, filas com banco como fonte da
verdade, camada de IA com RAG e proveniência, PWA com fila offline, portal do
cliente. Suíte: 110 → 199.

**Quatro decisões que divergiram do plano, com a razão:**

| Decisão | Plano dizia | Fizemos | Por quê |
|---|---|---|---|
| Filas | Dramatiq ou Celery (§6.7) | Redis puro + estado no Postgres | O registro precisa existir no banco por auditabilidade (§3.5); com o estado lá, o broker carrega um UUID e um framework é peso morto. Redis reiniciado não perde trabalho |
| RAG | pgvector (§6.8) | Recuperação lexical com sinônimos | Dezenas de regras por jurisdição; índice vetorial seria infra a manter sem ganho medido. `retrieve()` não muda quando trocar |
| Citação legal | — | IA devolve `rule_key`, nunca artigo | Não bastava instruir o modelo a não inventar; era preciso que não houvesse por onde |
| Offline | "funções essenciais de campo" (§3.7) | Lista explícita do que **recusa** offline | Veredicto sobre catálogo desatualizado é pior que ausência de veredicto |

### Fase D — Liberação do Estágio 1 ✅ (2026-08-15), **exceto o D3**

CI com cinco portões, RLS ativada de fato, segundo fator por TOTP, assinatura
de diário com hash, métricas do §11 em endpoint, backup com restauração
exercitada a cada push, retenção de conteúdo de IA e de trabalhos, integração
real com S3 e clamd, e TanStack Query no frontend. Suíte: 199 → 328, mais 15 de
frontend.

**Falta o D3, e ele nunca foi de engenharia.** Nove itens eram código e estão
fechados; o décimo é alguém abrir a legislação publicada de Lajeado.

**Seis coisas que só apareceram porque foram exercitadas de verdade** — todas
teriam passado despercebidas em revisão de código:

| O que se descobriu | Como |
|---|---|
| A política de RLS **nunca defendeu nada** | Superusuário ignora RLS mesmo com `FORCE`, e era assim que tudo conectava |
| `repr(settings)` **vazava a chave de assinatura** | Qualquer traceback com as configurações a mandaria para o log |
| Modelos e migrations **divergiram** | `alembic check`, ao montar o portão do D0 |
| O autogenerate propunha **apagar as tabelas do PostGIS** | Só apareceu contra Postgres real |
| `build_key` e `read` não eram o que supus | Só apareceu contra MinIO real |
| O EICAR **não é detectado embutido**, por definição do padrão | Só apareceu contra clamd real |

O padrão vale como método: **nenhuma dessas seis** teria sido encontrada por
leitura. Cada portão novo pagou-se na primeira execução.

### Depois da Fase D — o eixo transversal (2026-08-17)

Trabalho que **não pertence a fase nenhuma**: vem da tabela de *Operação e
infraestrutura*, cujos itens o roadmap não conseguia alocar em estágio porque
não são feature.

**Observabilidade** (§12) — log em JSON com correlação por requisição, e duas
sondas: vida, que não toca em dependência, e prontidão, que verifica banco,
storage, fila e antivírus e devolve 503 quando alguma essencial falha. Suíte:
328 → 353.

E o **sétimo achado** da mesma família dos seis acima:

> **`/health` afirmava saúde sem apurar nada.** Devolvia `{"status":
> "healthy"}` estático — a API se declarava saudável com o banco fora do ar, e
> um orquestrador que confiasse nela manteria em rotação um processo incapaz de
> atender. Havia um teste, vindo do lote automático, **travando aquele corpo** e
> portanto protegendo a afirmação.

É o mesmo defeito do diário que nascia `"assinado"` e do catálogo com artigo não
conferido: **afirmação sobre estado que ninguém apurou.** O projeto já o
encontrou em três camadas diferentes, o que sugere procurá-lo de propósito em
vez de esperar tropeçar: onde o sistema declara algo sem ter verificado?

**Cofre de segredos — a camada de rotação (§12)** — `SECRET_KEY` cifra o
segredo de MFA além de assinar token, então rotacioná-la destruía todo segundo
fator cadastrado; a rotação era tecnicamente possível e praticamente
proibitiva. `SECRET_KEY_PREVIOUS` abre uma janela em que a chave velha
continua assinando e decifrando, e cada login com MFA migra o próprio segredo
para a chave atual sozinho — a janela fecha por uso, sem lote de migração.
`SECRETS_BACKEND=file` lê segredo de `SECRETS_DIR/<nome>`, a convenção de
arquivo montado de qualquer cofre externo, tornando a aplicação compatível com
um sem escolher nenhum. Suíte: 353 → 367.

**Fora do eixo, e ainda pendente:** escolher o provedor e o cofre externo em
si. Depende de decisão e de conta, não de código — e, como o D3, não é
engenharia que o trava.

### Revisão de PRs automáticas — o Jules (2026-08-21 a 2026-10-27)

Um agente externo (Jules, do Google) abriu treze levas de PRs contra o
repositório — 30, 42, 24, 7, 38, 23, 12, 2, 18, 1, 30, 22 e 2 — do tipo "code health": remoção de import morto,
refator de função complexa, teste de caminho de erro, correção de N+1, e
algumas de segurança. Nenhuma foi mesclada às cegas por CI verde; cada uma foi
lida contra o código real antes de decidir. O que isso revelou vale mais do
que qualquer regra individual corrigida:

**Achados que se confirmaram reais:**

- **CORS com `allow_credentials=True`** sem que a aplicação jamais usasse
  cookie — a autenticação é 100% por `Authorization: Bearer`. Desligado; sem
  efeito observável, porque o navegador só manda credencial cross-origin se o
  cliente pedir, e o cliente nunca pedia;
- **`/health/ready` vazava o texto cru da exceção** (`f"{type(exc).__name__}:
  {exc}"`) num endpoint sem autenticação — o oitavo achado da família "afirma
  sem apurar", desta vez ao contrário: apurava demais, para quem não deveria
  ver;
- **senha de demonstração hardcoded** em `seed.py` e
  `stage0_concierge_seed.py`, visível a qualquer um que lesse o repositório;
- **SSRF no coletor**: `fetch_source` não conferia o esquema da URL antes de
  buscar — um índice malicioso podia apontar para `file://` ou outro esquema;
- **`refetchOnReconnect: true` não fazia o que o comentário ao lado dizia.**
  Com `staleTime` de 30 s, uma queda de rede mais curta que isso não disparava
  refetch — o técnico de campo voltava da queda vendo dado potencialmente
  velho, exatamente o cenário que o comentário original dizia resolver. Trocado
  para `"always"`;
- **`joinedload` faltando em `approval_metrics`.** Uma rodada anterior já
  havia eliminado o N+1 de "buscar a análise mais recente por projeto", mas
  `latest.validations` continuava lazy — cada leitura dentro do laço de
  precisão disparava uma consulta por projeto. Achado só na terceira leva,
  depois de duas rodadas já terem mexido nessa função;
- **um mock que não mockava nada.** Um teste de `generate_report` mirava o
  patch em `app.services.storage.get_storage`, mas `tasks.py` importa
  `get_storage` no topo do módulo — o nome já estava vinculado no namespace
  antes do teste rodar, e patchear o módulo de origem não alcança quem já
  importou de lá. O teste passava, mas por acaso: chamava o storage local de
  verdade, e o PDF mockado media, por coincidência, exatamente os bytes que a
  asserção esperava. Corrigido para mirar `app.workers.tasks.get_storage`;
- **import circular de verdade, na quarta leva.** `app/workers/queue.py`
  definia `HANDLERS`/`register` e importava `tasks` **por último**, comentado
  como "para evitar dependência circular" — porque `tasks.py` precisa de
  `register`, que só existe depois que `queue.py` termina de carregar. A PR
  extraiu os dois para `app/workers/registry.py`, um módulo sem dependência de
  nenhum dos dois lados, e ambos passaram a importar dali. O workaround
  desaparece em vez de ser documentado com mais cuidado — a melhor PR desta
  leva, mesclada direto depois de só normalizar espaçamento PEP8 que a geração
  automática deixou torto;
- **a CI inteira estava vermelha por um motivo alheio a qualquer PR.** As 38
  PRs da quinta leva chegaram todas com o job `Integração — S3 e clamd de
  verdade` falhando — não por código, mas porque `minio/minio` **saiu do
  Docker Hub** (`docker pull` respondia "repository does not exist"; a API do
  Hub confirmou 404). A imagem oficial segue publicada em
  `quay.io/minio/minio`. Corrigido no workflow (#224) antes de revisar
  qualquer PR de conteúdo — sem isso, nenhuma delas passaria CI de verdade,
  verde ou vermelha por acaso;
- **um bug real de produção, achado por um teste novo.** `lib/offline.ts`
  ordenava a fila offline por `createdAt` com precisão de milissegundo, mas
  `IndexedDB.getAll()` devolve os registros em ordem de **chave** (um UUID
  aleatório), não de inserção. Dois itens enfileirados no mesmo milissegundo —
  cenário real de preenchimento rápido de campo — empatavam no critério de
  ordenação e saíam em ordem arbitrária. Um teste novo (da mesma leva)
  expôs isso direto na CI, de forma intermitente: `expected 'task' to be
  'daily_log'`. Corrigido com um relógio monotônico local em `enqueue()`, que
  garante `createdAt` estritamente crescente mesmo dentro do mesmo
  milissegundo — confirmado rodando o teste cinco vezes seguidas antes de
  aceitar.

- **a correção da CI foi retirada em menos de uma semana.** A imagem do MinIO já tinha
  sido trocada por `quay.io/minio/minio` (#224); na sexta leva as 23 PRs
  chegaram de novo com o job `Integração` vermelho, e o Quay agora respondia
  **401**. O binário oficial em `dl.min.io` responde **410 Gone** e
  `minio/minio` no Docker Hub segue 404: a distribuição comunitária do MinIO
  acabou nos três canais, então trocar de espelho não resolve — só adia. O job
  passou a usar o arquivo congelado da Bitnami (`bitnamilegacy/minio`, tag
  exata, #257). **É dívida assumida**: a imagem não recebe atualização nem
  correção de segurança (aceitável para um servidor descartável de teste), e
  o caminho quando ela também sumir é um servidor S3 mantido. Registrada em
  *Dívidas técnicas*;
- **mais um segredo em `repr(settings)`.** A `ANTHROPIC_API_KEY` não estava na
  lista de campos sensíveis e saía em claro em `repr` e `str` — reproduzido
  em `master` antes de aceitar a correção (#248). É o mesmo defeito que a Fase
  D já tinha encontrado com a chave de assinatura: a lista de campos
  sensíveis é uma lista manual, e todo segredo novo precisa entrar nela.
  Aceita porque foi *demonstrada*, não porque a PR dizia "vazamento";

- **uma resposta que afirmava o que não fazia.** `_unvalidated_warning` diz,
  na resposta do assistente, que as regras em validação "tiveram a referência
  de artigo **omitida**" — mas o código citava `rule.source.citation()` sem
  olhar `is_publishable`. Um `source_article` preenchido (rascunho extraído por
  IA, ou cadastro ainda não conferido) saía em claro **na mesma resposta que
  dizia tê-lo omitido**: a família "afirma sem apurar", agora em texto de ajuda
  ao usuário. Achado ao revisar os testes de `deterministic_answer` (#264) e
  **reproduzido pelo caminho real** (`ask()`, com `source_article = "Art.
  99-X"` numa regra `em_validacao`) antes de corrigir. Corrigido em #274 com os
  testes escritos antes — dois falham em `master`; o contra-teste (regra
  *validada* continua citando o artigo) passa antes e depois, para a omissão
  não virar apagão. A decisão por `is_publishable` e não por
  `RuleSource.is_verified` importa: `is_verified` só quer dizer "tem documento
  e artigo", e seria verdadeiro justamente para o rascunho que extraiu os
  dois. O defeito reproduzido está no assistente; o motor e o laudo usam o
  mesmo `citation()`, mas gravam `source_is_verified` e o laudo sai "USO
  INTERNO" sem regra conferida — **não investiguei se isso basta**. Ficou em
  *Dívidas técnicas*;

- **um N+1 maior do que o relatado.** Duas PRs (#287, #289) acrescentavam
  `joinedload` em dois endpoints com N+1 de exigências. Contando os SELECTs de 2
  para 6 processos: portal 10 → 14, `prediction-accuracy` 5 → 9 — e a **lista de
  protocolos**, que nenhuma das duas tocava e serializa `requirements` **e**
  `events` de cada processo, 7 → 15 (+2 por processo). Corrigidos os três em
  #299, com `selectinload` (o `joinedload` das PRs multiplicaria as linhas na
  lista, que tem duas coleções) e um teste que afirma o *formato* do custo — as
  consultas não crescem com o número de processos — em vez de um número que
  mudaria a cada coluna nova; cada `selectinload` removido derruba o teste da
  sua tela. Só estes três endpoints foram medidos: ficou em *Dívidas técnicas*;
- **uma lacuna real, com a correção errada.** A #298 "corrigia falta de limite
  de tentativas no login" — e o login de fato não tem limite (conferido em
  `auth.py`). Mas o `slowapi` com contador em memória vale por processo (com N
  workers o limite real é N×5/min), a chave é o IP da conexão (atrás de proxy
  reverso, todo mundo divide um balde, e qualquer pessoa trava o login de
  todos) e não há limite por conta, que é o que cobriria força bruta
  distribuída e o código de MFA. Fechada sem descartar o problema: a política
  (atraso progressivo ou bloqueio, por conta ou por IP) e o lugar do estado
  são decisão de produto. Registrada em *Dívidas técnicas*;

- **uma função que apaga arquivo de cliente, quase sem teste.** A #326 só
  reorganizava `purge_expired_documents`; para saber se o refator preservava o
  comportamento, rodei as suítes existentes sob mutação — e **cinco das seis
  mutações sobreviveram**: contar arquivo ausente ou falha, marcar o registro
  como expurgado sem confirmação do storage, tratar a falha do lote, gravar o
  `commit`. Só o caminho feliz, a simulação (sem checar falhas) e o isolamento
  entre organizações eram testados. Escritos cinco testes (#338) com um storage
  de mentira — `deleted`/`missing`/`error`/exceção —, 8 de 9 mutações mortas (a
  que sobrevive é equivalente: a guarda `not dry_run` existe duas vezes no
  código). Só **depois** a #326 foi comparada com eles e mesclada. A ordem
  importa: um refator só se verifica contra testes que falham de verdade;
- **um defeito achado pelo teste de outra PR.** Ao consolidar o teste de laudo
  com `run_id` (#331), usei um nome de projeto acentuado e o cliente de teste
  quebrou com `UnicodeDecodeError` — não o servidor. `report_filename` filtrava
  com `str.isalnum`, que aceita letras acentuadas, e o nome vai no
  `Content-Disposition` (ASCII; RFC 6266 pede `filename*` para o resto). O
  projeto de demonstração do seed, *Residencial das Acácias*, mandava o byte
  `0xE1`. Navegadores costumam tolerar; clientes que decodificam o cabeçalho
  como UTF-8, não. Corrigido em #337 (NFKD e descarte do que não for ASCII), com
  o teste vermelho em `master` antes;
- **teste que sairia da suíte para a rede.** As #321 e #335 testavam
  `/catalog/jobs/discovery` até o sucesso: o job roda inline e o handler real
  buscaria páginas de órgãos públicos. Os testes existentes trocam o handler por
  isso; nas PRs o HTTP 200 mascarava a tentativa (o job falhava, o endpoint
  respondia 200 e o teste só olhava `job_type`). Não entraram;

- **o relatório do gate que inventava recall.** A #355 só reorganizava
  `stage0_report.py`; ao lê-la, vi que o script calculava recall e falsos
  negativos por conta própria. Sem exigência alguma, imprimia **"Recall
  100,0%"** e **0 falsos negativos críticos** — o portão do Estágio 0 passaria
  sem dado nenhum, o oposto do contrato do §11 (sem base amostral, o número é
  ausente). E contava como falso negativo toda exigência sem `was_predicted`,
  inclusive a que nenhuma regra poderia prever. Rodando o script sobre a
  demonstração do próprio seed: `master` dizia **66,7% e 1 falso negativo**;
  `/metrics` dizia **100% e 0**. Corrigido em #365: o relatório lê
  `approval_metrics` e escreve "n/d (sem base amostral)" quando não há número.
  O script nunca teve teste, o que explica por que ninguém tinha visto;
- **as métricas de IA nunca tinham visto uma interação.** `ai_metrics`
  carregava a linha inteira de toda interação da organização — com `prompt`,
  `response_text` e `response_json`, o que mais pesa na tabela — para contar
  cinco campos (#359). E a suíte nunca criava uma interação: tokens,
  fundamentadas, cache e falhas só eram exercidos com a tabela vazia. Em #364,
  seleção só das cinco colunas, conferida pelo `SELECT` emitido (vermelho antes
  da correção) e o cálculo sobre linhas de verdade. **Não medi o ganho em
  tamanho de resposta**; o que o teste prova é *o que sai do banco*;
- **teste de mock que passaria com o código quebrado.** A #354 trocava
  `PDFPlanParser.parse_file` por um dicionário pronto e conferia que o endpoint
  o devolvia. Em #363, o PDF é gerado de verdade (reportlab) e atravessa upload,
  armazenamento, pypdf e parser; trocar o mapeamento de campos, devolver zero em
  vez de ausente ou omitir a evidência derruba teste;

**Padrões que se repetiram e mudaram como a revisão foi feita:**

- **PRs em cacho mirando a mesma linha.** Em dois casos (segredo de MFA em
  `auth.py`, lote de rascunhos em `ai/service.py`) três PRs propunham o mesmo
  fix de N+1 com pequenas variações — só a mais completa foi mesclada, as
  outras fechadas como superadas. Em outros seis casos (`test_deps.py`,
  `test_observabilidade.py`, `test_regulatory_engine.py` duas vezes,
  `test_documents.py`), várias PRs criavam o **mesmo arquivo novo** ou
  apendiam no **mesmo ponto** cobrindo funções diferentes sem sobreposição
  real — nenhuma mesclava sozinha sem descartar as outras, então cada cluster
  foi reescrito à mão como uma PR só, com o melhor de cada uma;
- **framing de segurança/performance inflado.** "SQL injection" na string de
  conexão do SQLite cujo único componente variável é o caminho do próprio
  código-fonte, não entrada de usuário; "path traversal" numa função chamada
  só internamente, sempre com o mesmo argumento padrão. As correções foram
  aceitas como *hardening* honesto — o comentário do código diz isso agora —
  não como "vulnerabilidade corrigida";
- **PRs com arquivo de benchmark solto na raiz do backend**, um deles
  literalmente não executável fora de um ambiente montado à mão. Rejeitadas
  inteiras ou refeitas sem o lixo;
- **uma "otimização" que enfraquecia uma garantia documentada**: um pool de
  workers concorrentes em `flushOutbox()` (fila offline) que precisava de
  código extra só para conter a corrida que a própria concorrência introduzia,
  contra um volume de itens (poucos por sessão de campo) que não justificava o
  risco. Rejeitada;
- **quando a leitura não basta, testar de verdade.** Uma PR movia
  `from sqlalchemy.orm import Session` para dentro de um bloco
  `if TYPE_CHECKING:` — sem `from __future__ import annotations` no arquivo,
  isso quebraria o módulo na importação (a anotação `db: Session` seria
  avaliada na hora da definição da função, com `Session` indefinido em tempo
  de execução). O arquivo *tinha* o future import, só não nas primeiras
  linhas que uma leitura rápida cobre — em vez de confiar na leitura, o fix
  foi aplicado num arquivo de teste isolado e importado de verdade antes de
  aceitar;
- **uma leva pode quebrar a si mesma — e se repetiu.** Na quarta leva, duas
  PRs de teste (`test_jobs.py`, `test_workers_tasks.py`) importavam
  `register` de `app.workers.queue` — válido no início do dia, mas a PR do
  import circular (item acima), **da mesma leva**, moveu `register` para
  `app.workers.registry` e `queue.py` deixou de reexportá-lo. Nenhuma das
  duas citava a outra; a quebra só aparece em quem lê as duas junto com o
  código atual, não em quem lê cada PR isolada contra a CI (que roda contra a
  base de cada uma, não contra o que as PRs irmãs estão prestes a mudar). Uma
  delas também trazia `test_jobs.py.orig` — 731 linhas, cópia íntegra do
  arquivo original — versionado por engano; a outra duplicava por inteiro
  cobertura já mesclada numa leva anterior. As duas fechadas; o único teste
  com valor real de uma delas foi reescrito à mão com os imports corretos. Na
  quinta leva o mesmo defeito apareceu maior: duas PRs (#212 e #223)
  propunham o mesmo agrupamento de parâmetros para `create_version`, e
  **nenhuma das duas atualizava todos os seis pontos de chamada** — #212
  corrigia 1 das 3 chamadas em `seed.py`; #223 não tocava `seed.py` nem
  `stage0_concierge_seed.py`. As duas quebravam o job `Backup` com
  `TypeError: create_version() got an unexpected keyword argument 'user'`.
  Fechadas; reescritas como uma PR própria que atualiza as 6 chamadas reais,
  verificada rodando `seed.py` de fato contra um SQLite migrado — não só a
  suíte, que não exercita os scripts de seed;
- **um alvo pode virar cacho de até cinco PRs.** `app/ai/service.py` e
  `app/ai/provider.py` foram tocados por 13 das 38 PRs da quinta leva,
  formando cinco sub-cachos na mesma ideia (agrupar parâmetros em objeto):
  três propostas concorrentes só para `AIProvider.complete`, três só para
  `ask`/`_ask_model`, três só para `extract_rule_drafts`, e mais duas
  isoladas. Nenhuma delas conflitava por acidente — todas mexiam nas mesmas
  poucas funções do mesmo arquivo por motivos diferentes. Consolidadas por
  alvo (a versão mais cirúrgica de cada sub-cacho, sem reformatação Black
  não relacionada) numa única PR.

- **alegação de segurança ou de desempenho sem entrada de usuário nem laço
  de espera.** Uma PR "corrigia injeção de SQL" numa migração cujas tabelas são
  uma tupla constante — e reescrevia uma migração **já aplicada**, o que o
  histórico do Alembic não admite. Outra "consertava CPU a 100%" num laço
  `while not run_job(...).is_terminal: pass` que não espera nada: cada volta
  executa uma tentativa do job e o laço termina em no máximo 3; o `sleep`
  só acrescentaria até ~1 s de latência dentro do request. Rejeitadas com a
  explicação de por que o diagnóstico está errado;
- **um "conserto" de lint que era regressão.** Uma PR removia a supressão de
  `exhaustive-deps` de um efeito trocando a dependência do **id** da versão
  pelo objeto `currentVersion`. O efeito zera o rascunho de parâmetros que a
  pessoa está editando; o objeto muda de identidade a cada refetch (foco da
  janela, reconexão) — a edição em andamento seria apagada ao voltar para a
  aba. A supressão era deliberada; agora o código diz por quê (#260), porque
  esta tarefa volta;
- **cinco PRs, dois arquivos novos.** Três PRs apendavam no mesmo ponto de
  `test_parser.py` e duas criavam o mesmo `test_pdf_report_generator.py`.
  Consolidadas em duas (#258, #259). Nas duas, o que se descartou importa
  tanto quanto o que ficou: um `patch` incondicional de `builtins.__import__`
  (quebraria qualquer import durante o teste) e um teste de `generate_pdf`
  que mockava o `SimpleDocTemplate` e só conferia que `build()` foi chamado —
  passaria com o laudo errado. O substituto gera o PDF de verdade e lê o
  texto de volta;
- **teste bom se prova por mutação.** Os testes consolidados foram
  verificados quebrando o código de propósito: inverter o banner "USO
  INTERNO" derruba dois testes; tratar `0.0` como ausência em `_fmt` derruba
  um; remover o `re-raise` de `KeyboardInterrupt`/`SystemExit` na importação
  do `pypdf` derruba dois. Um teste que nunca falhou não provou nada;
- **o Jules passou a reconhecer tarefa vencida.** Entre a quinta e a sexta
  leva, uma PR chegou **sem diff**, dizendo que a tarefa já estava resolvida
  em `master` (#231) — o comportamento certo, em vez de fabricar mudança —,
  e outra reapresentou a mesma refatoração já mesclada com o mesmo teste
  (#233, fechada como duplicata). Uma terceira trouxe um teste novo e
  correto de `derive_next_version` (#232, mesclada). E uma branch órfã
  reapareceu com conteúdo **revisado** segundo o motivo da rejeição
  (`reset_queue_cache`, agora por identidade de objeto, sem tocar código de
  produção — mesclada, #230), o que só se percebe abrindo o diff em vez de
  apagar por reflexo;

- **"otimização" sem problema medido, desta vez refutada lendo o chamador.**
  Uma PR "otimizava a republicação de órfãos da fila" com `publish_bulk` — mas
  `requeue_orphans` roda **uma vez, na partida do worker, e só com a flag
  `--recover`**, antes do laço;
  outra "corrigia N+1" em `user.recovery_codes`, um relationship *lazy* que
  traz a coleção inteira em **uma** consulta (o custo real é o argon2 por
  código, que a mudança não toca); outra acrescentava um cache em memória para
  uma consulta indexada, mas em acerto ainda fazia `db.get(...)` — voltava ao
  banco, com estado global de brinde. Nenhuma exigiu benchmark: bastou abrir
  quem chama e como o relationship carrega;
- **o desenho recusado volta com outro nome.** Duas PRs reapresentaram, para
  `_process_model_response`, o objeto-contexto que carrega o resultado de cada
  etapa (`AskModelConfig`, `ModelResponseContext`) — o mesmo de #218/#221,
  recusado semanas antes — e uma delas ainda **apagava os comentários que
  documentam a invariante I9** ("a citação legal é resolvida pelo Atlas,
  nunca pelo texto que o modelo escreveu"). Recusar uma vez não impede a
  volta; o que permite recusar de novo em minutos é o motivo estar escrito na
  PR fechada;
- **um teste que sobrevive a mutação não é forte.** Ao consolidar os testes de
  `retrieve()`, a primeira versão do teste de `limit` **sobreviveu** à
  mutação que embaralhava a ordem: comparava o resultado limitado com o
  início da *própria lista mutada* (autoconsistente) e, nas consultas óbvias,
  a ordem verdadeira coincide com a alfabética invertida. Reescrito em torno
  do contrato `(-escore, rule_key)` e de uma consulta com **empate** de
  escore ("taxa recuo"), que é o que expõe o desempate; depois, o desempate
  invertido derrubou 1 teste, o `limit` pela cauda derrubou 3, e a falha do
  provedor seguindo adiante derrubou 1. A mutação só vale se o caso discrimina
  — e eu só soube porque rodei;
- **verde antigo não vale, e o agregado engana.** A #275 estava verde, mas
  fora testada antes de #274 mexer no mesmo arquivo; foi atualizada sobre o
  `master` real e a CI reexecutada antes do merge. E `gh pr view` mostrou
  `CANCELLED` em todos os jobs da #264, quando na verdade havia **duas**
  execuções no mesmo SHA — uma cancelada por duplicidade, a outra com
  sucesso; quem lê só o agregado concluiria que quebrou. Conferido pela lista
  de execuções;

- **teste que verifica a chamada, não o efeito — e outro que não discrimina.**
  A #278 provava a leitura da jurisdição do projeto com um `MagicMock` sobre
  `RegulatoryCatalog.from_db` (conferia o argumento, não o que o usuário vê) e
  usava, no teste "com projeto", um projeto de **Lajeado — a jurisdição
  padrão**, que passaria igualmente se `ask()` ignorasse o projeto. Um terceiro
  teste era cópia literal de um já existente. Consolidada em #279: o projeto de
  outro município não vê o catálogo de Lajeado, o provedor nem é consultado e a
  resposta cita o município dele; a regra sem verificação numérica passa por
  `ask()` em vez de chamar a função privada. Seis mutações em `service.py`
  (ignorar a jurisdição do projeto, o município, `statuses`, o contexto do
  empreendimento, o texto da regra sem `check`, a evidência da ação) derrubam
  um teste cada. A alegação "100% de cobertura" da PR **não foi verificada**;
- **a tarefa vencida voltou, e a branch velha também.** A #277 chegou **sem
  diff** ("já resolvido em `master`"), como a #231 antes dela; a branch da #252
  (`fold_accents`) foi reempurrada **duas vezes** na mesma semana, só com um
  commit de revert e o resto da árvore no estado antigo. Nenhuma tinha conteúdo
  novo — conferido pelo diff contra `master`, não presumido;

- **a "otimização" que mede pior.** A #295 trocava a carga das exigências por
  um `COUNT` por processo em `open_requirements_count`. Sobre o mesmo teste de
  contagem, `master` faz 7 → 15 consultas na lista de protocolos e a PR faz
  9 → 21: a resposta serializa `requirements` logo depois, e cada processo
  passa a pagar as duas. Só se sabe medindo — e a medição deu à PR um lugar
  na consolidação, não um merge;
- **equivalência medida, não lida.** As refatorações dos scripts de seed (#288,
  #291) mexem em quem carrega a invariante "nenhum script publica regra"
  (Estágio 0). Em vez de ler 540 linhas movidas, rodei `seed.py` e
  `stage0_concierge_seed.py` sobre um SQLite recém-migrado, no `master` e em
  cada PR, e comparei o estado de todas as tabelas, normalizando UUIDs,
  timestamps e hash de senha: **idêntico**, com zero análise publicável e os
  logs iguais. O único campo que muda entre execuções é `content_hash`,
  porque o hash inclui o `project.id` aleatório. Mescladas por isso;
- **três mudanças numa PR, e a pior escondida.** A #296 "removia duplicação"
  em `retention.py`, mas trazia junto `datetime.utcnow()` →
  `datetime.now(timezone.utc)` (num único módulo, sobre colunas e defaults
  naive-UTC) e a troca de `Optional`/`List` por `X | None`/`list`. Não
  reproduzi falha — as comparações são em SQL —, mas o efeito em Postgres
  depende do fuso da sessão e **não foi verificado**; e é código de expurgo de
  dado. Fechada; se voltar, que seja só a deduplicação;
- **o parâmetro-objeto, de novo, em dobro.** `ModelResponseContext` (#290,
  terceira vez) e `BaselineContext` (#297): este tem os mesmos 10 campos que
  `_return_baseline` já recebia, montados em 5 pontos de chamada, com
  `context: AskContext` como primeiro argumento — um objeto embrulhando outro.
  Fechadas com o motivo escrito, para recusar de novo em minutos;
- **uma PR por função fina, quatro no mesmo ponto do arquivo.** #281, #282,
  #283 e #286 apendavam no fim de `api.test.ts`; uma redeclarava `TOKEN` e
  montava a resposta à mão. Consolidadas em #301 com os helpers do arquivo,
  e verificadas por mutação em `api.ts` (`humanize` trocando só o primeiro
  `_`, `evaluateProject` como GET, caminho errado, documento sem corpo). O
  teste de token malformado (#285), parametrizado em #300, pegou algo que os
  testes de assinatura e expiração não pegavam: um `except` estreito demais em
  `decode_access_token`;

- **a leva dos 20 testes que se repetem.** Oito PRs apendavam no mesmo ponto
  de `test_protocol.py`; a lista de protocolos, o 422 de situação inválida e o
  404 de projeto apareciam em quatro a seis delas, e três tinham um teste com o
  mesmo nome (`test_create_protocol_invalid_version`) e asserções diferentes.
  Consolidadas em #336: só o que a suíte não cobria e que
  discrimina (ordem das listas, 404 de projeto/tenant/id, permissão, `dry_run`
  do expurgo nascendo ensaio, `analysis_run_id` no payload do laudo,
  `exclude_unset` no PATCH, `was_predicted` sem análise ou sem correspondência,
  `EM_CORRECAO` que não volta a `NOTIFICADO`). Duas melhorias sobre as PRs: a
  versão de *outro projeto* na criação de protocolo (a PR usava id inexistente,
  mesmo caminho de código) e a análise de *outro projeto* no laudo. E a ordem das
  listas é conferida pela identidade das linhas, não por comparação de
  timestamps. 23 mutações, todas mortas. Renomear testes existentes
  (`recall` → `prediction_accuracy`, #333) apagaria o nome de domínio do §11;
- **a segurança que não é.** Duas PRs (#315, #328) "corrigiam injeção de SQL"
  numa migração já aplicada cuja lista de tabelas é uma tupla constante — a
  mesma alegação de levas anteriores. Envolver uma f-string em `text()` não
  parametriza nada (e `text()` lê `:nome` como bind); reescrever a migração faz o
  código-fonte divergir do que de fato rodou. Fechadas;
- **o "perf" cuja alegação é falsa.** #317: "mover `db.commit` para fora do
  laço" em `consume_second_factor` — o laço já retorna na primeira
  correspondência, então havia um `commit` por chamada; o custo real é o argon2
  por código. #323: paralelizar o esvaziamento da fila de campo por projeto, sem
  medir nada, com um flag `isOffline` compartilhado entre promessas e sem teste
  do novo comportamento — numa fila cuja ordem já foi um bug (#228). #311:
  "import sem uso" que estava em uso (`math.sqrt`);
- **o desenho recusado, agora com um módulo novo.** #325 movia 45 linhas de
  `create_requirement` e o `EventPayload` para `ProtocolService`, uma classe só
  de `staticmethod`; #332 embrulhava três argumentos de `generate_pdf` num
  `PDFReportContext`. Mesma família de #218/#221/#290/#297. O corte natural, se a
  função precisa encolher, é um helper no próprio arquivo;
- **uma PR sem teste que merecia um.** A #307 desregistra o service worker em
  desenvolvimento: o comentário do `OfflineBar` já explicava por que ele só é
  registrado em produção, mas a defesa só valia para quem nunca rodou um build.
  Mesclada como #339, com dois testes sobre `navigator.serviceWorker` simulado e
  4 mutações mortas;
- **a ferramenta que falha em silêncio.** O executor de mutação que escrevi
  rodava o `pytest` com `-q` duas vezes; sem linha de resumo, "nenhuma falha"
  e "nada rodou" ficavam parecidos. Confirmei o baseline (15 passando) antes de
  confiar em "sobreviveu" — e a segunda tentativa, com `test_storage.py` incluído,
  mostrou que eu tinha deixado de rodar o arquivo certo. Mutação só vale com o
  baseline à vista;

- **o que decidiu entre aceitar e recusar um refator.** Quatro entraram (#342,
  #343, #347, #348); quinze saíram. Os aceitos extraem uma **função pura com um
  nome que carrega sentido** (`_parse_groups`/`_select_group` em `parse_robots`,
  três `_seed_*` com o corte do próprio domínio) ou removem código que não faz
  nada (`not parts`, que `"".split("-")` nunca torna verdadeiro; um argumento
  `url` não usado), e foram **verificados**: a #343 pelo estado das tabelas após
  rodar os seeds (idêntico, incluindo os logs), a #347 por três mutações em
  `_select_group`. Os recusados movem uma chamada de 12 linhas para uma função de
  6 a 10 parâmetros usada uma vez (#341, #353, #362), embrulham a lista de
  argumentos num objeto (#218/#221/#290/#297 e agora #353) ou criam camada
  nova. "Diminuiu a função" não é critério; "o pedaço tem um nome que eu
  procuraria" é;
- **a escada de lixo na raiz.** Seis PRs levaram arquivos do agente para o
  repositório: `benchmark_mfa.py` (mede uma *cópia* da função com um banco
  falso que dorme 10 ms por commit), `fix_test.py` e `fix_tests.py` (reescrevem
  o arquivo de teste por substituição de texto, um deles com comentários de
  rascunho — "wait, actually..."), `plan.md` (o plano do agente), um
  `backend/.gitignore` com `venv/` quando o ambiente é `.venv` e um
  `backend/test_stage0_report.py` que importa `backend.stage0_report` (caminho
  que não existe a partir de `backend/`) e não testa nada;
- **o agente não relê o que acabou de ser mesclado.** As #350, #351 e #358
  chegaram com testes que já estavam em `master` — mesclados na #336 e em
  `test_storage.py` —, e duas com o contexto do diff mostrando as linhas da #336.
  O custo de uma PR duplicada é a revisão inteira para descobrir que não há o
  que fazer;
- **a mesma alegação, outra PR.** A #346 repete a #317 ("mover `db.commit` para
  fora do laço" em `consume_second_factor`, que já retornava na primeira
  correspondência); a #345 "otimiza por bulk insert" com `add_all`, que é um laço
  sobre `add` e deixa a unit of work agrupar os INSERTs como antes. Fechadas com
  o argumento escrito, e a #346 com a referência à #317;
- **`utcnow()` → `now(UTC)`, pela terceira vez.** #296, #360 e #361, sempre em
  módulos isolados e sempre sobre colunas e defaults naive-UTC; o efeito em
  Postgres depende do fuso da sessão e **continua não verificado**. A convenção
  não está escrita em lugar nenhum, e é por isso que a proposta volta: ficou
  em *Dívidas técnicas*;
- **Black em metade do arquivo.** #349, #357, #359 e #362 misturam o que mudou
  com reformatação de linhas sem relação, que esconde no diff o que de fato
  mexe — em `provider.py` (que fala com o exterior), em `derive_next_version`,
  na invariante I9;
- **o mutante equivalente, duas vezes minhas.** Na #363, "tarefas sem filtro de
  tenant" sobreviveu porque `get_project_or_404` já barra o outro tenant antes
  (defesa em profundidade, não buraco de teste), e "troca a ordem das chaves
  extraídas" sobreviveu porque a ordem de um dicionário não muda a igualdade.
  Sobreviver não é prova de teste fraco: antes de escrever teste novo, vale
  perguntar se a mutação muda o comportamento observável;

Resultado: **21 PRs mescladas na primeira leva**; na segunda, **21 mescladas**
(16 diretas + 5 reescritas) e **25 fechadas**; na terceira, **12 mescladas
diretamente**, mais **7 refeitas em 4 PRs novas** (mesmo padrão de cachos na
mesma linha), **1 fechada por duplicar uma já mesclada** e **4 rejeitadas**,
com comentário explicando o motivo em cada uma; na quarta, **9 das 11
mescladas** (duas — a extração `_ask_model` e o import circular — com
espaçamento PEP8 corrigido antes do merge) e **2 fechadas**, com o único
teste aproveitável de uma delas reescrito numa PR própria (a décima mesclada
da leva); na quinta, **16 das 38 mescladas diretamente** e **22 fechadas**,
com os cachos redundantes — o de `ai/service.py`/`ai/provider.py` sozinho
tinha 13 PRs — e as duas versões quebradas de `create_version` reescritas em
3 PRs próprias (a consolidação do cacho de IA, a de `create_version`, e a
pré-compilação de regex salva de uma PR com arquivo de benchmark solto).
Mais duas PRs próprias fora da revisão de conteúdo: a imagem do MinIO
(infraestrutura de CI, não Jules) e a ordenação da fila offline (bug real
achado pela própria leva); na sexta, **8 das 23 mescladas diretamente**
(#234, #238, #239, #240, #243, #245, #247 — esta depois de tirar imports sem
uso —, #248) e **15 fechadas**: 10 rejeitadas ou duplicadas com o motivo
técnico em cada uma, e 5 absorvidas em duas consolidações próprias (#258,
#259). Mais duas PRs próprias, a da CI (#257) e a do comentário que protege o
efeito do `exhaustive-deps` (#260); na sétima, **2 das 12 mescladas
diretamente** (#264, depois de tirar um import sem uso, e #268), **2
absorvidas** numa consolidação própria (#275) e **8 fechadas** com o motivo
técnico em cada uma. Mais uma PR própria de correção (#274); na oitava, **1
PR com teste aproveitável** (#278, consolidada e reescrita em #279) e **1 sem
diff** (#277, fechada); na nona, **5 das 18 mescladas diretamente** (#288,
#291, #292, #293, #294), **8 absorvidas** em três consolidações próprias (#299,
#300, #301) e **5 fechadas** (#290, #295, #296, #297, #298) com o motivo
técnico em cada uma; na décima, **1 PR** (#303, testes de `fetchCatalogRules`),
reescrita em #304 porque conflitava com `master` depois da #301 — a primeira
função fina com lógica própria (monta a query string), logo com teste que vale;
a primeira versão do *meu* teste deixou sobreviver a mutação "`?` solto quando
não há filtro" (separava a URL no `?` e não via o sufixo), e só passou a pegá-la
depois de conferir a URL crua; na décima primeira, **30 PRs**: **2 mescladas
diretamente** (#326 e #329, ambas depois de verificadas — a primeira contra os
testes novos da #338, a segunda comparando o estado das tabelas após rodar os
seeds), **21 absorvidas** em duas consolidações próprias (#336, com 20, e #339,
a #307) e **7 fechadas** (#311, #315, #317, #323, #325, #328, #332). Mais duas
PRs próprias fora da revisão de conteúdo (#337, o nome do laudo, e #338, o
expurgo). Suíte: 367 → 441 → 452 → 453 → 469 → 534 → 551 → 554 → 561 → 596
(backend), 15 → 21 → 39 → 40 → 65 → 75 → 81 → 83 (frontend, 4 arquivos até a
quarta leva, 8 desde a quinta; da sexta à oitava nenhuma acrescentou teste de
frontend, a nona acrescentou 10, a décima 6, a décima primeira 2 e a décima
segunda, nenhum; na décima segunda, **22 PRs**: **4 mescladas diretamente**
(#342, #343, #347, #348), **3 absorvidas** em duas consolidações próprias (#363,
com #344 e #354, e #364, com #359) e **15 fechadas** (#341, #345, #346, #349,
#350, #351, #352, #353, #355, #356, #357, #358, #360, #361, #362) com o motivo
técnico em cada uma. Mais uma PR própria, a do relatório do Estágio 0 (#365).
Suíte do backend nesta leva: 596 → 605; na décima terceira, **2 PRs**: a #367
(`_seed_scenarios` do Estágio 0 dividido em `_get_demo_scenarios` e
`_seed_single_scenario`, a sequência da #288) foi **mesclada**, depois de rodar
`seed.py` e `stage0_concierge_seed.py` no `master` e na PR e comparar o estado de
todas as tabelas e os logs — idênticos, sem teste novo, portanto a suíte segue
em 605 —; a #368 (`with_entities(Project.city_ibge)` em `ai_metrics`) foi
**fechada**: `Project` é uma linha estreita, ao contrário da `AIInteraction`
cujo texto motivou a #364, a lista só serve para `len` e para o conjunto de
`city_ibge`, e `projects_list` passaria a ser `Row` enquanto a função que a
recebe continua anotada como `list[Project]`. Não houve achado novo.

**Pendência sem solução de código:** branches de PRs já mescladas ou fechadas
continuam reaparecendo em `origin` depois de apagadas — inclusive branches de
PRs tão antigas quanto #4–#26, e reapareceu de novo durante a quinta e a
sexta levas, com push novo em branches já fechadas na mesma revisão (uma
branch antiga chegou a reaparecer com conteúdo diferente do rejeitado). O Jules
aparenta manter acesso de push ao repositório para além da vida do PR que
abriu. Não há correção do lado do código; a correção é revogar ou
reconfigurar o acesso do Jules no GitHub. Em 2026-12-28 só `master` existia em
`origin`.

---

### Auditoria do código e correções — 2026-12-28

Uma checagem completa por erros e brechas, seguida de correções em PRs pequenas
(#370 a #392), cada uma com as cinco verificações verdes antes de entrar.

| Área | O que mudou | PRs |
|---|---|---|
| Acesso | `client` só no portal e só com as suas obras; papel `curator` para o catálogo compartilhado | #372, #379, #380 |
| Conta | Limite de tentativas, código de uso único, troca e redefinição de senha, reativação de usuário, o último responsável não é desativado; telas de segundo fator e de usuários | #374, #381, #382, #385, #392 |
| Isolamento e sessão | RLS em todas as transações da requisição e do worker; sair apaga o que a sessão carregou; fila offline por pessoa | #373, #376, #384 |
| Dados de entrada | Medidas impossíveis recusadas; erros que só apareciam com Postgres e Redis reais; nomes de arquivo, textos do laudo, pergunta repetida à IA e etapa de tarefa | #371, #375, #388, #389, #390 |
| Coerência | Reimportar não desfaz decisão do curador; a situação do licenciamento vem só dos protocolos | #386, #391 |
| Telas | Next 16 e React 19; data e hora no fuso de quem usa | #377, #378 |
| Operação | Sonda sem detalhe interno; antivírus na composição de produção; versões mínimas de `pypdf`, `PyJWT` e `pillow` | #370, #383, #387 |

Suíte: 605 → 725 (backend) e 83 → 117 (frontend).

**Ao atualizar uma instalação anterior** (detalhes em
[`OPERACAO.md`](OPERACAO.md)):

- rodar as migrations e repetir o `GRANT` do papel da aplicação;
- conceder o papel `curator` com `python grant_curator.py` — sem isso ninguém
  publica regra;
- vincular os clientes às obras — até lá, o portal deles fica vazio;
- reservar 4 GB de memória para o antivírus;
- reinstalar as dependências do backend, para pegar as versões mínimas novas.

O Portão 0 → 1 **não se moveu**: nada disso confere a lei nem traz projeto pago.

---

# Fase D — Liberação do Estágio 1 (encerrada, exceto o D3)

Recorte para rodar **em paralelo ao Estágio 0**, sem construir feature nova.
Tudo aqui era dívida que impedia liberar o que já existe.

> **Nove dos dez itens estão fechados.** O que sobra é o **D3**, e a tabela
> abaixo fica como está — riscada onde foi feito — para que a razão de cada
> item continue legível para quem chegar depois.

A ordem abaixo **não é por esforço, é por bloqueio**: o que trava o Estágio 0 vem
antes do que trava a liberação externa. Cada item é uma worktree e um PR.

### D-A — Bloqueia o Estágio 0 (fazer primeiro)

| # | Item | Esforço | Por quê antes de tudo |
|---|---|---|---|
| ~~**D0**~~ | ~~**CI**: rodar a suíte a cada push e PR, com serviço Postgres~~ | ✅ | Feito em `.github/workflows/ci.yml`. Três jobs: suíte de backend, migrations construídas e revertidas em Postgres, build do frontend. D1 já tem onde rodar os testes de RLS |
| **D3** | **Conferir e publicar o catálogo de Lajeado** | G | Segue **aberto como trabalho**, embora a issue tenha sido fechada como *not planned* em 2026-08-14. É o que libera laudo e portal, e é insumo do Estágio 0, não consequência dele. Precisa de quem confere a lei |
| ~~**D5**~~ | ~~**Instrumentar métricas §11** em endpoint próprio~~ | ✅ | Feito em `GET /api/v1/metrics`, com `services/metrics.py` e a seção `gate_0_to_1`. Custo sai em **tokens**, não em dinheiro: converter exigiria tabela de preços que não existe |
| ~~**D9**~~ | ~~**Backup com restauração testada**, gestão de segredos e destino de deploy~~ | ✅ | Feito em `ops/`, `backend/Dockerfile`, `docker-compose.prod.yml` e [`OPERACAO.md`](OPERACAO.md). O ciclo de restauração roda na CI a cada push. **Escolher o provedor segue pendente** — é decisão de negócio |

### D-B — Bloqueia a liberação externa do Estágio 1

| # | Item | Esforço | Por quê |
|---|---|---|---|
| ~~**D1**~~ | ~~**Ativar RLS** com `SET LOCAL` por transação~~ | ✅ | Feito em `core/tenant.py` e no listener de `core/database.py`, com testes contra Postgres na CI. **`users` ficou fora da política** — login e cadastro precedem o tenant; ver `a4d7e91c5b20` |
| ~~**D2**~~ | ~~**MFA (TOTP)** para `owner`, `admin`, `validator`~~ | ✅ | Feito em `core/mfa.py`. A exigência recai na **ação** (`org:manage`, `catalog:validate`), não no login — exigir na entrada trancaria para fora quem já existe |
| ~~**D4**~~ | ~~**Assinatura real do diário**~~ | ✅ | Feita, e não renomeada: `services/daily_log_signature.py` grava quem, quando e o hash do conteúdo. Diário nasce `rascunho`; alteração posterior devolve `signature_valid=false`, e não assinado devolve `null` |

### D-C — Higiene, sem data (fazer quando abrir espaço)

| # | Item | Esforço | Por quê |
|---|---|---|---|
| ~~**D6**~~ | ~~**Teste de integração real** de storage S3 e clamd~~ | ✅ | Job `integracao` na CI, com MinIO e ClamAV. Os testes **pulam** sem serviço, e um passo falha se pularem |
| ~~**D7**~~ | ~~**Retenção de `ai_interactions`** e `job_records`~~ | ✅ | Feito com a LGPD, em `POST /privacy/purge-*`. Expurga o conteúdo, preserva a proveniência |
| ~~**D8**~~ | ~~**Adotar TanStack Query** no frontend~~ | ✅ | Provedor montado, `useProjects` migrado por dentro (nove páginas, zero alteradas) e `/daily-log` como exemplar. As sete páginas restantes seguem no padrão antigo — ver a nota adiante |

**Não entra na Fase D:** fotos, inspeções, quantitativos, orçamento. São
Estágios 2 e 3 e dependem de portão.

**Critério de encerramento da Fase D:** D-A completo e verificado em CI verde.
D-B pode seguir em paralelo ao Estágio 0, mas **nenhum acesso externo é
concedido antes de D1 e D2 estarem em `master`.**

### Onde a Fase D parou

**Nove dos dez itens estão fechados.** O que sobra é o **D3** — conferir o
catálogo de Lajeado —, e ele nunca foi de engenharia.

| Bloco | Situação |
|---|---|
| D-A (bloqueia o Estágio 0) | D0, D5 e D9 feitos; **D3 aberto** |
| D-B (bloqueia liberação externa) | D1, D2 e D4 feitos |
| D-C (higiene) | D6, D7 e D8 feitos |

As duas issues que restavam, [#30](https://github.com/welz-gui/atlas/issues/30)
(D3) e [#33](https://github.com/welz-gui/atlas/issues/33) (LGPD), foram
**fechadas como *not planned*** em 2026-08-14, a pedido do mantenedor. Fechar
não as resolveu, e as issues registram isso: as sete regras seguem em
`em_validacao`, nenhum `source.article` foi conferido, e as três janelas de
retenção seguem em zero — que significa guardar indefinidamente.

O trabalho continua listado aqui porque o roadmap descreve o que falta ao
produto, e não o que está aberto no rastreador.

### O que a Fase D não mudou

Vale escrever, porque a quantidade de trabalho fechado pode sugerir avanço que
não houve: **o Portão 0 → 1 não se moveu.** Ele pede projetos pagos, recall
medido contra exigência real e ≥ 15 regras publicadas. O contador está em zero
nos três, e continuará até alguém conferir a lei.

O trabalho de observabilidade, feito depois dela, também não moveu o portão —
e nem se propunha a isso.

O que a Fase D fez foi outra coisa, e também vale: tirou do caminho todas as
razões técnicas para não liberar. Antes dela, um cliente externo esbarraria em
RLS inerte, ausência de segundo fator, backup não testado e diário que afirmava
assinatura inexistente. Nenhuma dessas objeções existe mais — resta a que
sempre foi a única que importava.

---

## Busca de dados no frontend (§6.1)

O TanStack Query entrou no **D8**, e o que importa não é a biblioteca — é a
regra que a acompanha:

> **Nenhuma consulta define `initialData` ou `placeholderData` com estrutura
> vazia.** Seria a mesma mentira que a Fase A removeu: a tela diria "nenhum
> empreendimento" enquanto o backend está fora do ar. É o **I13** dentro da
> camada de cache, e há teste para cada decisão em `lib/queryClient.test.ts`.

O que já está migrado:

| | |
|---|---|
| `lib/queryClient.ts` | política de repetição, revalidação e as chaves |
| `lib/useProjects` | consumido por **nove páginas, nenhuma alterada** — a forma de retorno foi preservada de propósito |
| `/daily-log` | exemplar de página completa: consulta, mutação e escrita no cache |

**Nove páginas seguem com `useState` + `useEffect`**, entre elas `/users` e
`/account`, escritas depois do D8. A migração de
cada uma é mecânica, e o exemplar mostra o formato — mas não há teste de
componente que cubra a troca, então cada uma deve ir junto da próxima mudança
que a toque, não em lote.

Ao escrever tela nova: chave em `queryKeys`, `useQuery` para leitura,
`useMutation` para escrita, e **erro exposto**, nunca substituído por lista
vazia.

---

# Dívidas técnicas conhecidas

| Dívida | Impacto | Onde |
|---|---|---|
| Frontend com pouco teste de tela | Das telas, só login, conta e usuários têm testes; há ainda componentes, cliente HTTP, datas e fila offline | `frontend/` |
| Sem cofre de segredos | `repr` não vaza, backend `file` já é compatível com um cofre externo e a rotação de `SECRET_KEY` não derruba MFA; falta o cofre em si, com rotação automática e auditoria de acesso | acompanha a escolha do provedor |
| Sem métricas, rastreamento nem alerta | O log estruturado existe e alimenta os três; falta para onde mandá-los | acompanha a escolha do provedor |
| **Servidor S3 de teste sem manutenção** | A CI usa `bitnamilegacy/minio` numa tag congelada: o MinIO encerrou a distribuição comunitária (Docker Hub 404, Quay 401, `dl.min.io` 410) e a Bitnami não atualiza o arquivo. Sem correção de segurança, mas é servidor descartável de teste. Quando a imagem sumir, o caminho é um servidor S3 mantido — não outro espelho do MinIO | `.github/workflows/ci.yml` |
| Falha intermitente em `Integração` | `test_conteudo_grande_atravessa_em_blocos` falhou **uma vez** em ~25 execuções (`ClientDisconnected` no primeiro `PutObject` de 5 MiB) e passou na repetição. Hipótese não comprovada: o passo de espera sonda `/minio/health/live` e não `/ready`. Amostra pequena demais para afirmar | `.github/workflows/ci.yml` |
| `RuleSource.is_verified` não quer dizer "conferido por pessoa" | Só significa "tem documento **e** artigo"; o critério real é `Rule.is_publishable` (estado + validador). O assistente já omite o artigo de regra não validada (#274), mas `ai/retrieval.py` ainda entrega ao modelo `fonte_conferida` calculado por `is_verified`, e o motor grava `source_is_verified` com o mesmo critério. Não revisado se isso basta no laudo | `regulatory/catalog.py`, `ai/retrieval.py`, `services/regulatory_engine.py` |
| Bloqueio de login é por conta | Quem errar de propósito consegue manter a entrada de outra pessoa bloqueada; sessões abertas não são afetadas | `endpoints/auth.py` |
| Sem recuperação de senha por e-mail | Outra pessoa da gestão define a nova senha; o **único responsável** que esquecer a própria fica sem saída pela tela | `endpoints/auth.py` |
| Ações administrativas sem histórico | Não se registra quem redefiniu senha, desativou ou reativou alguém | `endpoints/auth.py` |
| **QR Code sem página de destino** | O QR aponta para `/verificar/documento/<id>`, que não existe no frontend, e o botão na tela de documentos não faz nada | `endpoints/documents.py`, `app/documents` |
| Caractere nulo vira 500 | No Postgres, texto com `\x00` não é recusado com 422 | tratador de erros do banco |
| Texto muito longo impede o laudo | Milhares de caracteres numa célula não cabem na página do PDF | `services/pdf_report_generator.py` |
| Cabeçalhos HTTP de segurança | Não configurados na API nem no frontend | `app/main.py`, `frontend/` |
| `BACKEND_CORS_ORIGINS` só aceita JSON | Lista separada por vírgula, que o código parece aceitar, impede a API de subir | `core/config.py` |
| Avisos em dependências de desenvolvimento | Vitest, Vite e jsdom; não vão para produção | `frontend/package.json` |
| Papel de backup não documentado | Com RLS, o `pg_dump` precisa de um papel que a `OPERACAO.md` não descreve | `OPERACAO.md`, `ops/` |
| N+1 fora dos três endpoints medidos | Só a lista de protocolos, `prediction-accuracy` e o portal foram medidos e corrigidos (#299). Outras telas que serializam coleções não foram auditadas; `tests/test_protocol_queries.py` é o molde (conta SELECTs entre 2 e 6 filhos, sem fixar número) | `backend/app/api/v1/endpoints/` |
| Testes que dependem de a ordem ser a de criação | As listas ordenadas por `created_at` (portal, histórico de análises) são testadas criando os itens em sequência; se dois forem criados no mesmo instante, a ordem esperada deixa de ser determinística. Não falhou até hoje; se falhar, ordenar também por `id` no endpoint e no teste | `backend/tests/test_portal.py`, `test_regulatory_engine.py` |
| Convenção de datas não escrita (`utcnow()`) | O código usa `datetime.utcnow()` e colunas naive-UTC, mas a convenção não está em lugar nenhum — por isso o Jules propõe `now(UTC)` a cada leva (#296, #360, #361). Além disso, `utcnow()` está **obsoleto** no Python 3.12+ (a saída da suíte já mostra milhares de avisos, entre eles o de `utcnow()`). Migrar de uma vez, não módulo a módulo, e **verificar em Postgres** antes (o fuso da sessão pesa em comparação com coluna sem fuso) | `backend/app/` (todo) |
| Restante do relatório do Estágio 0 fora de `approval_metrics` | Só o bloco de recall passou a ler as métricas oficiais (#365). "Regras Vigentes (Conferidas)" ainda conta `state == vigente`, não `is_publishable` (estado **e** validador); não verifiquei se a diferença é alcançável com dado real. O script segue sem teste de ponta a ponta (`SessionLocal` global) | `backend/stage0_report.py` |
| **Sem provedor de hospedagem** | A imagem e a composição existem; o ambiente, não | `docker-compose.prod.yml` |
| **Catálogo maior, validação parada** | O coletor aumenta a fila do D3 sem que ninguém a consuma | `regulatory/discovery.py` |
| RLS não cobre `users` | Listagem de usuários tem só o filtro de aplicação; as tabelas com trabalho de cliente estão cobertas | `alembic/.../a4d7e91c5b20` |
| **Conexão de produção pode ser superusuária** | Superusuário ignora RLS mesmo com `FORCE`. A política só defende se o app conectar com papel restrito | `OPERACAO.md` |
| Sem refresh token | Sessão de 7 dias sem renovação; troca de senha, redefinição e desativação a encerram | `core/security.py` |
| Sem OCR | PDF digitalizado não é extraível | `services/pdf_parser.py` |
| Sem IFC/DXF/BIM | §3.6 parcial | — |
| Monitor regulatório ausente | O coletor descobre; nada detecta alteração ou revogação depois | §7.2 |
| RAG lexical | Degrada com catálogo grande | `ai/retrieval.py` |
| Fila offline sem mídia | Fotos não sincronizam | `lib/offline.ts` |
| `EAPItem` sem predecessoras | EAP incompleta para §8.8 | `models/domain.py` |
| Nove páginas ainda com estado manual | O padrão existe e está documentado; a migração de cada uma é mecânica e pede teste junto | `frontend/app/` |
| Sem TanStack Table, sem shadcn/ui | Divergência do §6.1 | `frontend/` |

---

# O que **não** fazer agora

Registrado porque cada item já foi tentação em algum momento:

1. **Não relaxar `is_publishable`** para destravar demonstração comercial.
2. **Não construir orçamento** antes do Portão 2 — é o caminho de virar ERP
   genérico, que o §2 descarta.
3. **Não escrever sincronização mobile artesanal** — avalie PowerSync/Electric
   primeiro (§6.3).
4. **Não trocar por pgvector** sem medir falha da busca lexical.
5. **Não deixar a IA publicar nada**, em nenhuma circunstância, por nenhum
   parâmetro de configuração (I8).
6. **Não pular o Estágio 0 de novo.** — *quebrado em 2026-08-12/14.* Quatro
   entregas de Estágio 6 entraram em `master` (#40 a #43) enquanto o Estágio 0
   seguia sem começar. Fica como está, e com a data: uma regra que se apaga
   quando é contrariada não é regra, é ornamento. O custo concreto está na nota
   do mapa dos estágios — catálogo maior, mesma taxa de validação.
7. **Não preencher `source.article` sem ter aberto o texto legal publicado**, e
   isso vale igualmente para YAML, script de seed, migration ou fixture de
   teste. Já aconteceu duas vezes: o protótipo trazia duas citações
   conflitantes para a mesma regra, e o commit `a3955a0` trouxe sete artigos
   vindos de um dicionário — corrigido em
   [#22](https://github.com/welz-gui/atlas/pull/22). Número de artigo plausível
   é indistinguível de número correto para quem lê o laudo.
   **Corolário:** nada além da tela `/catalog`, operada por gente, promove
   regra a `vigente` — script que grava `RuleValidationEvent` está forjando
   trilha de auditoria, qualquer que seja a intenção.
8. **Não medir acurácia contra exigência simulada.** Recall calculado sobre dado
   que nós mesmos inventamos devolve a nossa suposição com aparência de
   evidência. Exigência do órgão entra no sistema porque o órgão a emitiu.
9. **Não commitar em `master`, nem mesclar sem PR.** Inclusive documentação,
   inclusive correção de uma linha, inclusive com pressa. Ver *Como trabalhar*.

---

# Referências

- [`PLANO_DE_IMPLEMENTACAO_v2.md`](PLANO_DE_IMPLEMENTACAO_v2.md) — plano original
- [`REVISAO_ADERENCIA_PLANO_v2.md`](REVISAO_ADERENCIA_PLANO_v2.md) — diagnóstico
  do embrião, Fases A–C detalhadas
- [`../README.md`](../README.md) — como rodar, princípios, limites conhecidos
