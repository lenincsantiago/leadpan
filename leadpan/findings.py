"""Achados da busca: chaves para nao repetir lugares e a conversao de um achado em lead."""
import re
from datetime import datetime, timezone

from .kit import _norm, place_key


def cid_from_maps_url(url: str):
    m = re.search(r"[?&]cid=(\d+)", url or "")
    return m.group(1) if m else None


def bairro_from_address(address: str) -> str:
    """'Rua X, 10 - Centro, Cidade - UF' -> 'Centro'. Sem esse formato, ''."""
    parts = re.sub(r"\s+", " ", address or "").split(" - ")
    return parts[1].split(",")[0].strip() if len(parts) >= 3 else ""


def all_keys(f: dict) -> set:
    """Todas as chaves pelas quais este lugar pode ser reconhecido (place_id, cid, telefone, nome + endereco)."""
    keys = set()
    if f.get("place_id"):
        keys.add("p:" + f["place_id"])
    if f.get("cid"):
        keys.add("c:" + f["cid"])
    k = place_key({"phone": f.get("phone")})
    if k.startswith("t:"):
        keys.add(k)
    if _norm(f.get("address")):
        keys.add("n:" + _norm(f.get("name")) + "|" + _norm(f.get("address")))
    return keys


def _lead_as_place(lead: dict) -> dict:
    return {"place_id": lead.get("placeId") or "", "cid": lead.get("cid") or cid_from_maps_url(lead.get("mapsUrl")) or "",
            "phone": lead.get("phone") or "", "name": lead.get("name") or "", "address": lead.get("bairro") or ""}


def lead_keys(lead: dict) -> set:
    return all_keys(_lead_as_place(lead))


def known_places(leads: list, findings: list) -> list:
    """Linhas para o --exclude do kit: tudo que o Leadpan ja conhece (leads e achados)."""
    rows = []
    for l in leads:
        p = _lead_as_place(l)
        rows.append({"title": p["name"], "phone": p["phone"], "website": l.get("website") or "",
                     "address": p["address"], "place_id": p["place_id"], "cid": p["cid"]})
    for f in findings:
        rows.append({"title": f.get("name") or "", "phone": f.get("phone") or "", "website": f.get("website") or "",
                     "address": f.get("address") or "", "place_id": f.get("place_id") or "", "cid": f.get("cid") or ""})
    return rows


def finding_to_lead(f: dict, search: dict, lead_id: str, status: str = "suspect") -> dict:
    address = f.get("address") or ""
    return {
        "id": lead_id, "name": f.get("name") or "", "niche": f.get("category") or "", "bairro": bairro_from_address(address),
        "siteStatus": "TEM_SITE" if f.get("website") else "SEM_SITE", "temperature": "FRIO", "followUpDate": "", "nextAction": "",
        "googleRating": f.get("rating", ""), "googleReviews": f.get("reviews", ""), "tags": [], "phone": f.get("phone") or "",
        "email": f.get("email") or "", "website": f.get("website") or "", "value": "", "proposalValue": "", "proposalDate": "",
        "packageName": "", "lossReason": "", "closedDate": "", "siteCost": "", "monthlyRevenue": "", "status": status,
        "mapsUrl": f.get("mapsUrl") or "", "extra": "", "notes": ("Endereço: " + re.sub(r"\s+", " ", address)) if address else "",
        "history": [{"type": "Outro", "text": f"Achado em busca: {search.get('text', '')} em {search.get('city', '')}",
                     "date": datetime.now(timezone.utc).isoformat()}],
        "placeId": f.get("place_id") or "", "cid": f.get("cid") or "",
    }


class Known:
    """Lugares ja conhecidos. Chave forte (place_id, cid) vale sempre; telefone e nome+endereco so valem quando nao ha
    ids diferentes dos dois lados (filiais de uma rede compartilham telefone e nome). Mesma regra do dedupe do kit."""

    def __init__(self):
        self.strong, self.weak = set(), {}

    @staticmethod
    def _parts(f):
        pid, cid = f.get("place_id") or "", f.get("cid") or ""
        strong = ({"p:" + pid} if pid else set()) | ({"c:" + cid} if cid else set())
        weak = {k for k in all_keys(f) if k[:2] in ("t:", "n:")}
        return strong, weak, pid or cid

    def __contains__(self, f):
        strong, weak, ident = self._parts(f)
        if strong & self.strong:
            return True
        for k in weak:
            ids = self.weak.get(k)
            if ids is not None and (not ident or "" in ids or ident in ids):
                return True
        return False

    def add(self, f):
        strong, weak, ident = self._parts(f)
        self.strong |= strong
        for k in weak:
            self.weak.setdefault(k, set()).add(ident)

    def add_lead(self, lead):
        self.add(_lead_as_place(lead))

