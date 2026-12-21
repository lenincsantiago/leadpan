import json
import os
import shutil
import subprocess
import unittest

from leadpan.tasks import NEXT_ACTION, OUTCOMES, SUGGESTIONS, TYPES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "web", "js", "tasks.js")
FUNNEL = os.path.join(ROOT, "profiles", "funnel.json")


def task(id, lead="L1", due="2026-12-20", time="", status="open", type="call", outcome="", doneAt=""):
    return {"id": id, "leadId": lead, "type": type, "due": due, "time": time, "status": status, "outcome": outcome, "note": "", "doneAt": doneAt}


@unittest.skipUnless(shutil.which("node"), "node nao instalado")
class TasksJsTest(unittest.TestCase):
    def js(self, expr):
        code = (
            "const fs=require('fs');"
            f"const S=require({json.dumps(JS)});"
            f"const F=JSON.parse(fs.readFileSync({json.dumps(FUNNEL)},'utf8'));"
            f"console.log(JSON.stringify({expr}))"
        )
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_catalog_equals_python(self):
        self.assertEqual(self.js("S.TASK_TYPES"), list(TYPES))
        self.assertEqual(self.js("S.TASK_OUTCOMES"), {k: list(v) for k, v in OUTCOMES.items()})
        self.assertEqual(self.js("S.TASK_NEXT_ACTION"), NEXT_ACTION)

    def test_suggestions_equal_python(self):
        self.assertEqual(self.js("S.TASK_SUGGESTIONS"), json.loads(json.dumps(SUGGESTIONS)))

    def test_suggestion_lookup_and_nurture_return_to_first_stage(self):
        got = self.js("S.taskSuggestion({type:'call'},'answered','work')")
        self.assertEqual(got, {"next": {"type": "meeting", "days": 2}, "stage": "advance"})
        self.assertEqual(self.js("S.taskSuggestion({type:'other'},'done','nurture')"), {"next": None, "stage": "first"})

    def test_suggestion_none_for_other_done_outside_nurture(self):
        self.assertIsNone(self.js("S.taskSuggestion({type:'other'},'done','work')"))
        self.assertIsNone(self.js("S.taskSuggestion({type:'call'},'nao_existe','work')"))

    def test_due_state_boundaries(self):
        got = self.js("['2026-12-19','2026-12-20','2026-12-21'].map(d=>S.taskDueState({due:d},'2026-12-20'))")
        self.assertEqual(got, ["overdue", "today", "future"])

    def test_sort_open_by_due_then_time_then_id(self):
        ts = [task(5, due="2026-12-21"), task(4, due="2026-12-20", time="10:00"), task(3, due="2026-12-20", time="08:30"),
              task(2, due="2026-12-20"), task(1, due="2026-12-20")]
        self.assertEqual(self.js(f"S.taskSortOpen({json.dumps(ts)}).map(t=>t.id)"), [1, 2, 3, 4, 5])

    def test_schedule_mirror_picks_earliest_open_and_maps_next_action(self):
        ts = [task(1, due="2026-12-25", type="email"), task(2, due="2026-12-22", type="meeting"), task(3, lead="L2", due="2026-12-01"),
              task(4, due="2026-12-01", status="done", outcome="answered", doneAt="2026-12-01T10:00:00+00:00")]
        self.assertEqual(self.js(f"S.taskSchedule({json.dumps(ts)},'L1')"), {"followUpDate": "2026-12-22", "nextAction": "Agendar reunião"})

    def test_schedule_is_null_without_open_tasks_and_ignores_done(self):
        ts = [task(1, status="done", outcome="answered", doneAt="2026-12-01T10:00:00+00:00"), task(2, lead="L2")]
        self.assertIsNone(self.js(f"S.taskSchedule({json.dumps(ts)},'L1')"))
        self.assertIsNone(self.js("S.taskSchedule([],'L1')"))
        self.assertEqual(self.js(f"S.taskOpenOf({json.dumps(ts)},'L2').map(t=>t.id)"), [2])
        self.assertIsNone(self.js(f"S.taskNext({json.dumps(ts)},'L1')"))

    def test_today_groups(self):
        ts = [task(1, due="2026-12-19", time="09:00"), task(2, due="2026-12-18"), task(3, due="2026-12-20", time="08:00"), task(4, due="2026-12-20"),
              task(5, due="2026-12-21"), task(6, due="2026-12-10", status="done", outcome="answered", doneAt="2026-12-10T10:00:00+00:00")]
        g = self.js(f"(()=>{{const g=S.taskTodayGroups({json.dumps(ts)},'2026-12-20');return{{o:g.overdue.map(t=>t.id),t:g.today.map(t=>t.id)}}}})()")
        self.assertEqual(g, {"o": [2, 1], "t": [4, 3]})

    def test_timeline_merges_and_orders_and_puts_bad_dates_last(self):
        history = [{"type": "Ligação", "text": "a", "date": "2026-12-10T10:00:00.000Z"}, {"type": "Outro", "text": "sem data", "date": ""},
                   {"type": "Outro", "text": "ruim", "date": "lixo"}]
        ts = [task(1, status="done", type="whatsapp", outcome="sent", doneAt="2026-12-12T10:00:00+00:00"),
              task(2, status="done", outcome="answered", doneAt="2026-12-08T10:00:00+00:00"), task(3),
              task(4, lead="L2", status="done", outcome="answered", doneAt="2026-12-13T10:00:00+00:00")]
        got = self.js(f"S.taskTimeline({json.dumps(history)},{json.dumps(ts)},'L1').map(i=>i.kind+':'+(i.task?i.task.id:i.text))")
        self.assertEqual(got, ["task:1", "history:a", "task:2", "history:sem data", "history:ruim"])

    def test_timeline_skips_done_tasks_already_shown_by_a_linked_history_entry(self):
        history = [{"type": "WhatsApp enviado", "text": "Mensagem: Abertura", "date": "2026-12-12T10:00:01.000Z", "taskId": 1}]
        ts = [task(1, status="done", type="whatsapp", outcome="sent", doneAt="2026-12-12T10:00:00+00:00"),
              task(2, status="done", outcome="answered", doneAt="2026-12-11T10:00:00+00:00")]
        got = self.js(f"S.taskTimeline({json.dumps(history)},{json.dumps(ts)},'L1').map(i=>i.kind+':'+(i.task?i.task.id:i.text))")
        self.assertEqual(got, ["history:Mensagem: Abertura", "task:2"])

    def test_timeline_history_items_carry_original_index(self):
        history = [{"type": "A", "text": "velho", "date": "2026-12-01T10:00:00.000Z"}, {"type": "B", "text": "novo", "date": "2026-12-10T10:00:00.000Z"},
                   {"type": "C", "text": "sem data", "date": ""}]
        ts = [task(1, status="done", outcome="answered", doneAt="2026-12-05T10:00:00+00:00")]
        got = self.js(f"S.taskTimeline({json.dumps(history)},{json.dumps(ts)},'L1').map(i=>i.kind+':'+(i.kind==='history'?i.index:i.task.id))")
        self.assertEqual(got, ["history:1", "task:1", "history:0", "history:2"])

    def test_timeline_task_items_have_no_index(self):
        ts = [task(1, status="done", outcome="answered", doneAt="2026-12-05T10:00:00+00:00")]
        self.assertEqual(self.js(f"'index' in S.taskTimeline([],{json.dumps(ts)},'L1')[0]"), False)

    def test_done_on_day_uses_given_day_function(self):
        ts = [task(1, status="done", outcome="answered", doneAt="2026-12-20T01:00:00+00:00"),
              task(2, status="done", outcome="answered", doneAt="2026-12-21T01:00:00+00:00"), task(3)]
        self.assertEqual(self.js(f"S.taskDoneOnDay({json.dumps(ts)},'2026-12-20',iso=>iso.slice(0,10))"), 1)
        self.assertEqual(self.js(f"S.taskDoneOnDay({json.dumps(ts)},'2026-12-19',iso=>iso.slice(0,10))"), 0)

    def test_due_from_crosses_month_and_leap_day(self):
        self.assertEqual(self.js("S.taskDueFrom('2028-02-28',2)"), "2028-03-01")
        self.assertEqual(self.js("S.taskDueFrom('2026-12-30',3)"), "2027-01-02")
        self.assertEqual(self.js("S.taskDueFrom('2026-12-20',0)"), "2026-12-20")

    def test_return_due_default_30_days_crosses_month(self):
        self.assertEqual(self.js("S.taskReturnDue('2026-12-20')"), "2027-01-19")
        self.assertEqual(self.js("S.taskReturnDue('2026-12-20',10)"), "2026-12-30")

    def _metrics(self, ts, frm="2026-12-14", to="2026-12-20", day="iso=>iso.slice(0,10)"):
        return self.js(f"S.taskMetrics({json.dumps(ts)},'{frm}','{to}',{day})")

    def _done(self, id, type, outcome, at):
        return task(id, status="done", type=type, outcome=outcome, doneAt=at)

    def test_metrics_counts_and_rates(self):
        ts = [self._done(1, "call", "answered", "2026-12-20T10:00:00+00:00"), self._done(2, "call", "no_answer", "2026-12-19T10:00:00+00:00"),
              self._done(3, "call", "answered", "2026-12-18T10:00:00+00:00"), self._done(4, "call", "voicemail", "2026-12-18T11:00:00+00:00"),
              self._done(5, "meeting", "held", "2026-12-17T10:00:00+00:00"), self._done(6, "meeting", "no_show", "2026-12-17T11:00:00+00:00"),
              self._done(7, "meeting", "held", "2026-12-16T11:00:00+00:00"), self._done(8, "meeting", "held", "2026-12-16T12:00:00+00:00"),
              self._done(9, "whatsapp", "sent", "2026-12-01T10:00:00+00:00")]                  # fora do periodo
        m = self._metrics(ts)
        self.assertEqual(m["done"], 8)
        self.assertEqual(m["answerRate"], 0.5)
        self.assertEqual((m["meetingsHeld"], m["noShowRate"]), (3, 0.25))
        self.assertEqual(m["byOutcome"]["call:answered"], 2)

    def test_metrics_zero_tasks_has_no_division_by_zero(self):
        m = self._metrics([])
        self.assertEqual((m["done"], m["answerRate"], m["noShowRate"], m["meetingsHeld"], m["overdueOpen"]), (0, 0, 0, 0, 0))

    def test_metrics_uses_local_day_function_not_utc(self):
        ts = [self._done(1, "call", "answered", "2026-12-21T01:00:00+00:00")]
        self.assertEqual(self._metrics(ts)["done"], 0)                                           # UTC: dia 21, fora
        self.assertEqual(self._metrics(ts, day="iso=>'2026-12-20'")["done"], 1)                  # fuso local: ainda dia 20

    def test_metrics_per_day_fills_empty_days(self):
        ts = [self._done(1, "call", "answered", "2026-12-20T10:00:00+00:00"), self._done(2, "call", "answered", "2026-12-20T11:00:00+00:00")]
        m = self._metrics(ts, frm="2026-12-18")
        self.assertEqual(m["perDay"], [{"day": "2026-12-18", "n": 0}, {"day": "2026-12-19", "n": 0}, {"day": "2026-12-20", "n": 2}])

    def test_metrics_overdue_counts_only_open_before_today(self):
        ts = [task(1, due="2026-12-19"), task(2, due="2026-12-20"), task(3, due="2026-12-21"),
              self._done(4, "call", "answered", "2026-12-20T10:00:00+00:00")]
        self.assertEqual(self._metrics(ts)["overdueOpen"], 1)

    def test_entry_of_returns_null_for_missing_stage_or_task(self):
        self.assertEqual(self.js("S.taskEntryOf(F,'prospecting')"), {"type": "whatsapp", "days": 1})
        self.assertIsNone(self.js("S.taskEntryOf(F,'won')"))
        self.assertIsNone(self.js("S.taskEntryOf(F,'nao_existe')"))

    def test_functions_do_not_mutate_inputs(self):
        ts = [task(2, due="2026-12-22"), task(1, due="2026-12-20")]
        got = self.js(f"(()=>{{const t={json.dumps(ts)};const before=JSON.stringify(t);S.taskSortOpen(t);S.taskOpenOf(t,'L1');"
                      f"S.taskTodayGroups(t,'2026-12-25');S.taskTimeline([],t,'L1');return JSON.stringify(t)===before}})()")
        self.assertTrue(got)


if __name__ == "__main__":
    unittest.main()
