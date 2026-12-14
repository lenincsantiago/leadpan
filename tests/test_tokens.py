import glob
import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

TOKENS = [
    "--ground", "--surface", "--raised", "--active", "--border", "--rule", "--control", "--text", "--muted",
    "--accent", "--gold", "--chart-1", "--chart-2", "--chart-3", "--positive", "--negative", "--warning",
    "--radius-card", "--radius-control", "--radius-sheet", "--sheet-inset", "--row-height", "--sidebar-width",
    "--gap", "--pad", "--control-height", "--fs-title", "--fs-section", "--fs-kpi", "--fs-body", "--fs-small",
    "--ease-out", "--ease-in", "--dur-fast", "--dur", "--dur-slow",
]


def read(*parts):
    with open(os.path.join(WEB, *parts), encoding="utf-8") as f:
        return f.read()


class TokensTest(unittest.TestCase):
    def test_required_tokens_exist(self):
        css = read("css", "tokens.css")
        for name in TOKENS:
            with self.subTest(token=name):
                self.assertRegex(css, re.escape(name) + r"\s*:")

    def test_font_files_referenced_exist(self):
        css = read("css", "tokens.css") + read("css", "base.css")
        urls = re.findall(r"url\(\s*['\"]?([^'\")]+\.woff2)", css)
        self.assertGreaterEqual(len(urls), 4)
        for u in urls:
            with self.subTest(url=u):
                self.assertTrue(os.path.isfile(os.path.normpath(os.path.join(WEB, "css", u))), u)

    def test_no_gradients_or_shadows_in_css(self):
        for path in glob.glob(os.path.join(WEB, "css", "*.css")):
            for n, line in enumerate(open(path, encoding="utf-8"), 1):
                if "/* floating */" in line:
                    continue
                with self.subTest(file=os.path.basename(path), line=n):
                    self.assertNotRegex(line, r"gradient\(|box-shadow\s*:")

    def test_csp_allows_fonts(self):
        self.assertIn("font-src 'self'", read("index.html"))


if __name__ == "__main__":
    unittest.main()
