import os
import unittest

from leadpan.profiles import KINDS, LANGS, load_catalog, load_presets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILES = os.path.join(ROOT, "profiles")
FORBIDDEN = ("hospedagem", "90 dias", "12 meses", "hosting", "90 days", "12 months")


class ProfileDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog(PROFILES)
        cls.presets = {p["id"]: p for p in load_presets(PROFILES, cls.catalog)}

    def test_three_presets_load_and_validate(self):
        self.assertEqual(sorted(self.presets), ["b2b", "blank", "sites"])
        for pid, p in self.presets.items():
            self.assertEqual((p["version"], p["baseId"], p["baseVersion"]), (1, pid, 1))
            self.assertEqual((p["me"], p["business"], p["city"], p["goalPerMonth"]), ("", "", "", 0))

    def test_catalog_has_13_types_with_both_languages(self):
        self.assertEqual(len(self.catalog), 13)
        ids = [t["id"] for t in self.catalog]
        self.assertEqual(len(set(ids)), 13)
        for t in self.catalog:
            for key in ("name", "search", "pain"):
                self.assertEqual(sorted(t[key]), sorted(LANGS), (t["id"], key))
                self.assertTrue(all(t[key][l].strip() for l in LANGS))
            self.assertEqual(sorted(t["match"]), sorted(LANGS))
            self.assertTrue(all(t["match"][l] for l in LANGS), t["id"])
            self.assertIsInstance(t["formal"], bool)

    def test_every_preset_client_type_exists(self):
        ids = {t["id"] for t in self.catalog}
        for p in self.presets.values():
            self.assertTrue(set(p["clientTypes"]) <= ids)

    def test_sites_signals_match_today(self):
        p = self.presets["sites"]
        self.assertEqual(p["signals"], {"noWebsite": 35, "poorSite": 25, "lowRating": 0, "manyReviews": 0, "hasEmail": 0})
        self.assertEqual((p["sells"], p["nuggetMin"]), ("once", 60))
        self.assertEqual(p["cadence"], {"first": 2, "offer": 2, "follow_up": 6, "last": 0, "proposal": 3})
        self.assertTrue(p["clientTypes"])

    def test_b2b_hides_site_fields(self):
        p = self.presets["b2b"]
        for k in ("siteStatus", "siteCost", "noSiteCard"):
            self.assertFalse(p["fields"][k], k)
        self.assertGreater(p["signals"]["manyReviews"], 0)
        self.assertGreater(p["signals"]["hasEmail"], 0)
        self.assertEqual(p["sells"], "recurring")

    def test_blank_has_no_client_types(self):
        self.assertEqual(self.presets["blank"]["clientTypes"], [])

    def test_every_message_kind_has_both_languages(self):
        for pid, p in self.presets.items():
            for kind in KINDS:
                for lang in LANGS:
                    self.assertTrue(p["messages"][kind][lang][-1]["text"].strip(), (pid, kind, lang))
            for lang in LANGS:
                self.assertTrue(p["proposal"][lang][-1]["text"].strip(), (pid, lang))

    def test_sites_offer_differs_without_and_with_site(self):
        offer = self.presets["sites"]["messages"]["offer"]["pt-BR"]
        whens = [v.get("when") for v in offer]
        self.assertTrue(any(w and w.get("site") == "none" for w in whens))
        self.assertTrue(any(w and w.get("formal") for w in whens))

    def test_sites_proposal_has_once_and_recurring(self):
        sells = {(v.get("when") or {}).get("sells") for v in self.presets["sites"]["proposal"]["pt-BR"]}
        self.assertIn("recurring", sells)

    def test_no_personal_data_in_profiles(self):
        for name in os.listdir(PROFILES):
            with open(os.path.join(PROFILES, name), encoding="utf-8") as f:
                text = f.read().lower()
            for word in FORBIDDEN:
                self.assertNotIn(word, text, (name, word))


if __name__ == "__main__":
    unittest.main()
