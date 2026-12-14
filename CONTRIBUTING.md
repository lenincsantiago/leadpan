# Como contribuir / Contributing

**pt-BR** · [English below](#english)

Obrigado por querer ajudar! O Leadpan é mantido no tempo livre, então PRs pequenos e focados são os mais fáceis de revisar. Issues e pull requests podem ser escritos em **pt-BR ou en-US**.

## Rodar e testar

Requisito: Python 3 (e Node.js só para os testes de JavaScript puro).

```bash
python3 -m leadpan --data-dir /tmp/leadpan-teste   # usa uma pasta de dados de teste
python3 -m unittest                                # roda todos os testes
```

## Regras do projeto

- Só biblioteca padrão do Python e JavaScript puro: **sem frameworks e sem etapa de build**.
- **Nenhum dado pessoal** (nomes, telefones, e-mails reais de pessoas ou empresas) em código, testes, perfis, imagens ou documentos. Use dados falsos: "Empresa Falsa", telefone `(00) 90000-0001`, site `https://exemplo.invalid`.
- Texto novo da interface: a chave é o texto em português. Use `t('...')` no `web/app.js` ou texto direto no `web/index.html`, rode `python3 -m tests.i18n_extract` e acrescente a tradução em `web/locales/en-US.json`. O teste `tests/test_locales.py` confere.
- Mudou comportamento? Escreva o teste antes (ele deve falhar sem a sua mudança).

## Perfis novos (o jeito mais fácil de ajudar)

Um perfil é um arquivo JSON em `profiles/`. Leia [`docs/profiles.md`](docs/profiles.md), copie `profiles/blank.json`, ajuste e rode `python3 -m unittest`. Os testes validam o arquivo. Use só textos genéricos com marcadores como `{n}` e `{me}`.

## Pull requests

1. Abra uma issue antes se a mudança for grande.
2. Faça um fork, crie uma branch e envie o pull request.
3. Preencha o checklist do modelo. O GitHub roda os testes sozinho.

Ao contribuir, você concorda que o seu código usa a licença MIT do projeto. Veja também o [código de conduta](CODE_OF_CONDUCT.md) e a [política de segurança](SECURITY.md).

---

## English

Thanks for wanting to help! Leadpan is maintained in spare time, so small, focused PRs are the easiest to review. Issues and pull requests can be written in **pt-BR or en-US**.

## Run and test

Requirement: Python 3 (and Node.js only for the plain-JavaScript tests).

```bash
python3 -m leadpan --data-dir /tmp/leadpan-test   # uses a throwaway data folder
python3 -m unittest                               # runs every test
```

## Project rules

- Python standard library and plain JavaScript only: **no frameworks and no build step**.
- **No personal data** (real names, phones or e-mails of people or companies) in code, tests, profiles, images or docs. Use fake data: "Empresa Falsa", phone `(00) 90000-0001`, site `https://exemplo.invalid`.
- New interface text: the key is the Portuguese text. Use `t('...')` in `web/app.js` or plain text in `web/index.html`, run `python3 -m tests.i18n_extract` and add the translation to `web/locales/en-US.json`. `tests/test_locales.py` checks it.
- Changing behaviour? Write the test first (it must fail without your change).

## New profiles (the easiest way to help)

A profile is a JSON file in `profiles/`. Read [`docs/profiles.md`](docs/profiles.md), copy `profiles/blank.json`, adjust it and run `python3 -m unittest`. The tests validate the file. Use only generic texts with placeholders such as `{n}` and `{me}`.

## Pull requests

1. Open an issue first if the change is large.
2. Fork, create a branch and send the pull request.
3. Fill in the checklist of the template. GitHub runs the tests by itself.

By contributing, you agree that your code is released under the project's MIT license. See also the [code of conduct](CODE_OF_CONDUCT.md) and the [security policy](SECURITY.md).
