import subprocess
import unittest

PRIVATE = [
    "private/x.json",
    "data/leadpan.db",
    "web-leads-backup-completo.json",
    "web-leads-backup.csv",
    "leadpan.db",
]


class GitignoreTest(unittest.TestCase):
    def test_private_paths_are_ignored(self):
        for path in PRIVATE:
            with self.subTest(path=path):
                r = subprocess.run(["git", "check-ignore", "-q", path])
                self.assertEqual(r.returncode, 0, f"{path} nao esta ignorado")


if __name__ == "__main__":
    unittest.main()
