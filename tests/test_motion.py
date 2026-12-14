import json
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


@unittest.skipUnless(shutil.which("node"), "node nao instalado")
class MotionTest(unittest.TestCase):
    def js(self, expr):
        code = f"const M=require({json.dumps(os.path.join(WEB, 'js', 'motion.js'))});console.log(JSON.stringify({expr}))"
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_stagger_delay_caps(self):
        self.assertEqual(self.js("[M.staggerDelay(0),M.staggerDelay(3),M.staggerDelay(50)]"), [0, 120, 400])
        self.assertEqual(self.js("M.staggerDelay(2,100,150)"), 150)
        self.assertEqual(self.js("M.staggerDelay(-5)"), 0)

    def test_ease_out_cubic_bounds_and_monotonic(self):
        self.assertEqual(self.js("[M.easeOutCubic(0),M.easeOutCubic(1),M.easeOutCubic(-3),M.easeOutCubic(9)]"), [0, 1, 0, 1])
        vals = self.js("Array.from({length:11},(_, i)=>M.easeOutCubic(i/10))")
        self.assertEqual(vals, sorted(vals))
        self.assertGreater(vals[5], 0.5)  # desacelera: passa da metade antes da metade do tempo

    def test_count_up_value_ends_exact_and_clamps(self):
        self.assertEqual(self.js("[M.countUpValue(0,100,0),M.countUpValue(0,100,1),M.countUpValue(0,100,2),M.countUpValue(0,100,-1)]"), [0, 100, 100, 0])
        self.assertEqual(self.js("[M.countUpValue(10,4,1),M.countUpValue(10,4,0)]"), [4, 10])
        mid = self.js("M.countUpValue(0,100,0.5)")
        self.assertTrue(isinstance(mid, int) and 0 < mid < 100)

    def test_exports_dom_helpers(self):
        names = self.js("Object.keys(M).sort()")
        for n in ["countUp", "glintOnce", "prefersReduced", "reveal", "settle", "viewEnter"]:
            self.assertIn(n, names)


if __name__ == "__main__":
    unittest.main()
