"""Executa buscas do kit google-maps-scraper em segundo plano, uma por vez, sem shell.
Os argumentos vem so de campos validados; nenhum texto raspado vira comando, caminho ou URL."""
import json
import os
import re
import signal
import subprocess
import sys
import threading
import unicodedata

from .findings import known_places
from .kit import parse_results

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
FIELDS = "title,phone,emails,website,category,address,review_rating,review_count,link,cid,place_id,latitude,longitude"


class Busy(Exception):
    """Ja existe uma busca em andamento."""


def _text(body, key):
    v = body.get(key)
    if not isinstance(v, str) or any(unicodedata.category(c).startswith("C") for c in v):
        raise ValueError(f"{key}: texto invalido")
    v = " ".join(v.split())
    if not 2 <= len(v) <= 80:
        raise ValueError(f"{key}: use de 2 a 80 caracteres")
    if v.startswith("-"):
        raise ValueError(f"{key}: nao pode comecar com hifen")
    return v


def _int(body, key, default, lo, hi, optional=False):
    v = body.get(key)
    if v is None:
        return None if optional else default
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ValueError(f"{key}: numero inteiro de {lo} a {hi}")
    return v


def validate_search(body) -> dict:
    if not isinstance(body, dict):
        raise ValueError("corpo invalido")
    rating = body.get("minRating")
    if rating is not None and (isinstance(rating, bool) or not isinstance(rating, (int, float)) or not 1 <= rating <= 5):
        raise ValueError("minRating: de 1 a 5")
    flags = {}
    for k in ("onlyNoWebsite", "hasPhone"):
        v = body.get(k, False)
        if not isinstance(v, bool):
            raise ValueError(f"{k}: verdadeiro ou falso")
        flags[k] = v
    codes = {}
    for k, d in (("lang", "pt"), ("country", "br")):
        v = body.get(k, d)
        if not isinstance(v, str) or not re.fullmatch(r"[a-z]{2}", v):
            raise ValueError(f"{k}: duas letras minusculas")
        codes[k] = v
    return {"text": _text(body, "text"), "city": _text(body, "city"), "depth": _int(body, "depth", 5, 1, 10),
            "limit": _int(body, "limit", 100, 1, 200), "minRating": float(rating) if rating is not None else None,
            "minReviews": _int(body, "minReviews", None, 0, 10000, optional=True), **flags, **codes}


def build_args(kit: str, search: dict, out_csv: str, known_json: str, py: str = sys.executable) -> list:
    args = [py, os.path.join(kit, "scripts", "scrape.py"), f"{search['text']} in {search['city']}",
            "--city", search["city"], "--depth", str(search["depth"]), "--lang", search["lang"], "--country", search["country"],
            "--limit", str(search["limit"]), "--out", out_csv, "--exclude", known_json, "--fields", FIELDS]
    if search.get("onlyNoWebsite"):
        args.append("--no-website")
    if search.get("minRating") is not None:
        args += ["--min-rating", str(search["minRating"])]
    if search.get("minReviews") is not None:
        args += ["--min-reviews", str(search["minReviews"])]
    if search.get("hasPhone"):
        args.append("--has-phone")
    return args


def clean_line(s: str) -> str:
    s = "".join(" " if ord(c) < 32 or ord(c) == 127 else c for c in s or "")
    return " ".join(s.split())[:120]


