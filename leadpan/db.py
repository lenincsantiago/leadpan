"""Armazenamento local em SQLite. Cada lead e um documento JSON."""
import json
import os
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import date, datetime, timedelta, timezone

from .findings import Known, finding_to_lead
from .funnel import migrate_status
from .kit import place_key
from .tasks import NEXT_ACTION, TaskError, validate_new


class SearchRunning(Exception):
    """Ha uma busca em andamento."""


class LeadMissing(Exception):
    """A tarefa aponta para um lead que nao existe."""


class TaskClosed(Exception):
    """A tarefa ja foi concluida e nao pode mais ser editada."""


class RevConflict(Exception):
    """A base mudou desde a revisao que o cliente conhecia."""


class FunnelInUse(Exception):
    """Ainda ha leads em etapas removidas e sem destino valido."""

    def __init__(self, n):
        super().__init__(n)
        self.n = n


SCHEMA_VERSION = 4


class NewerDatabase(Exception):
    """O banco foi gravado por uma versao do Leadpan mais nova que esta: nao mexer nele."""


class Store:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with closing(self._con()) as con:
            version = con.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise NewerDatabase(version)
        with closing(self._con()) as con, con:
            con.execute("CREATE TABLE IF NOT EXISTS leads (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
            con.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
            con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
            con.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('rev', '0')")
            con.execute("""CREATE TABLE IF NOT EXISTS searches (
                id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, city TEXT NOT NULL, filters TEXT NOT NULL DEFAULT '{}',
                state TEXT NOT NULL DEFAULT 'queued', progress TEXT NOT NULL DEFAULT '', found INTEGER NOT NULL DEFAULT 0,
                added INTEGER NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '', started_at TEXT NOT NULL, finished_at TEXT)""")
            con.execute("""CREATE TABLE IF NOT EXISTS findings (
                id INTEGER PRIMARY KEY AUTOINCREMENT, search_id INTEGER NOT NULL, key TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'novo', data TEXT NOT NULL, created_at TEXT NOT NULL)""")
            con.execute("""CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT NOT NULL, type TEXT NOT NULL, due TEXT NOT NULL,
                time TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open', outcome TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, done_at TEXT NOT NULL DEFAULT '')""")
            con.execute("CREATE INDEX IF NOT EXISTS tasks_status_due ON tasks (status, due)")
            con.execute("CREATE INDEX IF NOT EXISTS tasks_lead ON tasks (lead_id)")
            if version < 2:
                con.execute("PRAGMA user_version = 2")
        if version < 3:
            self._migrate_stages()
        if version < 4:
            with closing(self._con()) as con, con:
                con.execute("PRAGMA user_version = 4")

    def _migrate_stages(self):
        """Versao 3: o campo `status` do lead passa a guardar a chave da etapa do funil (copia do banco antes)."""
        with closing(self._con()) as con:
            rows = con.execute("SELECT id, data FROM leads").fetchall()
        if rows:
            self.backup(os.path.join(os.path.dirname(os.path.abspath(self.path)), "backups"))
        changed = []
        for lead_id, raw in rows:
            try:
                lead = json.loads(raw)
            except json.JSONDecodeError:
                continue
            key, old = migrate_status(lead.get("status"))
            if key == lead.get("status") and not old:
                continue
            lead["status"] = key
            if old:
                lead.setdefault("history", []).append(
                    {"type": "Outro", "text": f"Etapa antiga: {old}", "date": datetime.now(timezone.utc).isoformat()})
            changed.append((json.dumps(lead, ensure_ascii=False), lead_id))
        with self._lock, closing(self._con()) as con, con:
            con.executemany("UPDATE leads SET data = ? WHERE id = ?", changed)
            if changed:
                self._bump(con)
            con.execute("PRAGMA user_version = 3")

    def _con(self):
        return sqlite3.connect(self.path)

    def list_leads(self) -> list:
        with closing(self._con()) as con:
            return [json.loads(r[0]) for r in con.execute("SELECT data FROM leads ORDER BY rowid")]

    def rev(self) -> int:
        with closing(self._con()) as con:
            return int(con.execute("SELECT value FROM meta WHERE key = 'rev'").fetchone()[0])

    @staticmethod
    def _bump(con):
        con.execute("UPDATE meta SET value = CAST(value AS INTEGER) + 1 WHERE key = 'rev'")

    @staticmethod
    def _rows(leads):
        return [(str(l["id"]), json.dumps(l, ensure_ascii=False)) for l in leads]

    _UPSERT = "INSERT INTO leads (id, data) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET data = excluded.data"

    def upsert_leads(self, leads: list) -> int:
        rows = self._rows(leads)
        with self._lock, closing(self._con()) as con, con:
            con.executemany(self._UPSERT, rows)
            self._bump(con)
        return len(rows)

    def delete_leads(self, ids: list) -> int:
        with self._lock, closing(self._con()) as con, con:
            n = con.executemany("DELETE FROM leads WHERE id = ?", [(str(i),) for i in ids]).rowcount
            con.executemany("DELETE FROM tasks WHERE lead_id = ?", [(str(i),) for i in ids])
            self._bump(con)
            return n

    def replace_leads(self, leads: list, expect_rev=None) -> int:
        """Deixa no banco exatamente estes leads, numa unica transacao. Com expect_rev, recusa se a base mudou."""
        rows = self._rows(leads)
        with self._lock, closing(self._con()) as con, con:
            if expect_rev is not None:
                cur = int(con.execute("SELECT value FROM meta WHERE key = 'rev'").fetchone()[0])
                if cur != int(expect_rev):
                    raise RevConflict(cur)
            con.execute("DELETE FROM leads")
            con.executemany(self._UPSERT, rows)
            con.execute("DELETE FROM tasks WHERE lead_id NOT IN (SELECT id FROM leads)")
            self._bump(con)
        return len(rows)

    # ---- tarefas (Fase 6, passo 2). Nao mexem na revisao dos leads.
    _TASK_COLS = "id, lead_id, type, due, time, status, outcome, note, created_at, done_at"

    @staticmethod
    def _task(r):
        return {"id": r[0], "leadId": r[1], "type": r[2], "due": r[3], "time": r[4], "status": r[5],
                "outcome": r[6], "note": r[7], "createdAt": r[8], "doneAt": r[9]}

    def add_task(self, lead_id: str, type: str, due: str, time: str = "", note: str = "", outcome: str = "") -> dict:
        now = self._now()
        with self._lock, closing(self._con()) as con, con:
            if con.execute("SELECT 1 FROM leads WHERE id = ?", (str(lead_id),)).fetchone() is None:
                raise LeadMissing(lead_id)
            cur = con.execute(
                "INSERT INTO tasks (lead_id, type, due, time, status, outcome, note, created_at, done_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (str(lead_id), type, due, time, "done" if outcome else "open", outcome, note, now, now if outcome else ""))
            row = con.execute(f"SELECT {self._TASK_COLS} FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._task(row)

    def get_task(self, task_id: int):
        with closing(self._con()) as con:
            row = con.execute(f"SELECT {self._TASK_COLS} FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._task(row) if row else None

    def list_tasks(self, lead_id=None, status=None, due_to=None, done_since=None, limit: int = 1000) -> list:
        where, args = [], []
        if lead_id is not None:
            where.append("lead_id = ?"); args.append(str(lead_id))
        if status in ("open", "done"):
            where.append("status = ?"); args.append(status)
        if due_to is not None:
            where.append("due <= ?"); args.append(due_to)
        if done_since is not None:
            where.append("done_at != '' AND done_at >= ?"); args.append(done_since)
        order = "done_at DESC, id DESC" if status == "done" else "due, time, id"
        sql = f"SELECT {self._TASK_COLS} FROM tasks" + (" WHERE " + " AND ".join(where) if where else "") + f" ORDER BY {order} LIMIT ?"
        with closing(self._con()) as con:
            return [self._task(r) for r in con.execute(sql, (*args, int(limit))).fetchall()]

    def update_task(self, task_id: int, **fields):
        """Edita uma tarefa aberta (type, due, time, note). None se nao existe; TaskClosed se ja foi concluida."""
        cols = [k for k in fields if k in ("type", "due", "time", "note")]
        with self._lock, closing(self._con()) as con, con:
            row = con.execute(f"SELECT {self._TASK_COLS} FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                return None
            if row[5] == "done":
                raise TaskClosed(task_id)
            if cols:
                con.execute("UPDATE tasks SET " + ", ".join(f"{c} = ?" for c in cols) + " WHERE id = ?", (*[fields[c] for c in cols], task_id))
            row = con.execute(f"SELECT {self._TASK_COLS} FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._task(row)

    def complete_task(self, task_id: int, outcome: str, note=None):
        """Conclui com o resultado. Tarefa ja concluida volta como esta (a segunda conclusao e ignorada)."""
        with self._lock, closing(self._con()) as con, con:
            row = con.execute(f"SELECT {self._TASK_COLS} FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                return None
            if row[5] == "open":
                con.execute("UPDATE tasks SET status = 'done', outcome = ?, note = ?, done_at = ? WHERE id = ?",
                            (outcome, row[7] if note is None else note, self._now(), task_id))
                row = con.execute(f"SELECT {self._TASK_COLS} FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._task(row)

    def delete_task(self, task_id: int) -> bool:
        with self._lock, closing(self._con()) as con, con:
            return con.execute("DELETE FROM tasks WHERE id = ?", (task_id,)).rowcount > 0

    def replace_tasks(self, tasks: list) -> int:
        """Restauracao de backup: deixa so estas tarefas (as invalidas e as de lead que nao existe ficam de fora)."""
        now = self._now()
        with self._lock, closing(self._con()) as con, con:
            known = {r[0] for r in con.execute("SELECT id FROM leads").fetchall()}
            rows, used = [], set()
            for t in tasks:
                if not isinstance(t, dict):
                    continue
                try:
                    v = validate_new({k: t.get(k, d) for k, d in (("leadId", None), ("type", None), ("due", None), ("time", ""), ("note", ""))}
                                     | {"outcome": t.get("outcome", "") if t.get("status") == "done" else ""})
                except TaskError:
                    continue
                if v["leadId"] not in known:
                    continue
                done = bool(v["outcome"])
                created = t.get("createdAt") if isinstance(t.get("createdAt"), str) and t.get("createdAt") else now
                done_at = (t.get("doneAt") if isinstance(t.get("doneAt"), str) and t.get("doneAt") else now) if done else ""
                tid = t.get("id")
                tid = tid if isinstance(tid, int) and not isinstance(tid, bool) and tid > 0 and tid not in used else None
                if tid:
                    used.add(tid)
                rows.append((tid, v["leadId"], v["type"], v["due"], v["time"], "done" if done else "open", v["outcome"], v["note"], created, done_at))
            con.execute("DELETE FROM tasks")
            con.executemany("INSERT INTO tasks (id, lead_id, type, due, time, status, outcome, note, created_at, done_at) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        return len(rows)

    def save_funnel(self, funnel: dict, old_keys: set, moves: dict) -> None:
        """Grava o funil e move para `moves[etapa_removida]` os leads das etapas removidas, tudo numa transacao so.
        Se algum lead ficaria sem destino valido, nada e gravado (FunnelInUse). Sempre sobe a revisao: outras abas recarregam."""
        new_keys = {s["key"] for s in funnel["stages"]}
        removed = old_keys - new_keys
        with self._lock, closing(self._con()) as con, con:
            updates, stuck = [], 0
            for lead_id, raw in con.execute("SELECT id, data FROM leads").fetchall():
                try:
                    lead = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                status = lead.get("status") if isinstance(lead, dict) else None
                if not isinstance(status, str) or status not in removed:
                    continue
                dest = moves.get(status)
                if dest in new_keys:
                    lead["status"] = dest
                    updates.append((json.dumps(lead, ensure_ascii=False), lead_id))
                else:
                    stuck += 1
            if stuck:
                raise FunnelInUse(stuck)
            con.executemany("UPDATE leads SET data = ? WHERE id = ?", updates)
            con.execute("INSERT INTO settings (key, value) VALUES ('funnel', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (json.dumps(funnel, ensure_ascii=False),))
            self._bump(con)

    def get_setting(self, key: str, default=None):
        with closing(self._con()) as con:
            row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with closing(self._con()) as con, con:
            con.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value))

    def all_settings(self) -> dict:
        with closing(self._con()) as con:
            return dict(con.execute("SELECT key, value FROM settings"))

    def backup(self, dest_dir: str, keep: int = 7, stamp: str = None, daily: bool = False) -> str:
        """Copia o banco para `dest_dir`. Com `daily=True`, so cria a copia se ainda nao ha uma do mesmo dia."""
        os.makedirs(dest_dir, exist_ok=True)
        stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
        names = sorted(f for f in os.listdir(dest_dir) if f.startswith("leadpan-") and f.endswith(".db"))
        if daily:
            same_day = [f for f in names if f.startswith(f"leadpan-{stamp[:8]}-")]
            if same_day:
                return os.path.join(dest_dir, same_day[-1])
        dest, n = os.path.join(dest_dir, f"leadpan-{stamp}.db"), 1
        while os.path.exists(dest):                       # nunca sobrescreve uma copia que ja existe
            dest, n = os.path.join(dest_dir, f"leadpan-{stamp}-{n}.db"), n + 1
        try:
            with closing(self._con()) as src, closing(sqlite3.connect(dest)) as dst:
                src.backup(dst)
        except Exception:
            if os.path.exists(dest):                       # copia pela metade nao fica na pasta (nem empurra copia boa para fora)
                os.remove(dest)
            raise
        olds = sorted(f for f in os.listdir(dest_dir) if f.startswith("leadpan-") and f.endswith(".db"))
        for f in olds[:-keep]:
            os.remove(os.path.join(dest_dir, f))
        return dest

    # ---- buscas e achados (Fase 3)
    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _search(r):
        return {"id": r[0], "text": r[1], "city": r[2], "filters": json.loads(r[3]), "state": r[4], "progress": r[5],
                "found": r[6], "added": r[7], "message": r[8], "startedAt": r[9], "finishedAt": r[10]}

    _SEARCH_COLS = "id, text, city, filters, state, progress, found, added, message, started_at, finished_at"

    def create_search(self, text: str, city: str, filters: dict) -> int:
        with self._lock, closing(self._con()) as con, con:
            return con.execute("INSERT INTO searches (text, city, filters, started_at) VALUES (?, ?, ?, ?)",
                               (text, city, json.dumps(filters, ensure_ascii=False), self._now())).lastrowid

    def get_search(self, id: int):
        with closing(self._con()) as con:
            r = con.execute(f"SELECT {self._SEARCH_COLS} FROM searches WHERE id = ?", (id,)).fetchone()
        return self._search(r) if r else None

    def list_searches(self, limit: int = 20) -> list:
        with closing(self._con()) as con:
            return [self._search(r) for r in con.execute(
                f"SELECT {self._SEARCH_COLS} FROM searches ORDER BY id DESC LIMIT ?", (limit,))]

    RUNNING_STATES = ("queued", "engine", "searching", "reading")

    def delete_search(self, id: int) -> bool:
        """Apaga a busca e seus achados novos e descartados; os aprovados ficam (ja viraram leads). False se nao existe."""
        with self._lock, closing(self._con()) as con, con:
            con.execute("DELETE FROM findings WHERE search_id = ? AND status != 'aprovado'", (id,))
            return con.execute("DELETE FROM searches WHERE id = ?", (id,)).rowcount > 0

    def update_search(self, id: int, **fields) -> None:
        cols = {"state", "progress", "found", "added", "message", "finished_at"}
        if not fields or set(fields) - cols:
            raise ValueError("campos invalidos: " + ", ".join(sorted(set(fields) - cols)))
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self._lock, closing(self._con()) as con, con:
            con.execute(f"UPDATE searches SET {sets} WHERE id = ?", (*fields.values(), id))

    def interrupted_searches_mark(self) -> int:
        with self._lock, closing(self._con()) as con, con:
            return con.execute(
                "UPDATE searches SET state = 'failed', message = 'busca interrompida (o Leadpan foi fechado)', finished_at = ? "
                "WHERE state IN ('queued', 'engine', 'searching', 'reading')", (self._now(),)).rowcount

    def add_findings(self, search_id: int, items: list) -> tuple:
        """Grava achados novos; ignora lugares ja conhecidos (achados de qualquer estado ou leads). -> (adicionados, duplicados)"""
        added = dup = 0
        with self._lock, closing(self._con()) as con, con:
            known = Known()
            for (data,) in con.execute("SELECT data FROM findings"):
                known.add(json.loads(data))
            for (data,) in con.execute("SELECT data FROM leads"):
                known.add_lead(json.loads(data))
            for it in items:
                if it in known:
                    dup += 1
                    continue
                try:
                    con.execute("INSERT INTO findings (search_id, key, data, created_at) VALUES (?, ?, ?, ?)",
                                (search_id, place_key(it), json.dumps(it, ensure_ascii=False), self._now()))
                except sqlite3.IntegrityError:
                    dup += 1
                    continue
                known.add(it)
                added += 1
        return added, dup

    def list_findings(self, status=None, search_id=None, limit: int = 50, offset: int = 0) -> dict:
        where, args = [], []
        if status:
            where.append("status = ?"); args.append(status)
        if search_id is not None:
            where.append("search_id = ?"); args.append(search_id)
        w = (" WHERE " + " AND ".join(where)) if where else ""
        with closing(self._con()) as con:
            total = con.execute("SELECT COUNT(*) FROM findings" + w, args).fetchone()[0]
            rows = con.execute("SELECT id, search_id, status, data, created_at FROM findings" + w +
                               " ORDER BY id LIMIT ? OFFSET ?", (*args, limit, offset)).fetchall()
        return {"items": [{"id": r[0], "searchId": r[1], "status": r[2], "data": json.loads(r[3]), "createdAt": r[4]} for r in rows],
                "total": total}

    def finding_counts(self) -> dict:
        out = {"novo": 0, "aprovado": 0, "descartado": 0}
        with closing(self._con()) as con:
            out.update(dict(con.execute("SELECT status, COUNT(*) FROM findings GROUP BY status")))
        return out

    def set_findings_status(self, ids: list, status: str) -> int:
        if status not in ("novo", "descartado"):
            raise ValueError("estado invalido")
        marks = ",".join("?" * len(ids))
        with self._lock, closing(self._con()) as con, con:
            return con.execute(f"UPDATE findings SET status = ? WHERE status != 'aprovado' AND id IN ({marks})",
                               (status, *[int(i) for i in ids])).rowcount if ids else 0

    def reset_data(self, backup_dir: str) -> str:
        """Apaga leads, tarefas, achados e buscas (perfil, funil e configuracoes ficam). Tudo sob o trava do banco: confere que nao
        ha busca em andamento (SearchRunning), copia o banco para `backup_dir` (keep=30, para nao expulsar as copias diarias) e so
        entao apaga; se a copia falhar, levanta o erro e nao apaga nada. -> caminho da copia"""
        with self._lock:
            with closing(self._con()) as con:
                marks = ",".join("?" * len(self.RUNNING_STATES))
                if con.execute(f"SELECT 1 FROM searches WHERE state IN ({marks}) LIMIT 1", self.RUNNING_STATES).fetchone():
                    raise SearchRunning()
            dest = self.backup(backup_dir, keep=30)
            with closing(self._con()) as con, con:
                for table in ("leads", "tasks", "findings", "searches"):
                    con.execute(f"DELETE FROM {table}")
                self._bump(con)
        return dest

    def delete_findings(self, ids=None, status=None, search_id=None) -> int:
        """Apaga achados aprovados ou descartados (novos nunca): pelos `ids` ou por `status` (com `search_id` opcional).
        Apagar um descartado deixa o lugar voltar nas proximas buscas; o lead de um aprovado continua. -> quantos apagou"""
        if (ids is None) == (status is None) or (ids is not None and search_id is not None):
            raise ValueError("informe ids ou status")
        if ids is not None:
            if not isinstance(ids, list) or any(isinstance(i, bool) or not isinstance(i, int) for i in ids):
                raise ValueError("ids invalidos")
            if not ids:
                return 0
            where, args = f"id IN ({','.join('?' * len(ids))})", list(ids)
        else:
            if status not in ("aprovado", "descartado") or (search_id is not None and (isinstance(search_id, bool) or not isinstance(search_id, int))):
                raise ValueError("estado invalido")
            where, args = "status = ?", [status]
            if search_id is not None:
                where += " AND search_id = ?"
                args.append(search_id)
        with self._lock, closing(self._con()) as con, con:
            return con.execute(f"DELETE FROM findings WHERE status IN ('aprovado', 'descartado') AND {where}", args).rowcount

    def approve_findings(self, ids: list, status: str = "suspect", entry_task=None, daily_cap: int = 20) -> list:
        """Cria um lead para cada achado ainda nao aprovado e marca como aprovado, numa transacao so.
        Com `entry_task` ({type, days}), cada lead novo ganha tambem a primeira tarefa e o agendamento espelhado;
        no maximo `daily_cap` tarefas abertas por dia (conta as que ja existem: o dia cheio empurra para o seguinte)."""
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        created = []
        with self._lock, closing(self._con()) as con, con:
            load = dict(con.execute("SELECT due, COUNT(*) FROM tasks WHERE status = 'open' AND due >= ? GROUP BY due",
                                    (date.today().isoformat(),)).fetchall())          # tarefas abertas por dia, de outras aprovacoes tambem
            rows = con.execute(
                f"SELECT f.id, f.data, s.text, s.city FROM findings f JOIN searches s ON s.id = f.search_id "
                f"WHERE f.status != 'aprovado' AND f.id IN ({marks}) ORDER BY f.id", [int(i) for i in ids]).fetchall()
            for fid, data, text, city in rows:
                lead = finding_to_lead(json.loads(data), {"text": text, "city": city},
                                       f"lead_{int(time.time() * 1000)}_{secrets.token_hex(3)}", status)
                if entry_task:
                    day = date.today() + timedelta(days=entry_task["days"])
                    while load.get(day.isoformat(), 0) >= max(1, daily_cap):
                        day += timedelta(days=1)
                    due = day.isoformat()
                    load[due] = load.get(due, 0) + 1
                    lead["followUpDate"], lead["nextAction"] = due, NEXT_ACTION[entry_task["type"]]
                    con.execute("INSERT INTO tasks (lead_id, type, due, time, status, outcome, note, created_at, done_at) "
                                "VALUES (?, ?, ?, '', 'open', '', '', ?, '')", (lead["id"], entry_task["type"], due, self._now()))
                con.execute(self._UPSERT, (lead["id"], json.dumps(lead, ensure_ascii=False)))
                con.execute("UPDATE findings SET status = 'aprovado' WHERE id = ?", (fid,))
                created.append(lead)
            if created:
                self._bump(con)
        return created

