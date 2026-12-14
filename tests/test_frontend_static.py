import os
import re
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def app():
    with open(os.path.join(WEB, "app.js"), encoding="utf-8") as f:
        return f.read()


class FrontendStaticTest(unittest.TestCase):
    """Guardas baratas para regressoes que o navegador mostrou (o app.js nao roda no node)."""

    def test_normalize_keeps_place_id_and_cid(self):
        src = app()
        body = src[src.index("function normalize("):src.index("function normalize(") + 3000]
        self.assertIn("placeId:pick('placeId')", body)
        self.assertIn("cid:pick('cid')", body)

    def test_lead_tabs_do_not_capture_findings_tabs(self):
        src = app()
        self.assertNotIn("querySelectorAll('.tab')", src)
        self.assertIn("querySelectorAll('.tab[data-tab]')", src)

    def test_findings_tabs_have_keyboard_arrows(self):
        self.assertRegex(app(), r"data-ftab[\s\S]{0,400}ArrowRight")

    def test_polling_patches_progress_instead_of_rebuilding_the_card(self):
        src = app()
        self.assertIn("function patchSearchProgress", src)
        self.assertRegex(src, r"async function pollSearch[\s\S]{0,900}patchSearchProgress")

    def test_no_fixed_timezone_in_app(self):
        for root, _, files in os.walk(WEB):
            for name in files:
                if name.endswith((".js", ".html")):
                    with open(os.path.join(root, name), encoding="utf-8") as f:
                        self.assertNotIn("America/Sao_Paulo", f.read(), name)

    def test_sale_model_select_exists(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        m = re.search(r'<select id="saleModel"[^>]*>(.*?)</select>', html, re.S)
        self.assertIsNotNone(m)
        self.assertIn('value="once"', m.group(1))
        self.assertIn('value="recurring"', m.group(1))

    def test_app_has_no_fixed_messages_or_weights(self):
        src = app()
        for needle in ("const MESSAGES", "const SEGMENTS", "const NUGGET_MIN=", "const MAINTENANCE", "const NEXT_STEP="):
            self.assertNotIn(needle, src)

    def test_profile_script_loads_before_app(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertLess(html.index("js/profile.js"), html.index('src="app.js"'))

    def test_onboarding_dialog_has_five_steps(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertEqual(len(re.findall(r"data-onboarding-step=", html)), 5)
        self.assertIn('id="onboarding"', html)

    def test_onboarding_fields_exist(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        for i in ("obName", "obBusiness", "obPreset", "obSells", "obGoal", "obCity", "obNext", "obBack", "obSkip", "obCancel", "obError"):
            self.assertIn(f'id="{i}"', html, i)

    def test_onboarding_has_no_escape_and_keeps_tab_inside(self):
        src = app()
        self.assertIn("'importReview','onboarding'", src)
        self.assertNotIn("closeOnboarding", src)

    def test_onboarding_opens_only_when_there_is_no_profile(self):
        src = app()
        self.assertIn("needsOnboarding", src)
        self.assertRegex(src, r"if\(needsOnboarding\)openOnboarding\(\)")

    def test_profile_card_fields_exist(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        ids = ["pfName", "pfBusiness", "pfCity", "pfGoal", "pfSells", "pfMessageLang", "pfNugget", "pfTypes", "pfSave", "pfError", "profileForm"]
        ids += [f"pfSignal-{k}" for k in ("noWebsite", "poorSite", "lowRating", "manyReviews", "hasEmail")]
        ids += [f"pfCadence-{k}" for k in ("first", "offer", "follow_up", "last", "proposal")]
        ids += [f"pfField-{k}" for k in ("siteStatus", "siteCost", "packageName", "monthlyRevenue", "noSiteCard")]
        for i in ids:
            self.assertIn(f'id="{i}"', html, i)

    def test_profile_card_in_config_section(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        config = html[html.index('<section data-view="config">'):]
        config = config[:config.index("</section>")]
        self.assertIn('id="profileCard"', config)

    def test_site_fields_can_be_hidden_by_profile(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('class="site-only"', html)
        self.assertIn('id="siteFilter" class="site-only"', html)
        with open(os.path.join(WEB, "css", "screens.css"), encoding="utf-8") as f:
            self.assertIn(".hide-site .site-only", f.read())
        src = app()
        self.assertIn("function applyFields", src)
        self.assertRegex(src, r"function render\(\)\{\s*applyFields\(\)")
        self.assertEqual(src.count("siteClass(l.siteStatus)"), src.count("site-only"), "todo selo de site precisa da classe site-only")

    def test_text_editor_container_and_buttons_exist(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        for i in ("pfMessages", "pfTextLang", "pfRestore", "pfRedo"):
            self.assertIn(f'id="{i}"', html, i)

    def test_profile_texts_are_never_injected_as_html(self):
        src = app()
        body = src[src.index("function renderProfileTexts"):]
        body = body[:body.index("\n}\n")]
        self.assertIn(".value=", body)
        self.assertNotRegex(body, r"innerHTML\s*=[^;]*variant\.text")
        self.assertNotRegex(body, r"\$\{[^}]*\.text[^}]*\}")

    def test_search_type_select_exists_inside_buscar(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        buscar = html[html.index('id="viewBuscar"'):html.index('id="viewAchados"')]
        self.assertIn('id="searchType"', buscar)

    def test_clients_goal_card_exists_in_dashboard(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        painel = html[html.index('<section data-view="painel">'):html.index('<section data-view="leads funil"')]
        self.assertIn('id="clientsGoalCard"', painel)

    def test_search_is_prefilled_when_entering_buscar(self):
        self.assertRegex(app(), r"route==='buscar'\)\{prefillSearch\(\)")

    def test_switching_branch_in_redo_asks_confirmation(self):
        self.assertRegex(app(), r"obMode==='redo'&&!keep[\s\S]{0,300}askConfirm")

    def test_redo_keeps_message_language(self):
        self.assertIn("messageLang:obMode==='redo'", app())

    def test_unsaved_profile_edits_survive_navigation(self):
        src = app()
        self.assertIn("function renderProfileCard(force)", src)
        self.assertIn("pfDirty", src)
        self.assertRegex(src, r"function renderProfileCard\(force\)\{\s*if\(pfDirty&&!force\)return")

    def test_site_tab_and_filter_follow_profile(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('class="tab site-only" role="tab" data-tab="semsite"', html)
        self.assertRegex(app(), r"function applyFields[\s\S]{0,900}\$\('siteFilter'\)\.value=''")

    def test_message_context_uses_message_language(self):
        src = app()
        self.assertIn("messageContext(profile.messageLang", src)
        self.assertNotIn("monthly:monthly?t(", src)


if __name__ == "__main__":
    unittest.main()