class Runner:
    def __init__(self, store, data_dir: str, kit_path, py: str = sys.executable):
        self.store, self.data_dir, self.kit_path, self.py = store, data_dir, kit_path, py
        self._lock = threading.Lock()
        self._thread = self._proc = self._sid = None
        self._cancel = False
        self._owned_kit = None          # pasta do kit cujo motor foi ligado por esta busca (None = nao ligamos)

    def running_id(self):
        with self._lock:
            return self._sid if self._thread and self._thread.is_alive() else None

    def start(self, search_id: int) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise Busy()
            self._cancel, self._sid, self._proc = False, search_id, None
            self._thread = threading.Thread(target=self._run, args=(search_id,), daemon=True)
            self._thread.start()      # dentro do lock: running_id() nunca ve "parado" entre criar e iniciar

    def cancel(self, search_id: int) -> bool:
        with self._lock:
            if self._sid != search_id or not (self._thread and self._thread.is_alive()):
                return False
            self._cancel = True
            proc = self._proc
        if proc and proc.poll() is None:
            self._interrupt(proc)
        return True

    @staticmethod
    def _interrupt(proc):
        """Ctrl+C no kit (ele avisa o trabalho que deixa no motor); se nao sair, terminate e depois kill."""
        try:
            proc.send_signal(signal.SIGINT)
        except Exception:
            proc.terminate()
        for delay, action in ((4, proc.terminate), (8, proc.kill)):
            t = threading.Timer(delay, lambda a=action: proc.poll() is None and a())
            t.daemon = True
            t.start()

    def join(self, timeout: float = 10) -> None:
        t = self._thread
        if t:
            t.join(timeout)

    # ---- tudo abaixo roda na thread da busca
    def _set(self, sid, **kw):
        self.store.update_search(sid, **kw)

    def _engine(self, kit, cmd, timeout, *extra):
        return subprocess.run([self.py, os.path.join(kit, "scripts", "engine.py"), cmd, *extra], cwd=kit, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, errors="replace", timeout=timeout)

    def _run(self, sid):
        started_engine = False
        try:
            s = self.store.get_search(sid)
            kit = self.kit_path()
            if not kit:
                return self._finish(sid, "failed", "Kit do scraper não encontrado. Informe a pasta dele em Configurações.")
            out_dir = os.path.join(self.data_dir, "searches", str(sid))
            os.makedirs(out_dir, exist_ok=True)
            out_csv, known = os.path.join(out_dir, "results.csv"), os.path.join(out_dir, "known.json")
            if os.path.exists(out_csv):
                os.remove(out_csv)
            findings = [x["data"] for x in self.store.list_findings(limit=10 ** 6)["items"]]
            with open(known, "w", encoding="utf-8") as f:
                json.dump(known_places(self.store.list_leads(), findings), f, ensure_ascii=False)

            self._set(sid, state="engine", progress="Ligando o motor do kit…")
            if self._engine(kit, "status", 30).returncode != 0:
                r = self._engine(kit, "start", 90)
                if r.returncode != 0:
                    why = clean_line((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "")
                    return self._finish(sid, "failed", "O motor do kit não ligou. " + why)
                started_engine = True
                self._owned_kit = kit
            if self._cancel:
                return self._finish(sid, "cancelled", "Busca cancelada.")
            jobs_before = self._job_ids(kit)       # trabalhos que ja existiam (do usuario ou de buscas anteriores)

            self._set(sid, state="searching", progress="Buscando no Google Maps…")
            search = {"text": s["text"], "city": s["city"], **s["filters"]}
            args = build_args(kit, search, out_csv, known, self.py)
            proc = subprocess.Popen(args, cwd=kit, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, errors="replace", bufsize=1)
            with self._lock:
                self._proc = proc
                cancelled_early = self._cancel
            if cancelled_early:                 # o cancelamento chegou antes de guardarmos o processo
                self._interrupt(proc)
            lines = []
            with open(os.path.join(out_dir, "log.txt"), "a", encoding="utf-8") as log:
                for raw in proc.stdout:
                    c = clean_line(raw)
                    if c:
                        lines.append(c)
                        log.write(c + "\n")
                        self._set(sid, progress=c)
            code = proc.wait()
            proc.stdout.close()
            if self._cancel:
                self._keep_partial(sid, out_csv)
                self._delete_new_jobs(kit, jobs_before, lines)     # so os trabalhos criados por esta busca
                return self._finish(sid, "cancelled", "Busca cancelada.")

            rows = None
            if os.path.exists(out_csv):
                try:
                    with open(out_csv, "rb") as f:
                        rows = parse_results(f.read())
                except ValueError:
                    rows = None
            if rows is None:
                tail = next((l for l in reversed(lines) if l[:1] in "✗⚠"), lines[-1] if lines else "")
                return self._finish(sid, "failed", tail or "O kit não gravou um resultado legível.")
            added, dup = self.store.add_findings(sid, rows)
            self._set(sid, found=len(rows), added=added)
            if code == 0:
                return self._finish(sid, "done", "")
            if rows:
                return self._finish(sid, "partial", "Busca incompleta: o Google pode ter limitado o acesso. Os achados foram guardados.")
            tail = next((l for l in reversed(lines) if l[:1] in "✗⚠"), lines[-1] if lines else "")
            return self._finish(sid, "failed", tail or "A busca falhou.")
        except Exception as e:  # a thread nunca pode morrer calada
            self._finish(sid, "failed", clean_line(f"Erro inesperado: {e}"))
        finally:
            self._release_engine()
            with self._lock:
                self._sid = self._proc = None

    def _keep_partial(self, sid, out_csv):
        try:
            if os.path.exists(out_csv):
                with open(out_csv, "rb") as f:
                    rows = parse_results(f.read())
                added, _ = self.store.add_findings(sid, rows)
                self._set(sid, found=len(rows), added=added)
        except (OSError, ValueError):
            pass

    def _job_ids(self, kit):
        try:
            r = self._engine(kit, "jobs", 20)
            return set(UUID.findall(r.stdout)) if r.returncode == 0 else set()
        except (OSError, subprocess.TimeoutExpired):
            return set()

    def _delete_new_jobs(self, kit, before, lines):
        """Apaga do motor do usuario so o(s) trabalho(s) desta busca: os que apareceram depois do inicio
        (ou que o kit citou ao ser interrompido), nunca os que ele ja tinha."""
        ids = (self._job_ids(kit) | set(UUID.findall(" ".join(lines)))) - before
        for jid in sorted(ids)[:5]:
            try:
                self._engine(kit, "delete", 30, jid)
            except (OSError, subprocess.TimeoutExpired):
                pass

    def _release_engine(self):
        """Desliga o motor se foi esta busca que o ligou (e so uma vez)."""
        kit, self._owned_kit = self._owned_kit, None
        if kit:
            try:
                self._engine(kit, "stop", 30)
            except Exception:
                pass

    def _finish(self, sid, state, message):
        from datetime import datetime, timezone
        self._release_engine()          # o estado final so aparece com o motor ja desligado
        self._set(sid, state=state, message=message, finished_at=datetime.now(timezone.utc).isoformat())
