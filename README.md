# Leadpan

**pt-BR** · [English below](#english)

Sistema de prospecção de clientes que roda **no seu computador**: busca empresas no Google Maps, tem uma fila de achados para aprovar, funil de vendas (CRM), mensagens de WhatsApp, propostas e backup. Ele se adapta ao seu ramo por meio de um **perfil** (sites, produtos para empresas ou o seu próprio). Sem frameworks, sem servidor na nuvem: Python, SQLite e JavaScript puro.

## Telas

![Primeira abertura: o Leadpan pergunta o ramo e monta o perfil](docs/screenshots/pt-BR/1-primeira-abertura.png)
![Painel com metas, funil e próximos passos](docs/screenshots/pt-BR/2-painel.png)
![Lista de leads com pontuação de prioridade](docs/screenshots/pt-BR/3-leads.png)
![Funil de vendas em colunas](docs/screenshots/pt-BR/4-funil.png)
![Buscar empresas e aprovar os achados](docs/screenshots/pt-BR/5-buscar-achados.png)
![Tela do perfil de prospecção](docs/screenshots/pt-BR/6-perfil.png)

## Como usar

Requisito: Python 3.10 ou mais novo (testado até o 3.14).

```bash
pipx install git+https://github.com/lenincsantiago/leadpan
leadpan
```

Não tem o `pipx`? Veja o [guia de instalação](docs/install.md) (uma linha para cada sistema). Para atualizar: `pipx upgrade leadpan`. Para ver a versão: `leadpan --version`.

O Leadpan abre no navegador em `http://127.0.0.1:8765`. Opções: `--port N`, `--data-dir PASTA`, `--no-browser`.

**Rodar do código-fonte** (para contribuir): `git clone https://github.com/lenincsantiago/leadpan.git`, entre na pasta e rode `python3 -m leadpan`. Aí os dados ficam em `data/`, ao lado do código.

Na primeira abertura ele faz poucas perguntas (seu nome, ramo, como vende, meta e cidade) e monta o seu perfil. Você pode mudar tudo depois, em **Configurações → Perfil**.

- **Seus dados** ficam numa pasta sua, fora do programa (no Linux `~/.local/share/leadpan`; os outros sistemas estão no [guia](docs/install.md)), em `leadpan.db`, com uma cópia automática por dia em `backups/` (as 7 últimas). Atualizar o Leadpan não apaga nada. Rodando do código-fonte, a pasta é `data/`.
- **Importar um backup:** botão "Restaurar backup" (JSON) ou "Importar CSV".
- **Idioma:** menu no topo (Português do Brasil ou English US). O idioma das mensagens enviadas aos leads é do perfil.
- As pastas `data/` e `private/` e os arquivos `*.db` **não vão para o git** (veja `.gitignore`).

## Buscar empresas no Google Maps

O Leadpan usa o kit [google-maps-scraper-kit](https://github.com/Mahanaicoach/google-maps-scraper-kit) (licença AGPL-3.0, de terceiros, **instalado à parte**; o Leadpan só o chama como programa separado). O passo a passo está em [`docs/scraper-kit.md`](docs/scraper-kit.md).

**Atenção:** raspar o Google Maps vai contra os termos do Google e pode bloquear o seu IP por um tempo: busque pouco. Telefones e e-mails são dados pessoais (LGPD): use só para contato comercial legítimo.

## Perfis

Um perfil é um arquivo JSON em `profiles/` (tipos de cliente, pontos, mensagens e campos). Criar um novo não exige programar: veja [`docs/profiles.md`](docs/profiles.md).

## Como funciona por dentro

Veja [`docs/architecture.md`](docs/architecture.md).

## Testes

```bash
python3 -m unittest
```

## Contribuir

Contribuições são bem-vindas, em pt-BR ou en-US: veja [`CONTRIBUTING.md`](CONTRIBUTING.md), o [código de conduta](CODE_OF_CONDUCT.md) e a [política de segurança](SECURITY.md).

## Avisos

Dados de empresas e telefones são dados pessoais: use com responsabilidade e respeite a LGPD (e leis equivalentes, como GDPR e CCPA). Este projeto e a sua documentação **não são aconselhamento jurídico**.

## Licença

MIT. Veja [`LICENSE`](LICENSE) e [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

---

## English

Customer prospecting that runs **on your own computer**: Google Maps business search, a findings queue to approve from, sales funnel (CRM), WhatsApp messages, proposals and backups. It adapts to your field through a **profile** (websites, products for businesses, or your own). No frameworks and no cloud server: Python, SQLite and plain JavaScript.

## Screenshots

![First run: Leadpan asks about your field and builds your profile](docs/screenshots/en-US/1-primeira-abertura.png)
![Dashboard with goals, funnel and next steps](docs/screenshots/en-US/2-painel.png)
![Lead list with priority score](docs/screenshots/en-US/3-leads.png)
![Sales funnel in columns](docs/screenshots/en-US/4-funil.png)
![Search for businesses and approve the findings](docs/screenshots/en-US/5-buscar-achados.png)
![Prospecting profile screen](docs/screenshots/en-US/6-perfil.png)

## Usage

Requirement: Python 3.10 or newer (tested up to 3.14).

```bash
pipx install git+https://github.com/lenincsantiago/leadpan
leadpan
```

No `pipx`? See the [install guide](docs/install.md) (one line per system). To update: `pipx upgrade leadpan`. To see the version: `leadpan --version`.

Leadpan opens in your browser at `http://127.0.0.1:8765` (options: `--port N`, `--data-dir DIR`, `--no-browser`).

**Run from source** (to contribute): `git clone https://github.com/lenincsantiago/leadpan.git`, enter the folder and run `python3 -m leadpan`. Your data then lives in `data/`, next to the code.

On first run it asks a few questions (your name, field, how you sell, goal and city) and builds your profile. You can change everything later in **Settings → Profile**.

- **Your data** lives in a folder of yours, outside the program (on Linux `~/.local/share/leadpan`; other systems are in the [guide](docs/install.md)), in `leadpan.db`, with one automatic copy per day in `backups/` (the last 7). Updating Leadpan deletes nothing. Running from source, the folder is `data/`.
- **Import a backup:** "Restore backup" (JSON) or "Import CSV".
- **Language:** menu at the top (Português do Brasil or English US). The language of the messages sent to leads belongs to the profile.
- `data/`, `private/` and `*.db` files **are not committed to git** (see `.gitignore`).

## Searching Google Maps

Leadpan uses the [google-maps-scraper-kit](https://github.com/Mahanaicoach/google-maps-scraper-kit) (AGPL-3.0 license, third-party, **installed separately**; Leadpan only calls it as a separate program). Step by step in [`docs/scraper-kit.md`](docs/scraper-kit.md).

**Warning:** scraping Google Maps goes against Google's terms and can get your IP blocked for a while: search sparingly. Phone numbers and e-mails are personal data (LGPD/GDPR): use them only for legitimate business contact.

## Profiles

A profile is a JSON file in `profiles/` (client types, points, messages and fields). Creating a new one needs no programming: see [`docs/profiles.md`](docs/profiles.md).

## How it works inside

See [`docs/architecture.md`](docs/architecture.md).

## Tests

```bash
python3 -m unittest
```

## Contributing

Contributions are welcome, in pt-BR or en-US: see [`CONTRIBUTING.md`](CONTRIBUTING.md), the [code of conduct](CODE_OF_CONDUCT.md) and the [security policy](SECURITY.md).

## Notices

Company data and phone numbers are personal data: use them responsibly and follow your local privacy law (e.g. LGPD, GDPR, CCPA). This project and its documentation are **not legal advice**.

## License

MIT. See [`LICENSE`](LICENSE) and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
