import copy
import json
import os
import tempfile
import unittest

from leadpan.profiles import ProfileError, load_catalog, load_presets, validate_profile

LANGS = ("pt-BR", "en-US")
KINDS = ("first", "offer", "follow_up", "last", "proposal")


def both(text):
    return {l: copy.deepcopy(text) for l in LANGS}


def variants(text="Oi {n}, aqui é {me}."):
    return both([{"text": text}])


def good(pid="falso"):
    return {
        "id": pid, "version": 1, "baseId": pid, "baseVersion": 1,
        "name": both("Perfil falso"), "description": both("Só para teste"),
        "sells": "once", "me": "", "business": "", "city": "", "goalPerMonth": 0,
        "clientTypes": ["t1"],
        "searchDefaults": {"noWebsite": False, "hasPhone": True, "minRating": None, "minReviews": None},
        "signals": {"noWebsite": 35, "poorSite": 25, "lowRating": 0, "manyReviews": 0, "hasEmail": 0},
        "nuggetMin": 60,
        "fields": {"siteStatus": True, "siteCost": True, "packageName": True, "monthlyRevenue": True, "noSiteCard": True},
        "messageLang": "pt-BR",
        "cadence": {"first": 2, "offer": 2, "follow_up": 6, "last": 0, "proposal": 3},
        "defaultPain": both("Dor padrão."),
        "praise": both({"withReviews": "Nota {rating} com {reviews} avaliações.", "noReviews": "Nota {rating}."}),
        "messages": {k: variants() for k in KINDS},
        "proposal": variants("Proposta para {n}: {value} / {monthly} / {deadline}"),
    }


CAT = [
    {"id": "t1", "name": both("Tipo um"), "search": both("tipo um"), "match": {"pt-BR": ["um"], "en-US": ["one"]},
     "pain": both("Dor um."), "formal": False},
    {"id": "t2", "name": both("Tipo dois"), "search": both("tipo dois"), "match": {"pt-BR": ["dois"], "en-US": ["two"]},
     "pain": both("Dor dois."), "formal": True},
]


def field_of(data):
    with_error = None
    try:
        validate_profile(data, CAT)
    except ProfileError as e:
        with_error = e
    return with_error


