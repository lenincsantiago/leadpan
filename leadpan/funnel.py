"""Funil de vendas: validação e leitura do funil padrão.

O funil é um arquivo de dados (JSON): lista de etapas com chave estável, nome nos dois
idiomas e tipo. Aqui nada é executado, só se confere formato e limites.
"""
import json
import os
import re

from .tasks import TYPES as TASK_TYPES

FUNNEL_FILE = "funnel.json"
LANGS = ("pt-BR", "en-US")
KINDS = ("work", "won", "lost", "nurture")
MAX_STAGES = 12
MIN_WORK, MAX_WORK = 3, 8
MAX_NAME = 40
_KEY = re.compile(r"[a-z][a-z0-9_]{0,31}")

# Etapas do Leadpan antes do funil configurável (Fases 1 a 5) e a chave que cada uma ganhou.
LEGACY_STAGES = {
    "Novo": "suspect", "Contato inicial": "prospecting", "Conversa iniciada": "qualification",
    "Fazendo protótipo": "negotiation", "Proposta enviada": "negotiation", "Negociação": "negotiation",
    "Fechado": "won", "Perdido": "lost",
}
_DEFAULT_KEYS = {"suspect", "prospecting", "qualification", "scheduling", "negotiation", "won", "lost", "nurture"}


class FunnelError(ValueError):
    def __init__(self, field, message):
        super().__init__(f"{field}: {message}" if field else message)
        self.field = field
        self.message = message


def _name(v, field):
    if not isinstance(v, dict):
        raise FunnelError(field, "esperado um objeto com pt-BR e en-US")
    out = {}
    for lang in LANGS:
        if lang not in v:
            raise FunnelError(f"{field}.{lang}", "campo obrigatório")
        text = v[lang]
        if not isinstance(text, str):
            raise FunnelError(f"{field}.{lang}", "esperado um texto")
        text = text.strip()
        if not 1 <= len(text) <= MAX_NAME:
            raise FunnelError(f"{field}.{lang}", f"esperado de 1 a {MAX_NAME} caracteres")
        out[lang] = text
    return out


def _entry_task(v, field):
    """Tarefa criada ao entrar na etapa: {type, days}. Ausente ou nula = nenhuma."""
    if v is None:
        return None
    if not isinstance(v, dict):
        raise FunnelError(field, "esperado um objeto com type e days")
    if v.get("type") not in TASK_TYPES:
        raise FunnelError(field + ".type", "tipo de tarefa desconhecido")
    days = v.get("days")
    if isinstance(days, bool) or not isinstance(days, int) or not 0 <= days <= 60:
        raise FunnelError(field + ".days", "esperado um número inteiro de 0 a 60")
    return {"type": v["type"], "days": days}


def validate_funnel(data):
    """Devolve uma cópia normalizada do funil ou levanta FunnelError com o campo."""
    if not isinstance(data, dict):
        raise FunnelError("", "esperado um objeto")
    if data.get("version") != 1 or isinstance(data.get("version"), bool):
        raise FunnelError("version", "versão não suportada (use 1)")
    stages = data.get("stages")
    if not isinstance(stages, list):
        raise FunnelError("stages", "esperado uma lista")
    if len(stages) > MAX_STAGES:
        raise FunnelError("stages", f"no máximo {MAX_STAGES} etapas")
    out, seen, final_seen = [], set(), False
    for i, s in enumerate(stages):
        f = f"stages[{i}]"
        if not isinstance(s, dict):
            raise FunnelError(f, "esperado um objeto")
        key = s.get("key")
        if not isinstance(key, str) or not _KEY.fullmatch(key):
            raise FunnelError(f + ".key", "use letras minúsculas, números e _ (começa com letra, até 32)")
        if key in seen:
            raise FunnelError(f + ".key", "chave repetida")
        seen.add(key)
        kind = s.get("kind")
        if kind not in KINDS:
            raise FunnelError(f + ".kind", "use work, won, lost ou nurture")
        if kind == "work" and final_seen:
            raise FunnelError(f + ".kind", "etapas de trabalho vêm antes de Ganhos, Perdido e Nutrição")
        final_seen = final_seen or kind != "work"
        stage = {"key": key, "name": _name(s.get("name"), f + ".name"), "kind": kind}
        entry = _entry_task(s.get("entryTask"), f + ".entryTask")
        if entry is not None:
            stage["entryTask"] = entry
        out.append(stage)
    kinds = [s["kind"] for s in out]
    if not MIN_WORK <= kinds.count("work") <= MAX_WORK:
        raise FunnelError("stages", f"esperado de {MIN_WORK} a {MAX_WORK} etapas de trabalho")
    if kinds.count("won") != 1 or kinds.count("lost") != 1:
        raise FunnelError("stages", "esperado exatamente uma etapa won e uma lost")
    if kinds.count("nurture") > 1:
        raise FunnelError("stages", "no máximo uma etapa nurture")
    return {"version": 1, "stages": out}


def load_default(dir_path):
    with open(os.path.join(dir_path, FUNNEL_FILE), encoding="utf-8") as f:
        return validate_funnel(json.load(f))


def migrate_status(status):
    """Etapa de um lead antigo -> (chave, nome antigo). O nome antigo só vem quando a etapa é desconhecida."""
    if status is None or str(status).strip() == "":
        return "suspect", ""
    status = str(status)
    if status in LEGACY_STAGES:
        return LEGACY_STAGES[status], ""
    if status in _DEFAULT_KEYS:
        return status, ""
    return "suspect", status
