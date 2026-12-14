import http.client
import json
import os
import tempfile
import threading
import unittest

from leadpan.db import Store
from leadpan.server import make_server
from tests.test_profiles import CAT, good


class ApiProfileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        web = os.path.join(self.tmp.name, "web")
        prof = os.path.join(self.tmp.name, "profiles")
        os.makedirs(web)
        os.makedirs(prof)
        with open(os.path.join(web, "index.html"), "w", encoding="utf-8") as f:
            f.write("<h1>oi</h1>")
        with open(os.path.join(prof, "falso.json"), "w", encoding="utf-8") as f:
            json.dump(good("falso"), f)
        with open(os.path.join(prof, "client-types.json"), "w", encoding="utf-8") as f:
            json.dump(CAT, f)
        self.store = Store(os.path.join(self.tmp.name, "d", "leadpan.db"))
        self.srv = make_server(self.store, web, port=0, profiles_dir=prof)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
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
        return r.status, json.loads(r.read() or b"null")

    def test_profiles_lists_presets_and_catalog(self):
        s, b = self.req("GET", "/api/profiles")
        self.assertEqual(s, 200)
        self.assertEqual([p["id"] for p in b["presets"]], ["falso"])
        self.assertEqual([t["id"] for t in b["catalog"]], ["t1", "t2"])

    def test_profile_is_null_before_first_save(self):
        self.assertEqual(self.req("GET", "/api/profile"), (200, {"profile": None}))

    def test_put_profile_then_get(self):
        p = good("meu")
        p["me"] = "Pessoa Falsa"
        s, b = self.req("PUT", "/api/profile", p)
        self.assertEqual(s, 200)
        self.assertEqual(b["profile"]["me"], "Pessoa Falsa")
        s, b = self.req("GET", "/api/profile")
        self.assertEqual(b["profile"]["id"], "meu")

    def test_put_invalid_profile_is_400_with_field_and_keeps_active(self):
        self.req("PUT", "/api/profile", good("bom"))
        bad = good("ruim")
        bad["messages"]["first"]["pt-BR"][0]["text"] = "Oi {hack}"
        s, b = self.req("PUT", "/api/profile", bad)
        self.assertEqual(s, 400)
        self.assertIn("messages.first.pt-BR[0].text", b["error"])
        self.assertEqual(self.req("GET", "/api/profile")[1]["profile"]["id"], "bom")

    def test_put_non_object_is_400(self):
        self.assertEqual(self.req("PUT", "/api/profile", [1, 2])[0], 400)
        self.assertEqual(self.req("PUT", "/api/profile", b"null", {"Content-Type": "application/json"})[0], 400)

    def test_put_profile_too_big_is_400(self):
        big = good("grande")
        big["description"]["pt-BR"] = "x" * 120
        raw = json.dumps(big).encode() + b" " * (100 * 1024)
        self.assertEqual(self.req("PUT", "/api/profile", raw, {"Content-Type": "application/json"})[0], 400)

    def test_settings_put_rejects_profile_key(self):
        s, b = self.req("PUT", "/api/settings", {"profile": "{}", "x": "1"})
        self.assertEqual(s, 400)
        self.assertNotIn("x", self.req("GET", "/api/settings")[1])
        self.assertEqual(self.req("GET", "/api/profile")[1], {"profile": None})

    def test_settings_get_hides_profile(self):
        self.req("PUT", "/api/profile", good("bom"))
        self.req("PUT", "/api/settings", {"lang": "pt-BR"})
        s, b = self.req("GET", "/api/settings")
        self.assertEqual(b, {"lang": "pt-BR"})

    def test_profile_routes_keep_host_and_origin_guards(self):
        self.assertEqual(self.req("GET", "/api/profile", headers={"Host": "evil.test"})[0], 403)
        self.assertEqual(self.req("GET", "/api/profiles", headers={"Host": "evil.test"})[0], 403)
        s, _ = self.req("PUT", "/api/profile", good("bom"), {"Origin": "http://evil.test"})
        self.assertEqual(s, 403)
        self.assertEqual(self.req("GET", "/api/profile")[1], {"profile": None})

    def test_corrupt_stored_profile_reads_as_null(self):
        self.store.set_setting("profile", "{nao e json")
        self.assertEqual(self.req("GET", "/api/profile"), (200, {"profile": None}))


if __name__ == "__main__":
    unittest.main()
