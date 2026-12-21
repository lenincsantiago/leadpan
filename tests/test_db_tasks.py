import os
import sqlite3
import tempfile
import time
import unittest

from leadpan.db import LeadMissing, Store, TaskClosed


class TaskDbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "leadpan.db")
        self.store = Store(self.path)
        self.store.upsert_leads([{"id": "L1", "name": "Falso 1", "status": "suspect"}, {"id": "L2", "name": "Falso 2", "status": "suspect"}])

    def test_add_and_get_roundtrip_with_defaults(self):
        t = self.store.add_task("L1", "call", "2026-12-20")
        self.assertEqual({k: t[k] for k in ("leadId", "type", "due", "time", "status", "outcome", "note", "doneAt")},
                         {"leadId": "L1", "type": "call", "due": "2026-12-20", "time": "", "status": "open", "outcome": "", "note": "", "doneAt": ""})
        self.assertIsInstance(t["id"], int)
        self.assertTrue(t["createdAt"])
        self.assertEqual(self.store.get_task(t["id"]), t)
        self.assertIsNone(self.store.get_task(9999))

    def test_add_for_missing_lead_raises(self):
        with self.assertRaises(LeadMissing):
            self.store.add_task("NOPE", "call", "2026-12-20")
        self.assertEqual(self.store.list_tasks(), [])

    def test_add_done_task_sets_status_outcome_and_done_at(self):
        t = self.store.add_task("L1", "whatsapp", "2026-12-20", outcome="sent")
        self.assertEqual((t["status"], t["outcome"]), ("done", "sent"))
        self.assertTrue(t["doneAt"])

    def test_list_filters_and_order(self):
        a = self.store.add_task("L1", "call", "2026-12-22", time="10:00")
        b = self.store.add_task("L1", "call", "2026-12-21")
        c = self.store.add_task("L2", "email", "2026-12-21", time="08:00")
        d = self.store.add_task("L2", "call", "2026-12-19", outcome="answered")
        self.assertEqual([t["id"] for t in self.store.list_tasks(status="open")], [b["id"], c["id"], a["id"]])
        self.assertEqual(sorted(t["id"] for t in self.store.list_tasks(lead_id="L2")), sorted([d["id"], c["id"]]))
        self.assertEqual([t["id"] for t in self.store.list_tasks(status="open", due_to="2026-12-21")], [b["id"], c["id"]])
        self.assertEqual([t["id"] for t in self.store.list_tasks(status="done")], [d["id"]])
        self.assertEqual(self.store.list_tasks(status="done", done_since="2999-01-01T00:00:00+00:00"), [])
        self.assertEqual(len(self.store.list_tasks(status="done", done_since="2000-01-01T00:00:00+00:00")), 1)
        self.assertEqual(len(self.store.list_tasks(limit=2)), 2)
        self.assertEqual(len(self.store.list_tasks()), 4)

    def test_update_open_task_and_closed_task_raises(self):
        t = self.store.add_task("L1", "call", "2026-12-20")
        u = self.store.update_task(t["id"], due="2026-12-25", note="depois")
        self.assertEqual((u["due"], u["note"], u["type"]), ("2026-12-25", "depois", "call"))
        self.store.complete_task(t["id"], "answered")
        with self.assertRaises(TaskClosed):
            self.store.update_task(t["id"], due="2026-12-26")
        self.assertIsNone(self.store.update_task(9999, due="2026-12-26"))

    def test_complete_is_idempotent_and_keeps_first_outcome(self):
        t = self.store.add_task("L1", "call", "2026-12-20", note="antes")
        first = self.store.complete_task(t["id"], "answered", "falei")
        self.assertEqual((first["status"], first["outcome"], first["note"]), ("done", "answered", "falei"))
        time.sleep(0.01)
        again = self.store.complete_task(t["id"], "voicemail", "outra")
        self.assertEqual(again, first)
        other = self.store.add_task("L1", "call", "2026-12-20", note="mantida")
        self.assertEqual(self.store.complete_task(other["id"], "callback")["note"], "mantida")   # sem nota nova: fica a antiga

    def test_complete_unknown_id_returns_none(self):
        self.assertIsNone(self.store.complete_task(9999, "answered"))

    def test_delete_task(self):
        t = self.store.add_task("L1", "call", "2026-12-20")
        self.assertTrue(self.store.delete_task(t["id"]))
        self.assertFalse(self.store.delete_task(t["id"]))

    def test_delete_leads_removes_their_tasks(self):
        self.store.add_task("L1", "call", "2026-12-20")
        keep = self.store.add_task("L2", "call", "2026-12-20")
        self.store.delete_leads(["L1"])
        self.assertEqual([t["id"] for t in self.store.list_tasks()], [keep["id"]])

    def test_replace_leads_removes_orphan_tasks_but_keeps_others(self):
        self.store.add_task("L1", "call", "2026-12-20")
        keep = self.store.add_task("L2", "call", "2026-12-20")
        self.store.replace_leads([{"id": "L2", "name": "Falso 2"}])
        self.assertEqual([t["id"] for t in self.store.list_tasks()], [keep["id"]])

    def test_replace_tasks_keeps_original_ids_so_history_links_survive(self):
        rows = [{"id": 7, "leadId": "L1", "type": "call", "due": "2026-12-20", "status": "open"},
                {"id": 7, "leadId": "L2", "type": "call", "due": "2026-12-21", "status": "open"},
                {"id": "x", "leadId": "L2", "type": "email", "due": "2026-12-22", "status": "open"}]
        self.assertEqual(self.store.replace_tasks(rows), 3)
        got = self.store.list_tasks(status="all")
        ids = sorted(t["id"] for t in got)
        self.assertIn(7, ids)
        self.assertEqual(len(set(ids)), 3)                       # repetido ou invalido ganha id novo
        self.assertEqual(self.store.get_task(7)["leadId"], "L1")

    def test_replace_tasks_drops_unknown_lead_and_returns_count(self):
        self.store.add_task("L1", "call", "2026-12-20")
        rows = [{"leadId": "L1", "type": "email", "due": "2026-12-21", "status": "open", "outcome": "", "note": "x"},
                {"leadId": "L2", "type": "call", "due": "2026-12-19", "status": "done", "outcome": "answered",
                 "doneAt": "2026-12-19T10:00:00+00:00", "createdAt": "2026-12-18T10:00:00+00:00"},
                {"leadId": "SUMIU", "type": "call", "due": "2026-12-21"},
                {"leadId": "L1", "type": "call", "due": "2026-02-30"},
                {"leadId": "L1", "type": "fax", "due": "2026-12-21"}, "lixo"]
        self.assertEqual(self.store.replace_tasks(rows), 2)
        got = self.store.list_tasks()
        self.assertEqual(sorted((t["leadId"], t["type"], t["status"]) for t in got), [("L1", "email", "open"), ("L2", "call", "done")])
        done = [t for t in got if t["status"] == "done"][0]
        self.assertEqual((done["doneAt"], done["createdAt"]), ("2026-12-19T10:00:00+00:00", "2026-12-18T10:00:00+00:00"))

    def test_migration_v3_to_v4_keeps_leads_and_creates_table(self):
        con = sqlite3.connect(self.path)
        with con:
            con.execute("DROP TABLE tasks")
            con.execute("PRAGMA user_version = 3")
        con.close()
        store = Store(self.path)
        self.assertEqual(sorted(l["id"] for l in store.list_leads()), ["L1", "L2"])
        self.assertEqual(store.list_tasks(), [])
        store.add_task("L1", "call", "2026-12-20")
        con = sqlite3.connect(self.path)
        self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 4)
        con.close()

    def test_task_changes_do_not_bump_lead_rev(self):
        rev = self.store.rev()
        t = self.store.add_task("L1", "call", "2026-12-20")
        self.store.update_task(t["id"], note="x")
        self.store.complete_task(t["id"], "answered")
        self.store.delete_task(t["id"])
        self.assertEqual(self.store.rev(), rev)


if __name__ == "__main__":
    unittest.main()
