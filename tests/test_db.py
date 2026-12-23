import os
import tempfile
import unittest

from leadpan.db import RevConflict, Store


def fake(i, **extra):
    d = {"id": str(i), "name": f"Falso {i}", "tags": ["a", "b"], "history": [{"type": "Contato", "text": "oi", "date": "2026-01-01"}], "googleRating": 4.5}
    d.update(extra)
    return d


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "sub", "leadpan.db")
        self.store = Store(self.path)

    def test_creates_missing_parent_dir(self):
        self.assertTrue(os.path.exists(self.path))

    def test_roundtrip_preserves_all_fields(self):
        leads = [fake(1), fake(2, notes='aspas "x"\nlinha')]
        self.assertEqual(self.store.upsert_leads(leads), 2)
        self.assertEqual(sorted(self.store.list_leads(), key=lambda l: l["id"]), leads)

    def test_upsert_same_id_twice_keeps_one_row(self):
        self.store.upsert_leads([fake(1)])
        self.store.upsert_leads([fake(1, name="Novo nome")])
        got = self.store.list_leads()
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["name"], "Novo nome")

    def test_numeric_id_is_stored_as_text(self):
        self.store.upsert_leads([fake(1), {"id": 1, "name": "mesmo"}])
        self.assertEqual(len(self.store.list_leads()), 1)

    def test_delete_removes_only_given_ids(self):
        self.store.upsert_leads([fake(1), fake(2), fake(3)])
        self.assertEqual(self.store.delete_leads(["1", "3"]), 2)
        self.assertEqual([l["id"] for l in self.store.list_leads()], ["2"])

    def test_settings_default_and_set(self):
        self.assertIsNone(self.store.get_setting("lang"))
        self.assertEqual(self.store.get_setting("lang", "pt-BR"), "pt-BR")
        self.store.set_setting("lang", "en-US")
        self.assertEqual(self.store.get_setting("lang"), "en-US")

    def test_all_settings_returns_dict(self):
        self.assertEqual(self.store.all_settings(), {})
        self.store.set_setting("a", "1")
        self.store.set_setting("b", "2")
        self.assertEqual(self.store.all_settings(), {"a": "1", "b": "2"})

    def test_replace_leads_removes_missing_and_upserts(self):
        self.store.upsert_leads([fake(1), fake(2), fake(3)])
        self.assertEqual(self.store.replace_leads([fake(2, name="B2"), fake(4)]), 2)
        got = {l["id"]: l["name"] for l in self.store.list_leads()}
        self.assertEqual(got, {"2": "B2", "4": "Falso 4"})
        self.assertEqual(self.store.replace_leads([]), 0)
        self.assertEqual(self.store.list_leads(), [])

    def test_rev_increments_on_lead_writes_not_settings(self):
        r0 = self.store.rev()
        self.store.set_setting("a", "1")
        self.assertEqual(self.store.rev(), r0)
        self.store.upsert_leads([fake(1)])
        r1 = self.store.rev()
        self.store.delete_leads(["1"])
        r2 = self.store.rev()
        self.store.replace_leads([fake(5)])
        self.assertTrue(r0 < r1 < r2 < self.store.rev())
        self.assertNotIn("rev", "".join(self.store.all_settings()))

    def test_replace_with_stale_rev_raises_and_changes_nothing(self):
        self.store.upsert_leads([fake(1)])
        stale = self.store.rev()
        self.store.upsert_leads([fake(2)])
        with self.assertRaises(RevConflict):
            self.store.replace_leads([fake(9)], expect_rev=stale)
        self.assertEqual(sorted(l["id"] for l in self.store.list_leads()), ["1", "2"])
        self.assertEqual(self.store.replace_leads([fake(9)], expect_rev=self.store.rev()), 1)

    def test_backup_copies_db_and_keeps_only_last_n(self):
        self.store.upsert_leads([fake(1), fake(2)])
        dest = os.path.join(self.tmp.name, "bk")
        paths = [self.store.backup(dest, keep=2, stamp=f"2026010{i}-000000") for i in range(1, 5)]
        self.assertEqual(sorted(os.listdir(dest)), ["leadpan-20260103-000000.db", "leadpan-20260104-000000.db"])
        self.assertEqual(len(Store(paths[-1]).list_leads()), 2)

    def test_daily_backup_skips_second_copy_same_day(self):
        self.store.upsert_leads([fake(1)])
        dest = os.path.join(self.tmp.name, "bk")
        a = self.store.backup(dest, stamp="20260105-010000", daily=True)
        b = self.store.backup(dest, stamp="20260105-230000", daily=True)
        self.assertEqual(a, b)
        self.assertEqual(os.listdir(dest), ["leadpan-20260105-010000.db"])

    def test_daily_backup_creates_one_per_day_and_keeps_last_n(self):
        self.store.upsert_leads([fake(1)])
        dest = os.path.join(self.tmp.name, "bk")
        for day in range(1, 5):
            self.store.backup(dest, keep=2, stamp=f"2026010{day}-080000", daily=True)
            self.store.backup(dest, keep=2, stamp=f"2026010{day}-180000", daily=True)
        self.assertEqual(sorted(os.listdir(dest)), ["leadpan-20260103-080000.db", "leadpan-20260104-080000.db"])

    def test_default_backup_is_not_daily(self):
        self.store.upsert_leads([fake(1)])
        dest = os.path.join(self.tmp.name, "bk")
        self.store.backup(dest, stamp="20260105-010000")
        self.store.backup(dest, stamp="20260105-230000")
        self.assertEqual(len(os.listdir(dest)), 2)

    def test_user_version_is_4(self):
        import sqlite3
        con = sqlite3.connect(self.path)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 4)


class NewerDatabaseTest(unittest.TestCase):
    def test_database_from_a_newer_version_is_refused_untouched(self):
        import sqlite3
        from leadpan.db import NewerDatabase
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "leadpan.db")
            Store(path)
            con = sqlite3.connect(path)
            con.execute("PRAGMA user_version = 99")
            con.commit()
            con.close()
            before = open(path, "rb").read()
            with self.assertRaises(NewerDatabase):
                Store(path)
            self.assertEqual(open(path, "rb").read(), before)      # nada foi gravado no banco


if __name__ == "__main__":
    unittest.main()
