"""Tarefas de BDR: tipos, resultados padronizados e validação das entradas da API."""
import re
from datetime import datetime

TYPES = ("call", "whatsapp", "email", "meeting", "other")
OUTCOMES = {
    "call": ("answered", "no_answer", "voicemail", "wrong_number", "callback"),
    "whatsapp": ("sent", "replied", "no_reply", "no_whatsapp"),
    "email": ("sent", "replied", "bounced"),
    "meeting": ("held", "no_show", "rescheduled", "canceled"),
    "other": ("done",),
}
# Texto de "Próxima ação" do lead por tipo (as opções que o formulário já tem).
NEXT_ACTION = {"call": "Ligar", "whatsapp": "Enviar WhatsApp", "email": "Enviar e-mail",
               "meeting": "Agendar reunião", "other": "Fazer follow-up"}
# Sugestao depois de concluir: proxima tarefa e/ou mudanca de etapa (advance, first, lost, nurture). Espelho em web/js/tasks.js.
def _n(type, days):
    return {"type": type, "days": days}


SUGGESTIONS = {
    "call": {"answered": {"next": _n("meeting", 2), "stage": "advance"}, "no_answer": {"next": _n("call", 1), "stage": None},
             "voicemail": {"next": _n("whatsapp", 0), "stage": None}, "wrong_number": {"next": None, "stage": "lost"},
             "callback": {"next": _n("call", 1), "stage": None}},
    "whatsapp": {"sent": {"next": _n("whatsapp", 2), "stage": None}, "replied": {"next": _n("call", 0), "stage": "advance"},
                 "no_reply": {"next": _n("call", 2), "stage": None}, "no_whatsapp": {"next": _n("call", 0), "stage": None}},
    "email": {"sent": {"next": _n("whatsapp", 2), "stage": None}, "replied": {"next": _n("call", 0), "stage": "advance"},
              "bounced": {"next": _n("call", 0), "stage": None}},
    "meeting": {"held": {"next": _n("other", 1), "stage": "advance"}, "no_show": {"next": _n("meeting", 1), "stage": None},
                "rescheduled": {"next": _n("meeting", 1), "stage": None}, "canceled": {"next": None, "stage": "nurture"}},
    "other": {"done": {"next": None, "stage": None}},
}
MAX_NOTE = 1000
MAX_LEAD_ID = 200
_TIME = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class TaskError(ValueError):
    def __init__(self, field, message):
        super().__init__(f"{field}: {message}" if field else message)
        self.field = field
        self.message = message


def valid_date(v):
    if not isinstance(v, str) or not _DATE.fullmatch(v):
        raise TaskError("due", "esperado uma data AAAA-MM-DD")
    try:
        datetime.strptime(v, "%Y-%m-%d")
    except ValueError:
        raise TaskError("due", "data inexistente") from None
    return v


def valid_time(v):
    if v == "":
        return v
    if not isinstance(v, str) or not _TIME.fullmatch(v):
        raise TaskError("time", "esperado HH:MM ou vazio")
    return v


def _note(v):
    if not isinstance(v, str):
        raise TaskError("note", "esperado um texto")
    if len(v) > MAX_NOTE:
        raise TaskError("note", f"texto maior que {MAX_NOTE} caracteres")
    return v


def _type(v):
    if v not in TYPES:
        raise TaskError("type", "tipo desconhecido")
    return v


def _outcome(task_type, v):
    if v not in OUTCOMES[task_type]:
        raise TaskError("outcome", "resultado não pertence a este tipo de tarefa")
    return v


def validate_new(data):
    """Tarefa nova. `outcome` vazio = aberta; preenchido = já concluída (precisa ser do tipo)."""
    if not isinstance(data, dict):
        raise TaskError("", "esperado um objeto")
    lead = data.get("leadId")
    if not isinstance(lead, str) or not 1 <= len(lead) <= MAX_LEAD_ID:
        raise TaskError("leadId", "esperado o id do lead")
    task_type = _type(data.get("type"))
    out = {"leadId": lead, "type": task_type, "due": valid_date(data.get("due")),
           "time": valid_time(data.get("time", "")), "note": _note(data.get("note", "")), "outcome": ""}
    if data.get("outcome", "") != "":
        out["outcome"] = _outcome(task_type, data["outcome"])
    return out


def validate_edit(data):
    if not isinstance(data, dict) or not data:
        raise TaskError("", "esperado um objeto com ao menos um campo")
    for k in data:
        if k not in ("type", "due", "time", "note"):
            raise TaskError(k, "campo não editável")
    checks = {"type": _type, "due": valid_date, "time": valid_time, "note": _note}
    return {k: checks[k](v) for k, v in data.items()}


def validate_completion(task_type, data):
    """(resultado, nota ou None)."""
    if not isinstance(data, dict):
        raise TaskError("", "esperado um objeto")
    outcome = _outcome(task_type, data.get("outcome"))
    return outcome, (_note(data["note"]) if "note" in data else None)
