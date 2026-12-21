import os
import tempfile
import unittest

from leadpan.db import SearchRunning, Store
from tests.test_db_search import f


class ResetDataTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "data", "leadpan.db")
        self.store = Store(self.path)
        self.backups = os.path.join(self.tmp.name, "data", "backups")
        self.store.upsert_leads([{"id": "L1", "name": "Falso 1", "status": "suspect"}])
        self.store.add_task("L1", "call", "2026-12-21")
        sid = self.store.create_search("agências", "Cidade Falsa", {})
        self.store.add_findings(sid, [f(1), f(2)])
        self.store.update_search(sid, state="done")
        self.store.set_setting("profile", '{"x": 1}')
        self.store.set_setting("funnel", '{"y": 2}')
        self.store.set_setting("goal", "3000")

    def test_reset_data_makes_backup_then_clears_prospecting_tables(self):
        rev = self.store.rev()
        dest = self.store.reset_data(self.backups)
        self.assertTrue(os.path.isfile(dest))
        self.assertEqual((self.store.list_leads(), self.store.list_tasks(status=None), self.store.list_searches(), self.store.list_findings()["total"]),
                         ([], [], [], 0))
        self.assertGreater(self.store.rev(), rev)
        old = Store(dest)                                              # a copia abre e tem os dados antigos
        self.assertEqual(len(old.list_leads()), 1)
        self.assertEqual(old.list_findings()["total"], 2)

    def test_reset_data_keeps_settings_profile_and_funnel(self):
        self.store.reset_data(self.backups)
        self.assertEqual([self.store.get_setting(k) for k in ("profile", "funnel", "goal")], ['{"x": 1}', '{"y": 2}', "3000"])

    def test_reset_data_aborts_when_backup_fails(self):
        blocked = os.path.join(self.tmp.name, "arquivo")
        with open(blocked, "w") as fh:
            fh.write("x")                                              # um arquivo no lugar da pasta: a copia nao pode ser feita
        with self.assertRaises(OSError):
            self.store.reset_data(os.path.join(blocked, "backups"))
        self.assertEqual(len(self.store.list_leads()), 1)
        self.assertEqual(self.store.list_findings()["total"], 2)

    def test_backups_in_the_same_second_never_overwrite_each_other(self):
        first = self.store.backup(self.backups, keep=30, stamp="20261221-000000")
        self.store.reset_data(self.backups)                              # esvazia o banco
        second = self.store.backup(self.backups, keep=30, stamp="20261221-000000")
        self.assertNotEqual(first, second)
        self.assertEqual(len(Store(first).list_leads()), 1)              # a primeira copia ainda tem os dados

    def test_reset_data_refuses_when_a_search_is_running_and_deletes_nothing(self):
        self.store.create_search("em andamento", "Cidade Falsa", {})      # nasce 'queued'
        with self.assertRaises(SearchRunning):
            self.store.reset_data(self.backups)
        self.assertEqual(len(self.store.list_leads()), 1)
        self.assertFalse(os.path.isdir(self.backups) and os.listdir(self.backups))   # nem copia foi feita

    def test_reset_data_does_not_evict_daily_backups(self):
        for day in range(8):
            self.store.backup(self.backups, keep=30, stamp=f"2026120{day + 1}-000000")
        self.store.reset_data(self.backups)
        self.assertGreaterEqual(len([n for n in os.listdir(self.backups) if n.endswith(".db")]), 9)


if __name__ == "__main__":
    unittest.main()
