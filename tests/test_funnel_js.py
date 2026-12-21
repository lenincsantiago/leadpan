import json
import os
import shutil
import subprocess
import unittest

from leadpan.funnel import LEGACY_STAGES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "web", "js", "funnel.js")
FUNNEL = os.path.join(ROOT, "profiles", "funnel.json")


@unittest.skipUnless(shutil.which("node"), "node nao instalado")
class FunnelJsTest(unittest.TestCase):
    def js(self, expr):
        code = (
            "const fs=require('fs');"
            f"const S=require({json.dumps(JS)});"
            f"const F=JSON.parse(fs.readFileSync({json.dumps(FUNNEL)},'utf8'));"
            "const keys=f=>f.stages.map(s=>s.key);"
            f"console.log(JSON.stringify({expr}))"
        )
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_legacy_map_equals_python_map(self):
        self.assertEqual(self.js("S.LEGACY_STAGES"), LEGACY_STAGES)

    def test_stage_name_by_language_with_fallback(self):
        self.assertEqual(self.js("S.stageName(F,'prospecting','pt-BR')"), "Prospecção")
        self.assertEqual(self.js("S.stageName(F,'prospecting','en-US')"), "Prospecting")
        self.assertEqual(self.js("S.stageName(F,'prospecting','fr-FR')"), "Prospecção")
        self.assertEqual(self.js("S.stageName(F,'nao_existe','pt-BR')"), "nao_existe")
        self.assertEqual(self.js("S.stageByKey(F,'won').kind"), "won")
        self.assertIsNone(self.js("S.stageByKey(F,'x')"))

    def test_resolve_stage_by_key_legacy_name_and_localized_name(self):
        for text, key in [("won", "won"), ("Novo", "suspect"), ("Fazendo protótipo", "negotiation"),
                          ("contato inicial", "prospecting"), ("prospeccao", "prospecting"), ("Prospecção", "prospecting"),
                          ("WON", "won"), ("  Qualification ", "qualification"), ("Nutrição", "nurture"), ("Perdido", "lost")]:
            self.assertEqual(self.js(f"S.resolveStage(F,{json.dumps(text)})"), key, text)

    def test_resolve_unknown_is_null_and_coerce_goes_to_first(self):
        for text in ("Etapa X", "", None, 5):
            self.assertIsNone(self.js(f"S.resolveStage(F,{json.dumps(text)})"), text)
            self.assertEqual(self.js(f"S.coerceStatus(F,{json.dumps(text)})"), "suspect", text)

    def test_resolve_legacy_ignored_when_target_missing(self):
        self.assertIsNone(self.js("S.resolveStage(S.removeStage(F,'negotiation'),'Negociação')"))
        self.assertEqual(self.js("S.coerceStatus(S.removeStage(F,'negotiation'),'Negociação')"), "suspect")

    def test_kind_helpers_and_open_keys(self):
        self.assertEqual(self.js("['suspect','won','lost','nurture','zzz'].map(k=>S.kindOf(F,k))"), ["work", "won", "lost", "nurture", None])
        self.assertEqual(self.js("['suspect','won','lost','nurture','zzz'].map(k=>S.isOpenKey(F,k))"), [True, False, False, True, True])
        self.assertEqual(self.js("[S.firstKey(F),S.lastWorkKey(F),S.wonKey(F),S.lostKey(F)]"), ["suspect", "negotiation", "won", "lost"])

    def test_next_work_key(self):
        self.assertEqual(self.js("S.nextWorkKey(F,'suspect')"), "prospecting")
        self.assertIsNone(self.js("S.nextWorkKey(F,'negotiation')"))
        self.assertIsNone(self.js("S.nextWorkKey(F,'won')"))
        self.assertIsNone(self.js("S.nextWorkKey(F,'zzz')"))

    def test_sieve_keys_exclude_lost_and_nurture(self):
        self.assertEqual(self.js("S.sieveKeys(F)"), ["suspect", "prospecting", "qualification", "scheduling", "negotiation", "won"])

    def test_add_stage_generates_free_key_and_respects_max(self):
        r = self.js("keys(S.addStage(F,'Minha etapa'))")
        self.assertEqual(r, ["suspect", "prospecting", "qualification", "scheduling", "negotiation", "etapa_1", "won", "lost", "nurture"])
        r = self.js("(()=>{let f=S.addStage(F,'A');f=S.addStage(f,'B');return[keys(f),f.stages.find(s=>s.key==='etapa_2').name]})()")
        self.assertIn("etapa_2", r[0])
        self.assertEqual(r[1], {"pt-BR": "B", "en-US": "B"})
        self.assertEqual(self.js("S.addStage(S.addStage(S.addStage(F,'A'),'B'),'C').stages.filter(s=>s.kind==='work').length"), 8)
        self.assertEqual(self.js("(()=>{let f=F;for(let i=0;i<5;i++)f=S.addStage(f,'x');return f.stages.filter(s=>s.kind==='work').length})()"), 8)

    def test_add_stage_avoids_keys_already_used_by_the_saved_funnel(self):
        r = self.js("(()=>{const saved=S.addStage(F,'Demo');const draft=S.removeStage(saved,'etapa_1');"
                    "return keys(S.addStage(draft,'Nova',keys(saved)))})()")
        self.assertIn("etapa_2", r)
        self.assertNotIn("etapa_1", r)

    def test_remove_stage_keeps_min_3_and_only_work(self):
        self.assertEqual(self.js("keys(S.removeStage(F,'qualification'))"),
                         ["suspect", "prospecting", "scheduling", "negotiation", "won", "lost", "nurture"])
        self.assertEqual(self.js("keys(S.removeStage(F,'won'))"), self.js("keys(F)"))
        self.assertEqual(self.js("keys(S.removeStage(S.removeStage(S.removeStage(F,'suspect'),'prospecting'),'qualification'))"),
                         ["qualification", "scheduling", "negotiation", "won", "lost", "nurture"])

    def test_move_stage_only_among_work(self):
        self.assertEqual(self.js("keys(S.moveStage(F,'prospecting',1))")[:3], ["suspect", "qualification", "prospecting"])
        self.assertEqual(self.js("keys(S.moveStage(F,'prospecting',-1))")[:2], ["prospecting", "suspect"])
        self.assertEqual(self.js("keys(S.moveStage(F,'suspect',-1))"), self.js("keys(F)"))
        self.assertEqual(self.js("keys(S.moveStage(F,'negotiation',1))"), self.js("keys(F)"))
        self.assertEqual(self.js("keys(S.moveStage(F,'won',-1))"), self.js("keys(F)"))

    def test_neighbor_key_prefers_previous_work_stage(self):
        keep = "['suspect','qualification','scheduling','negotiation','won','lost','nurture']"
        self.assertEqual(self.js(f"S.neighborKey(F,{keep},'prospecting')"), "suspect")
        self.assertEqual(self.js("S.neighborKey(F,['prospecting','won','lost'],'suspect')"), "prospecting")
        self.assertEqual(self.js("S.neighborKey(F,['won','lost'],'suspect')"), "won")
        self.assertEqual(self.js("S.neighborKey(F,['suspect','won'],'negotiation')"), "suspect")
        self.assertEqual(self.js("S.neighborKey(F,[],'suspect')"), "")

    def test_suggest_stage_key_targets_and_guards(self):
        k = lambda stage, cur, f="F": self.js(f"S.suggestStageKey({f},'{stage}','{cur}')")
        self.assertEqual(k("advance", "suspect"), "prospecting")
        self.assertIsNone(k("advance", "negotiation"))               # ultima etapa de trabalho
        self.assertIsNone(k("advance", "won"))
        self.assertEqual(k("first", "nurture"), "suspect")
        self.assertEqual(k("lost", "qualification"), "lost")
        self.assertIsNone(k("lost", "won"))                           # nao reabre lead ganho
        self.assertEqual(k("nurture", "qualification"), "nurture")
        self.assertIsNone(k("nurture", "nurture"))                    # ja la
        self.assertIsNone(k("nurture", "qualification", "{stages:F.stages.filter(s=>s.kind!=='nurture')}"))  # funil sem Nutricao
        self.assertIsNone(k("nada", "suspect"))

    def test_set_entry_task_helper(self):
        got = self.js("(()=>{const g=S.setEntryTask(F,'suspect',{type:'email',days:3});return{e:g.stages[0].entryTask,orig:F.stages[0].entryTask}})()")
        self.assertEqual(got["e"], {"type": "email", "days": 3})
        self.assertNotEqual(got["orig"], got["e"])                                       # nao muda o original
        self.assertNotIn("entryTask", self.js("S.setEntryTask(F,'suspect',null).stages[0]"))
        self.assertEqual(self.js("S.setEntryTask(F,'won',{type:'call',days:1})"), self.js("F"))   # etapa final: ignora
        self.assertEqual(self.js("S.setEntryTask(F,'nao_existe',{type:'call',days:1})"), self.js("F"))

    def test_rename_and_no_mutation_of_input(self):
        r = self.js("(()=>{const before=JSON.stringify(F);const g=S.renameStage(F,'suspect','en-US','Cold list');"
                    "S.addStage(F,'x');S.removeStage(F,'suspect');S.moveStage(F,'prospecting',1);"
                    "return[g.stages[0].name,JSON.stringify(F)===before]})()")
        self.assertEqual(r, [{"pt-BR": "Suspect", "en-US": "Cold list"}, True])


if __name__ == "__main__":
    unittest.main()
