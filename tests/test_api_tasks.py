import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
from urllib.parse import quote

from leadpan.db import Store
from leadpan.server import make_server

PROFILES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "profiles")


class ApiTasksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        web = os.path.join(self.tmp.name, "web")
        prof = os.path.join(self.tmp.name, "profiles")
        os.makedirs(web)
        os.makedirs(prof)
        with open(os.path.join(web, "index.html"), "w", encoding="utf-8") as f:
            f.write("<h1>oi</h1>")
        shutil.copy(os.path.join(PROFILES, "funnel.json"), prof)
        self.store = Store(os.path.join(self.tmp.name, "d", "leadpan.db"))
        self.srv = make_server(self.store, web, port=0, profiles_dir=prof)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.srv.shutdown(), self.srv.server_close()))
        self.req("PUT", "/api/leads", [{"id": "L1", "name": "Falso 1", "status": "suspect"}, {"id": "L2", "name": "Falso 2", "status": "suspect"}])

    def req(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(c.close)
        h = {}
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        return r.status, json.loads(r.read() or b"null")

    def post(self, **kw):
        body = {"leadId": "L1", "type": "call", "due": "2026-12-20"}
        body.update(kw)
        return self.req("POST", "/api/tasks", body)

    def test_post_creates_open_task(self):
        s, b = self.post(note="oi", time="09:30")
        self.assertEqual(s, 201)
        self.assertEqual((b["leadId"], b["type"], b["due"], b["time"], b["note"], b["status"], b["outcome"]),
                         ("L1", "call", "2026-12-20", "09:30", "oi", "open", ""))
        self.assertEqual(self.req("GET", "/api/tasks")[1]["tasks"], [b])

    def test_post_for_missing_lead_is_400(self):
        s, b = self.post(leadId="SUMIU")
        self.assertEqual(s, 400)
        self.assertIn("lead inexistente", b["error"])

    def test_post_invalid_fields_are_400_with_field_name(self):
        for kw, field in [({"due": "2026-02-30"}, "due"), ({"time": "25:00"}, "time"), ({"type": "fax"}, "type"),
                          ({"note": "x" * 1001}, "note"), ({"leadId": ""}, "leadId")]:
            s, b = self.post(**kw)
            self.assertEqual(s, 400, kw)
            self.assertIn(field, b["error"])
        self.assertEqual(self.req("POST", "/api/tasks", [1])[0], 400)
        self.assertEqual(self.req("GET", "/api/tasks")[1]["tasks"], [])

    def test_post_with_outcome_creates_done_task(self):
        s, b = self.post(outcome="answered")
        self.assertEqual((s, b["status"], b["outcome"]), (201, "done", "answered"))
        self.assertTrue(b["doneAt"])

    def test_post_with_wrong_outcome_for_type_is_400(self):
        self.assertEqual(self.post(outcome="held")[0], 400)

    def test_get_filters_by_lead_status_due_to_done_since(self):
        a = self.post(due="2026-12-22")[1]
        b = self.post(due="2026-12-21", leadId="L2")[1]
        c = self.post(due="2026-12-19", outcome="answered")[1]
        ids = lambda q: [t["id"] for t in self.req("GET", "/api/tasks" + q)[1]["tasks"]]
        self.assertEqual(ids(""), [b["id"], a["id"]])                                   # padrao: abertas
        self.assertEqual(ids("?status=done"), [c["id"]])
        self.assertEqual(sorted(ids("?status=all")), sorted([a["id"], b["id"], c["id"]]))
        self.assertEqual(ids("?lead=L2"), [b["id"]])
        self.assertEqual(ids("?dueTo=2026-12-21"), [b["id"]])
        self.assertEqual(ids("?status=done&doneSince=" + quote("2000-01-01T00:00:00.000Z")), [c["id"]])
        self.assertEqual(ids("?status=done&doneSince=" + quote("2999-01-01T00:00:00+00:00")), [])
        self.assertEqual(len(ids("?status=all&limit=1")), 1)

    def test_get_bad_params_are_400(self):
        for q in ("?status=zzz", "?dueTo=2026-02-30", "?doneSince=lixo", "?limit=0", "?limit=100001", "?limit=abc", "?lead="):
            self.assertEqual(self.req("GET", "/api/tasks" + q)[0], 400, q)

    def test_get_accepts_limit_above_5000_for_full_backup(self):
        self.post()
        self.assertEqual(self.req("GET", "/api/tasks?status=all&limit=100000")[0], 200)

    def test_put_completes_and_second_completion_keeps_first_outcome(self):
        t = self.post()[1]
        s, done = self.req("PUT", f"/api/tasks/{t['id']}", {"outcome": "answered", "note": "falei"})
        self.assertEqual((s, done["status"], done["outcome"], done["note"]), (200, "done", "answered", "falei"))
        s, again = self.req("PUT", f"/api/tasks/{t['id']}", {"outcome": "voicemail", "note": "outra"})
        self.assertEqual((s, again), (200, done))

    def test_put_wrong_outcome_for_type_is_400(self):
        t = self.post()[1]
        self.assertEqual(self.req("PUT", f"/api/tasks/{t['id']}", {"outcome": "held"})[0], 400)
        self.assertEqual(self.req("GET", "/api/tasks")[1]["tasks"][0]["status"], "open")

    def test_put_edit_reschedules_open_task_and_closed_is_409(self):
        t = self.post()[1]
        s, b = self.req("PUT", f"/api/tasks/{t['id']}", {"due": "2026-12-30", "time": "10:00"})
        self.assertEqual((s, b["due"], b["time"]), (200, "2026-12-30", "10:00"))
        self.assertEqual(self.req("PUT", f"/api/tasks/{t['id']}", {"due": "2026-02-30"})[0], 400)
        self.assertEqual(self.req("PUT", f"/api/tasks/{t['id']}", {"status": "done"})[0], 400)
        self.req("PUT", f"/api/tasks/{t['id']}", {"outcome": "callback"})
        self.assertEqual(self.req("PUT", f"/api/tasks/{t['id']}", {"due": "2026-12-31"})[0], 409)

    def test_put_unknown_id_is_404(self):
        self.assertEqual(self.req("PUT", "/api/tasks/9999", {"outcome": "answered"})[0], 404)
        self.assertEqual(self.req("PUT", "/api/tasks/9999", {"due": "2026-12-31"})[0], 404)

    def test_delete_task_and_404(self):
        t = self.post()[1]
        self.assertEqual(self.req("DELETE", f"/api/tasks/{t['id']}"), (200, {"deleted": True}))
        self.assertEqual(self.req("DELETE", f"/api/tasks/{t['id']}")[0], 404)

    def test_delete_lead_removes_tasks_via_api(self):
        self.post()
        keep = self.post(leadId="L2")[1]
        self.assertEqual(self.req("DELETE", "/api/leads", {"ids": ["L1"]})[0], 200)
        self.assertEqual([t["id"] for t in self.req("GET", "/api/tasks?status=all")[1]["tasks"]], [keep["id"]])

    def test_put_replace_restores_list_and_drops_unknown_leads(self):
        self.post()
        rows = [{"leadId": "L2", "type": "email", "due": "2026-12-21", "status": "open"},
                {"leadId": "SUMIU", "type": "call", "due": "2026-12-21", "status": "open"}]
        self.assertEqual(self.req("PUT", "/api/tasks?replace=1", rows), (200, {"saved": 1}))
        got = self.req("GET", "/api/tasks?status=all")[1]["tasks"]
        self.assertEqual([(t["leadId"], t["type"]) for t in got], [("L2", "email")])
        self.assertEqual(self.req("PUT", "/api/tasks?replace=1", {"x": 1})[0], 400)
        self.assertEqual(self.req("PUT", "/api/tasks?replace=1", b"x" * (5 * 1024 * 1024 + 1))[0], 400)
        self.assertEqual(len(self.req("GET", "/api/tasks?status=all")[1]["tasks"]), 1)

    def test_export_includes_tasks(self):
        t = self.post()[1]
        s, b = self.req("GET", "/api/export.json")
        self.assertEqual(s, 200)
        self.assertEqual([x["id"] for x in b["tasks"]], [t["id"]])


    def test_put_daily_cap_validates_range(self):
        for ok in ("1", "20", "200", 5):
            self.assertEqual(self.req("PUT", "/api/settings", {"dailyTaskCap": ok})[0], 200, ok)
        for bad in ("0", "201", "-1", "abc", "2.5", "", None):
            s, b = self.req("PUT", "/api/settings", {"dailyTaskCap": bad})
            self.assertEqual(s, 400, bad)
            self.assertIn("dailyTaskCap", b["error"])
        self.assertEqual(self.store.get_setting("dailyTaskCap"), "5")


if __name__ == "__main__":
    unittest.main()
