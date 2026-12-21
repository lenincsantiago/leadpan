import os
import re
import unittest

from leadpan.tasks import (MAX_NOTE, NEXT_ACTION, OUTCOMES, SUGGESTIONS, TYPES, TaskError, valid_date, valid_time,
                           validate_completion, validate_edit, validate_new)

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def err(test, fn, *a):
    with test.assertRaises(TaskError) as cm:
        fn(*a)
    return cm.exception


class TasksTest(unittest.TestCase):
    def test_catalog_has_5_types_and_exact_outcomes(self):
        self.assertEqual(TYPES, ("call", "whatsapp", "email", "meeting", "other"))
        self.assertEqual(OUTCOMES, {
            "call": ("answered", "no_answer", "voicemail", "wrong_number", "callback"),
            "whatsapp": ("sent", "replied", "no_reply", "no_whatsapp"),
            "email": ("sent", "replied", "bounced"),
            "meeting": ("held", "no_show", "rescheduled", "canceled"),
            "other": ("done",)})
        self.assertEqual(MAX_NOTE, 1000)

    def test_next_action_matches_form_options(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        select = re.search(r'<select id="nextAction">.*?</select>', html, re.S).group(0)
        options = re.findall(r"<option[^>]*>([^<]*)</option>", select)
        self.assertEqual(set(NEXT_ACTION), set(TYPES))
        for text in NEXT_ACTION.values():
            self.assertIn(text, options)

    def test_valid_date_rejects_impossible_and_bad_format(self):
        self.assertEqual(valid_date("2028-02-29"), "2028-02-29")
        for bad in ("2026-02-30", "2026-2-3", "", "20260203", 20260203, None, "2026-13-01"):
            self.assertEqual(err(self, valid_date, bad).field, "due", bad)

    def test_valid_time_accepts_empty_and_rejects_25h(self):
        for ok in ("", "00:00", "09:05", "23:59"):
            self.assertEqual(valid_time(ok), ok)
        for bad in ("25:00", "24:00", "9:05", "12:60", "12", 1230, None):
            self.assertEqual(err(self, valid_time, bad).field, "time", bad)

    def test_validate_new_open_task(self):
        t = validate_new({"leadId": "L1", "type": "call", "due": "2026-12-20"})
        self.assertEqual(t, {"leadId": "L1", "type": "call", "due": "2026-12-20", "time": "", "note": "", "outcome": ""})

    def test_validate_new_done_task_needs_outcome_of_the_type(self):
        base = {"leadId": "L1", "type": "call", "due": "2026-12-20"}
        self.assertEqual(validate_new({**base, "outcome": "answered"})["outcome"], "answered")
        self.assertEqual(err(self, validate_new, {**base, "outcome": "held"}).field, "outcome")

    def test_validate_new_rejects_unknown_type_empty_lead_and_long_note(self):
        base = {"leadId": "L1", "type": "call", "due": "2026-12-20"}
        self.assertEqual(err(self, validate_new, {**base, "type": "fax"}).field, "type")
        for lead in ("", None, 5, "x" * 201):
            self.assertEqual(err(self, validate_new, {**base, "leadId": lead}).field, "leadId", lead)
        self.assertEqual(err(self, validate_new, {**base, "note": "x" * (MAX_NOTE + 1)}).field, "note")
        validate_new({**base, "note": "x" * MAX_NOTE})
        self.assertEqual(err(self, validate_new, {**base, "note": 5}).field, "note")
        self.assertEqual(err(self, validate_new, ["x"]).field, "")

    def test_validate_edit_only_allowed_keys_and_not_empty(self):
        self.assertEqual(validate_edit({"due": "2026-12-21", "note": "oi"}), {"due": "2026-12-21", "note": "oi"})
        self.assertEqual(err(self, validate_edit, {}).field, "")
        self.assertEqual(err(self, validate_edit, {"status": "done"}).field, "status")
        self.assertEqual(err(self, validate_edit, {"due": "2026-02-30"}).field, "due")
        self.assertEqual(err(self, validate_edit, {"type": "fax"}).field, "type")

    def test_validate_completion_outcome_must_belong_to_type(self):
        self.assertEqual(validate_completion("meeting", {"outcome": "no_show"}), ("no_show", None))
        self.assertEqual(validate_completion("call", {"outcome": "answered", "note": "ok"}), ("answered", "ok"))
        self.assertEqual(err(self, validate_completion, "call", {"outcome": "held"}).field, "outcome")
        self.assertEqual(err(self, validate_completion, "call", {}).field, "outcome")
        self.assertEqual(err(self, validate_completion, "call", {"outcome": "answered", "note": 3}).field, "note")

    def test_error_names_the_field(self):
        e = err(self, valid_date, "x")
        self.assertTrue(str(e).startswith("due: "))


class SuggestionsTest(unittest.TestCase):
    def test_suggestions_cover_every_outcome_and_use_valid_types(self):
        self.assertEqual({t: set(o) for t, o in SUGGESTIONS.items()}, {t: set(o) for t, o in OUTCOMES.items()})
        for outcomes in SUGGESTIONS.values():
            for s in outcomes.values():
                self.assertIn(s["stage"], (None, "advance", "first", "lost", "nurture"))
                if s["next"]:
                    self.assertIn(s["next"]["type"], TYPES)
                    self.assertTrue(0 <= s["next"]["days"] <= 60)


if __name__ == "__main__":
    unittest.main()
