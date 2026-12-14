import json
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


@unittest.skipUnless(shutil.which("node"), "node nao instalado")
class TabsTest(unittest.TestCase):
    def js(self, expr):
        code = f"const T=require({json.dumps(os.path.join(WEB, 'js', 'tabs.js'))});console.log(JSON.stringify({expr}))"
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_tab_for_each_quick_filter(self):
        cases = [
            ({"follow": "", "site": "", "temp": ""}, "todos"),
            ({"follow": "overdue", "site": "", "temp": ""}, "retornos"),
            ({"follow": "", "site": "SEM_SITE", "temp": ""}, "semsite"),
            ({"follow": "", "site": "", "temp": "QUENTE"}, "quentes"),
        ]
        for f, want in cases:
            with self.subTest(f=f):
                self.assertEqual(self.js(f"T.tabFor({json.dumps(f)})"), want)

    def test_tab_for_combinations_and_unknown_are_none(self):
        for f in [
            {"follow": "overdue", "site": "SEM_SITE", "temp": ""},
            {"follow": "", "site": "SEM_SITE", "temp": "QUENTE"},
            {"follow": "scheduled", "site": "", "temp": ""},
            {"follow": "", "site": "TEM_SITE", "temp": ""},
            {"follow": "", "site": "", "temp": "MORNO"},
        ]:
            with self.subTest(f=f):
                self.assertIsNone(self.js(f"T.tabFor({json.dumps(f)})"))

    def test_tab_for_tolerates_missing_fields(self):
        self.assertEqual(self.js("T.tabFor({})"), "todos")
        self.assertEqual(self.js("T.tabFor(undefined)"), "todos")

    def test_filters_for_each_tab(self):
        self.assertEqual(self.js("T.filtersFor('retornos')"), {"follow": "overdue", "site": "", "temp": ""})
        self.assertEqual(self.js("T.filtersFor('quentes')"), {"follow": "", "site": "", "temp": "QUENTE"})
        self.assertEqual(self.js("T.filtersFor('todos')"), {"follow": "", "site": "", "temp": ""})
        self.assertEqual(self.js("T.filtersFor('inexistente')"), {"follow": "", "site": "", "temp": ""})

    def test_filters_and_tab_are_inverse(self):
        for name in ["todos", "retornos", "semsite", "quentes"]:
            with self.subTest(tab=name):
                self.assertEqual(self.js(f"T.tabFor(T.filtersFor('{name}'))"), name)


if __name__ == "__main__":
    unittest.main()
