import json
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


@unittest.skipUnless(shutil.which("node"), "node nao instalado")
class SearchJsTest(unittest.TestCase):
    def js(self, expr):
        code = f"const S=require({json.dumps(os.path.join(WEB, 'js', 'search.js'))});console.log(JSON.stringify({expr}))"
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_build_search_body_trims_and_converts(self):
        f = {"text": "  agências   de viagens ", "city": " Cidade Falsa ", "onlyNoWebsite": True, "hasPhone": True,
             "minRating": "4,5", "minReviews": " 20 ", "limit": "50", "lang": "pt"}
        self.assertEqual(self.js(f"S.buildSearchBody({json.dumps(f)})"),
                         {"text": "agências de viagens", "city": "Cidade Falsa", "onlyNoWebsite": True, "hasPhone": True,
                          "minRating": 4.5, "minReviews": 20, "limit": 50, "lang": "pt", "country": "br"})

    def test_build_search_body_omits_empty_filters(self):
        f = {"text": "pizzaria", "city": "Cidade", "onlyNoWebsite": False, "hasPhone": False, "minRating": "", "minReviews": "", "limit": "", "lang": "en"}
        self.assertEqual(self.js(f"S.buildSearchBody({json.dumps(f)})"), {"text": "pizzaria", "city": "Cidade", "lang": "en", "country": "us"})

    def test_build_search_body_ignores_garbage_numbers(self):
        f = {"text": "x y", "city": "z w", "minRating": "abc", "minReviews": "-3", "limit": "1e9", "lang": "pt"}
        body = self.js(f"S.buildSearchBody({json.dumps(f)})")
        for k in ("minRating", "minReviews", "limit"):
            self.assertNotIn(k, body)

    def test_state_info_known_states(self):
        cases = {"queued": (True, "neutral"), "engine": (True, "neutral"), "searching": (True, "neutral"),
                 "done": (False, "good"), "partial": (False, "warn"), "failed": (False, "bad"), "cancelled": (False, "neutral")}
        for state, (running, tone) in cases.items():
            with self.subTest(state=state):
                self.assertEqual(self.js(f"S.stateInfo({json.dumps(state)})"), {"state": state, "running": running, "tone": tone})

    def test_state_info_unknown_state(self):
        self.assertEqual(self.js("S.stateInfo('xyz')"), {"state": "xyz", "running": False, "tone": "neutral"})
        self.assertEqual(self.js("S.stateInfo(undefined)"), {"state": "", "running": False, "tone": "neutral"})


    def test_safe_url_only_http_and_https(self):
        for u, want in [("https://www.google.com/maps?cid=1", "https://www.google.com/maps?cid=1"), ("HTTP://exemplo.invalid/a", "HTTP://exemplo.invalid/a"),
                        ("javascript:alert(1)", ""), ("data:text/html,<b>x</b>", ""), ("//evil.example", ""), ("ftp://x.invalid", ""),
                        ("https://a b.invalid", ""), ("https://x.invalid/\u0001", ""), ("", ""), (None, ""), ("  https://ok.invalid  ", "https://ok.invalid")]:
            with self.subTest(url=u):
                self.assertEqual(self.js(f"S.safeUrl({json.dumps(u)})"), want)
        self.assertEqual(self.js("S.safeUrl('https://x.invalid/' + 'a'.repeat(3000))"), "")

    def test_findings_query_reads_search_from_hash(self):
        self.assertEqual(self.js("S.findingsQuery('#/achados?search=3')"), {"search": 3})
        self.assertEqual(self.js("S.findingsQuery('#/achados')"), {"search": None})
        for h in ["#/achados?search=abc", "#/achados?search=-1", "#/achados?search=", "#/achados?outro=1", ""]:
            with self.subTest(hash=h):
                self.assertEqual(self.js(f"S.findingsQuery({json.dumps(h)})"), {"search": None})


if __name__ == "__main__":
    unittest.main()
