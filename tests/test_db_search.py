import json
import os
import sqlite3
import tempfile
import unittest

from leadpan.db import Store

def f(i, **kw):
    d = {"place_id": f"PID-{i}", "cid": str(1000 + i), "name": f"Agência Falsa {i}", "phone": f"(00) 90000-{1000 + i}",
         "email": "", "website": "", "category": "Agência", "address": f"Rua {i}, {i} - Centro, Cidade Falsa - XX",
         "rating": 4.5, "reviews": 10 + i, "mapsUrl": f"https://www.google.com/maps?cid={1000 + i}", "lat": "", "lng": "", "socials": {}}
    d.update(kw)
    return d


class SearchDbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "leadpan.db")
        self.store = Store(self.path)
        self.sid = self.store.create_search("agências", "Cidade Falsa", {"depth": 5})

    def test_migrates_v1_db_keeping_leads(self):
        old = os.path.join(self.tmp.name, "v1.db")
        con = sqlite3.connect(old)
        con.execute("CREATE TABLE leads (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
        con.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT INTO meta VALUES ('rev', '7')")
        for i in range(3):
            con.execute("INSERT INTO leads VALUES (?, ?)", (str(i), json.dumps({"id": str(i), "name": f"Falso {i}"})))
        con.execute("PRAGMA user_version = 1")
        con.commit()
        con.close()
        s = Store(old)
        self.assertEqual(len(s.list_leads()), 3)
        self.assertEqual(s.rev(), 7)
        con = sqlite3.connect(old)
        self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 2)
        names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        con.close()
        self.assertTrue({"searches", "findings"} <= names)

    def test_add_findings_dedupes_against_findings_and_leads(self):
        self.store.upsert_leads([{"id": "L1", "name": "Empresa Antiga", "phone": "(00) 90000-1002", "mapsUrl": "", "placeId": ""}])
        self.assertEqual(self.store.add_findings(self.sid, [f(1), f(3)]), (2, 0))
        # f(2) tem o telefone de um lead existente; f(1) repete; descartado tambem conta
        ids = [x["id"] for x in self.store.list_findings(status="novo")["items"]]
        self.store.set_findings_status(ids[:1], "descartado")
        added, dup = self.store.add_findings(self.sid, [f(2), f(1), f(3), f(4)])
        self.assertEqual((added, dup), (1, 3))
        self.assertEqual(self.store.finding_counts(), {"novo": 2, "aprovado": 0, "descartado": 1})

    def test_add_findings_without_place_id_uses_phone_then_name_address(self):
        a = f(5, place_id="", cid="")
        b = f(6, place_id="", cid="", phone="", name="Sem Telefone", address="Rua Seis, 6")
        self.assertEqual(self.store.add_findings(self.sid, [a, b]), (2, 0))
        self.assertEqual(self.store.add_findings(self.sid, [dict(a), dict(b, name="SEM telefone")]), (0, 2))

    def test_approve_creates_lead_once_and_bumps_rev(self):
        self.store.add_findings(self.sid, [f(1), f(2)])
        ids = [x["id"] for x in self.store.list_findings(status="novo")["items"]]
        rev0 = self.store.rev()
        leads = self.store.approve_findings(ids[:1])
        self.assertEqual(len(leads), 1)
        self.assertGreater(self.store.rev(), rev0)
        self.assertEqual(self.store.approve_findings(ids[:1]), [])          # de novo: nada
        stored = self.store.list_leads()
        self.assertEqual(len(stored), 1)
        self.assertEqual((stored[0]["status"], stored[0]["placeId"]), ("Novo", leads[0]["placeId"]))
        self.assertEqual(stored[0]["history"][0]["text"], "Achado em busca: agências em Cidade Falsa")
        self.assertEqual(self.store.finding_counts()["aprovado"], 1)

    def test_discard_and_restore(self):
        self.store.add_findings(self.sid, [f(1), f(2)])
        ids = [x["id"] for x in self.store.list_findings()["items"]]
        self.assertEqual(self.store.set_findings_status(ids, "descartado"), 2)
        self.assertEqual(self.store.set_findings_status(ids[:1], "novo"), 1)
        self.assertEqual(self.store.finding_counts(), {"novo": 1, "aprovado": 0, "descartado": 1})
        self.store.approve_findings(ids[:1])
        self.assertEqual(self.store.set_findings_status(ids[:1], "descartado"), 0)   # aprovado nao muda
        with self.assertRaises(ValueError):
            self.store.set_findings_status(ids, "aprovado")

    def test_counts_and_pagination(self):
        self.store.add_findings(self.sid, [f(i) for i in range(120)])
        page = self.store.list_findings(status="novo", limit=50, offset=100)
        self.assertEqual((len(page["items"]), page["total"]), (20, 120))
        other = self.store.create_search("outra", "Outra", {})
        self.store.add_findings(other, [f(500)])
        self.assertEqual(self.store.list_findings(search_id=other)["total"], 1)
        self.assertEqual(self.store.finding_counts()["novo"], 121)
        item = page["items"][0]
        self.assertEqual(set(item), {"id", "searchId", "status", "data", "createdAt"})

    def test_interrupted_searches_marked_failed(self):
        s2 = self.store.create_search("x", "y", {})
        self.store.update_search(s2, state="searching")
        s3 = self.store.create_search("z", "w", {})
        self.store.update_search(s3, state="done")
        self.assertEqual(self.store.interrupted_searches_mark(), 2)        # a de setUp (queued) e s2
        self.assertEqual(self.store.get_search(s2)["state"], "failed")
        self.assertIn("interrompida", self.store.get_search(s2)["message"])
        self.assertEqual(self.store.get_search(s3)["state"], "done")

    def test_list_searches_newest_first_and_update_fields(self):
        s2 = self.store.create_search("segunda", "Cidade", {"limit": 20})
        self.store.update_search(s2, state="done", progress="pronto", found=9, added=7, message="ok", finished_at="2026-01-01T00:00:00Z")
        got = self.store.list_searches()
        self.assertEqual([x["text"] for x in got], ["segunda", "agências"])
        s = self.store.get_search(s2)
        self.assertEqual((s["state"], s["progress"], s["found"], s["added"], s["message"]), ("done", "pronto", 9, 7, "ok"))
        self.assertEqual(s["filters"], {"limit": 20})
        self.assertIsNone(self.store.get_search(9999))
        with self.assertRaises(ValueError):
            self.store.update_search(s2, text="nao pode")


    def test_add_findings_keeps_branches_with_same_phone_but_distinct_place_ids(self):
        a = f(1, phone="(00) 90000-0800")
        b = f(2, phone="(00) 90000-0800", address="Av. Outra, 2 - Centro, Cidade Falsa - XX")
        self.assertEqual(self.store.add_findings(self.sid, [a, b]), (2, 0))
        self.assertEqual(self.store.add_findings(self.sid, [dict(a), dict(b)]), (0, 2))


if __name__ == "__main__":
    unittest.main()
