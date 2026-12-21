import copy
import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest

from leadpan.db import Store
from leadpan.server import make_server

PROFILES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "profiles")


class ApiFunnelTest(unittest.TestCase):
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
        with open(os.path.join(prof, "funnel.json"), encoding="utf-8") as f:
            self.default = json.load(f)
        self.store = Store(os.path.join(self.tmp.name, "d", "leadpan.db"))
        self.srv = make_server(self.store, web, port=0, profiles_dir=prof)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.srv.shutdown(), self.srv.server_close()))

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

    def without(self, key):
        f = copy.deepcopy(self.default)
        f["stages"] = [s for s in f["stages"] if s["key"] != key]
        return f

    def test_get_includes_default_copy(self):
        s, b = self.req("GET", "/api/funnel")
        self.assertEqual(s, 200)
        self.assertEqual(b["default"], self.default)

    def test_get_returns_default_before_first_save(self):
        s, b = self.req("GET", "/api/funnel")
        self.assertEqual((b["funnel"], b["isDefault"]), (self.default, True))

    def test_put_then_get_returns_saved_and_not_default(self):
        f = copy.deepcopy(self.default)
        f["stages"][0]["name"]["pt-BR"] = "Lista fria"
        s, b = self.req("PUT", "/api/funnel", f)
        self.assertEqual((s, b["isDefault"], b["funnel"]["stages"][0]["name"]["pt-BR"]), (200, False, "Lista fria"))
        s, b = self.req("GET", "/api/funnel")
        self.assertEqual((b["isDefault"], b["funnel"]["stages"][0]["name"]["pt-BR"]), (False, "Lista fria"))
        self.assertEqual(b["default"], self.default)

    def test_put_invalid_returns_400_with_field(self):
        f = copy.deepcopy(self.default)
        f["stages"][1]["key"] = "suspect"
        s, b = self.req("PUT", "/api/funnel", f)
        self.assertEqual(s, 400)
        self.assertIn("stages[1].key", b["error"])
        self.assertEqual(self.req("GET", "/api/funnel")[1]["isDefault"], True)

    def test_put_not_json_and_too_big_return_400(self):
        self.assertEqual(self.req("PUT", "/api/funnel", b"nao e json")[0], 400)
        self.assertEqual(self.req("PUT", "/api/funnel", b"x" * (100 * 1024 + 1))[0], 400)

    def test_put_refuses_when_removed_stage_has_leads(self):
        self.req("PUT", "/api/leads", [{"id": "1", "name": "Falso", "status": "negotiation"}])
        s, b = self.req("PUT", "/api/funnel", self.without("negotiation"))
        self.assertEqual(s, 409)
        self.assertIn("etapa em uso: 1 lead(s)", b["error"])
        self.assertEqual(self.req("GET", "/api/funnel")[1]["isDefault"], True)

    def test_put_allows_removing_stage_without_leads(self):
        self.req("PUT", "/api/leads", [{"id": "1", "name": "Falso", "status": "suspect"}])
        s, b = self.req("PUT", "/api/funnel", self.without("negotiation"))
        self.assertEqual(s, 200)
        self.assertNotIn("negotiation", [x["key"] for x in b["funnel"]["stages"]])

    def test_put_with_moves_moves_leads_atomically_and_bumps_rev(self):
        self.req("PUT", "/api/leads", [{"id": "1", "name": "Falso", "status": "negotiation"}, {"id": "2", "name": "Outro", "status": "suspect"}])
        rev = self.store.rev()
        s, b = self.req("PUT", "/api/funnel", {"funnel": self.without("negotiation"), "moves": {"negotiation": "scheduling"}})
        self.assertEqual(s, 200)
        self.assertNotIn("negotiation", [x["key"] for x in b["funnel"]["stages"]])
        self.assertEqual({l["id"]: l["status"] for l in self.store.list_leads()}, {"1": "scheduling", "2": "suspect"})
        self.assertGreater(self.store.rev(), rev)

    def test_put_invalid_funnel_with_moves_moves_nothing(self):
        self.req("PUT", "/api/leads", [{"id": "1", "name": "Falso", "status": "negotiation"}])
        f = self.without("negotiation")
        f["stages"][0]["name"]["pt-BR"] = "  "
        rev = self.store.rev()
        s, b = self.req("PUT", "/api/funnel", {"funnel": f, "moves": {"negotiation": "scheduling"}})
        self.assertEqual(s, 400)
        self.assertEqual(self.store.list_leads()[0]["status"], "negotiation")
        self.assertEqual(self.store.rev(), rev)
        self.assertEqual(self.req("GET", "/api/funnel")[1]["isDefault"], True)

    def test_put_with_moves_missing_or_bad_destination_returns_409_and_moves_nothing(self):
        self.req("PUT", "/api/leads", [{"id": "1", "name": "Falso", "status": "negotiation"}])
        for moves in ({}, {"negotiation": "nao_existe"}, {"negotiation": "negotiation"}):
            s, b = self.req("PUT", "/api/funnel", {"funnel": self.without("negotiation"), "moves": moves})
            self.assertEqual(s, 409, moves)
            self.assertEqual(self.store.list_leads()[0]["status"], "negotiation")
        self.assertEqual(self.req("GET", "/api/funnel")[1]["isDefault"], True)

    def test_moves_must_be_an_object_of_texts(self):
        for moves in ([], "x", 5, {"negotiation": 5}):
            self.assertEqual(self.req("PUT", "/api/funnel", {"funnel": self.default, "moves": moves})[0], 400)

    def test_saving_the_funnel_bumps_rev_so_other_tabs_reload(self):
        rev = self.store.rev()
        self.assertEqual(self.req("PUT", "/api/funnel", self.default)[0], 200)
        self.assertGreater(self.store.rev(), rev)

    def test_unknown_status_leads_do_not_block_saving(self):
        self.req("PUT", "/api/leads", [{"id": "1", "name": "Falso", "status": "Etapa X"}])
        self.assertEqual(self.req("PUT", "/api/funnel", self.without("negotiation"))[0], 200)

    def test_settings_hide_and_refuse_funnel_key(self):
        self.req("PUT", "/api/funnel", self.default)
        self.assertNotIn("funnel", self.req("GET", "/api/settings")[1])
        s, b = self.req("PUT", "/api/settings", {"funnel": "x"})
        self.assertEqual(s, 400)
        self.assertIn("/api/funnel", b["error"])

    def test_approve_uses_first_stage_of_active_funnel(self):
        f = copy.deepcopy(self.default)
        f["stages"][0], f["stages"][1] = f["stages"][1], f["stages"][0]     # "prospecting" passa a ser a primeira
        self.assertEqual(self.req("PUT", "/api/funnel", f)[0], 200)
        sid = self.store.create_search("agências", "Cidade Falsa", {})
        self.store.add_findings(sid, [{"name": "Falso", "place_id": "P1", "cid": "1", "phone": "", "website": "", "address": "", "category": "", "rating": "", "reviews": "", "email": "", "mapsUrl": ""}])
        ids = [x["id"] for x in self.store.list_findings(status="novo")["items"]]
        self.assertEqual(self.req("POST", "/api/findings/approve", {"ids": ids})[1], {"approved": 1})
        self.assertEqual(self.store.list_leads()[0]["status"], "prospecting")


if __name__ == "__main__":
    unittest.main()
