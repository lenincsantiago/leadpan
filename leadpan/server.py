"""Servidor local: API JSON + arquivos estaticos. Escuta so em 127.0.0.1."""
import json
import mimetypes
import os
import re
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from .importer import parse_backup
from .db import FunnelInUse, LeadMissing, RevConflict, SearchRunning, Store, TaskClosed
from .funnel import FunnelError, load_default, validate_funnel
from .kit import engine_running, find_kit
from .profiles import ProfileError, load_catalog, load_presets, validate_profile
from .runner import Busy, Runner, validate_search
from .tasks import TaskError, valid_date, validate_completion, validate_edit, validate_new

MAX_BODY = 30 * 1024 * 1024
MAX_PROFILE = 100 * 1024
MAX_FUNNEL = 100 * 1024
MAX_TASKS_BODY = 5 * 1024 * 1024
mimetypes.add_type("text/javascript", ".js")


FINDING_STATUS = ("novo", "aprovado", "descartado")
MAX_ID = 2 ** 63 - 1      # o SQLite guarda inteiros de 64 bits


def _ids(data):
    """Lista de 1 a 500 inteiros em {"ids": [...]}; senao None."""
    ids = data.get("ids") if isinstance(data, dict) else None
    if not isinstance(ids, list) or not 1 <= len(ids) <= 500 or any(isinstance(i, bool) or not isinstance(i, int) or not 0 <= i <= MAX_ID for i in ids):
        return None
    return ids


