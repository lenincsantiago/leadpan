import json
import os
import tempfile
import time
import unittest

from leadpan.db import Store
from leadpan.runner import Busy, Runner, build_args, clean_line, validate_search
from tests.fakekit import make_fake_kit

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "fake-kit-results.csv")
def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


CSV = read(FIX)
EVIL = 'ao; echo pwn "x" $(id) `id`'


class ValidateBuildTest(unittest.TestCase):
    def test_validate_search_defaults_and_limits(self):
        v = validate_search({"text": "  agências   de viagens ", "city": "Cidade Falsa"})
        self.assertEqual(v, {"text": "agências de viagens", "city": "Cidade Falsa", "depth": 5, "limit": 100, "minRating": None,
                             "minReviews": None, "onlyNoWebsite": False, "hasPhone": False, "lang": "pt", "country": "br"})
        ok = {"text": "ab", "city": "cd"}
        bad = [("depth", 0), ("depth", 11), ("depth", "5"), ("depth", True), ("limit", 0), ("limit", 201), ("minRating", 0.5),
               ("minRating", 5.5), ("minReviews", -1), ("minReviews", 10001), ("lang", "por"), ("lang", "PT"), ("country", "b"),
               ("onlyNoWebsite", "sim"), ("text", "a"), ("city", "x" * 81)]
        for k, val in bad:
            with self.subTest(field=k, value=val):
                with self.assertRaises(ValueError):
                    validate_search({**ok, k: val})
        good = validate_search({**ok, "depth": 10, "limit": 200, "minRating": 4.5, "minReviews": 20, "onlyNoWebsite": True, "hasPhone": True, "lang": "en", "country": "us"})
        self.assertEqual((good["depth"], good["limit"], good["minRating"], good["minReviews"], good["onlyNoWebsite"], good["hasPhone"], good["lang"], good["country"]),
                         (10, 200, 4.5, 20, True, True, "en", "us"))

    def test_validate_search_rejects_control_chars_long_text_and_option_lookalikes(self):
        for text in ["linha1\nlinha2", "tab\taqui", "nulo\x00x", "x" * 81, "  ", "--proxy http://evil", "-x tudo"]:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    validate_search({"text": text, "city": "Cidade"})
        with self.assertRaises(ValueError):
            validate_search({"text": "ok ok", "city": "--city"})
        with self.assertRaises(ValueError):
            validate_search("nao e dict")

    def test_build_args_is_a_list_and_keeps_text_as_one_arg(self):
        s = validate_search({"text": EVIL, "city": "Cidade Falsa"})
        args = build_args("/kit", s, "/o/results.csv", "/o/known.json", py="python3")
        self.assertIsInstance(args, list)
        self.assertEqual(args[:3], ["python3", "/kit/scripts/scrape.py", EVIL + " in Cidade Falsa"])
        self.assertEqual(args[args.index("--city") + 1], "Cidade Falsa")
        self.assertEqual(args[args.index("--out") + 1], "/o/results.csv")
        self.assertEqual(args[args.index("--exclude") + 1], "/o/known.json")
        self.assertIn("place_id", args[args.index("--fields") + 1].split(","))
        self.assertEqual(sum(1 for a in args if "echo pwn" in a), 1)

    def test_build_args_filters_only_when_checked(self):
        base = validate_search({"text": "ab", "city": "cd"})
        a = build_args("/kit", base, "/o/r.csv", "/o/k.json")
        for flag in ("--no-website", "--min-rating", "--min-reviews", "--has-phone"):
            self.assertNotIn(flag, a)
        full = validate_search({"text": "ab", "city": "cd", "onlyNoWebsite": True, "hasPhone": True, "minRating": 4.5, "minReviews": 20})
        b = build_args("/kit", full, "/o/r.csv", "/o/k.json")
        self.assertIn("--no-website", b)
        self.assertIn("--has-phone", b)
        self.assertEqual(b[b.index("--min-rating") + 1], "4.5")
        self.assertEqual(b[b.index("--min-reviews") + 1], "20")
        self.assertEqual(b[b.index("--lang") + 1], "pt")
        self.assertEqual(b[b.index("--limit") + 1], "100")

    def test_clean_line_strips_control_and_truncates(self):
        self.assertEqual(clean_line("\x1b[31m  ola\r\n   mundo\x00 "), "[31m ola mundo")
        self.assertEqual(len(clean_line("x" * 500)), 120)
        self.assertEqual(clean_line(""), "")


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(os.path.join(self.tmp.name, "data", "leadpan.db"))
        self.data = os.path.join(self.tmp.name, "data")
        self.kit = None

    def make(self, **kw):
        self.kit = make_fake_kit(os.path.join(self.tmp.name, "kit"), **kw)
        return Runner(self.store, self.data, lambda: self.kit)

    def new_search(self, **extra):
        f = validate_search({"text": "agências", "city": "Cidade Falsa", **extra})
        return self.store.create_search(f["text"], f["city"], {k: v for k, v in f.items() if k not in ("text", "city")})

    def engine_on(self):
        return os.path.exists(os.path.join(self.kit, "engine_state"))

    def wait_state(self, sid, state, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if self.store.get_search(sid)["state"] == state:
                return
            time.sleep(0.05)
        self.fail(f"estado {state} nao chegou: {self.store.get_search(sid)}")

    def test_run_success_adds_findings_and_state_done(self):
        r = self.make(csv_text=CSV)
        sid = self.new_search()
        r.start(sid)
        r.join()
        s = self.store.get_search(sid)
        self.assertEqual((s["state"], s["found"], s["added"]), ("done", 6, 5))
        self.assertIsNotNone(s["finishedAt"])
        self.assertEqual(self.store.finding_counts()["novo"], 5)
        self.assertFalse(self.engine_on())                       # o motor que o Leadpan ligou foi desligado
        self.assertTrue(os.path.isfile(os.path.join(self.data, "searches", str(sid), "log.txt")))

    def test_run_excludes_known_places(self):
        self.store.upsert_leads([{"id": "L1", "name": "Empresa Antiga", "phone": "(00) 90000-7777", "website": "", "mapsUrl": "https://www.google.com/maps?cid=999", "bairro": ""}])
        r = self.make(csv_text=CSV)
        sid = self.new_search()
        r.start(sid)
        r.join()
        args = json.loads(read(os.path.join(self.kit, "args.txt")))
        known = args[args.index("--exclude") + 1]
        self.assertEqual(known, os.path.join(self.data, "searches", str(sid), "known.json"))
        rows = json.loads(read(known))
        self.assertEqual([x["title"] for x in rows], ["Empresa Antiga"])
        self.assertEqual(rows[0]["cid"], "999")

    def test_engine_already_running_is_left_running(self):
        r = self.make(csv_text=CSV)
        with open(os.path.join(self.kit, "engine_state"), "w") as f:
            f.write("on")
        sid = self.new_search()
        r.start(sid)
        r.join()
        self.assertEqual(self.store.get_search(sid)["state"], "done")
        self.assertTrue(self.engine_on())

    def test_second_start_raises_busy(self):
        r = self.make(csv_text=CSV, delay=3)
        s1, s2 = self.new_search(), self.new_search()
        r.start(s1)
        self.assertEqual(r.running_id(), s1)
        with self.assertRaises(Busy):
            r.start(s2)
        r.cancel(s1)
        r.join()
        self.assertIsNone(r.running_id())

    def test_cancel_stops_process_and_engine(self):
        r = self.make(csv_text=CSV, delay=30)
        sid = self.new_search()
        r.start(sid)
        self.wait_state(sid, "searching")
        pidfile = os.path.join(self.kit, "scrape_pid")
        end = time.time() + 5
        while not os.path.exists(pidfile) and time.time() < end:
            time.sleep(0.05)
        pid = int(read(pidfile))
        t0 = time.time()
        self.assertTrue(r.cancel(sid))
        r.join(10)
        self.assertLess(time.time() - t0, 8)
        s = self.store.get_search(sid)
        self.assertEqual(s["state"], "cancelled")
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        self.assertFalse(self.engine_on())
        self.assertFalse(r.cancel(sid))                          # nada a cancelar

    def test_failure_sets_failed_with_clean_message(self):
        r = self.make(fail=True)
        sid = self.new_search()
        r.start(sid)
        r.join()
        s = self.store.get_search(sid)
        self.assertEqual(s["state"], "failed")
        self.assertIn("erro falso", s["message"])
        self.assertFalse(any(ord(c) < 32 for c in s["message"]))
        self.assertFalse(self.engine_on())

    def test_missing_kit_fails_with_message(self):
        r = Runner(self.store, self.data, lambda: None)
        sid = self.new_search()
        r.start(sid)
        r.join()
        s = self.store.get_search(sid)
        self.assertEqual(s["state"], "failed")
        self.assertIn("Configurações", s["message"])

    def test_engine_that_does_not_start_fails(self):
        r = self.make(engine_ok=False)
        sid = self.new_search()
        r.start(sid)
        r.join()
        s = self.store.get_search(sid)
        self.assertEqual(s["state"], "failed")
        self.assertIn("motor", s["message"])
        self.assertEqual(self.store.finding_counts()["novo"], 0)

    def test_partial_results_kept_on_nonzero_exit_with_file(self):
        r = self.make(csv_text=CSV, partial=True)
        sid = self.new_search()
        r.start(sid)
        r.join()
        s = self.store.get_search(sid)
        self.assertEqual((s["state"], s["added"]), ("partial", 5))
        self.assertEqual(self.store.finding_counts()["novo"], 5)

    def test_unreadable_results_do_not_crash(self):
        r = self.make(csv_text="isto nao e um CSV do kit\n")
        sid = self.new_search()
        r.start(sid)
        r.join()
        self.assertEqual(self.store.get_search(sid)["state"], "failed")

    def test_progress_line_is_stored_clean(self):
        r = self.make(csv_text=CSV)
        sid = self.new_search()
        r.start(sid)
        r.join()
        p = self.store.get_search(sid)["progress"]
        self.assertTrue(len(p) <= 120 and p == p.strip())


    def test_concurrent_starts_only_one_wins(self):
        import threading
        r = self.make(csv_text=CSV, delay=2)
        for _ in range(5):
            sids = [self.new_search() for _ in range(8)]
            wins, busy, barrier = [], [], threading.Barrier(8)

            def go(sid):
                barrier.wait()
                try:
                    r.start(sid)
                    wins.append(sid)
                except Busy:
                    busy.append(sid)
            ts = [threading.Thread(target=go, args=(x,)) for x in sids]
            [t.start() for t in ts]
            [t.join() for t in ts]
            self.assertEqual((len(wins), len(busy)), (1, 7))
            r.cancel(wins[0])
            r.join(15)

    def test_cancel_sends_sigint_and_deletes_job_when_engine_was_not_ours(self):
        r = self.make(csv_text=CSV, delay=30)
        with open(os.path.join(self.kit, "engine_state"), "w") as f:      # motor do usuario, ja ligado
            f.write("on")
        sid = self.new_search()
        r.start(sid)
        self.wait_state(sid, "searching")
        end = time.time() + 5
        while not os.path.exists(os.path.join(self.kit, "scrape_pid")) and time.time() < end:
            time.sleep(0.05)
        time.sleep(0.3)
        self.assertTrue(r.cancel(sid))
        r.join(15)
        self.assertEqual(self.store.get_search(sid)["state"], "cancelled")
        self.assertTrue(os.path.exists(os.path.join(self.kit, "sigint")))     # o kit recebeu Ctrl+C e pode limpar
        self.assertEqual(read(os.path.join(self.kit, "deleted.txt")).split(), ["11111111-2222-3333-4444-555555555555"])
        self.assertTrue(self.engine_on())                                     # motor do usuario continua ligado

    def test_cancel_keeps_findings_when_results_file_already_exists(self):
        r = self.make(csv_text=CSV, delay=30, write_first=True)
        sid = self.new_search()
        r.start(sid)
        self.wait_state(sid, "searching")
        end = time.time() + 5
        while not os.path.exists(os.path.join(self.data, "searches", str(sid), "results.csv")) and time.time() < end:
            time.sleep(0.05)
        time.sleep(0.3)
        r.cancel(sid)
        r.join(15)
        s = self.store.get_search(sid)
        self.assertEqual((s["state"], s["added"]), ("cancelled", 5))
        self.assertEqual(self.store.finding_counts()["novo"], 5)

    def test_cancel_arriving_before_process_is_registered_still_stops_it(self):
        from unittest import mock
        import subprocess as sp
        r = self.make(csv_text=CSV, delay=30)
        sid = self.new_search()
        real = sp.Popen

        def popen_then_cancel(*a, **k):
            proc = real(*a, **k)
            if any("scrape.py" in str(x) for x in a[0]):
                r.cancel(sid)      # o cancelamento chega antes de o Runner guardar o processo
            return proc
        t0 = time.time()
        with mock.patch("leadpan.runner.subprocess.Popen", side_effect=popen_then_cancel):
            r.start(sid)
            r.join(20)
        self.assertLess(time.time() - t0, 15)
        self.assertEqual(self.store.get_search(sid)["state"], "cancelled")


    def test_cancel_deletes_only_new_jobs_even_if_kit_ignores_ctrl_c(self):
        r = self.make(csv_text=CSV, delay=30, ignore_sigint=True, job_id="22222222-3333-4444-5555-666666666666")
        with open(os.path.join(self.kit, "engine_state"), "w") as f:      # motor do usuario, ja ligado
            f.write("on")
        old = "99999999-aaaa-bbbb-cccc-dddddddddddd"
        with open(os.path.join(self.kit, "jobs.txt"), "w") as f:          # trabalho antigo do proprio usuario
            f.write(old + " ok 2026-01-01 outra busca\n")
        sid = self.new_search()
        r.start(sid)
        self.wait_state(sid, "searching")
        end = time.time() + 5
        while time.time() < end and read(os.path.join(self.kit, "jobs.txt")).count("\n") < 2:
            time.sleep(0.05)
        time.sleep(0.3)
        t0 = time.time()
        self.assertTrue(r.cancel(sid))
        r.join(20)
        self.assertLess(time.time() - t0, 15)                              # Ctrl+C ignorado: terminate depois de 4 s
        self.assertEqual(self.store.get_search(sid)["state"], "cancelled")
        self.assertEqual(read(os.path.join(self.kit, "deleted.txt")).split(), ["22222222-3333-4444-5555-666666666666"])
        self.assertIn(old, read(os.path.join(self.kit, "jobs.txt")))      # o trabalho do usuario nao foi tocado
        self.assertTrue(self.engine_on())


    def test_cancel_with_engine_started_by_leadpan_removes_new_job_and_keeps_old_ones(self):
        r = self.make(csv_text=CSV, delay=30, job_id="22222222-3333-4444-5555-666666666666")
        old = "99999999-aaaa-bbbb-cccc-dddddddddddd"
        with open(os.path.join(self.kit, "jobs.txt"), "w") as f:          # resto de buscas anteriores, em disco
            f.write(old + " ok 2026-01-01 busca antiga\n")
        sid = self.new_search()
        r.start(sid)
        self.wait_state(sid, "searching")
        end = time.time() + 5
        while time.time() < end and read(os.path.join(self.kit, "jobs.txt")).count("\n") < 2:
            time.sleep(0.05)
        time.sleep(0.3)
        r.cancel(sid)
        self.wait_state(sid, "cancelled", 15)
        self.assertFalse(self.engine_on())                                # o motor ja esta desligado quando o estado vira "cancelada"
        self.assertEqual(read(os.path.join(self.kit, "deleted.txt")).split(), ["22222222-3333-4444-5555-666666666666"])
        self.assertIn(old, read(os.path.join(self.kit, "jobs.txt")))


if __name__ == "__main__":
    unittest.main()
