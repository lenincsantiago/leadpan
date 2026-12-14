import json
import os
import tempfile
import unittest

from leadpan.db import Store
from leadpan.importer import parse_backup

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def raw(name):
    with open(os.path.join(FIX, name), "rb") as f:
        return f.read()


class ImporterTest(unittest.TestCase):
    def test_json_backup_returns_five_leads(self):
        leads = parse_backup(raw("fake-backup.json"))
        self.assertEqual(len(leads), 5)
        self.assertEqual(leads[0]["id"], "9000000000001")

    def test_csv_with_bom_quotes_and_newlines_matches_json(self):
        from_json = parse_backup(raw("fake-backup.json"))
        from_csv = parse_backup(raw("fake-backup.csv"))
        self.assertEqual(len(from_csv), 5)
        self.assertEqual(from_csv[2]["notes"], from_json[2]["notes"])
        self.assertIn('"ligar às 10"\nsegunda linha', from_csv[2]["notes"])
        self.assertEqual(from_csv[0]["tags"], ["teste", "falso"])
        self.assertEqual(from_csv[2]["history"], from_json[2]["history"])
        self.assertEqual(from_csv[3]["phone"], "")

    def test_numbers_cast_googleRating_and_googleReviews(self):
        l = parse_backup(raw("fake-backup.csv"))
        self.assertEqual(l[0]["googleRating"], 4.5)
        self.assertEqual(l[0]["googleReviews"], 11)
        self.assertEqual(l[1]["googleRating"], "")

    def test_formula_guard_apostrophe_is_removed(self):
        csv_bytes = "id,name\r\n1,'=SOMA(1)\r\n2,'texto normal\r\n".encode("utf-8")
        l = parse_backup(csv_bytes)
        self.assertEqual(l[0]["name"], "=SOMA(1)")
        self.assertEqual(l[1]["name"], "'texto normal")

    def test_empty_or_invalid_raises_ValueError(self):
        for bad in [b"", b"   ", b"nao e backup", b'{"leads": 5}', b"[1,2]", b"id,name\r\n"]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_backup(bad)

    def test_reimport_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "x.db"))
            for _ in range(2):
                store.upsert_leads(parse_backup(raw("fake-backup.json")))
            store.upsert_leads(parse_backup(raw("fake-backup.csv")))
            self.assertEqual(len(store.list_leads()), 5)


if __name__ == "__main__":
    unittest.main()
