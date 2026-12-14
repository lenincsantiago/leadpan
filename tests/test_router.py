import json
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


@unittest.skipUnless(shutil.which("node"), "node nao instalado")
class RouterTest(unittest.TestCase):
    def run_js(self, expr):
        code = f"const R=require({json.dumps(os.path.join(WEB, 'js', 'router.js'))});console.log(JSON.stringify({expr}))"
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_parse_route_known(self):
        for h, want in [("#/painel", "painel"), ("#/leads", "leads"), ("#/funil", "funil"), ("#/buscar", "buscar"), ("#/achados", "achados"), ("#/config", "config")]:
            with self.subTest(hash=h):
                self.assertEqual(self.run_js(f"R.parseRoute({json.dumps(h)})"), want)

    def test_parse_route_default(self):
        for h in ["", "#", "#/", "#/xyz", "#leads", "#/LEADS", "#/../etc"]:
            with self.subTest(hash=h):
                self.assertEqual(self.run_js(f"R.parseRoute({json.dumps(h)})"), "painel")
        self.assertEqual(self.run_js("R.parseRoute(undefined)"), "painel")
        self.assertEqual(self.run_js("R.parseRoute('#/leads/extra')"), "leads")

    def test_routes_list(self):
        self.assertEqual(self.run_js("R.ROUTES"), ["painel", "leads", "funil", "buscar", "achados", "config"])

    def test_shows_matches_space_separated_views(self):
        self.assertTrue(self.run_js("R.shows('leads funil','funil')"))
        self.assertTrue(self.run_js("R.shows('painel','painel')"))
        self.assertFalse(self.run_js("R.shows('leads funil','painel')"))
        self.assertFalse(self.run_js("R.shows('','painel')"))

    def test_should_focus_title_not_while_typing_in_search(self):
        self.assertFalse(self.run_js("R.shouldFocusTitle(true,'')"))
        self.assertFalse(self.run_js("R.shouldFocusTitle(false,'search')"))
        self.assertTrue(self.run_js("R.shouldFocusTitle(false,'')"))
        self.assertTrue(self.run_js("R.shouldFocusTitle(false,'newBtn')"))
        self.assertTrue(self.run_js("R.shouldFocusTitle(false,undefined)"))

    def test_is_route_hash(self):
        for h, want in [("#/leads", True), ("#/xyz", True), ("#main", False), ("", False), ("#", False), (None, False)]:
            with self.subTest(hash=h):
                self.assertEqual(self.run_js(f"R.isRouteHash({json.dumps(h)})"), want)


if __name__ == "__main__":
    unittest.main()
