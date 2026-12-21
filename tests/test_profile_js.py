import copy
import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "web", "js", "profile.js")
PROFILES = os.path.join(ROOT, "profiles")
ENV = {"today": "2026-12-14", "isOpen": True, "inProposal": ["negotiation"]}


def old_score(l, env=ENV):
    """A fórmula que o app.js tinha antes do perfil (Fase 3)."""
    if not env["isOpen"]:
        return 0
    n = 0
    if l.get("siteStatus") == "SEM_SITE":
        n += 35
    elif l.get("siteStatus") == "SITE_RUIM":
        n += 25
    if l.get("temperature") == "QUENTE":
        n += 25
    elif l.get("temperature") == "MORNO":
        n += 12
    if l.get("followUpDate") and l["followUpDate"] <= env["today"]:
        n += 15
    if l.get("status") in env["inProposal"]:
        n += 15
    if any(h.get("type") == "Resposta recebida" for h in l.get("history", [])):
        n += 10
    if float(l.get("value") or 0) >= 1500:
        n += 8
    return min(100, n)


@unittest.skipUnless(shutil.which("node"), "node nao instalado")
class ProfileJsTest(unittest.TestCase):
    def js(self, expr):
        code = (
            "const fs=require('fs'),path=require('path');"
            f"const S=require({json.dumps(JS)});"
            f"const rd=f=>JSON.parse(fs.readFileSync(path.join({json.dumps(PROFILES)},f),'utf8'));"
            "const sites=rd('sites.json'),b2b=rd('b2b.json'),blank=rd('blank.json'),CAT=rd('client-types.json');"
            f"const ENV={json.dumps(ENV)};"
            f"console.log(JSON.stringify({expr}))"
        )
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    # ---- pontuação
    def test_score_matches_old_formula_for_sites_profile(self):
        leads = [
            {}, {"siteStatus": "SEM_SITE"}, {"siteStatus": "SITE_RUIM", "temperature": "QUENTE"},
            {"siteStatus": "TEM_SITE", "temperature": "MORNO", "value": "1500"},
            {"siteStatus": "SEM_SITE", "temperature": "QUENTE", "followUpDate": "2026-12-01", "status": "negotiation",
             "history": [{"type": "Resposta recebida"}], "value": 2000},
            {"followUpDate": "2026-12-14"}, {"followUpDate": "2026-12-15"}, {"status": "negotiation"},
            {"history": [{"type": "WhatsApp enviado"}]}, {"value": "1499.99"},
            {"siteStatus": "SEM_SITE", "googleRating": 2.1, "googleReviews": 500, "email": "a@falso.test"},
            {"siteStatus": "SITE_RUIM", "temperature": "QUENTE", "followUpDate": "2026-01-01", "status": "negotiation", "history": [{"type": "Resposta recebida"}], "value": 9999},
        ]
        got = self.js(f"{json.dumps(leads)}.map(l=>S.scoreLead(sites,l,ENV))")
        self.assertEqual(got, [old_score(l) for l in leads])
        self.assertEqual(got[4], 100)

    def test_closed_lead_scores_zero(self):
        env = dict(ENV, isOpen=False)
        self.assertEqual(self.js(f"S.scoreLead(sites,{{siteStatus:'SEM_SITE'}},{json.dumps(env)})"), 0)

    def test_b2b_scores_reviews_and_email(self):
        lead = {"siteStatus": "SEM_SITE", "googleReviews": 150, "email": "a@falso.test"}
        self.assertEqual(self.js(f"S.scoreLead(b2b,{json.dumps(lead)},ENV)"), 45)
        self.assertEqual(self.js("S.scoreLead(b2b,{googleReviews:99},ENV)"), 0)

    def test_low_rating_signal_uses_profile_weight(self):
        p = "Object.assign({},sites,{signals:Object.assign({},sites.signals,{lowRating:7})})"
        self.assertEqual(self.js(f"S.scoreLead({p},{{googleRating:3.5}},ENV)"), 7)
        self.assertEqual(self.js(f"S.scoreLead({p},{{googleRating:0}},ENV)"), 0)
        self.assertEqual(self.js(f"S.scoreLead({p},{{googleRating:4}},ENV)"), 0)

    # ---- tipo de cliente
    def test_pick_type_ignores_accents_and_case(self):
        cases = {"Clínica Odontológica": "dentists", "CLÍNICA MÉDICA": "clinics", "Agência de Turismo": "travel",
                 "Pet Shop": "pets", "Padaria": "restaurants", "Escritório de Advocacia": "lawyers", "Law Firm": "lawyers"}
        for niche, want in cases.items():
            with self.subTest(niche=niche):
                self.assertEqual(self.js(f"(S.pickType(CAT,{json.dumps(niche)})||{{}}).id"), want)

    def test_pick_type_unknown_is_null(self):
        for niche in ("xyz", "", None):
            self.assertIsNone(self.js(f"S.pickType(CAT,{json.dumps(niche)})"))

    # ---- mensagens
    def msg(self, kind, lead, ctx=None, profile="sites"):
        ctx = {"n": "Empresa Falsa"} if ctx is None else ctx
        return self.js(f"S.renderMessage({profile},CAT,{json.dumps(kind)},{json.dumps(lead)},{json.dumps(ctx)})")

    def test_message_uses_first_matching_variant(self):
        none = self.msg("offer", {"siteStatus": "SEM_SITE", "niche": "Restaurante"})
        has = self.msg("offer", {"siteStatus": "TEM_SITE", "niche": "Restaurante"})
        self.assertIn("ainda não tem um site", none)
        self.assertIn("Vi o site da Empresa Falsa", has)
        self.assertIn("Cardápio só em PDF", none)

    def test_formal_type_changes_variant(self):
        formal = self.msg("offer", {"siteStatus": "SEM_SITE", "niche": "Advogado"})
        normal = self.msg("offer", {"siteStatus": "SEM_SITE", "niche": "Padaria"})
        self.assertIn("modernos e rápidos", formal)
        self.assertNotIn("animação", formal)
        self.assertIn("com animação", normal)

    def test_unknown_niche_uses_default_pain(self):
        self.assertIn("Hoje o cliente pesquisa e compara pelo celular", self.msg("offer", {"siteStatus": "SEM_SITE", "niche": "xyz"}))

    def test_praise_only_with_rating_4_or_more(self):
        ctx = {"n": "Empresa Falsa", "rating": "4,7"}
        good = self.msg("first", {"googleRating": 4.7, "googleReviews": 120}, ctx)
        self.assertIn("nota 4,7 no Google com 120 avaliações", good)
        self.assertNotIn("parabéns", self.msg("first", {"googleRating": 3.9, "googleReviews": 120}))
        no_reviews = self.msg("first", {"googleRating": 5}, {"n": "Empresa Falsa", "rating": "5,0"})
        self.assertIn("nota 5,0 no Google, parabéns", no_reviews)

    def test_no_praise_no_rating_no_exception(self):
        for kind in ("first", "offer", "follow_up", "last", "proposal"):
            for profile in ("sites", "b2b", "blank"):
                with self.subTest(kind=kind, profile=profile):
                    text = self.msg(kind, {}, {"n": ""}, profile)
                    self.assertIsInstance(text, str)
                    self.assertNotIn("{", text)
                    self.assertNotIn("  ", text)

    def test_lead_name_with_placeholder_is_not_expanded(self):
        p = "Object.assign({},sites,{me:'Pessoa Falsa'})"
        for name in ("{me}", "{pain}", "{n}", "{praise}"):
            with self.subTest(name=name):
                text = self.js(f"S.renderMessage({p},CAT,'first',{{}},{json.dumps({'n': name})})")
                self.assertIn(f"com a {name} por", text)
                self.assertIn("Aqui é Pessoa Falsa", text)

    def test_empty_business_leaves_no_stray_comma(self):
        p = "Object.assign({},sites,{me:'Pessoa Falsa',business:''})"
        text = self.js(f"S.renderMessage({p},CAT,'first',{{}},{{n:'Empresa Falsa'}})")
        self.assertIn("Aqui é Pessoa Falsa. Tentei", text)
        p2 = "Object.assign({},sites,{me:'Pessoa Falsa',business:'Negócio Falso'})"
        self.assertIn("Aqui é Pessoa Falsa, Negócio Falso. Tentei", self.js(f"S.renderMessage({p2},CAT,'first',{{}},{{n:'X'}})"))

    def test_unknown_kind_falls_back_to_first(self):
        self.assertEqual(self.msg("xyz", {}), self.msg("first", {}))

    def test_message_language_follows_profile_and_ctx(self):
        self.assertIn("Aqui é", self.msg("first", {}))
        en = self.msg("first", {}, {"n": "Empresa Falsa", "lang": "en-US"})
        self.assertIn("I tried calling", en)
        p = "Object.assign({},sites,{messageLang:'en-US'})"
        self.assertIn("I tried calling", self.js(f"S.renderMessage({p},CAT,'first',{{}},{{n:'X'}})"))

    def test_proposal_recurring_vs_once(self):
        ctx = {"n": "Empresa Falsa", "value": "R$ 1.000,00", "monthly": "R$ 100,00", "deadline": "10 dias úteis"}
        rec = self.js(f"S.renderProposal(sites,CAT,{{saleModel:'recurring',siteStatus:'SEM_SITE'}},{json.dumps(ctx)})")
        once = self.js(f"S.renderProposal(sites,CAT,{{saleModel:'once',siteStatus:'TEM_SITE'}},{json.dumps(ctx)})")
        self.assertIn("assinatura", rec)
        self.assertIn("R$ 100,00", rec)
        self.assertNotIn("R$ 1.000,00", rec)
        self.assertIn("Criação do site: R$ 1.000,00", once)
        self.assertIn("10 dias úteis", once)
        self.assertIn("Enquanto a Empresa Falsa não tem site", rec)
        self.assertIn("Enquanto o site da Empresa Falsa não melhora", once)
        self.assertIn("\n", once)

    def test_html_in_profile_text_is_returned_unchanged(self):
        p = "Object.assign({},sites,{messages:Object.assign({},sites.messages,{last:{'pt-BR':[{text:'<b>oi</b> {n}'}],'en-US':[{text:'x'}]}})})"
        self.assertEqual(self.js(f"S.renderMessage({p},CAT,'last',{{}},{{n:'X'}})"), "<b>oi</b> X")

    # ---- modelo de venda, busca e perfil
    def test_sale_model_default_and_override(self):
        self.assertEqual(self.js("S.saleModelOf({},sites)"), "once")
        self.assertEqual(self.js("S.saleModelOf({},b2b)"), "recurring")
        self.assertEqual(self.js("S.saleModelOf({saleModel:'recurring'},sites)"), "recurring")
        self.assertEqual(self.js("S.saleModelOf({saleModel:'lixo'},sites)"), "once")

    def test_search_keyword_per_language(self):
        self.assertEqual(self.js("S.searchKeyword(CAT,'restaurants','pt-BR')"), "restaurantes")
        self.assertEqual(self.js("S.searchKeyword(CAT,'restaurants','en-US')"), "restaurants")
        self.assertEqual(self.js("S.searchKeyword(CAT,'nao-existe','pt-BR')"), "")

    def test_build_profile_applies_answers_and_does_not_mutate_preset(self):
        answers = {"me": "Pessoa Falsa", "business": "Negócio Falso", "sells": "recurring", "goalPerMonth": "5",
                   "city": "Cidade Falsa", "messageLang": "en-US"}
        out = self.js(f"(()=>{{const before=JSON.stringify(sites);const p=S.buildProfile(sites,{json.dumps(answers)});return {{p,same:before===JSON.stringify(sites)}}}})()")
        p = out["p"]
        self.assertTrue(out["same"])
        self.assertEqual((p["me"], p["business"], p["city"], p["sells"], p["goalPerMonth"], p["messageLang"]),
                         ("Pessoa Falsa", "Negócio Falso", "Cidade Falsa", "recurring", 5, "en-US"))
        self.assertEqual((p["id"], p["baseId"], p["baseVersion"]), ("sites", "sites", 1))
        self.assertEqual(p["signals"]["noWebsite"], 35)

    def test_build_profile_ignores_garbage_answers(self):
        answers = {"me": "A", "business": "", "sells": "x", "goalPerMonth": "abc", "city": "", "messageLang": "fr-FR"}
        p = self.js(f"S.buildProfile(sites,{json.dumps(answers)})")
        self.assertEqual((p["sells"], p["goalPerMonth"], p["messageLang"]), ("once", 0, "pt-BR"))

    def test_migrate_sale_model(self):
        leads = [{"id": 1, "packageName": "Assinatura (sem taxa de criação)"}, {"id": 2, "packageName": "Site próprio + manutenção"},
                 {"id": 3}, {"id": 4, "packageName": "Assinatura", "saleModel": "once"}, {"id": 5, "packageName": "Monthly Subscription"}]
        out = self.js(f"(()=>{{const L={json.dumps(leads)};const n=S.migrateSaleModel(L);const n2=S.migrateSaleModel(L);return {{n,n2,L}}}})()")
        self.assertEqual((out["n"], out["n2"]), (2, 0))
        by = {l["id"]: l for l in out["L"]}
        self.assertEqual(by[1]["saleModel"], "recurring")
        self.assertEqual(by[5]["saleModel"], "recurring")
        self.assertNotIn("saleModel", by[2])
        self.assertNotIn("saleModel", by[3])
        self.assertEqual(by[4]["saleModel"], "once")

    def test_onboarding_problem(self):
        cases = [(1, {"me": ""}, "name"), (1, {"me": "   "}, "name"), (1, {"me": "Pessoa Falsa"}, ""),
                 (4, {"goalPerMonth": ""}, ""), (4, {"goalPerMonth": "5"}, ""), (4, {"goalPerMonth": "abc"}, "goal"),
                 (4, {"goalPerMonth": "-2"}, "goal"), (4, {"goalPerMonth": "2,5"}, "goal"), (4, {"goalPerMonth": "1000000"}, "goal"),
                 (2, {}, ""), (5, {"city": "x" * 200}, "city"), (5, {"city": "{x}"}, "city"), (5, {"city": "Cidade Falsa"}, "")]
        for step, values, want in cases:
            with self.subTest(step=step, values=values):
                self.assertEqual(self.js(f"S.onboardingProblem({step},{json.dumps(values)})"), want)

    def test_restore_keeps_personal_answers(self):
        code = ("(()=>{const cur=JSON.parse(JSON.stringify(sites));cur.me='Pessoa Falsa';cur.business='Negócio Falso';cur.city='Cidade Falsa';"
                "cur.goalPerMonth=4;cur.messageLang='en-US';cur.signals.noWebsite=1;cur.messages.first['pt-BR'][0].text='editado';cur.fields.siteCost=false;"
                "const before=JSON.stringify(sites);const out=S.restoreProfile(sites,cur);return {out,same:before===JSON.stringify(sites)}})()")
        res = self.js(code)
        out = res["out"]
        self.assertTrue(res["same"])
        self.assertEqual((out["me"], out["business"], out["city"], out["goalPerMonth"], out["messageLang"]),
                         ("Pessoa Falsa", "Negócio Falso", "Cidade Falsa", 4, "en-US"))
        self.assertEqual(out["signals"]["noWebsite"], 35)
        self.assertTrue(out["fields"]["siteCost"])
        self.assertNotEqual(out["messages"]["first"]["pt-BR"][0]["text"], "editado")
        self.assertEqual((out["baseId"], out["baseVersion"]), ("sites", 1))

    def test_parse_profile_error(self):
        cases = {"messages.last.pt-BR[0].text: marcador desconhecido {hack}": {"where": "last", "why": "marcador desconhecido {hack}"},
                 "proposal.en-US[2].text: texto maior que 4000 caracteres": {"where": "proposal", "why": "texto maior que 4000 caracteres"},
                 "signals.hasEmail: esperado um número inteiro de 0 a 40": {"where": "", "why": "signals.hasEmail: esperado um número inteiro de 0 a 40"},
                 "": {"where": "", "why": ""}}
        for detail, want in cases.items():
            with self.subTest(detail=detail):
                self.assertEqual(self.js(f"S.parseProfileError({json.dumps(detail)})"), want)

    def test_type_options_follow_profile_and_language(self):
        en = self.js("S.typeOptions(sites,CAT,'en-US')")
        self.assertEqual(len(en), 13)
        self.assertEqual(en[0], {"id": "dentists", "name": "Dentists"})
        self.assertEqual(self.js("S.typeOptions(sites,CAT,'pt-BR')")[3]["name"], "Restaurantes e lanchonetes")
        self.assertEqual(self.js("S.typeOptions(blank,CAT,'pt-BR')"), [])
        self.assertEqual([o["id"] for o in self.js("S.typeOptions(b2b,CAT,'pt-BR')")], ["restaurants", "clinics", "dentists", "schools", "gyms", "hotels"])

    def test_type_options_skip_unknown_ids(self):
        p = "Object.assign({},sites,{clientTypes:['dentists','sumiu']})"
        self.assertEqual([o["id"] for o in self.js(f"S.typeOptions({p},CAT,'pt-BR')")], ["dentists"])

    def test_closed_this_month(self):
        leads = [{"status": "won", "closedDate": "2026-12-03"}, {"status": "won", "closedDate": "2026-12-30"},
                 {"status": "won", "closedDate": "2026-11-30"}, {"status": "won"}, {"status": "lost", "closedDate": "2026-12-05"},
                 {"status": "suspect", "closedDate": "2026-12-05"}]
        self.assertEqual(self.js(f"S.closedThisMonth({json.dumps(leads)},'2026-12','won')"), 2)
        self.assertEqual(self.js("S.closedThisMonth([],'2026-12','won')"), 0)
        self.assertEqual(self.js(f"S.closedThisMonth({json.dumps(leads)},'2026-12','ganho_x')"), 0)

    def test_message_context_follows_message_language(self):
        en_empty = self.js("S.messageContext('en-US',{name:'',value:0,monthly:0,days:0,rating:0})")
        self.assertEqual(en_empty, {"lang": "en-US", "n": "your company", "value": "[set the amount]", "monthly": "[set the monthly fee]",
                                    "deadline": "[set the deadline]", "rating": ""})
        pt = self.js("S.messageContext('pt-BR',{name:' Empresa Falsa ',value:1000,monthly:100,days:10,rating:4.7})")
        self.assertEqual(pt["n"], "Empresa Falsa")
        self.assertIn("R$", pt["value"])
        self.assertIn("1.000,00", pt["value"])
        self.assertTrue(pt["monthly"].endswith("por mês") and "100,00" in pt["monthly"])
        self.assertEqual((pt["deadline"], pt["rating"]), ("até 10 dias úteis", "4,7"))
        en = self.js("S.messageContext('en-US',{name:'X',value:1000,monthly:100,days:10,rating:4.7})")
        self.assertEqual((en["value"], en["monthly"], en["deadline"], en["rating"]),
                         ("$1,000.00", "$100.00 per month", "within 10 business days", "4.7"))
        self.assertEqual(self.js("S.messageContext('fr-FR',{}).lang"), "pt-BR")
        self.assertEqual(self.js("S.messageContext('pt-BR',{rating:9}).rating"), "")


if __name__ == "__main__":
    unittest.main()
