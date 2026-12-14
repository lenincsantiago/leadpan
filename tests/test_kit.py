import os
import tempfile
import unittest

from leadpan.kit import find_kit, parse_results, place_key
from tests.fakekit import make_fake_kit

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "fake-kit-results.csv")


def raw():
    with open(FIX, "rb") as f:
        return f.read()


class KitTest(unittest.TestCase):
    def setUp(self):
        # nunca olhar o HOME real: o kit verdadeiro do usuario nao pode influenciar os testes
        self._home = tempfile.TemporaryDirectory()
        self.addCleanup(self._home.cleanup)
        self._old = os.environ.get("HOME")
        os.environ["HOME"] = self._home.name
        self.addCleanup(lambda: os.environ.__setitem__("HOME", self._old) if self._old is not None else os.environ.pop("HOME", None))

    def test_find_kit_valid_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = make_fake_kit(os.path.join(tmp, "kit"))
            self.assertEqual(find_kit(kit), kit)
            empty = os.path.join(tmp, "vazia")
            os.makedirs(empty)
            self.assertIsNone(find_kit(empty))
            self.assertIsNone(find_kit(os.path.join(tmp, "nao-existe")))

    def test_find_kit_falls_back_to_home_default(self):
        kit = make_fake_kit(os.path.join(self._home.name, "google-maps-scraper-kit"))
        self.assertEqual(find_kit(None), kit)
        self.assertEqual(find_kit("/pasta/que/nao/existe"), kit)

    def test_parse_results_fields_and_numbers(self):
        rows = parse_results(raw())
        self.assertEqual(len(rows), 6)
        a, b, c = rows[0], rows[1], rows[2]
        self.assertEqual((a["name"], a["phone"], a["website"], a["category"]), ("Agência Falsa Um", "(00) 90000-1001", "https://um.exemplo.invalid", "Agência de viagens"))
        self.assertEqual((a["rating"], a["reviews"]), (4.8, 120))
        self.assertEqual(a["email"], "um@exemplo.invalid")
        self.assertEqual((a["place_id"], a["cid"], a["mapsUrl"]), ("PID-1", "111", "https://www.google.com/maps?cid=111"))
        self.assertEqual((a["lat"], a["lng"]), (-27.1, -48.1))
        self.assertEqual(a["socials"], {"instagram": "https://instagram.com/umfalso"})
        self.assertEqual(b["rating"], 4.5)          # virgula decimal
        self.assertEqual(b["website"], "")
        self.assertEqual((c["rating"], c["reviews"], c["lat"]), ("", "", ""))

    def test_parse_results_unguards_formula_quote(self):
        rows = parse_results(raw())
        self.assertEqual(rows[4]["name"], '=HYPERLINK("http://x.invalid","y")')

    def test_parse_results_bom_quotes_newlines(self):
        rows = parse_results(raw())
        self.assertEqual(rows[4]["address"], "Rua Cinco, 5\nBloco B - Centro, Cidade Falsa - XX")

    def test_parse_results_rejects_missing_title_and_empty(self):
        for bad in [b"", b"   ", b"nome,telefone\r\nx,y\r\n"]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_results(bad)

    def test_parse_results_header_only_is_empty_list(self):
        self.assertEqual(parse_results("title,phone\r\n".encode()), [])

    def test_place_key_priority(self):
        self.assertEqual(place_key({"place_id": "P", "cid": "C", "phone": "(00) 90000-1001", "name": "X", "address": "Y"}), "p:P")
        self.assertEqual(place_key({"place_id": "", "cid": "C", "phone": "(00) 90000-1001", "name": "X", "address": "Y"}), "c:C")
        self.assertEqual(place_key({"place_id": "", "cid": "", "phone": "(00) 90000-1001", "name": "X", "address": "Y"}), "t:00900001001")
        self.assertEqual(place_key({"place_id": "", "cid": "", "phone": "123", "name": "Ação Ltda", "address": "Rua Á, 1"}), "n:acao ltda|rua a 1")

    def test_place_key_name_address_is_accent_and_case_insensitive(self):
        a = place_key({"name": "AGÊNCIA  Falsa", "address": "Rua Falsa, 10"})
        b = place_key({"name": "agencia falsa", "address": "rua falsa 10"})
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
