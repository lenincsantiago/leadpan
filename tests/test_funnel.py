import copy
import os
import unittest

from leadpan.funnel import KINDS, LEGACY_STAGES, FunnelError, load_default, migrate_status, validate_funnel
from leadpan.profiles import load_presets

PROFILES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "profiles")
KEYS = ["suspect", "prospecting", "qualification", "scheduling", "negotiation", "won", "lost", "nurture"]
PT = ["Suspect", "Prospecção", "Qualificação", "Agendamento", "Negociação", "Ganhos", "Perdido", "Nutrição"]
EN = ["Suspect", "Prospecting", "Qualification", "Scheduling", "Negotiation", "Won", "Lost", "Nurturing"]


def stage(key, kind="work", pt=None, en=None):
    return {"key": key, "name": {"pt-BR": pt or key, "en-US": en or key}, "kind": kind}


def good():
    kinds = ["work"] * 5 + ["won", "lost", "nurture"]
    return {"version": 1, "stages": [stage(k, kd, p, e) for k, kd, p, e in zip(KEYS, kinds, PT, EN)]}


def bad_msg(test, data):
    with test.assertRaises(FunnelError) as cm:
        validate_funnel(data)
    return cm.exception


class FunnelTest(unittest.TestCase):
    def test_default_file_is_valid_with_8_stages_in_order(self):
        f = load_default(PROFILES)
        self.assertEqual([s["key"] for s in f["stages"]], KEYS)
        self.assertEqual([s["kind"] for s in f["stages"]], ["work"] * 5 + ["won", "lost", "nurture"])

    def test_default_names_in_both_languages(self):
        f = load_default(PROFILES)
        self.assertEqual([s["name"]["pt-BR"] for s in f["stages"]], PT)
        self.assertEqual([s["name"]["en-US"] for s in f["stages"]], EN)

    def test_default_file_is_not_a_profile(self):
        self.assertEqual(sorted(p["id"] for p in load_presets(PROFILES)), ["b2b", "blank", "sites"])

    def test_legacy_map_targets_exist_in_default(self):
        keys = {s["key"] for s in load_default(PROFILES)["stages"]}
        self.assertEqual(len(LEGACY_STAGES), 8)
        self.assertTrue(set(LEGACY_STAGES.values()) <= keys)
        self.assertEqual(KINDS, ("work", "won", "lost", "nurture"))

    def test_good_funnel_roundtrips_without_mutating_input(self):
        d = good()
        before = copy.deepcopy(d)
        self.assertEqual(validate_funnel(d), before)
        self.assertEqual(d, before)

    def test_rejects_not_an_object_and_wrong_version(self):
        for d in (None, [], "x", 1):
            bad_msg(self, d)
        d = good()
        d["version"] = 2
        self.assertEqual(bad_msg(self, d).field, "version")

    def test_rejects_duplicate_key(self):
        d = good()
        d["stages"][1]["key"] = "suspect"
        self.assertEqual(bad_msg(self, d).field, "stages[1].key")

    def test_rejects_bad_key_pattern(self):
        for k in ("Abc", "1a", "a-b", "", "a" * 33, 5):
            d = good()
            d["stages"][0]["key"] = k
            self.assertEqual(bad_msg(self, d).field, "stages[0].key", k)

    def test_accepts_key_of_32_chars(self):
        d = good()
        d["stages"][0]["key"] = "a" * 32
        validate_funnel(d)

    def test_rejects_two_won_or_no_lost(self):
        d = good()
        d["stages"][6]["kind"] = "won"
        self.assertEqual(bad_msg(self, d).field, "stages")
        d = good()
        d["stages"][6]["kind"] = "nurture"
        self.assertEqual(bad_msg(self, d).field, "stages")

    def test_rejects_more_than_one_nurture(self):
        d = good()
        d["stages"].append(stage("nurture2", "nurture"))
        self.assertEqual(bad_msg(self, d).field, "stages")

    def test_nurture_is_optional(self):
        d = good()
        d["stages"].pop()
        validate_funnel(d)

    def test_rejects_less_than_3_or_more_than_8_work(self):
        d = good()
        d["stages"] = d["stages"][3:]
        self.assertEqual(bad_msg(self, d).field, "stages")
        d = good()
        for i in range(4):
            d["stages"].insert(5, stage(f"extra{i}"))
        self.assertEqual(bad_msg(self, d).field, "stages")

    def test_accepts_3_and_8_work_stages(self):
        d = good()
        d["stages"] = d["stages"][2:]
        validate_funnel(d)
        d = good()
        for i in range(3):
            d["stages"].insert(5, stage(f"extra{i}"))
        validate_funnel(d)

    def test_rejects_work_after_final_stage(self):
        d = good()
        d["stages"].insert(6, stage("depois"))
        self.assertEqual(bad_msg(self, d).field, "stages[6].kind")

    def test_rejects_more_than_12_stages(self):
        d = good()
        d["stages"] += [stage(f"x{i}", "nurture") for i in range(5)]
        self.assertEqual(bad_msg(self, d).field, "stages")

    def test_rejects_unknown_kind(self):
        d = good()
        d["stages"][0]["kind"] = "outro"
        self.assertEqual(bad_msg(self, d).field, "stages[0].kind")

    def test_rejects_empty_or_long_name_and_missing_language(self):
        d = good()
        d["stages"][2]["name"]["en-US"] = "   "
        self.assertEqual(bad_msg(self, d).field, "stages[2].name.en-US")
        d = good()
        d["stages"][2]["name"]["pt-BR"] = "x" * 41
        self.assertEqual(bad_msg(self, d).field, "stages[2].name.pt-BR")
        d = good()
        del d["stages"][2]["name"]["en-US"]
        self.assertEqual(bad_msg(self, d).field, "stages[2].name.en-US")
        d = good()
        d["stages"][2]["name"] = "Texto"
        self.assertEqual(bad_msg(self, d).field, "stages[2].name")

    def test_strips_name_spaces(self):
        d = good()
        d["stages"][0]["name"]["pt-BR"] = "  Novo nome  "
        self.assertEqual(validate_funnel(d)["stages"][0]["name"]["pt-BR"], "Novo nome")

    def test_error_names_the_field(self):
        d = good()
        d["stages"][2]["name"]["en-US"] = ""
        e = bad_msg(self, d)
        self.assertEqual(e.field, "stages[2].name.en-US")
        self.assertTrue(str(e).startswith("stages[2].name.en-US: "))

    def test_default_entry_tasks(self):
        got = {s["key"]: s.get("entryTask") for s in load_default(PROFILES)["stages"]}
        self.assertEqual(got, {
            "suspect": {"type": "call", "days": 0}, "prospecting": {"type": "whatsapp", "days": 1},
            "qualification": {"type": "call", "days": 2}, "scheduling": {"type": "meeting", "days": 3},
            "negotiation": {"type": "whatsapp", "days": 2}, "won": None, "lost": None, "nurture": None})

    def test_entry_task_is_optional_and_null_is_dropped(self):
        d = good()
        d["stages"][0]["entryTask"] = None
        self.assertNotIn("entryTask", validate_funnel(d)["stages"][0])
        d["stages"][0]["entryTask"] = {"type": "email", "days": 60}
        self.assertEqual(validate_funnel(d)["stages"][0]["entryTask"], {"type": "email", "days": 60})
        d["stages"][5]["entryTask"] = {"type": "call", "days": 0}      # tambem vale em etapas finais
        validate_funnel(d)

    def test_rejects_bad_entry_task_type_and_days(self):
        for et, field in [({"type": "fax", "days": 1}, "type"), ({"type": "call", "days": 61}, "days"),
                          ({"type": "call", "days": -1}, "days"), ({"type": "call", "days": True}, "days"),
                          ({"type": "call", "days": "2"}, "days"), ({"type": "call"}, "days"), ({"days": 1}, "type"), ("call", "")]:
            d = good()
            d["stages"][1]["entryTask"] = et
            e = bad_msg(self, d)
            self.assertEqual(e.field, "stages[1].entryTask" + ("." + field if field else ""), et)

    def test_migrate_status(self):
        for old, key in LEGACY_STAGES.items():
            self.assertEqual(migrate_status(old), (key, ""))
        self.assertEqual(LEGACY_STAGES["Fazendo protótipo"], "negotiation")
        for k in KEYS:
            self.assertEqual(migrate_status(k), (k, ""))
        self.assertEqual(migrate_status(""), ("suspect", ""))
        self.assertEqual(migrate_status(None), ("suspect", ""))
        self.assertEqual(migrate_status("Etapa X"), ("suspect", "Etapa X"))
        self.assertEqual(migrate_status(5), ("suspect", "5"))


if __name__ == "__main__":
    unittest.main()
