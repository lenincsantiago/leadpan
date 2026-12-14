"""Liga o Leadpan ao kit google-maps-scraper (instalado a parte): achar o kit e ler o CSV de resultados.
Tudo que vem do CSV e texto de terceiros: so e lido e guardado como dado."""
import csv
import io
import os
import re
import subprocess
import sys
import unicodedata

SOCIALS = ("instagram", "facebook", "linkedin", "tiktok", "youtube", "x")


def find_kit(path=None):
    """Pasta do kit (com scripts/scrape.py e scripts/engine.py): a informada ou ~/google-maps-scraper-kit."""
    for p in (path, os.path.join(os.path.expanduser("~"), "google-maps-scraper-kit")):
        if p and all(os.path.isfile(os.path.join(p, "scripts", f)) for f in ("scrape.py", "engine.py")):
            return os.path.abspath(p)
    return None


def _unguard(v):
    # o kit poe ' antes de celulas que uma planilha leria como formula
    return v[1:] if len(v) > 1 and v[0] == "'" and v[1] in "=+-@\t\r" else v


def _num(v, cast):
    try:
        return cast(v.replace(",", "."))
    except ValueError:
        return ""


def parse_results(raw: bytes) -> list:
    text = raw.decode("utf-8-sig", errors="replace").strip()
    if not text:
        raise ValueError("arquivo vazio")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if "title" not in (reader.fieldnames or []):
        raise ValueError("arquivo sem a coluna title")
    out = []
    for r in reader:
        g = lambda k: _unguard((r.get(k) or "").strip())
        reviews = g("review_count")
        out.append({
            "place_id": g("place_id"), "cid": g("cid"), "name": g("title"), "phone": g("phone"),
            "email": next((e.strip() for e in g("emails").split(",") if e.strip()), ""),
            "website": g("website"), "category": g("category"), "address": g("address"),
            "rating": _num(g("review_rating"), float) if g("review_rating") else "",
            "reviews": int(reviews) if reviews.isdigit() else "",
            "mapsUrl": g("link"), "lat": _num(g("latitude"), float) if g("latitude") else "",
            "lng": _num(g("longitude"), float) if g("longitude") else "",
            "socials": {k: g(k) for k in SOCIALS if g(k)},
        })
    return out


def _norm(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def place_key(f: dict) -> str:
    """Chave para nao repetir um lugar: place_id, depois cid, depois telefone, depois nome + endereco."""
    if f.get("place_id"):
        return "p:" + f["place_id"]
    if f.get("cid"):
        return "c:" + f["cid"]
    digits = re.sub(r"\D", "", f.get("phone") or "")
    if len(digits) >= 8:
        return "t:" + digits
    return "n:" + _norm(f.get("name")) + "|" + _norm(f.get("address"))


def engine_running(kit: str, py: str = sys.executable) -> bool:
    """O motor do kit esta ligado? (engine.py status sai com 0 quando sim)"""
    try:
        r = subprocess.run([py, os.path.join(kit, "scripts", "engine.py"), "status"], cwd=kit, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=15)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False

