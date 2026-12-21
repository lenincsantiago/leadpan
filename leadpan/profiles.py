"""Perfil de prospecção: validação e leitura dos perfis prontos.

O perfil é um arquivo de dados (JSON). Aqui nada é executado: só se confere
formato, limites e marcadores de texto permitidos.
"""
import json
import os
import re

from .funnel import FUNNEL_FILE

LANGS = ("pt-BR", "en-US")
KINDS = ("first", "offer", "follow_up", "last", "proposal")
SIGNALS = ("noWebsite", "poorSite", "lowRating", "manyReviews", "hasEmail")
FIELDS = ("siteStatus", "siteCost", "packageName", "monthlyRevenue", "noSiteCard")
PLACEHOLDERS = {"n", "me", "business", "city", "pain", "praise", "value", "monthly", "deadline"}
PRAISE_ONLY = {"rating", "reviews"}
MAX_TEXT = 4000
CATALOG_FILE = "client-types.json"
_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


class ProfileError(ValueError):
    def __init__(self, field, message):
        super().__init__(f"{field}: {message}" if field else message)
        self.field = field
        self.message = message


def _obj(v, field):
    if not isinstance(v, dict):
        raise ProfileError(field, "esperado um objeto")
    return v


def _get(d, key, field):
    if key not in d:
        raise ProfileError(field, "campo obrigatório")
    return d[key]


