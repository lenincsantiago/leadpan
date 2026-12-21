import json
import os
import sqlite3
import tempfile
import unittest

from leadpan.db import Store


def legacy_db(path, statuses):
    """Cria um banco como era antes do funil configurável (user_version 2) com um lead por status."""
    Store(path)                                   # cria as tabelas
    con = sqlite3.connect(path)
    with con:
        con.execute("DELETE FROM leads")
        for i, s in enumerate(statuses):
            lead = {"id": f"L{i}", "name": f"Falso {i}", "history": [{"type": "Contato", "text": "oi", "date": "2026-01-01"}]}
            if s is not None:
                lead["status"] = s
            con.execute("INSERT INTO leads (id, data) VALUES (?, ?)", (lead["id"], json.dumps(lead, ensure_ascii=False)))
        con.execute("UPDATE meta SET value = '0' WHERE key = 'rev'")
        con.execute("PRAGMA user_version = 2")
    con.close()


class StageMigrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "sub", "leadpan.db")
        self.backups = os.path.join(self.tmp.name, "sub", "backups")

    def version(self):
        con = sqlite3.connect(self.path)
        try:
            return con.execute("PRAGMA user_version").fetchone()[0]
        finally:
            con.close()

    def statuses(self, store):
        return {l["id"]: l["status"] for l in store.list_leads()}

    def test_migration_converts_legacy_status_and_sets_version_3(self):
        legacy = ["Novo", "Contato inicial", "Conversa iniciada", "Fazendo protótipo", "Proposta enviada", "Negociação", "Fechado", "Perdido"]
        legacy_db(self.path, legacy)
        store = Store(self.path)
        self.assertEqual(list(self.statuses(store).values()),
                         ["suspect", "prospecting", "qualification", "negotiation", "negotiation", "negotiation", "won", "lost"])
        self.assertEqual(self.version(), 4)

    def test_migration_makes_backup_before_changing(self):
        legacy_db(self.path, ["Fechado", "Novo"])
        Store(self.path)
        files = [f for f in os.listdir(self.backups) if f.startswith("leadpan-") and f.endswith(".db")]
        self.assertEqual(len(files), 1)
        con = sqlite3.connect(os.path.join(self.backups, files[0]))
        try:
            old = sorted(json.loads(r[0])["status"] for r in con.execute("SELECT data FROM leads"))
        finally:
            con.close()
        self.assertEqual(old, ["Fechado", "Novo"])

    def test_migration_is_idempotent(self):
        legacy_db(self.path, ["Fechado", "Etapa X"])
        first = Store(self.path)
        snapshot, rev = first.list_leads(), first.rev()
        second = Store(self.path)
        self.assertEqual(second.list_leads(), snapshot)
        self.assertEqual(second.rev(), rev)
        self.assertEqual(len(os.listdir(self.backups)), 1)

    def test_unknown_status_goes_to_suspect_with_history_note(self):
        legacy_db(self.path, ["Etapa X", None, ""])
        leads = {l["id"]: l for l in Store(self.path).list_leads()}
        self.assertEqual([leads[i]["status"] for i in ("L0", "L1", "L2")], ["suspect"] * 3)
        h = leads["L0"]["history"]
        self.assertEqual(h[0], {"type": "Contato", "text": "oi", "date": "2026-01-01"})
        self.assertEqual((h[-1]["type"], h[-1]["text"]), ("Outro", "Etapa antiga: Etapa X"))
        self.assertEqual(len(leads["L1"]["history"]), 1)          # sem status: sem nota
        self.assertEqual(len(leads["L2"]["history"]), 1)

    def test_empty_database_migrates_without_backup(self):
        store = Store(self.path)
        self.assertEqual(store.list_leads(), [])
        self.assertEqual(self.version(), 4)
        self.assertFalse(os.path.exists(self.backups))

    def test_migration_bumps_rev_once_when_leads_changed(self):
        legacy_db(self.path, ["Novo", "Fechado"])
        self.assertEqual(Store(self.path).rev(), 1)

    def test_current_leads_with_valid_keys_stay_and_do_not_bump_rev(self):
        legacy_db(self.path, ["suspect", "won"])
        store = Store(self.path)
        self.assertEqual(list(self.statuses(store).values()), ["suspect", "won"])
        self.assertEqual(store.rev(), 0)


if __name__ == "__main__":
    unittest.main()
