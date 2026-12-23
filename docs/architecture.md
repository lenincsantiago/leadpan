# Arquitetura / Architecture

**pt-BR** · [English below](#english)

O Leadpan é um app **local**: um servidor Python da biblioteca padrão, um banco SQLite e telas em HTML, CSS e JavaScript puros. Sem frameworks e sem etapa de build. Tudo roda no computador da pessoa.

**Pastas e instalação.** O pacote instalado (`pipx`) leva as telas e os perfis para dentro de si (`leadpan/web` e `leadpan/profile_files`, mapeadas no `pyproject.toml`); rodando do código-fonte elas ficam em `web/` e `profiles/`. `leadpan/paths.py` acha as duas pastas nos dois casos e escolhe a pasta de dados: `data/` ao lado do código-fonte, ou a pasta do usuário quando instalado. Ver [install.md](install.md).

```
Navegador (web/) <-- API JSON local --> Servidor Python (leadpan/) <--> SQLite (data/leadpan.db)
                                              |
                                              +--> kit do scraper (programa separado) --> Google Maps
```

## Pastas

| Pasta | O que tem |
|---|---|
| `leadpan/` | `__main__.py` (comando), `server.py` (API e arquivos estáticos), `db.py` (SQLite), `importer.py` (importar CSV e backup JSON), `kit.py` (achar o kit e ler o CSV), `findings.py` (achados e chaves anti-duplicado), `runner.py` (executa o `scrape.py` do kit), `profiles.py` (valida e lê perfis), `funnel.py` (valida o funil de vendas). |
| `web/` | `index.html`, `app.js`, `i18n.js`, `phone.js`, `js/` (módulos puros: roteador, gráficos, abas, movimento, busca, motor do perfil), `css/`, `locales/` (pt-BR e en-US), `fonts/`, `img/`. |
| `profiles/` | Perfis prontos, o catálogo de tipos de cliente e o funil de vendas padrão (JSON). |
| `tests/` | `python3 -m unittest`. Inclui testes em Node dos módulos JavaScript puros e um kit falso (`tests/fakekit.py`). |

## Banco de dados

Um arquivo `leadpan.db` (SQLite) na pasta de dados (`data/` por padrão, ou `--data-dir`). Tabelas: `leads` (um documento JSON por lead), `settings`, `meta` (a revisão `rev`), `searches`, `findings` e `tasks` (tarefas de BDR: tipo, data, hora, resultado; apagar um lead apaga as tarefas dele; mudar tarefas não muda a `rev` dos leads). A cada dia de uso o Leadpan guarda uma cópia em `backups/` (as 7 últimas). Apagar é sempre uma ação do usuário, com confirmação: achados aprovados e descartados e buscas antigas podem ser apagados (apagar um achado descartado deixa o lugar voltar nas buscas; os leads de achados aprovados continuam) e "Apagar dados" em Configurações esvazia leads, tarefas, achados e buscas depois de guardar uma cópia em `backups/`.

## API local

Só em `127.0.0.1`. Toda rota confere os cabeçalhos `Host` e `Origin` (outros sites não conseguem chamar a API). As escritas de leads usam a revisão `X-Rev`: se outra aba mudou a base, o servidor responde `409`.

| Rota | O que faz |
|---|---|
| `GET /api/leads`, `PUT /api/leads` (`?replace=1` com `X-Rev`), `DELETE /api/leads` | Ler, gravar e apagar leads. |
| `GET /api/settings`, `PUT /api/settings` | Configurações do usuário (as chaves `profile` e `funnel` são recusadas aqui). |
| `GET /api/info` | Pasta de dados, último backup, total de leads. |
| `POST /api/import` | Importar CSV ou backup JSON. |
| `GET /api/export.json` | Backup completo. |
| `GET /api/kit` | Se o kit do scraper foi achado e se o motor está ligado. |
| `GET /api/searches`, `POST /api/searches`, `GET /api/searches/<id>`, `POST /api/searches/<id>/cancel` | Buscas no Google Maps (uma por vez). |
| `GET /api/findings`, `POST /api/findings/approve`, `POST /api/findings/discard`, `POST /api/findings/restore` | A fila de achados: aprovar vira lead, descartar e restaurar. |
| `GET /api/profiles` | Perfis prontos e catálogo de tipos de cliente. |
| `GET /api/profile`, `PUT /api/profile` | O perfil ativo; o `PUT` valida tudo no servidor. |
| `DELETE /api/searches/<id>` | Apaga uma busca e os achados novos e descartados dela (os aprovados ficam: já são leads); recusa (`409`) enquanto ela roda. |
| `POST /api/reset` | Apaga todos os leads, tarefas, achados e buscas (perfil, funil e configurações ficam) depois de guardar uma cópia em `backups/`; exige `{"confirm": true}`; recusa (`409`) enquanto uma busca roda. |
| `DELETE /api/findings` | Apaga achados aprovados ou descartados (por ids, ou todos de um estado); achados novos nunca. Apagar um descartado deixa o lugar voltar nas buscas. |
| `GET /api/tasks`, `POST /api/tasks`, `PUT /api/tasks/<id>`, `DELETE /api/tasks/<id>`, `PUT /api/tasks?replace=1` | Tarefas de BDR (ligação, WhatsApp, e-mail, agendamento): criar, concluir com resultado padronizado, reagendar, apagar e restaurar de backup. |
| `GET /api/funnel`, `PUT /api/funnel` | O funil de vendas ativo (etapas editáveis) e o padrão; o `PUT` valida e recusa (`409`) remover etapa que ainda tem leads. |

## O kit do scraper

O `runner.py` executa o `scrape.py` do kit com uma **lista de argumentos, sem shell**, e só com valores validados. Texto vindo do Google nunca vira comando, caminho ou URL. Uma busca por vez; cancelar usa Ctrl+C (SIGINT) primeiro, e `terminate` e `kill` como reserva.

## Perfil

O perfil é um arquivo de dados (veja [`profiles.md`](profiles.md)). O servidor valida e guarda a cópia ativa em `settings`. O motor `web/js/profile.js` (funções puras) calcula pontuação, mensagens e proposta; o `app.js` só o chama.

## Funil de vendas

As etapas do kanban também são um arquivo de dados (`profiles/funnel.json`): cada etapa tem uma chave estável, o nome em pt-BR e en-US e um tipo (`work`, `won`, `lost`, `nurture`). O servidor valida e guarda a cópia ativa em `settings`; o campo `status` do lead guarda a **chave** da etapa. Cada etapa de trabalho pode ter uma `entryTask` (tipo e prazo em dias): é a tarefa criada quando o achado aprovado cai na primeira etapa. O catálogo de tipos e resultados de tarefa está em `leadpan/tasks.py` e em `web/js/tasks.js` (um teste confere que são iguais); o lead mostra "Retorno" e "Próxima ação" a partir da tarefa aberta mais próxima. Ao concluir uma tarefa o app sugere o próximo passo (tabela `SUGGESTIONS` em `leadpan/tasks.py`, espelhada em `web/js/tasks.js`); mover um lead para Nutrição pede a data de volta e cria a tarefa de retorno; o Painel mostra métricas de BDR, calculadas no navegador; ao aprovar achados em massa o servidor espalha as primeiras tarefas por no máximo `dailyTaskCap` por dia (padrão 20). As regras puras ficam em `web/js/funnel.js`; o usuário edita as etapas em Configurações.

## Segurança em poucas linhas

Escuta só em `127.0.0.1`; verificação de `Host` e `Origin`; página com CSP restrita (`script-src 'self'`); `X-Frame-Options: DENY`; todo texto externo (do Google, do perfil, do usuário) é mostrado com escape ou `textContent`. Veja [`SECURITY.md`](../SECURITY.md).

---

## English

Leadpan is a **local** app: a Python standard-library server, a SQLite database and screens in plain HTML, CSS and JavaScript. No frameworks and no build step. Everything runs on the user's computer.

**Folders and install.** The installed package (`pipx`) carries the screens and profiles inside itself (`leadpan/web` and `leadpan/profile_files`, mapped in `pyproject.toml`); running from source they stay in `web/` and `profiles/`. `leadpan/paths.py` finds both folders in either case and picks the data folder: `data/` next to the source, or the user's own folder when installed. See [install.md](install.md).

```
Browser (web/) <-- local JSON API --> Python server (leadpan/) <--> SQLite (data/leadpan.db)
                                            |
                                            +--> scraper kit (separate program) --> Google Maps
```

## Folders

| Folder | What is in it |
|---|---|
| `leadpan/` | `__main__.py` (command), `server.py` (API and static files), `db.py` (SQLite), `importer.py` (CSV and JSON backup import), `kit.py` (find the kit and read its CSV), `findings.py` (findings and anti-duplicate keys), `runner.py` (runs the kit's `scrape.py`), `profiles.py` (validates and reads profiles), `funnel.py` (validates the sales funnel). |
| `web/` | `index.html`, `app.js`, `i18n.js`, `phone.js`, `js/` (pure modules: router, charts, tabs, motion, search, profile engine), `css/`, `locales/` (pt-BR and en-US), `fonts/`, `img/`. |
| `profiles/` | Ready-made profiles, the client-type catalog and the default sales funnel (JSON). |
| `tests/` | `python3 -m unittest`. Includes Node tests of the plain JavaScript modules and a fake kit (`tests/fakekit.py`). |

## Database

One `leadpan.db` file (SQLite) in the data folder (`data/` by default, or `--data-dir`). Tables: `leads` (one JSON document per lead), `settings`, `meta` (the `rev` revision), `searches`, `findings` and `tasks` (BDR tasks: type, date, time, outcome; deleting a lead deletes its tasks; changing tasks does not change the leads `rev`). Each day of use Leadpan keeps a copy in `backups/` (the last 7). Deleting is always a user action with confirmation: approved and discarded findings and old searches can be deleted (deleting a discarded finding lets the place come back in searches; the leads of approved findings stay) and "Delete data" in Settings empties leads, tasks, findings and searches after saving a copy in `backups/`.

## Local API

`127.0.0.1` only. Every route checks the `Host` and `Origin` headers (other websites cannot call the API). Lead writes use the `X-Rev` revision: if another tab changed the data, the server answers `409`.

| Route | What it does |
|---|---|
| `GET /api/leads`, `PUT /api/leads` (`?replace=1` with `X-Rev`), `DELETE /api/leads` | Read, save and delete leads. |
| `GET /api/settings`, `PUT /api/settings` | User settings (the `profile` and `funnel` keys are refused here). |
| `GET /api/info` | Data folder, last backup, lead count. |
| `POST /api/import` | Import a CSV or a JSON backup. |
| `GET /api/export.json` | Full backup. |
| `GET /api/kit` | Whether the scraper kit was found and whether the engine is running. |
| `GET /api/searches`, `POST /api/searches`, `GET /api/searches/<id>`, `POST /api/searches/<id>/cancel` | Google Maps searches (one at a time). |
| `GET /api/findings`, `POST /api/findings/approve`, `POST /api/findings/discard`, `POST /api/findings/restore` | The findings queue: approving creates a lead; discard and restore. |
| `GET /api/profiles` | Ready-made profiles and client-type catalog. |
| `GET /api/profile`, `PUT /api/profile` | The active profile; `PUT` validates everything on the server. |
| `DELETE /api/searches/<id>` | Deletes a search and its new and discarded findings (approved ones stay: they are leads now); refuses (`409`) while it runs. |
| `POST /api/reset` | Deletes all leads, tasks, findings and searches (profile, funnel and settings stay) after saving a copy in `backups/`; needs `{"confirm": true}`; refuses (`409`) while a search runs. |
| `DELETE /api/findings` | Deletes approved or discarded findings (by ids, or all of one state); new findings never. Deleting a discarded one lets the place come back in searches. |
| `GET /api/tasks`, `POST /api/tasks`, `PUT /api/tasks/<id>`, `DELETE /api/tasks/<id>`, `PUT /api/tasks?replace=1` | BDR tasks (call, WhatsApp, e-mail, meeting): create, complete with a standard outcome, reschedule, delete and restore from backup. |
| `GET /api/funnel`, `PUT /api/funnel` | The active sales funnel (editable stages) and the default one; `PUT` validates and refuses (`409`) removing a stage that still has leads. |

## The scraper kit

`runner.py` runs the kit's `scrape.py` with an **argument list, no shell**, using validated values only. Text coming from Google never becomes a command, a path or a URL. One search at a time; cancelling uses Ctrl+C (SIGINT) first, with `terminate` and `kill` as fallbacks.

## Profile

The profile is a data file (see [`profiles.md`](profiles.md)). The server validates it and stores the active copy in `settings`. The `web/js/profile.js` engine (pure functions) computes score, messages and proposal; `app.js` only calls it.

## Sales funnel

The kanban stages are a data file too (`profiles/funnel.json`): each stage has a stable key, a pt-BR and an en-US name and a kind (`work`, `won`, `lost`, `nurture`). The server validates it and stores the active copy in `settings`; a lead's `status` field holds the stage **key**. Each work stage may carry an `entryTask` (type and due in days): the task created when an approved finding lands in the first stage. The task catalog of types and outcomes lives in `leadpan/tasks.py` and `web/js/tasks.js` (a test checks they match); a lead's follow-up date and next action mirror its nearest open task. On completing a task the app suggests the next step (`SUGGESTIONS` table in `leadpan/tasks.py`, mirrored in `web/js/tasks.js`); moving a lead to Nurture asks for a return date and creates the return task; the dashboard shows BDR metrics computed in the browser; when approving findings in bulk the server spreads the first tasks over at most `dailyTaskCap` per day (default 20). The pure rules live in `web/js/funnel.js`; users edit the stages in Settings.

## Security in a few lines

Listens on `127.0.0.1` only; `Host` and `Origin` checks; a page with a strict CSP (`script-src 'self'`); `X-Frame-Options: DENY`; every external text (from Google, the profile, the user) is shown escaped or through `textContent`. See [`SECURITY.md`](../SECURITY.md).
