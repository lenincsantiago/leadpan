# Guia de perfis / Profiles guide

**pt-BR** · [English below](#english)

Um **perfil** é um arquivo JSON em `profiles/` que diz ao Leadpan quem buscar, o que vale pontos, o que escrever nas mensagens e quais campos mostrar. Não precisa programar: copie `profiles/blank.json`, ajuste e rode `python3 -m unittest`. Os testes validam o arquivo.

O Leadpan já vem com três perfis: `sites` (vender sites e marketing digital), `b2b` (vender produtos ou serviços para empresas) e `blank` (em branco). Os tipos de cliente ficam em `profiles/client-types.json`.

## Campos do arquivo

| Campo | Para que serve |
|---|---|
| `id`, `version`, `baseId`, `baseVersion` | Identificação. `id` usa só letras, números, `-` e `_`. `version` começa em 1. |
| `name`, `description` | Textos por idioma: `{ "pt-BR": "...", "en-US": "..." }`. |
| `sells` | `"once"` (venda única) ou `"recurring"` (mensal). Padrão dos leads novos. |
| `me`, `business`, `city`, `goalPerMonth` | Respostas da primeira abertura. Nos perfis prontos ficam vazios (`goalPerMonth` 0). |
| `clientTypes` | Lista de ids de `client-types.json` marcados no perfil. |
| `searchDefaults` | `noWebsite`, `hasPhone` (verdadeiro ou falso), `minRating` (0 a 5 ou `null`) e `minReviews` (número ou `null`). Preenchem a tela Buscar. |
| `signals` | Pontos de cada sinal (veja abaixo), inteiros de 0 a 40. |
| `nuggetMin` | Pontuação a partir da qual o lead é uma "pepita": de 1 a 100. |
| `fields` | Quais campos aparecem (veja abaixo), verdadeiro ou falso. |
| `messageLang` | Idioma das mensagens enviadas ao lead: `"pt-BR"` ou `"en-US"`. |
| `cadence` | Dias até o próximo retorno depois de cada mensagem, de 0 a 60: `first`, `offer`, `follow_up`, `last`, `proposal`. |
| `defaultPain` | Frase usada no marcador `{pain}` quando a categoria do lead não casa com nenhum tipo de cliente. |
| `praise` | Frases do elogio por idioma: `withReviews` e `noReviews`. |
| `messages` | Textos de cada mensagem (`first`, `offer`, `follow_up`, `last`, `proposal`), por idioma. |
| `proposal` | Textos da proposta, por idioma. |

### Sinais (`signals`)

Os pontos de dados do lead: `noWebsite` (não tem site), `poorSite` (site ruim, marcado à mão), `lowRating` (nota abaixo de 4), `manyReviews` (100 avaliações ou mais) e `hasEmail` (tem e-mail). Os sinais do funil (temperatura, retorno vencido, em proposta, respondeu, valor alto) valem para todo perfil e não são configuráveis. A pontuação passa de 100? Ela para em 100.

### Campos (`fields`)

`siteStatus`, `siteCost`, `packageName`, `monthlyRevenue` e `noSiteCard`. Um campo desligado some da tela, mas o dado continua guardado no lead.

## Textos, variantes e marcadores

Cada mensagem e a proposta são uma **lista de variantes** por idioma. Cada variante tem `text` e, opcionalmente, `when`. Vale a primeira variante cuja condição bate; a **última não pode ter `when`** (é o padrão). Condições possíveis: `site` (`"none"` ou `"has"`), `formal` (verdadeiro ou falso, do tipo de cliente) e `sells` (`"once"` ou `"recurring"`).

Marcadores permitidos nos textos: `{n}` (empresa do lead), `{me}` (seu nome), `{business}` (seu negócio), `{city}` (sua cidade), `{pain}` (a dor do tipo de cliente), `{praise}` (o elogio, só com nota 4 ou mais), `{value}`, `{monthly}` e `{deadline}`. Dentro de `praise` valem também `{rating}` e `{reviews}`. Qualquer outro `{...}` é recusado.

## Limites

O arquivo tem no máximo 100 KB e cada texto no máximo 4000 caracteres. Pesos de 0 a 40, `nuggetMin` de 1 a 100, cadência de 0 a 60. O servidor valida tudo e mostra o campo que falhou.

## Regras para contribuir um perfil

Use **só textos genéricos**: sem nome, cidade, preço, telefone ou condição de contrato reais. O que é pessoal fica no perfil do próprio usuário, que mora no banco de dados dele, não no repositório.

---

## English

A **profile** is a JSON file in `profiles/` that tells Leadpan who to search for, what earns points, what to write in the messages and which fields to show. No programming needed: copy `profiles/blank.json`, adjust it and run `python3 -m unittest`. The tests validate the file.

Leadpan ships with three profiles: `sites` (selling websites and digital marketing), `b2b` (selling products or services to businesses) and `blank`. Client types live in `profiles/client-types.json`.

## File fields

| Field | What it is for |
|---|---|
| `id`, `version`, `baseId`, `baseVersion` | Identification. `id` uses letters, numbers, `-` and `_` only. `version` starts at 1. |
| `name`, `description` | Texts per language: `{ "pt-BR": "...", "en-US": "..." }`. |
| `sells` | `"once"` (one-time sale) or `"recurring"` (monthly). Default of new leads. |
| `me`, `business`, `city`, `goalPerMonth` | Answers from the first-run questions. Empty in the ready-made profiles (`goalPerMonth` 0). |
| `clientTypes` | List of ids from `client-types.json` ticked in the profile. |
| `searchDefaults` | `noWebsite`, `hasPhone` (true or false), `minRating` (0 to 5 or `null`) and `minReviews` (number or `null`). They pre-fill the Search screen. |
| `signals` | Points for each signal (see below), integers from 0 to 40. |
| `nuggetMin` | Score from which a lead is a "nugget": 1 to 100. |
| `fields` | Which fields are shown (see below), true or false. |
| `messageLang` | Language of the messages sent to the lead: `"pt-BR"` or `"en-US"`. |
| `cadence` | Days until the next follow-up after each message, 0 to 60: `first`, `offer`, `follow_up`, `last`, `proposal`. |
| `defaultPain` | Sentence used by the `{pain}` placeholder when the lead's category matches no client type. |
| `praise` | Compliment sentences per language: `withReviews` and `noReviews`. |
| `messages` | Text of each message (`first`, `offer`, `follow_up`, `last`, `proposal`), per language. |
| `proposal` | Proposal texts, per language. |

### Signals (`signals`)

Points from lead data: `noWebsite` (no website), `poorSite` (poor website, set by hand), `lowRating` (rating below 4), `manyReviews` (100 reviews or more) and `hasEmail` (has an e-mail). Funnel signals (temperature, overdue follow-up, in proposal, replied, high value) apply to every profile and are not configurable. Score over 100? It stops at 100.

### Fields (`fields`)

`siteStatus`, `siteCost`, `packageName`, `monthlyRevenue` and `noSiteCard`. A field turned off disappears from the screen, but its data stays stored on the lead.

## Texts, variants and placeholders

Each message and the proposal are a **list of variants** per language. A variant has `text` and, optionally, `when`. The first variant whose condition matches wins; the **last one must not have `when`** (it is the default). Possible conditions: `site` (`"none"` or `"has"`), `formal` (true or false, from the client type) and `sells` (`"once"` or `"recurring"`).

Placeholders allowed in texts: `{n}` (the lead's company), `{me}` (your name), `{business}` (your business), `{city}` (your city), `{pain}` (the client type's pain), `{praise}` (the compliment, only with a rating of 4 or more), `{value}`, `{monthly}` and `{deadline}`. Inside `praise`, `{rating}` and `{reviews}` are also valid. Any other `{...}` is rejected.

## Limits

The file is at most 100 KB and each text at most 4000 characters. Weights 0 to 40, `nuggetMin` 1 to 100, cadence 0 to 60. The server validates everything and shows the field that failed.

## Rules for contributing a profile

Use **generic texts only**: no real name, city, price, phone number or contract terms. Anything personal lives in the user's own profile, stored in their database, not in the repository.
