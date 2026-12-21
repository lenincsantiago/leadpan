# Instalar o kit do scraper / Installing the scraper kit

**pt-BR** · [English below](#english)

O Leadpan busca empresas no Google Maps usando o kit [google-maps-scraper-kit](https://github.com/Mahanaicoach/google-maps-scraper-kit), de terceiros, com licença **AGPL-3.0**. O kit é **instalado à parte**: o Leadpan não copia nem embute o código dele, só o chama como um programa separado (`scripts/scrape.py` e `scripts/engine.py`).

## Passo a passo

1. Instale o kit seguindo o README dele. Ele precisa de **Python 3 e Google Chrome** (ou Chromium, Edge ou Brave).
2. Deixe o kit em `~/google-maps-scraper-kit` **ou** guarde a pasta onde quiser.
3. No Leadpan, abra **Configurações**, campo **Pasta do kit**, e informe o caminho (deixe em branco se usou `~/google-maps-scraper-kit`).
4. Abra **Buscar**, escolha o tipo de cliente, a cidade e os filtros, e clique em **Buscar**. O Leadpan liga e desliga o motor do kit sozinho, **uma busca por vez**.
5. Os resultados caem em **Achados**: aprove os bons (viram leads na primeira etapa do funil, já com a primeira tarefa) e descarte o resto. Lugares já aprovados, descartados ou que já são seus leads não voltam.

## Problemas comuns

- "O kit do scraper não foi encontrado": confira a pasta em Configurações; ela deve ter `scripts/engine.py` e `scripts/scrape.py`.
- A busca demora ou termina incompleta: o Google pode ter limitado o acesso. Espere um pouco e busque menos.
- O botão **Cancelar** para a busca e apaga só o trabalho novo do motor.

## Avisos importantes

- **Termos do Google:** raspar o Google Maps vai contra os termos do Google e pode bloquear o seu IP por um tempo. Busque pouco e use por sua conta e risco.
- **LGPD, GDPR e leis equivalentes:** telefones e e-mails de empresas e pessoas são dados pessoais. Use só para contato comercial legítimo, respeite pedidos de remoção e guarde os dados com cuidado.
- Este guia **não é aconselhamento jurídico**.
- A licença AGPL-3.0 vale para o kit, não para o Leadpan.

---

## English

Leadpan finds businesses on Google Maps using the third-party kit [google-maps-scraper-kit](https://github.com/Mahanaicoach/google-maps-scraper-kit), licensed **AGPL-3.0**. The kit is **installed separately**: Leadpan does not copy or embed its code, it only calls it as a separate program (`scripts/scrape.py` and `scripts/engine.py`).

## Step by step

1. Install the kit by following its README. It needs **Python 3 and Google Chrome** (or Chromium, Edge or Brave).
2. Keep the kit in `~/google-maps-scraper-kit` **or** store the folder anywhere you like.
3. In Leadpan open **Settings**, field **Kit folder**, and enter the path (leave it blank if you used `~/google-maps-scraper-kit`).
4. Open **Search**, pick the client type, the city and the filters, and click **Search**. Leadpan starts and stops the kit's engine by itself, **one search at a time**.
5. Results land in **Findings**: approve the good ones (they become leads in the first funnel stage, already with their first task) and discard the rest. Places already approved, discarded or already your leads do not come back.

## Common problems

- "The scraper kit was not found": check the folder in Settings; it must contain `scripts/engine.py` and `scripts/scrape.py`.
- The search is slow or ends incomplete: Google may have limited access. Wait a while and search less.
- The **Cancel** button stops the search and deletes only the new job from the engine.

## Important warnings

- **Google's terms:** scraping Google Maps goes against Google's terms and may get your IP blocked for a while. Search sparingly and use it at your own risk.
- **LGPD, GDPR and equivalent laws:** phone numbers and e-mails of businesses and people are personal data. Use them only for legitimate business contact, honor removal requests and store the data carefully.
- This guide is **not legal advice**.
- The AGPL-3.0 license applies to the kit, not to Leadpan.