def make_server(store: Store, web_dir: str, host: str = "127.0.0.1", port: int = 0, runner=None, profiles_dir=None) -> ThreadingHTTPServer:
    root = os.path.realpath(web_dir)
    profiles_dir = profiles_dir or os.path.join(os.path.dirname(root), "profiles")
    if runner is None:
        runner = Runner(store, os.path.dirname(os.path.abspath(store.path)), lambda: find_kit(store.get_setting("kitPath")))

    def active_funnel():
        """(funil ativo, e_o_padrao). Se o salvo estiver quebrado, vale o padrao do arquivo."""
        raw = store.get_setting("funnel")
        if raw:
            try:
                return validate_funnel(json.loads(raw)), False
            except (json.JSONDecodeError, FunnelError):
                pass
        return load_default(profiles_dir), True

    def daily_cap():
        """Limite de tarefas por dia ao aprovar em massa: inteiro de 1 a 200, senao 20."""
        try:
            n = int(store.get_setting("dailyTaskCap", "20"))
        except (TypeError, ValueError):
            return 20
        return n if 1 <= n <= 200 else 20

    def first_stage():
        """(chave, tarefa de entrada) da primeira etapa do funil ativo."""
        try:
            s = active_funnel()[0]["stages"][0]
            return s["key"], s.get("entryTask")
        except (OSError, ValueError):
            return "suspect", None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        # ---- helpers
        def _send(self, status, body=b"", ctype="application/json; charset=utf-8", extra=None):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _err(self, status, msg):
            self._send(status, {"error": msg})

        def _body(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n < 0:
                self.close_connection = True
                self._err(400, "Content-Length invalido")
                return None
            if n > MAX_BODY:
                self.close_connection = True
                self._err(413, "corpo grande demais")
                return None
            return self.rfile.read(n)

        def _json(self):
            raw = self._body()
            if raw is None:
                return None, False
            try:
                return json.loads(raw or b"null"), True
            except json.JSONDecodeError:
                self._err(400, "JSON invalido")
                return None, False

        def _guard(self, write):
            p = self.server.server_address[1]
            if self.headers.get("Host") not in (f"127.0.0.1:{p}", f"localhost:{p}"):
                self._err(403, "host nao permitido")
                return False
            origin = self.headers.get("Origin")
            if write and origin and origin not in (f"http://127.0.0.1:{p}", f"http://localhost:{p}"):
                self._err(403, "origem nao permitida")
                return False
            return True

        # ---- verbos
        def do_GET(self):
            if not self._guard(False):
                return
            path = unquote(urlsplit(self.path).path)
            if path == "/api/leads":
                return self._send(200, store.list_leads(), extra={"X-Rev": str(store.rev())})
            if path == "/api/settings":
                return self._send(200, {k: v for k, v in store.all_settings().items() if k not in ("profile", "funnel")})
            if path == "/api/profiles":
                try:
                    catalog = load_catalog(profiles_dir)
                    return self._send(200, {"presets": load_presets(profiles_dir, catalog), "catalog": catalog})
                except (ProfileError, ValueError, OSError) as e:
                    return self._err(500, f"perfis prontos invalidos: {e}")
            if path == "/api/profile":
                try:
                    return self._send(200, {"profile": json.loads(store.get_setting("profile") or "null")})
                except json.JSONDecodeError:
                    return self._send(200, {"profile": None})
            if path == "/api/funnel":
                try:
                    funnel, is_default = active_funnel()
                    return self._send(200, {"funnel": funnel, "isDefault": is_default, "default": load_default(profiles_dir)})
                except (OSError, ValueError) as e:
                    return self._err(500, f"funil padrao invalido: {e}")
            if path == "/api/info":
                db_path = os.path.abspath(store.path)
                data_dir = os.path.dirname(db_path)
                backups = os.path.join(data_dir, "backups")
                names = sorted(f for f in (os.listdir(backups) if os.path.isdir(backups) else [])
                               if f.startswith("leadpan-") and f.endswith(".db"))
                return self._send(200, {"dataDir": data_dir, "dbPath": db_path, "backupsDir": backups,
                                        "lastBackup": names[-1] if names else None, "leads": len(store.list_leads())})
            if path == "/api/kit":
                kit = runner.kit_path()
                return self._send(200, {"found": bool(kit), "path": kit, "engineRunning": bool(kit) and engine_running(kit)})
            if path == "/api/searches":
                return self._send(200, store.list_searches())
            m = re.fullmatch(r"/api/searches/(\d{1,18})", path)
            if m:
                found = store.get_search(int(m.group(1)))
                return self._send(200, found) if found else self._err(404, "busca inexistente")
            if path == "/api/findings":
                q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
                try:
                    status = q.get("status")
                    if status is not None and status not in FINDING_STATUS:
                        raise ValueError
                    search = int(q["search"]) if "search" in q else None
                    if search is not None and not 0 <= search <= MAX_ID:
                        raise ValueError
                    limit = min(max(int(q.get("limit", 50)), 1), 200)
                    offset = max(int(q.get("offset", 0)), 0)
                except ValueError:
                    return self._err(400, "parametros invalidos")
                page = store.list_findings(status=status, search_id=search, limit=limit, offset=offset)
                return self._send(200, {**page, "counts": store.finding_counts()})
            if path == "/api/tasks":
                return self._get_tasks()
            if path == "/api/export.json":
                payload = {"app": "Leadpan", "version": 1, "exportedAt": datetime.now(timezone.utc).isoformat(),
                           "leads": store.list_leads(), "tasks": store.list_tasks(limit=1000000)}
                return self._send(200, payload, extra={"Content-Disposition": 'attachment; filename="leadpan-backup.json"'})
            if path.startswith("/api/"):
                return self._err(404, "rota inexistente")
            self._static(path)

        def _static(self, path):
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            try:
                full = os.path.realpath(os.path.join(root, rel))
                inside = os.path.commonpath([root, full]) == root and os.path.isfile(full)
            except ValueError:
                inside = False
            if not inside:
                return self._err(404, "nao encontrado")
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            with open(full, "rb") as f:
                self._send(200, f.read(), ctype if "charset" in ctype or not ctype.startswith("text") else ctype + "; charset=utf-8")

        def do_PUT(self):
            if not self._guard(True):
                return
            path = urlsplit(self.path).path
            if path == "/api/profile":
                return self._put_profile()
            if path == "/api/funnel":
                return self._put_funnel()
            if path == "/api/tasks" or re.fullmatch(r"/api/tasks/\d{1,18}", path):
                return self._put_task(path)
            data, ok = self._json()
            if not ok:
                return
            if path == "/api/leads":
                if not isinstance(data, list) or not all(isinstance(l, dict) and l.get("id") not in (None, "") for l in data):
                    return self._err(400, "esperado uma lista de leads com id")
                if parse_qs(urlsplit(self.path).query).get("replace") == ["1"]:
                    expect = self.headers.get("X-Rev")
                    try:
                        saved = store.replace_leads(data, expect_rev=expect)
                    except ValueError:
                        return self._err(400, "X-Rev invalido")
                    except RevConflict:
                        return self._err(409, "conflito: a base mudou em outra aba ou janela")
                else:
                    saved = store.upsert_leads(data)
                return self._send(200, {"saved": saved}, extra={"X-Rev": str(store.rev())})
            if path == "/api/settings":
                if not isinstance(data, dict):
                    return self._err(400, "esperado um objeto")
                if "profile" in data:
                    return self._err(400, "o perfil so entra por /api/profile")
                if "funnel" in data:
                    return self._err(400, "o funil so entra por /api/funnel")
                if "dailyTaskCap" in data:
                    cap = data["dailyTaskCap"]
                    if isinstance(cap, bool) or not (isinstance(cap, int) or (isinstance(cap, str) and re.fullmatch(r"\d{1,4}", cap))) or not 1 <= int(cap) <= 200:
                        return self._err(400, "dailyTaskCap: esperado um inteiro de 1 a 200")
                for k, v in data.items():
                    store.set_setting(str(k), str(v))
                return self._send(200, store.all_settings())
            self._err(404, "rota inexistente")

        def _put_profile(self):
            raw = self._body()
            if raw is None:
                return
            if len(raw) > MAX_PROFILE:
                return self._err(400, "perfil: arquivo maior que 100 KB")
            try:
                data = json.loads(raw or b"null")
                profile = validate_profile(data, load_catalog(profiles_dir))
            except json.JSONDecodeError:
                return self._err(400, "JSON invalido")
            except ProfileError as e:
                return self._err(400, str(e))
            store.set_setting("profile", json.dumps(profile, ensure_ascii=False))
            self._send(200, {"profile": profile})

        # ---- tarefas
        def _get_tasks(self):
            q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query, keep_blank_values=True).items()}
            try:
                status = q.get("status", "open")
                if status not in ("open", "done", "all"):
                    raise ValueError
                lead = q.get("lead")
                if lead is not None and not 1 <= len(lead) <= 200:
                    raise ValueError
                due_to = valid_date(q["dueTo"]) if "dueTo" in q else None
                since = None
                if "doneSince" in q:
                    stamp = datetime.fromisoformat(q["doneSince"].strip().replace("Z", "+00:00"))
                    since = (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()
                limit = int(q.get("limit", 1000))
                if not 1 <= limit <= 100000:
                    raise ValueError
            except (ValueError, TaskError):
                return self._err(400, "parametros invalidos")
            self._send(200, {"tasks": store.list_tasks(lead_id=lead, status=None if status == "all" else status,
                                                       due_to=due_to, done_since=since, limit=limit)})

        def _post_task(self):
            data, ok = self._json()
            if not ok:
                return
            try:
                v = validate_new(data)
                task = store.add_task(v["leadId"], v["type"], v["due"], v["time"], v["note"], v["outcome"])
            except TaskError as e:
                return self._err(400, str(e))
            except LeadMissing:
                return self._err(400, "lead inexistente")
            self._send(201, task)

        def _put_task(self, path):
            if path == "/api/tasks":
                raw = self._body()
                if raw is None:
                    return
                if parse_qs(urlsplit(self.path).query).get("replace") != ["1"]:
                    return self._err(400, "use ?replace=1")
                if len(raw) > MAX_TASKS_BODY:
                    return self._err(400, "tarefas: arquivo maior que 5 MB")
                try:
                    rows = json.loads(raw or b"null")
                except json.JSONDecodeError:
                    return self._err(400, "JSON invalido")
                if not isinstance(rows, list):
                    return self._err(400, "esperado uma lista de tarefas")
                return self._send(200, {"saved": store.replace_tasks(rows)})
            data, ok = self._json()
            if not ok:
                return
            task_id = int(path.rsplit("/", 1)[1])
            task = store.get_task(task_id)
            if task is None:
                return self._err(404, "tarefa inexistente")
            try:
                if isinstance(data, dict) and "outcome" in data:
                    outcome, note = validate_completion(task["type"], data)
                    return self._send(200, store.complete_task(task_id, outcome, note))
                return self._send(200, store.update_task(task_id, **validate_edit(data)))
            except TaskError as e:
                return self._err(400, str(e))
            except TaskClosed:
                return self._err(409, "tarefa ja concluida")

        def _put_funnel(self):
            raw = self._body()
            if raw is None:
                return
            if len(raw) > MAX_FUNNEL:
                return self._err(400, "funil: arquivo maior que 100 KB")
            try:
                data = json.loads(raw or b"null")
                moves = {}
                if isinstance(data, dict) and "stages" not in data and "funnel" in data:    # {funnel, moves}: mover leads e gravar juntos
                    moves = data.get("moves", {})
                    if not isinstance(moves, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in moves.items()):
                        return self._err(400, "moves: esperado um objeto de textos")
                    data = data["funnel"]
                funnel = validate_funnel(data)
            except json.JSONDecodeError:
                return self._err(400, "JSON invalido")
            except FunnelError as e:
                return self._err(400, str(e))
            try:
                old_keys = {s["key"] for s in active_funnel()[0]["stages"]}
            except (OSError, ValueError):
                old_keys = set()
            try:
                store.save_funnel(funnel, old_keys, moves)
            except FunnelInUse as e:
                return self._err(409, f"etapa em uso: {e.n} lead(s) em etapas removidas")
            self._send(200, {"funnel": funnel, "isDefault": False, "default": load_default(profiles_dir)}, extra={"X-Rev": str(store.rev())})

        def do_DELETE(self):
            if not self._guard(True):
                return
            data, ok = self._json()
            if not ok:
                return
            m = re.fullmatch(r"/api/searches/(\d{1,18})", urlsplit(self.path).path)
            if m:
                sid = int(m.group(1))
                search = store.get_search(sid)
                if search is None:
                    return self._err(404, "busca inexistente")
                if search["state"] in store.RUNNING_STATES or runner.running_id() == sid:
                    return self._err(409, "a busca esta em andamento: cancele antes de apagar")
                return self._send(200, {"deleted": store.delete_search(sid)})
            m = re.fullmatch(r"/api/tasks/(\d{1,18})", urlsplit(self.path).path)
            if m:
                return self._send(200, {"deleted": True}) if store.delete_task(int(m.group(1))) else self._err(404, "tarefa inexistente")
            if urlsplit(self.path).path == "/api/findings":
                return self._delete_findings(data)
            if urlsplit(self.path).path != "/api/leads":
                return self._err(404, "rota inexistente")
            if not isinstance(data, dict) or not isinstance(data.get("ids"), list):
                return self._err(400, 'esperado {"ids": [...]}')
            self._send(200, {"deleted": store.delete_leads(data["ids"])})

        def do_POST(self):
            if not self._guard(True):
                return
            path = urlsplit(self.path).path
            if path.startswith(("/api/searches", "/api/findings")):
                return self._post_json(path)
            if path == "/api/tasks":
                return self._post_task()
            if path == "/api/reset":
                return self._post_reset()
            raw = self._body()
            if raw is None:
                return
            if path != "/api/import":
                return self._err(404, "rota inexistente")
            try:
                leads = parse_backup(raw)
            except ValueError as e:
                return self._err(400, str(e))
            self._send(200, {"imported": store.upsert_leads(leads)})

        def _post_reset(self):
            data, ok = self._json()
            if not ok:
                return
            if not isinstance(data, dict) or data.get("confirm") is not True:
                return self._err(400, 'esperado {"confirm": true}')
            if runner.running_id() is not None or any(s["state"] in store.RUNNING_STATES for s in store.list_searches(limit=50)):
                return self._err(409, "ha uma busca em andamento: cancele antes de apagar os dados")
            backups = os.path.join(os.path.dirname(os.path.abspath(store.path)), "backups")
            try:
                dest = store.reset_data(backups)
            except SearchRunning:
                return self._err(409, "ha uma busca em andamento: cancele antes de apagar os dados")
            except (OSError, sqlite3.Error) as e:
                return self._err(500, f"nao consegui fazer a copia de seguranca; nada foi apagado ({e.__class__.__name__})")
            self._send(200, {"backup": os.path.basename(dest), "rev": store.rev()})

        def _delete_findings(self, data):
            bad = 'esperado {"ids": [1 a 500 inteiros]} ou {"status": "aprovado"|"descartado", "search": numero}'
            if not isinstance(data, dict):
                return self._err(400, bad)
            try:
                if "ids" in data:
                    ids = _ids(data) if set(data) == {"ids"} else None
                    if ids is None:
                        return self._err(400, bad)
                    return self._send(200, {"deleted": store.delete_findings(ids=ids)})
                search = data.get("search")
                if set(data) - {"status", "search"} or (search is not None and (isinstance(search, bool) or not isinstance(search, int) or not 0 <= search <= MAX_ID)):
                    return self._err(400, bad)
                return self._send(200, {"deleted": store.delete_findings(status=data.get("status"), search_id=search)})
            except ValueError:
                return self._err(400, bad)

        def _post_json(self, path):
            data, ok = self._json()
            if not ok:
                return
            if path == "/api/searches":
                try:
                    f = validate_search(data)
                except ValueError as e:
                    return self._err(400, str(e))
                if not runner.kit_path():
                    return self._err(503, "kit nao configurado: informe a pasta dele em Configuracoes")
                if runner.running_id() is not None:
                    return self._err(409, "ja ha uma busca em andamento")
                sid = store.create_search(f["text"], f["city"], {k: v for k, v in f.items() if k not in ("text", "city")})
                try:
                    runner.start(sid)
                except Busy:
                    store.update_search(sid, state="failed", message="outra busca estava em andamento")
                    return self._err(409, "ja ha uma busca em andamento")
                return self._send(201, {"id": sid})
            m = re.fullmatch(r"/api/searches/(\d{1,18})/cancel", path)
            if m:
                sid = int(m.group(1))
                if store.get_search(sid) is None:
                    return self._err(404, "busca inexistente")
                return self._send(200, {"cancelled": runner.cancel(sid)})
            m = re.fullmatch(r"/api/findings/(approve|discard|restore)", path)
            if m:
                ids = _ids(data)
                if ids is None:
                    return self._err(400, 'esperado {"ids": [1 a 500 numeros inteiros]}')
                if m.group(1) == "approve":
                    key, entry = first_stage()
                    n = len(store.approve_findings(ids, status=key, entry_task=entry, daily_cap=daily_cap()))
                    return self._send(200, {"approved": n}, extra={"X-Rev": str(store.rev())})
                n = store.set_findings_status(ids, "descartado" if m.group(1) == "discard" else "novo")
                return self._send(200, {"changed": n})
            self._err(404, "rota inexistente")

    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    srv.daily_cap = daily_cap   # usado pelos testes
    return srv
