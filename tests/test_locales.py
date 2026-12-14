import json
import os
import unittest

from tests.i18n_extract import WEB, all_keys, html_keys, js_keys


def load(lang):
    with open(os.path.join(WEB, "locales", f"{lang}.json"), encoding="utf-8") as f:
        return json.load(f)


class LocalesTest(unittest.TestCase):
    def test_same_keys_in_both_languages(self):
        self.assertEqual(set(load("pt-BR")), set(load("en-US")))

    def test_no_empty_values(self):
        for lang in ("pt-BR", "en-US"):
            for k, v in load(lang).items():
                with self.subTest(lang=lang, key=k):
                    self.assertTrue(v.strip())

    def test_html_and_js_keys_exist(self):
        missing = sorted(all_keys() - set(load("en-US")))
        self.assertEqual(missing, [], f"{len(missing)} textos sem traducao, ex.: {missing[:5]}")

    def test_placeholders_match_between_languages(self):
        import re
        ph = lambda s: sorted(re.findall(r"\{\w+\}", s))
        for k, v in load("en-US").items():
            with self.subTest(key=k):
                self.assertEqual(ph(k), ph(v))

    def test_extractors_find_something(self):
        self.assertGreater(len(html_keys()), 100)


if __name__ == "__main__":
    unittest.main()