def _int(v, field, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ProfileError(field, f"esperado um número inteiro de {lo} a {hi}")
    return v


def _bool(v, field):
    if not isinstance(v, bool):
        raise ProfileError(field, "esperado verdadeiro ou falso")
    return v


def _str(v, field, allowed_extra=frozenset(), maxlen=MAX_TEXT):
    if not isinstance(v, str):
        raise ProfileError(field, "esperado um texto")
    if len(v) > maxlen:
        raise ProfileError(field, f"texto maior que {maxlen} caracteres")
    for name in _PLACEHOLDER.findall(v):
        if name not in PLACEHOLDERS and name not in allowed_extra:
            raise ProfileError(field, f"marcador desconhecido {{{name}}}")
    return v


def _by_lang(v, field, check):
    v = _obj(v, field)
    return {lang: check(_get(v, lang, f"{field}.{lang}"), f"{field}.{lang}") for lang in LANGS}


def _variants(v, field, sells_default=None):
    if not isinstance(v, list) or not v:
        raise ProfileError(field, "esperado ao menos uma variante")
    out = []
    for i, item in enumerate(v):
        f = f"{field}[{i}]"
        item = _obj(item, f)
        variant = {"text": _str(_get(item, "text", f + ".text"), f + ".text")}
        last = i == len(v) - 1
        if "when" in item:
            if last:
                raise ProfileError(f + ".when", "a última variante não pode ter condição")
            when = _obj(item["when"], f + ".when")
            clean = {}
            for k, allowed in (("site", ("none", "has")), ("sells", ("once", "recurring"))):
                if k in when:
                    if when[k] not in allowed:
                        raise ProfileError(f + ".when." + k, "valor inválido")
                    clean[k] = when[k]
            if "formal" in when:
                clean["formal"] = _bool(when["formal"], f + ".when.formal")
            for k in when:
                if k not in ("site", "sells", "formal"):
                    raise ProfileError(f + ".when." + k, "condição desconhecida")
            variant["when"] = clean
        out.append(variant)
    return out


def validate_profile(data, catalog):
    """Devolve o perfil normalizado (cópia) ou levanta ProfileError com o campo."""
    d = _obj(data, "")
    types = {t.get("id") for t in catalog if isinstance(t, dict)}
    out = {
        "id": _str(_get(d, "id", "id"), "id", maxlen=60),
        "version": _int(_get(d, "version", "version"), "version", 1, 10**6),
        "baseId": _str(_get(d, "baseId", "baseId"), "baseId", maxlen=60),
        "baseVersion": _int(_get(d, "baseVersion", "baseVersion"), "baseVersion", 1, 10**6),
    }
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", out["id"]):
        raise ProfileError("id", "use letras, números, - e _")
    out["name"] = _by_lang(_get(d, "name", "name"), "name", lambda v, f: _str(v, f, maxlen=120))
    out["description"] = _by_lang(_get(d, "description", "description"), "description", lambda v, f: _str(v, f, maxlen=400))
    sells = _get(d, "sells", "sells")
    if sells not in ("once", "recurring"):
        raise ProfileError("sells", "use once ou recurring")
    out["sells"] = sells
    for k in ("me", "business", "city"):
        out[k] = _str(_get(d, k, k), k, maxlen=120)
        if _PLACEHOLDER.search(out[k]):
            raise ProfileError(k, "não use chaves { } aqui")
    out["goalPerMonth"] = _int(_get(d, "goalPerMonth", "goalPerMonth"), "goalPerMonth", 0, 100000)
    ct = _get(d, "clientTypes", "clientTypes")
    if not isinstance(ct, list):
        raise ProfileError("clientTypes", "esperado uma lista")
    for i, tid in enumerate(ct):
        if tid not in types:
            raise ProfileError(f"clientTypes[{i}]", "tipo de cliente inexistente")
    out["clientTypes"] = list(ct)
    sd = _obj(_get(d, "searchDefaults", "searchDefaults"), "searchDefaults")
    rating = _get(sd, "minRating", "searchDefaults.minRating")
    if rating is not None and (isinstance(rating, bool) or not isinstance(rating, (int, float)) or not 0 <= rating <= 5):
        raise ProfileError("searchDefaults.minRating", "esperado um número de 0 a 5 ou nada")
    reviews = _get(sd, "minReviews", "searchDefaults.minReviews")
    if reviews is not None:
        _int(reviews, "searchDefaults.minReviews", 0, 100000)
    out["searchDefaults"] = {
        "noWebsite": _bool(_get(sd, "noWebsite", "searchDefaults.noWebsite"), "searchDefaults.noWebsite"),
        "hasPhone": _bool(_get(sd, "hasPhone", "searchDefaults.hasPhone"), "searchDefaults.hasPhone"),
        "minRating": rating, "minReviews": reviews,
    }
    sg = _obj(_get(d, "signals", "signals"), "signals")
    out["signals"] = {k: _int(_get(sg, k, "signals." + k), "signals." + k, 0, 40) for k in SIGNALS}
    out["nuggetMin"] = _int(_get(d, "nuggetMin", "nuggetMin"), "nuggetMin", 1, 100)
    fl = _obj(_get(d, "fields", "fields"), "fields")
    out["fields"] = {k: _bool(_get(fl, k, "fields." + k), "fields." + k) for k in FIELDS}
    lang = _get(d, "messageLang", "messageLang")
    if lang not in LANGS:
        raise ProfileError("messageLang", "use pt-BR ou en-US")
    out["messageLang"] = lang
    cd = _obj(_get(d, "cadence", "cadence"), "cadence")
    out["cadence"] = {k: _int(_get(cd, k, "cadence." + k), "cadence." + k, 0, 60) for k in KINDS}
    out["defaultPain"] = _by_lang(_get(d, "defaultPain", "defaultPain"), "defaultPain", _str)

    def praise(v, f):
        v = _obj(v, f)
        return {k: _str(_get(v, k, f"{f}.{k}"), f"{f}.{k}", PRAISE_ONLY) for k in ("withReviews", "noReviews")}

    out["praise"] = _by_lang(_get(d, "praise", "praise"), "praise", praise)
    msgs = _obj(_get(d, "messages", "messages"), "messages")
    out["messages"] = {}
    for kind in KINDS:
        m = _obj(_get(msgs, kind, "messages." + kind), "messages." + kind)
        out["messages"][kind] = {lang: _variants(_get(m, lang, f"messages.{kind}.{lang}"), f"messages.{kind}.{lang}") for lang in LANGS}
    prop = _obj(_get(d, "proposal", "proposal"), "proposal")
    out["proposal"] = {lang: _variants(_get(prop, lang, f"proposal.{lang}"), f"proposal.{lang}") for lang in LANGS}
    return out


def load_catalog(dir_path):
    path = os.path.join(dir_path, CATALOG_FILE)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_presets(dir_path, catalog=None):
    """Perfis prontos de `dir_path` (todo *.json exceto o catálogo), validados e ordenados por id."""
    if not os.path.isdir(dir_path):
        return []
    if catalog is None:
        catalog = load_catalog(dir_path)
    out = []
    for name in sorted(os.listdir(dir_path)):
        if not name.endswith(".json") or name in (CATALOG_FILE, FUNNEL_FILE):
            continue
        with open(os.path.join(dir_path, name), encoding="utf-8") as f:
            out.append(validate_profile(json.load(f), catalog))
    return sorted(out, key=lambda p: p["id"])
