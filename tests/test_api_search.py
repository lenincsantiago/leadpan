import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
from datetime import date, timedelta

from leadpan.__main__ import parse_args, prepare
from leadpan.db import Store
from leadpan.runner import Runner
from leadpan.server import make_server
from tests.fakekit import make_fake_kit

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "fake-kit-results.csv")
with open(FIX, encoding="utf-8") as _f:
    CSV = _f.read()
BODY = {"text": "agências de viagens", "city": "Cidade Falsa"}


class ApiSearchTest(unittest.TestCase):
    def start(self, kit=True, **kitkw):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = os.path.join(self.tmp.name, "data")
        self.store = Store(os.path.join(self.data, "leadpan.db"))
        self.kit = make_fake_kit(os.path.join(self.tmp.name, "kit"), csv_text=CSV, **kitkw) if kit else None
        self.runner = Runner(self.store, self.data, lambda: self.kit)
        web = os.path.join(self.tmp.name, "web")
        os.makedirs(web)
        prof = os.path.join(self.tmp.name, "profiles")
        os.makedirs(prof)
        shutil.copy(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "profiles", "funnel.json"), prof)
        self.srv = make_server(self.store, web, port=0, runner=self.runner, profiles_dir=prof)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.runner.join(10), self.srv.shutdown(), self.srv.server_close()))

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(c.close)
        h = dict(headers or {})
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        raw = r.read()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, (json.loads(raw) if raw else None)

    def run_search(self, body=BODY):
        s, _, b = self.req("POST", "/api/searches", body)
        self.assertEqual(s, 201, b)
        self.runner.join(10)
        return b["id"]

    def test_post_search_runs_and_findings_listed(self):
        self.start()
        sid = self.run_search()
        s, _, b = self.req("GET", f"/api/searches/{sid}")
        self.assertEqual((s, b["state"], b["found"], b["added"], b["text"], b["city"]), (200, "done", 6, 5, "agências de viagens", "Cidade Falsa"))
        s, _, b = self.req("GET", "/api/findings?status=novo")
        self.assertEqual((s, b["total"], len(b["items"]), b["counts"]["novo"]), (200, 5, 5, 5))
        self.assertEqual(set(b["items"][0]), {"id", "searchId", "status", "data", "createdAt"})
        s, _, lst = self.req("GET", "/api/searches")
        self.assertEqual([x["id"] for x in lst], [sid])

    def test_post_search_invalid_returns_400(self):
        self.start()
        for body in [{"text": "--proxy x", "city": "Cidade"}, {"text": "ok ok"}, {"text": "ok ok", "city": "Cidade", "depth": 99}, []]:
            with self.subTest(body=body):
                s, _, b = self.req("POST", "/api/searches", body)
                self.assertEqual(s, 400)
                self.assertIn("error", b)
        self.assertEqual(self.req("GET", "/api/searches")[2], [])

    def test_second_search_while_running_is_409(self):
        self.start(delay=3)
        s1, _, b1 = self.req("POST", "/api/searches", BODY)
        self.assertEqual(s1, 201)
        s2, _, b2 = self.req("POST", "/api/searches", BODY)
        self.assertEqual(s2, 409)
        self.assertIn("andamento", b2["error"])
        self.assertEqual(len(self.req("GET", "/api/searches")[2]), 1)       # a recusada nao cria linha
        self.req("POST", f"/api/searches/{b1['id']}/cancel")
        self.runner.join(10)

    def test_missing_kit_is_503(self):
        self.start(kit=False)
        s, _, b = self.req("POST", "/api/searches", BODY)
        self.assertEqual(s, 503)
        self.assertIn("kit", b["error"].lower())
        self.assertEqual(self.req("GET", "/api/searches")[2], [])

    def test_cancel_endpoint(self):
        self.start(delay=30)
        s, _, b = self.req("POST", "/api/searches", BODY)
        sid = b["id"]
        import time
        for _ in range(100):
            if self.req("GET", f"/api/searches/{sid}")[2]["state"] == "searching":
                break
            time.sleep(0.05)
        s, _, b = self.req("POST", f"/api/searches/{sid}/cancel")
        self.assertEqual((s, b), (200, {"cancelled": True}))
        self.runner.join(10)
        self.assertEqual(self.req("GET", f"/api/searches/{sid}")[2]["state"], "cancelled")
        self.assertEqual(self.req("POST", f"/api/searches/{sid}/cancel")[2], {"cancelled": False})
        self.assertEqual(self.req("POST", "/api/searches/9999/cancel")[0], 404)
        self.assertEqual(self.req("GET", "/api/searches/9999")[0], 404)

    def test_approve_creates_leads_and_changes_rev(self):
        self.start()
        self.run_search()
        ids = [x["id"] for x in self.req("GET", "/api/findings?status=novo")[2]["items"]][:2]
        rev0 = self.req("GET", "/api/leads")[1]["x-rev"]
        s, h, b = self.req("POST", "/api/findings/approve", {"ids": ids})
        self.assertEqual((s, b), (200, {"approved": 2}))
        self.assertNotEqual(h["x-rev"], rev0)
        _, _, leads = self.req("GET", "/api/leads")
        self.assertEqual((len(leads), leads[0]["status"], leads[0]["siteStatus"] in ("SEM_SITE", "TEM_SITE")), (2, "suspect", True))
        self.assertEqual(self.req("POST", "/api/findings/approve", {"ids": ids})[2], {"approved": 0})
        self.assertEqual(len(self.req("GET", "/api/leads")[2]), 2)
        counts = self.req("GET", "/api/findings?status=aprovado")[2]
        self.assertEqual((counts["total"], counts["counts"]["novo"], counts["counts"]["aprovado"]), (2, 3, 2))

    def test_approve_creates_first_task_from_funnel_entry_task(self):
        self.start()
        self.run_search()
        ids = [x["id"] for x in self.req("GET", "/api/findings?status=novo")[2]["items"]][:2]
        self.req("POST", "/api/findings/approve", {"ids": ids})
        leads = {l["id"]: l for l in self.req("GET", "/api/leads")[2]}
        tasks = self.req("GET", "/api/tasks")[2]["tasks"]
        self.assertEqual(len(tasks), 2)
        today = date.today().isoformat()
        for t in tasks:
            self.assertEqual((t["type"], t["due"], t["status"]), ("call", today, "open"))
            self.assertEqual((leads[t["leadId"]]["followUpDate"], leads[t["leadId"]]["nextAction"]), (today, "Ligar"))
        self.assertEqual(self.req("POST", "/api/findings/approve", {"ids": ids})[2], {"approved": 0})
        self.assertEqual(len(self.req("GET", "/api/tasks")[2]["tasks"]), 2)             # reaprovar nao duplica

    def test_approve_uses_active_funnel_entry_task(self):
        self.start()
        funnel = self.req("GET", "/api/funnel")[2]["funnel"]
        funnel["stages"][0]["entryTask"] = {"type": "email", "days": 2}
        self.assertEqual(self.req("PUT", "/api/funnel", funnel)[0], 200)
        self.run_search()
        ids = [x["id"] for x in self.req("GET", "/api/findings?status=novo")[2]["items"]][:1]
        self.req("POST", "/api/findings/approve", {"ids": ids})
        t = self.req("GET", "/api/tasks")[2]["tasks"][0]
        self.assertEqual((t["type"], t["due"]), ("email", (date.today() + timedelta(days=2)).isoformat()))
        self.assertEqual(self.req("GET", "/api/leads")[2][0]["nextAction"], "Enviar e-mail")

    def test_approve_reads_daily_cap_setting_and_falls_back_to_20_when_invalid(self):
        self.start()
        self.run_search()
        ids = [x["id"] for x in self.req("GET", "/api/findings?status=novo")[2]["items"]]
        for bad in ("abc", "0", "-3", "9999"):
            self.store.set_setting("dailyTaskCap", bad)
            self.assertEqual(self.srv.daily_cap(), 20, bad)
        self.store.set_setting("dailyTaskCap", "2")
        self.assertEqual(self.srv.daily_cap(), 2)
        self.store.set_setting("dailyTaskCap", "1")
        self.req("POST", "/api/findings/approve", {"ids": ids})
        dues = sorted({t["due"] for t in self.req("GET", "/api/tasks")[2]["tasks"]})
        self.assertEqual(len(dues), len(ids))                                          # cap 1: cada tarefa num dia

    def _seed_findings(self):
        self.start()
        self.run_search()
        items = self.req("GET", "/api/findings?status=novo")[2]["items"]
        ids = [x["id"] for x in items]
        self.req("POST", "/api/findings/approve", {"ids": ids[:1]})
        self.req("POST", "/api/findings/discard", {"ids": ids[1:2]})
        return ids

    def test_delete_findings_api_by_ids_and_by_status(self):
        ids = self._seed_findings()                          # ids[0] aprovado, ids[1] descartado, o resto novo
        s, _, b = self.req("DELETE", "/api/findings", {"ids": [ids[0], ids[2]]})
        self.assertEqual((s, b), (200, {"deleted": 1}))      # o novo (ids[2]) nao se apaga
        s, _, b = self.req("DELETE", "/api/findings", {"status": "descartado"})
        self.assertEqual((s, b), (200, {"deleted": 1}))
        counts = self.req("GET", "/api/findings?status=novo")[2]["counts"]
        self.assertEqual((counts["aprovado"], counts["descartado"]), (0, 0))
        self.assertGreaterEqual(counts["novo"], 1)

    def test_delete_search_api_ok_404_and_409_while_running(self):
        ids = self._seed_findings()
        sid = self.store.list_searches()[0]["id"]
        running = self.store.create_search("em andamento", "Cidade Falsa", {})          # nasce 'queued': conta como em andamento
        self.assertEqual(self.req("DELETE", f"/api/searches/{running}")[0], 409)
        self.assertEqual(self.req("DELETE", "/api/searches/987654")[0], 404)
        s, _, b = self.req("DELETE", f"/api/searches/{sid}")
        self.assertEqual((s, b), (200, {"deleted": True}))
        self.assertEqual(self.req("GET", f"/api/searches/{sid}")[0], 404)
        counts = self.req("GET", "/api/findings?status=aprovado")[2]["counts"]
        self.assertEqual((counts["aprovado"], counts["descartado"], counts["novo"]), (1, 0, 0))

    def test_reset_requires_confirm_true(self):
        self.start()
        self.store.upsert_leads([{"id": "L1", "name": "Falso 1", "status": "suspect"}])
        for body in ({}, {"confirm": "true"}, {"confirm": False}, {"confirm": 1}, [True]):
            self.assertEqual(self.req("POST", "/api/reset", body)[0], 400, body)
        self.assertEqual(len(self.store.list_leads()), 1)

    def test_reset_refused_while_search_running(self):
        self.start()
        self.store.create_search("em andamento", "Cidade Falsa", {})
        self.store.upsert_leads([{"id": "L1", "name": "Falso 1", "status": "suspect"}])
        self.assertEqual(self.req("POST", "/api/reset", {"confirm": True})[0], 409)
        self.assertEqual(len(self.store.list_leads()), 1)

    def test_reset_returns_backup_name_and_backup_opens(self):
        self._seed_findings()
        self.store.upsert_leads([{"id": "L1", "name": "Falso 1", "status": "suspect"}])
        self.store.set_setting("goal", "500")
        s, h, b = self.req("POST", "/api/reset", {"confirm": True})
        self.assertEqual(s, 200)
        self.assertRegex(b["backup"], r"^leadpan-\d{8}-\d{6}\.db$")
        self.assertEqual(b["rev"], self.store.rev())
        old = Store(os.path.join(self.data, "backups", b["backup"]))
        self.assertGreaterEqual(len(old.list_leads()), 1)
        self.assertEqual((self.store.list_leads(), self.store.list_searches()), ([], []))
        self.assertEqual(self.store.get_setting("goal"), "500")

    def test_delete_findings_api_bad_bodies_are_400(self):
        self.start()
        for body in ({"ids": []}, {"ids": list(range(501))}, {"ids": "x"}, [True], {}, {"status": "novo"}, {"status": "aprovado", "ids": [1]},
                     {"status": "aprovado", "search": "x"}, {"status": "aprovado", "search": True}):
            self.assertEqual(self.req("DELETE", "/api/findings", body)[0], 400, body)

    def test_delete_findings_unknown_ids_delete_zero(self):
        self.start()
        self.assertEqual(self.req("DELETE", "/api/findings", {"ids": [987654]})[0:3:2], (200, {"deleted": 0}))

    def test_approved_leads_are_excluded_from_next_search(self):
        self.start()
        self.run_search()
        ids = [x["id"] for x in self.req("GET", "/api/findings?status=novo")[2]["items"]]
        self.req("POST", "/api/findings/approve", {"ids": ids[:1]})
        self.req("POST", "/api/findings/discard", {"ids": ids[1:2]})
        sid = self.run_search()
        s = self.req("GET", f"/api/searches/{sid}")[2]
        self.assertEqual((s["found"], s["added"]), (6, 0))                   # tudo ja conhecido: nada volta

    def test_discard_and_restore_endpoints(self):
        self.start()
        self.run_search()
        ids = [x["id"] for x in self.req("GET", "/api/findings?status=novo")[2]["items"]][:3]
        self.assertEqual(self.req("POST", "/api/findings/discard", {"ids": ids})[2], {"changed": 3})
        self.assertEqual(self.req("GET", "/api/findings?status=descartado")[2]["total"], 3)
        self.assertEqual(self.req("POST", "/api/findings/restore", {"ids": ids[:1]})[2], {"changed": 1})
        self.assertEqual(self.req("GET", "/api/findings")[2]["counts"], {"novo": 3, "aprovado": 0, "descartado": 2})

    def test_ids_must_be_integer_list(self):
        self.start()
        for body in [{"ids": ["a"]}, {"ids": []}, {"ids": list(range(501))}, {"ids": [True]}, {"ids": "1"}, {}, [1]]:
            with self.subTest(body=body if len(str(body)) < 40 else "grande"):
                for route in ("approve", "discard", "restore"):
                    self.assertEqual(self.req("POST", f"/api/findings/{route}", body)[0], 400)

    def test_findings_query_params_validated_and_paged(self):
        self.start()
        self.run_search()
        self.assertEqual(self.req("GET", "/api/findings?limit=abc")[0], 400)
        self.assertEqual(self.req("GET", "/api/findings?status=xyz")[0], 400)
        _, _, b = self.req("GET", "/api/findings?limit=2&offset=4")
        self.assertEqual((b["total"], len(b["items"])), (5, 1))

    def test_new_routes_block_foreign_host_and_origin(self):
        self.start()
        for path in ("/api/searches", "/api/findings", "/api/kit"):
            self.assertEqual(self.req("GET", path, headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/searches", BODY, headers={"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/findings/approve", {"ids": [1]}, headers={"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.req("GET", "/api/searches")[2], [])

    def test_api_kit_reports_found_and_not_found(self):
        self.start()
        s, _, b = self.req("GET", "/api/kit")
        self.assertEqual((s, b["found"], b["path"], b["engineRunning"]), (200, True, self.kit, False))
        with open(os.path.join(self.kit, "engine_state"), "w") as f:
            f.write("on")
        self.assertTrue(self.req("GET", "/api/kit")[2]["engineRunning"])
        self.start(kit=False)
        b = self.req("GET", "/api/kit")[2]
        self.assertEqual((b["found"], b["path"], b["engineRunning"]), (False, None, False))

    def test_prepare_marks_interrupted_searches(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "leadpan.db"))
            sid = store.create_search("x y", "z w", {})
            store.update_search(sid, state="searching")
            srv = prepare(parse_args(["--port", "0", "--no-browser", "--data-dir", tmp]))
            srv.server_close()
            self.assertEqual(Store(os.path.join(tmp, "leadpan.db")).get_search(sid)["state"], "failed")


    def test_huge_ids_do_not_crash_the_connection(self):
        self.start()
        big = 10 ** 30
        self.assertEqual(self.req("GET", f"/api/searches/{big}")[0], 404)
        self.assertEqual(self.req("POST", f"/api/searches/{big}/cancel")[0], 404)
        for route in ("approve", "discard", "restore"):
            self.assertEqual(self.req("POST", f"/api/findings/{route}", {"ids": [big]})[0], 400)
        self.assertEqual(self.req("GET", f"/api/findings?search={big}")[0], 400)
        self.assertEqual(self.req("GET", "/api/searches")[0], 200)              # o servidor segue vivo


if __name__ == "__main__":
    unittest.main()
