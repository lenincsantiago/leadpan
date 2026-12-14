import contextlib
import io
import os
import socket
import tempfile
import unittest

from leadpan.__main__ import main, parse_args, prepare
from leadpan.db import Store


class CliTest(unittest.TestCase):
    def test_defaults(self):
        a = parse_args([])
        self.assertEqual((a.port, a.no_browser), (8765, False))

    def test_port_in_use_returns_1_with_message(self):
        s = socket.socket()
        self.addCleanup(s.close)
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(err):
            rc = main(["--port", str(port), "--no-browser", "--data-dir", tmp])
        self.assertEqual(rc, 1)
        self.assertIn(str(port), err.getvalue())

    def test_main_creates_backup_in_data_dir_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            Store(os.path.join(tmp, "leadpan.db")).upsert_leads([{"id": "1", "name": "Falso"}])
            srv = prepare(parse_args(["--port", "0", "--no-browser", "--data-dir", tmp]))
            srv.server_close()
            files = os.listdir(os.path.join(tmp, "backups"))
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].startswith("leadpan-") and files[0].endswith(".db"))

    def test_two_opens_same_day_make_one_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            Store(os.path.join(tmp, "leadpan.db")).upsert_leads([{"id": "1", "name": "Falso"}])
            prepare(parse_args(["--port", "0", "--no-browser", "--data-dir", tmp])).server_close()
            backups = os.path.join(tmp, "backups")
            first = os.listdir(backups)[0]
            earlier = first[:len("leadpan-YYYYMMDD-")] + "000000.db"   # mesma data, horario diferente
            os.rename(os.path.join(backups, first), os.path.join(backups, earlier))
            prepare(parse_args(["--port", "0", "--no-browser", "--data-dir", tmp])).server_close()
            self.assertEqual(os.listdir(backups), [earlier])

    def test_empty_db_makes_no_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            srv = prepare(parse_args(["--port", "0", "--no-browser", "--data-dir", tmp]))
            srv.server_close()
            self.assertFalse(os.path.exists(os.path.join(tmp, "backups")))

    def test_corrupt_db_returns_1_and_points_to_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "leadpan.db"), "wb") as f:
                f.write(b"isto nao e um banco sqlite" * 50)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = main(["--no-browser", "--port", "0", "--data-dir", tmp])
            self.assertEqual(rc, 1)
            self.assertIn("backups", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())

    def test_unusable_data_dir_blames_the_folder_not_the_port(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = os.path.join(tmp, "arquivo")
            open(blocker, "w").close()
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = main(["--no-browser", "--port", "0", "--data-dir", os.path.join(blocker, "sub")])
            self.assertEqual(rc, 1)
            self.assertIn("pasta de dados", err.getvalue())
            self.assertNotIn("porta", err.getvalue())

    def test_default_data_dir_is_next_to_the_project_not_the_cwd(self):
        from leadpan.__main__ import DEFAULT_DATA_DIR
        self.assertTrue(os.path.isabs(DEFAULT_DATA_DIR))
        self.assertEqual(parse_args([]).data_dir, DEFAULT_DATA_DIR)


if __name__ == "__main__":
    unittest.main()
