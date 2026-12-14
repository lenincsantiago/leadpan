import os
import unittest

from tests.personal_data import PUBLIC_PATHS, find_personal_data

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class NoPersonalDataTest(unittest.TestCase):
    def test_public_files_have_no_personal_data_patterns(self):
        only = list(PUBLIC_PATHS)
        if not os.path.isdir(os.path.join(ROOT, "tools")):   # so o repositorio privado tem tools/; na pasta publica o docs/ tambem vai
            only.append("docs")
        self.assertEqual(find_personal_data(ROOT, only=only), [])


if __name__ == "__main__":
    unittest.main()
