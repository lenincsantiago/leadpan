import json
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


@unittest.skipUnless(shutil.which("node"), "node nao instalado")
class PhoneTest(unittest.TestCase):
    def run_js(self, expr):
        code = f"const P=require({json.dumps(os.path.join(WEB, 'phone.js'))});console.log(JSON.stringify({expr}))"
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_wa_number_cases(self):
        cases = [
            ("(11) 99999-0001", "55", "5511999990001"),
            ("5511999990001", "55", "5511999990001"),
            ("(011) 99999-0001", "55", "5511999990001"),
            ("(555) 555-0123", "1", "15555550123"),
            ("15555550123", "1", "15555550123"),
            ("+1 (619) 555-0123", "55", "16195550123"),
            ("+55 11 99999-0001", "1", "5511999990001"),
            ("0044 20 7946 0958", "55", "442079460958"),
            ("", "55", ""),
        ]
        for phone, cc, want in cases:
            with self.subTest(phone=phone, cc=cc):
                self.assertEqual(self.run_js(f"P.waNumber({json.dumps(phone)},{json.dumps(cc)})"), want)

    def test_can_whatsapp_cases(self):
        cases = [
            ("(11) 99999-0001", "55", True),
            ("(011) 99999-0001", "55", True),
            ("(11) 3333-4444", "55", False),
            ("+1 (619) 555-0123", "55", True),
            ("(555) 123-4567", "1", True),
            ("123", "1", False),
        ]
        for phone, cc, want in cases:
            with self.subTest(phone=phone, cc=cc):
                self.assertEqual(self.run_js(f"P.canWhatsapp({json.dumps(phone)},{json.dumps(cc)})"), want)


if __name__ == "__main__":
    unittest.main()