class ValidateProfileTest(unittest.TestCase):
    def test_valid_profile_passes(self):
        out = validate_profile(good(), CAT)
        self.assertEqual(out["id"], "falso")
        self.assertEqual(out["signals"]["noWebsite"], 35)

    def test_validate_does_not_mutate_input(self):
        data = good()
        snapshot = copy.deepcopy(data)
        validate_profile(data, CAT)
        self.assertEqual(data, snapshot)

    def test_unknown_placeholder_is_rejected(self):
        data = good()
        data["messages"]["first"]["pt-BR"][0]["text"] = "Oi {hack}"
        err = field_of(data)
        self.assertIsNotNone(err)
        self.assertEqual(err.field, "messages.first.pt-BR[0].text")

    def test_rating_placeholder_only_in_praise(self):
        data = good()
        data["messages"]["offer"]["en-US"][0]["text"] = "Nota {rating}"
        self.assertEqual(field_of(data).field, "messages.offer.en-US[0].text")
        ok = good()
        ok["praise"]["pt-BR"]["withReviews"] = "Nota {rating}, {reviews}"
        validate_profile(ok, CAT)

    def test_unknown_client_type_is_rejected(self):
        data = good()
        data["clientTypes"] = ["t1", "inexistente"]
        self.assertEqual(field_of(data).field, "clientTypes[1]")

    def test_signal_weight_out_of_range(self):
        for bad in (41, -1, 3.5, "10", True):
            with self.subTest(bad=bad):
                data = good()
                data["signals"]["hasEmail"] = bad
                self.assertEqual(field_of(data).field, "signals.hasEmail")

    def test_text_too_long(self):
        data = good()
        data["proposal"]["pt-BR"][0]["text"] = "x" * 4001
        self.assertEqual(field_of(data).field, "proposal.pt-BR[0].text")
        data["proposal"]["pt-BR"][0]["text"] = "x" * 4000
        validate_profile(data, CAT)

    def test_last_variant_must_have_no_when(self):
        data = good()
        data["messages"]["offer"]["pt-BR"] = [{"text": "a", "when": {"site": "none"}}]
        self.assertEqual(field_of(data).field, "messages.offer.pt-BR[0].when")
        data["messages"]["offer"]["pt-BR"] = [{"text": "a", "when": {"site": "none"}}, {"text": "b"}]
        validate_profile(data, CAT)

    def test_when_values_are_checked(self):
        data = good()
        data["messages"]["offer"]["pt-BR"] = [{"text": "a", "when": {"site": "talvez"}}, {"text": "b"}]
        self.assertEqual(field_of(data).field, "messages.offer.pt-BR[0].when.site")

    def test_missing_language_is_rejected(self):
        data = good()
        del data["name"]["en-US"]
        self.assertEqual(field_of(data).field, "name.en-US")

    def test_empty_variant_list_is_rejected(self):
        data = good()
        data["messages"]["last"]["pt-BR"] = []
        self.assertEqual(field_of(data).field, "messages.last.pt-BR")

    def test_missing_message_kind_is_rejected(self):
        data = good()
        del data["messages"]["follow_up"]
        self.assertEqual(field_of(data).field, "messages.follow_up")

    def test_non_object_is_rejected(self):
        for bad in (None, [], "x", 3):
            with self.subTest(bad=bad):
                self.assertEqual(field_of(bad).field, "")

    def test_numbers_are_checked(self):
        for path, bad in (("nuggetMin", 0), ("nuggetMin", 101), ("goalPerMonth", -1)):
            with self.subTest(path=path, bad=bad):
                data = good()
                data[path] = bad
                self.assertEqual(field_of(data).field, path)
        data = good()
        data["cadence"]["first"] = 61
        self.assertEqual(field_of(data).field, "cadence.first")

    def test_enums_are_checked(self):
        data = good()
        data["sells"] = "weekly"
        self.assertEqual(field_of(data).field, "sells")
        data = good()
        data["messageLang"] = "fr-FR"
        self.assertEqual(field_of(data).field, "messageLang")

    def test_search_defaults_are_checked(self):
        data = good()
        data["searchDefaults"]["minRating"] = "alto"
        self.assertEqual(field_of(data).field, "searchDefaults.minRating")

    def test_html_text_is_kept_as_plain_text(self):
        data = good()
        data["messages"]["first"]["pt-BR"][0]["text"] = "<script>x</script> {n}"
        out = validate_profile(data, CAT)
        self.assertIn("<script>", out["messages"]["first"]["pt-BR"][0]["text"])

    def test_unknown_top_level_key_is_dropped(self):
        data = good()
        data["extra"] = {"a": 1}
        self.assertNotIn("extra", validate_profile(data, CAT))


class LoadTest(unittest.TestCase):
    def test_load_presets_skips_catalog_and_sorts(self):
        with tempfile.TemporaryDirectory() as d:
            for pid in ("zeta", "alfa"):
                with open(os.path.join(d, pid + ".json"), "w", encoding="utf-8") as f:
                    json.dump(good(pid), f)
            with open(os.path.join(d, "client-types.json"), "w", encoding="utf-8") as f:
                json.dump(CAT, f)
            presets = load_presets(d, CAT)
            self.assertEqual([p["id"] for p in presets], ["alfa", "zeta"])
            self.assertEqual(load_catalog(d), CAT)

    def test_load_presets_rejects_bad_file(self):
        with tempfile.TemporaryDirectory() as d:
            bad = good("ruim")
            bad["sells"] = "x"
            with open(os.path.join(d, "ruim.json"), "w", encoding="utf-8") as f:
                json.dump(bad, f)
            with self.assertRaises(ProfileError):
                load_presets(d, CAT)

    def test_load_missing_dir_is_empty(self):
        self.assertEqual(load_presets("/nao/existe", CAT), [])
        self.assertEqual(load_catalog("/nao/existe"), [])


if __name__ == "__main__":
    unittest.main()
