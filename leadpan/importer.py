"""Le backups do Web Leads CRM / Leadpan (JSON ou CSV) e devolve uma lista de leads."""
import csv
import io
import json
import time


def parse_backup(raw: bytes) -> list:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ValueError("arquivo nao e UTF-8") from e
    text = text.strip()
    if not text:
        raise ValueError("arquivo vazio")
    leads = _from_json(text) if text[0] in "{[" else _from_csv(text)
    if not leads:
        raise ValueError("nenhum lead encontrado")
    base = time.time_ns() // 1000
    for i, l in enumerate(leads):
        if l.get("id") in (None, ""):
            l["id"] = str(base + i)
        l["id"] = str(l["id"])
    return leads


def _from_json(text):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError("JSON invalido") from e
    leads = data.get("leads") if isinstance(data, dict) else data
    if not isinstance(leads, list) or not all(isinstance(l, dict) for l in leads):
        raise ValueError("JSON sem lista de leads")
    return leads


def _unguard(v: str) -> str:
    # o export do prototipo poe ' antes de celulas que a planilha leria como formula
    return v[1:] if len(v) > 1 and v[0] == "'" and v[1] in "=+-@\t\r" else v


def _from_csv(text):
    rows = list(csv.DictReader(io.StringIO(text, newline="")))
    leads = []
    for r in rows:
        l = {k: _unguard(v or "") for k, v in r.items() if k}
        if "tags" in l:
            l["tags"] = [t.strip() for t in l["tags"].split(";") if t.strip()]
        if "history" in l:
            try:
                h = json.loads(l["history"] or "[]")
            except json.JSONDecodeError:
                h = []
            l["history"] = h if isinstance(h, list) else []
        if "googleReviews" in l:
            l["googleReviews"] = int(l["googleReviews"]) if l["googleReviews"].isdigit() else ""
        if "googleRating" in l:
            try:
                l["googleRating"] = float(l["googleRating"].replace(",", "."))
            except ValueError:
                l["googleRating"] = ""
        leads.append(l)
    return leads
