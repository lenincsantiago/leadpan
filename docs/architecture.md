# Arquitetura / Architecture

**pt-BR** · [English below](#english)

O Leadpan é um app **local**: um servidor Python da biblioteca padrão, um banco SQLite e telas em HTML, CSS e JavaScript puros. Sem frameworks e sem etapa de build. Tudo roda no computador da pessoa.

```
Navegador (web/) <-- API JSON local --> Servidor Python (leadpan/) <--> SQLite (data/leadpan.db)
                                              |
                                              +--> kit do scraper (programa separado) --> Google Maps
```

## Pastas

| Pasta | O que tem |
|---|---|
| `leadpan/` | `__main__.py` (comando), `server.py` (API e arquivos estáticos), `db.py` (SQLite), `importer.py` (importar CSV e backup JSON), `kit.py` (achar o kit e ler o CSV), `findings.py` (achados e chaves anti-duplicado), `runner.py` (executa o `scrape.py` do kit), `profiles.py` (valida e lê perfis). |
| `web/` | `index.html`, `app.js`, `i18n.js`, `phone.js`, `js/` (módulos puros: roteador, gráficos, abas, movimento, busca, motor do perfil), `css/`, `locales/` (pt-BR e en-US), `fonts/`, `img/`. |
| `profiles/` | Perfis prontos e o catálogo de tipos de cliente (JSON). |
| `tests/` | `python3 -m unittest`. Inclui testes em Node dos módulos JavaScript puros e um kit falso (`tests/fakekit.py`). |

## Banco de dados

Um arquivo `leadpan.db` (SQLite) na pasta de dados (`data/` por padrão, ou `--data-dir`). Tabelas: `leads` (um documento JSON por lead), `settings`, `meta` (a revisão `rev`), `searches` e `findings`. A cada dia de uso o Leadpan guarda uma cópia em `backups/` (as 7 últimas).

## API local

Só em `127.0.0.1`. Toda rota confere os cabeçalhos `Host` e `Origin` (outros sites não conseguem chamar a API). As escritas de leads usam a revisão `X-Rev`: se outra aba mudou a base, o servidor responde `409`.

| Rota | O que faz |
|---|---|
| `GET /api/leads`, `PUT /api/leads` (`?replace=1` com `X-Rev`), `DELETE /api/leads` | Ler, gravar e apagar leads. |
| `GET /api/settings`, `PUT /api/settings` | Configurações do usuário (a chave `profile` é recusada aqui). |
| `GET /api/info` | Pasta de dados, último backup, total de leads. |
| `POST /api/import` | Importar CSV ou backup JSON. |
| `GET /api/export.json` | Backup completo. |
| `GET /api/kit` | Se o kit do scraper foi achado e se o motor está ligado. |
| `GET /api/searches`, `POST /api/searches`, `GET /api/searches/<id>`, `POST /api/searches/<id>/cancel` | Buscas no Google Maps (uma por vez). |
| `GET /api/findings`, `POST /api/findings/approve`, `POST /api/findings/discard`, `POST /api/findings/restore` | A fila de achados: aprovar vira lead, descartar e restaurar. |
| `GET /api/profiles` | Perfis prontos e catálogo de tipos de cliente. |
| `GET /api/profile`, `PUT /api/profile` | O perfil ativo; o `PUT` valida tudo no servidor. |

## O kit do scraper

O `runner.py` executa o `scrape.py` do kit com uma **lista de argumentos, sem shell**, e só com valores validados. Texto vindo do Google nunca vira comando, caminho ou URL. Uma busca por vez; cancelar usa Ctrl+C (SIGINT) primeiro, e `terminate` e `kill` como reserva.

## Perfil

O perfil é um arquivo de dados (veja [`profiles.md`](profiles.md)). O servidor valida e guarda a cópia ativa em `settings`. O motor `web/js/profile.js` (funções puras) calcula pontuação, mensagens e proposta; o `app.js` só o chama.

## Segurança em poucas linhas

Escuta só em `127.0.0.1`; verificação de `Host` e `Origin`; página com CSP restrita (`script-src 'self'`); `X-Frame-Options: DENY`; todo texto externo (do Google, do perfil, do usuário) é mostrado com escape ou `textContent`. Veja [`SECURITY.md`](../SECURITY.md).

---

## English

Leadpan is a **local** app: a Python standard-library server, a SQLite database and screens in plain HTML, CSS and JavaScript. No frameworks and no build step. Everything runs on the user's computer.

```
Browser (web/) <-- local JSON API --> Python server (leadpan/) <--> SQLite (data/leadpan.db)
                                            |
                                            +--> scraper kit (separate program) --> Google Maps
```

## Folders

| Folder | What is in it |
|---|---|
| `leadpan/` | `__main__.py` (command), `server.py` (API and static files), `db.py` (SQLite), `importer.py` (CSV and JSON backup import), `kit.py` (find the kit and read its CSV), `findings.py` (findings and anti-duplicate keys), `runner.py` (runs the kit's `scrape.py`), `profiles.py` (validates and reads profiles). |
| `web/` | `index.html`, `app.js`, `i18n.js`, `phone.js`, `js/` (pure modules: router, charts, tabs, motion, search, profile engine), `css/`, `locales/` (pt-BR and en-US), `fonts/`, `img/`. |
| `profiles/` | Ready-made profiles and the client-type catalog (JSON). |
| `tests/` | `python3 -m unittest`. Includes Node tests of the plain JavaScript modules and a fake kit (`tests/fakekit.py`). |

## Database

One `leadpan.db` file (SQLite) in the data folder (`data/` by default, or `--data-dir`). Tables: `leads` (one JSON document per lead), `settings`, `meta` (the `rev` revision), `searches` and `findings`. Each day of use Leadpan keeps a copy in `backups/` (the last 7).

## Local API

`127.0.0.1` only. Every route checks the `Host` and `Origin` headers (other websites cannot call the API). Lead writes use the `X-Rev` revision: if another tab changed the data, the server answers `409`.

| Route | What it does |
|---|---|
| `GET /api/leads`, `PUT /api/leads` (`?replace=1` with `X-Rev`), `DELETE /api/leads` | Read, save and delete leads. |
| `GET /api/settings`, `PUT /api/settings` | User settings (the `profile` key is refused here). |
| `GET /api/info` | Data folder, last backup, lead count. |
| `POST /api/import` | Import a CSV or a JSON backup. |
| `GET /api/export.json` | Full backup. |
| `GET /api/kit` | Whether the scraper kit was found and whether the engine is running. |
| `GET /api/searches`, `POST /api/searches`, `GET /api/searches/<id>`, `POST /api/searches/<id>/cancel` | Google Maps searches (one at a time). |
| `GET /api/findings`, `POST /api/findings/approve`, `POST /api/findings/discard`, `POST /api/findings/restore` | The findings queue: approving creates a lead; discard and restore. |
| `GET /api/profiles` | Ready-made profiles and client-type catalog. |
| `GET /api/profile`, `PUT /api/profile` | The active profile; `PUT` validates everything on the server. |

## The scraper kit

`runner.py` runs the kit's `scrape.py` with an **argument list, no shell**, using validated values only. Text coming from Google never becomes a command, a path or a URL. One search at a time; cancelling uses Ctrl+C (SIGINT) first, with `terminate` and `kill` as fallbacks.

## Profile

The profile is a data file (see [`profiles.md`](profiles.md)). The server validates it and stores the active copy in `settings`. The `web/js/profile.js` engine (pure functions) computes score, messages and proposal; `app.js` only calls it.

## Security in a few lines

Listens on `127.0.0.1` only; `Host` and `Origin` checks; a page with a strict CSP (`script-src 'self'`); `X-Frame-Options: DENY`; every external text (from Google, the profile, the user) is shown escaped or through `textContent`. See [`SECURITY.md`](../SECURITY.md).
