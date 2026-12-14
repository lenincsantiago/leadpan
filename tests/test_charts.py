import json
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
STAGES = ["Novo", "Contato inicial", "Conversa iniciada", "Fazendo protótipo", "Proposta enviada", "Negociação", "Fechado", "Perdido"]


def leads(*statuses):
    return [{"id": str(i), "status": s} for i, s in enumerate(statuses)]


@unittest.skipUnless(shutil.which("node"), "node nao instalado")
class SieveTest(unittest.TestCase):
    def sieve(self, ls):
        code = (f"const C=require({json.dumps(os.path.join(WEB, 'js', 'charts.js'))});"
                f"console.log(JSON.stringify(C.sieveModel({json.dumps(ls)},{json.dumps(STAGES)})))")
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_sieve_model_counts_reached(self):
        m = self.sieve(leads("Novo", "Novo", "Contato inicial", "Negociação", "Fechado"))
        self.assertEqual([x["stage"] for x in m], STAGES[:7])
        self.assertEqual([x["count"] for x in m], [2, 1, 0, 0, 0, 1, 1])
        self.assertEqual([x["reached"] for x in m], [5, 3, 2, 2, 2, 2, 1])

    def test_sieve_first_stage_is_100_and_widths(self):
        m = self.sieve(leads("Novo", "Novo", "Contato inicial", "Negociação", "Fechado"))
        self.assertEqual(m[0]["widthPct"], 100)
        self.assertEqual(m[0]["passPct"], 100)
        self.assertEqual([x["widthPct"] for x in m], [100, 60, 40, 40, 40, 40, 20])

    def test_sieve_pass_pct_and_zero_division(self):
        m = self.sieve(leads("Novo", "Contato inicial", "Fechado"))
        self.assertEqual([x["passPct"] for x in m], [100, 67, 50, 100, 100, 100, 100])
        m = self.sieve(leads("Novo", "Fechado"))
        self.assertEqual(m[1]["reached"], 1)
        only = self.sieve(leads("Fechado"))
        self.assertEqual([x["reached"] for x in only], [1, 1, 1, 1, 1, 1, 1])

    def test_sieve_ignores_lost_and_unknown_stages(self):
        m = self.sieve(leads("Novo", "Perdido", "Etapa Inventada", "Contato inicial"))
        self.assertEqual([x["reached"] for x in m][:3], [2, 1, 0])
        self.assertTrue(all(x["stage"] != "Perdido" for x in m))

    def test_empty_leads_all_zero(self):
        m = self.sieve([])
        self.assertEqual(len(m), 7)
        for x in m:
            self.assertEqual((x["count"], x["reached"], x["widthPct"], x["passPct"]), (0, 0, 0, 0))

    def test_lead_without_status_does_not_break(self):
        m = self.sieve([{"id": "1"}, {"id": "2", "status": None}, {"id": "3", "status": "Novo"}])
        self.assertEqual(m[0]["reached"], 1)


if __name__ == "__main__":
    unittest.main()
