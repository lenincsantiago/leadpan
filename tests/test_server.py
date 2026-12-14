import http.client
import json
import os
import tempfile
import threading
import unittest

from leadpan.db import Store
from leadpan.server import make_server

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.web = os.path.join(self.tmp.name, "web")
        os.makedirs(self.web)
        with open(os.path.join(self.web, "index.html"), "w", encoding="utf-8") as f:
            f.write("<h1>oi</h1>")
        self.store = Store(os.path.join(self.tmp.name, "d", "leadpan.db"))
        self.srv = make_server(self.store, self.web, port=0)
        self.port = self.srv.server_address[1]
        t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        t.start()
        self.addCleanup(lambda: (self.srv.shutdown(), self.srv.server_close()))

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(c.close)
        h = dict(headers or {})
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        return r.status, r.getheaders(), r.read()

    def fixture(self, name):
        with open(os.path.join(FIX, name), "rb") as f:
            return f.read()

    def test_put_then_get_leads(self):
        s, _, b = self.req("PUT", "/api/leads", [{"id": "1", "name": "A"}, {"id": "2", "name": "B"}])
        self.assertEqual((s, json.loads(b)), (200, {"saved": 2}))
        s, _, b = self.req("GET", "/api/leads")
        self.assertEqual([l["name"] for l in json.loads(b)], ["A", "B"])

    def test_delete_leads(self):
        self.req("PUT", "/api/leads", [{"id": "1"}, {"id": "2"}])
        s, _, b = self.req("DELETE", "/api/leads", {"ids": ["1"]})
        self.assertEqual((s, json.loads(b)), (200, {"deleted": 1}))
        self.assertEqual([l["id"] for l in json.loads(self.req("GET", "/api/leads")[2])], ["2"])

    def test_import_json_and_csv_then_list(self):
        s, _, b = self.req("POST", "/api/import", self.fixture("fake-backup.json"))
        self.assertEqual((s, json.loads(b)), (200, {"imported": 5}))
        s, _, b = self.req("POST", "/api/import", self.fixture("fake-backup.csv"))
        self.assertEqual((s, json.loads(b)), (200, {"imported": 5}))
        self.assertEqual(len(json.loads(self.req("GET", "/api/leads")[2])), 5)

    def test_import_garbage_returns_400(self):
        s, _, b = self.req("POST", "/api/import", b"lixo qualquer")
        self.assertEqual(s, 400)
        self.assertIn("error", json.loads(b))

    def test_export_has_all_leads_and_attachment_header(self):
        self.req("POST", "/api/import", self.fixture("fake-backup.json"))
        s, h, b = self.req("GET", "/api/export.json")
        hd = {k.lower(): v for k, v in h}
        self.assertEqual(s, 200)
        self.assertIn("attachment", hd["content-disposition"])
        data = json.loads(b)
        self.assertEqual((data["app"], data["version"], len(data["leads"])), ("Leadpan", 1, 5))

    def test_settings_roundtrip(self):
        self.assertEqual(json.loads(self.req("GET", "/api/settings")[2]), {})
        self.req("PUT", "/api/settings", {"lang": "en-US", "goal": "5000"})
        self.assertEqual(json.loads(self.req("GET", "/api/settings")[2]), {"lang": "en-US", "goal": "5000"})

    def test_serves_index_and_blocks_path_traversal(self):
        s, h, b = self.req("GET", "/")
        self.assertEqual((s, b), (200, b"<h1>oi</h1>"))
        self.assertIn("text/html", dict((k.lower(), v) for k, v in h)["content-type"])
        for p in ["/../leadpan/db.py", "/%2e%2e/leadpan/db.py", "/nao-existe.js"]:
            with self.subTest(p=p):
                self.assertEqual(self.req("GET", p)[0], 404)

    def test_foreign_host_header_is_403(self):
        self.assertEqual(self.req("GET", "/api/leads", headers={"Host": "evil.example"})[0], 403)

    def test_foreign_origin_on_write_is_403(self):
        s, _, _ = self.req("PUT", "/api/leads", [{"id": "1"}], headers={"Origin": "https://evil.example"})
        self.assertEqual(s, 403)
        self.assertEqual(json.loads(self.req("GET", "/api/leads")[2]), [])
        ok = self.req("PUT", "/api/leads", [{"id": "1"}], headers={"Origin": f"http://127.0.0.1:{self.port}"})
        self.assertEqual(ok[0], 200)

    def test_body_over_30mb_is_413(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(c.close)
        c.putrequest("POST", "/api/import")
        c.putheader("Content-Length", str(31 * 1024 * 1024))
        c.endheaders()
        self.assertEqual(c.getresponse().status, 413)

    def test_replace_with_rev_and_conflict(self):
        self.req("PUT", "/api/leads", [{"id": "1"}, {"id": "2"}])
        _, h, _ = self.req("GET", "/api/leads")
        rev = {k.lower(): v for k, v in h}["x-rev"]
        s, h2, b = self.req("PUT", "/api/leads?replace=1", [{"id": "2", "name": "novo"}], headers={"X-Rev": rev})
        self.assertEqual((s, json.loads(b)), (200, {"saved": 1}))
        new_rev = {k.lower(): v for k, v in h2}["x-rev"]
        self.assertNotEqual(rev, new_rev)
        self.assertEqual([l["id"] for l in json.loads(self.req("GET", "/api/leads")[2])], ["2"])
        s, _, b = self.req("PUT", "/api/leads?replace=1", [{"id": "7"}], headers={"X-Rev": rev})
        self.assertEqual(s, 409)
        self.assertEqual([l["id"] for l in json.loads(self.req("GET", "/api/leads")[2])], ["2"])
        s, _, b = self.req("PUT", "/api/leads?replace=1", [], headers={"X-Rev": new_rev})
        self.assertEqual((s, json.loads(b)), (200, {"saved": 0}))
        self.assertEqual(json.loads(self.req("GET", "/api/leads")[2]), [])

    def test_security_headers_block_framing(self):
        for path in ["/", "/api/leads"]:
            with self.subTest(path=path):
                _, h, _ = self.req("GET", path)
                hd = {k.lower(): v for k, v in h}
                self.assertEqual(hd["x-frame-options"], "DENY")
                self.assertIn("frame-ancestors 'none'", hd["content-security-policy"])
                self.assertEqual(hd["x-content-type-options"], "nosniff")

    def test_malformed_requests_do_not_crash(self):
        self.assertEqual(self.req("GET", "/%00")[0], 404)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(c.close)
        c.putrequest("PUT", "/api/leads")
        c.putheader("Content-Length", "abc")
        c.endheaders()
        self.assertEqual(c.getresponse().status, 400)

    def test_api_info_reports_paths_and_counts(self):
        self.store.upsert_leads([{"id": "1"}, {"id": "2"}])
        bdir = os.path.join(os.path.dirname(self.store.path), "backups")
        self.store.backup(bdir, stamp="20260101-000000")
        newest = self.store.backup(bdir, stamp="20260102-000000")
        s, _, b = self.req("GET", "/api/info")
        info = json.loads(b)
        self.assertEqual(s, 200)
        self.assertEqual(info["leads"], 2)
        self.assertEqual(info["lastBackup"], os.path.basename(newest))
        self.assertTrue(os.path.isabs(info["dbPath"]) and info["dbPath"].endswith("leadpan.db"))
        self.assertEqual(info["dataDir"], os.path.dirname(info["dbPath"]))
        self.assertEqual(info["backupsDir"], bdir)

    def test_api_info_without_backups(self):
        s, _, b = self.req("GET", "/api/info")
        info = json.loads(b)
        self.assertEqual((s, info["lastBackup"], info["leads"]), (200, None, 0))

    def test_api_info_blocks_foreign_host(self):
        self.assertEqual(self.req("GET", "/api/info", headers={"Host": "evil.example"})[0], 403)


if __name__ == "__main__":
    unittest.main()
