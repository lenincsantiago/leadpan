"""Armazenamento local em SQLite. Cada lead e um documento JSON."""
import json
import os
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timezone

from .findings import Known, finding_to_lead
from .kit import place_key


class RevConflict(Exception):
    """A base mudou desde a revisao que o cliente conhecia."""


class Store:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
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
            con.execute("PRAGMA user_version = 2")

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
            self._bump(con)
        return len(rows)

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
        dest = os.path.join(dest_dir, f"leadpan-{stamp}.db")
        with closing(self._con()) as src, closing(sqlite3.connect(dest)) as dst:
            src.backup(dst)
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

    def approve_findings(self, ids: list) -> list:
        """Cria um lead para cada achado ainda nao aprovado e marca como aprovado, numa transacao so."""
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        created = []
        with self._lock, closing(self._con()) as con, con:
            rows = con.execute(
                f"SELECT f.id, f.data, s.text, s.city FROM findings f JOIN searches s ON s.id = f.search_id "
                f"WHERE f.status != 'aprovado' AND f.id IN ({marks}) ORDER BY f.id", [int(i) for i in ids]).fetchall()
            for fid, data, text, city in rows:
                lead = finding_to_lead(json.loads(data), {"text": text, "city": city},
                                       f"lead_{int(time.time() * 1000)}_{secrets.token_hex(3)}")
                con.execute(self._UPSERT, (lead["id"], json.dumps(lead, ensure_ascii=False)))
                con.execute("UPDATE findings SET status = 'aprovado' WHERE id = ?", (fid,))
                created.append(lead)
            if created:
                self._bump(con)
        return created

