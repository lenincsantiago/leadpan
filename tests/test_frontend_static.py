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
        body = src[src.index("function normalize("):src.index("function normalize(") + 4000]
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

    def test_funnel_script_loads_before_app(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertLess(html.index("js/funnel.js"), html.index('src="app.js"'))

    def test_app_has_no_hardcoded_stage_names(self):
        src = app()
        for needle in ("const STAGES", "const CLOSED", "const IN_PROPOSAL", "STAGES.", "CLOSED."):
            self.assertNotIn(needle, src)
        self.assertIsNone(re.search(r"""['"](Novo|Contato inicial|Conversa iniciada|Fazendo protótipo|Negociação|Fechado|Perdido)['"]""", src))

    def test_stage_selects_are_filled_by_script(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        flt = re.search(r'<select id="stageFilter".*?</select>', html, re.S).group(0)
        status = re.search(r'<select id="status".*?</select>', html, re.S).group(0)
        self.assertEqual(len(re.findall(r"<option", flt)), 1)       # so "Todas as etapas"; as etapas vem do funil
        self.assertEqual(len(re.findall(r"<option", status)), 0)
        self.assertIn("function renderStageOptions", app())

    def test_funnel_is_fetched_before_leads(self):
        src = app()
        body = src[src.index("async function load()"):][:600]
        self.assertLess(body.index("/api/funnel"), body.index("/api/leads"))

    def test_tasks_script_loads_before_app(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertLess(html.index("js/tasks.js"), html.index('src="app.js"'))

    def test_tasks_panel_has_labeled_controls(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        panel = html[html.index('id="tasksPanel"'):]
        panel = panel[:panel.index('<div class="form-grid">')]
        for ident in ("taskList", "taskSuggest", "newTaskType", "newTaskDue", "newTaskTime", "newTaskNote", "addTaskBtn"):
            self.assertIn(f'id="{ident}"', panel)
        for tag in re.findall(r"<(?:input|select)[^>]*>", panel):
            ident = re.search(r'id="([^"]+)"', tag).group(1)
            self.assertTrue(f'for="{ident}"' in panel or "aria-label=" in tag, ident)

    def test_task_text_is_never_put_in_innerhtml_unescaped(self):
        src = app()
        body = src[src.index("function renderTasksPanel"):][:3500]
        body = body[:body.index("\n}\n")]
        self.assertNotIn("innerHTML", body)

    def test_tasks_are_loaded_in_load(self):
        src = app()
        body = src[src.index("async function load()"):][:600]
        self.assertIn("loadTasks(", body)
        helper = src[src.index("async function loadTasks"):][:600]
        self.assertIn("/api/tasks", helper)

    def test_history_renders_through_timeline(self):
        src = app()
        body = src[src.index("function renderHistory"):][:900]
        self.assertIn("taskTimeline(", body)

    def test_contact_done_creates_tasks_not_direct_schedule(self):
        src = app()
        for name in ("async function contactDone", "async function proposalDone"):
            body = src[src.index(name):]
            body = body[:body.index("\n}\n")]
            self.assertNotIn("l.followUpDate=", body, name)
            self.assertNotIn("l.nextAction=", body, name)
            self.assertIn("recordContact(", body, name)
        helper = src[src.index("async function recordContactNow"):]
        helper = helper[:helper.index("\n}\n")]
        self.assertIn("syncSchedule(", helper)
        self.assertIn("/api/tasks", helper)

    def test_dashboard_today_uses_task_groups(self):
        src = app()
        body = src[src.index("function renderDashboard"):][:6000]
        self.assertIn("taskTodayGroups(", body)
        self.assertIn("taskDoneOnDay(", body)

    def test_history_keeps_task_link(self):
        src = app()
        body = src[src.index("function normalize("):][:4000]
        self.assertIn("taskId", body)

    def test_funnel_card_has_entry_task_controls_with_labels(self):
        src = app()
        body = src[src.index("function drawFunnelList"):]
        body = body[:body.index("\n}\n")]
        self.assertNotIn("innerHTML", body)
        self.assertIn("setAttribute('aria-label'", body)
        self.assertIn("entryTask", body)
        self.assertIn("'number'", body)

    def test_backup_payload_includes_tasks(self):
        src = app()
        body = src[src.index("$('backupBtn').onclick"):][:900]
        self.assertIn("/api/tasks", body)
        self.assertIn("tasks", body)

    def test_restore_replaces_tasks_when_present(self):
        src = app()
        body = src[src.index("$('backupFile').addEventListener"):][:2600]
        self.assertIn("replace=1", body)
        self.assertIn("obj.tasks", body)

    def test_backup_asks_for_all_tasks_not_only_5000(self):
        src = app()
        body = src[src.index("$('backupBtn').onclick"):][:900]
        self.assertIn("limit=100000", body)

    def test_restore_checks_tasks_before_replacing_leads(self):
        src = app()
        body = src[src.index("$('backupFile').addEventListener"):][:2600]
        self.assertLess(body.index("obj.tasks"), body.index("await save()"))

    def test_deleting_task_clears_schedule_of_lead(self):
        src = app()
        self.assertIn("function syncSchedule(l,hadTask", src)
        self.assertIn("afterTaskChange(l,t('Tarefa excluída.'),true)", src)

    def test_contact_and_add_task_are_guarded_against_double_click(self):
        src = app()
        helper = src[src.index("async function recordContact"):]
        helper = helper[:helper.index("\n}\n")]
        self.assertIn("contactBusy", helper)
        add = src[src.index("$('addTaskBtn').onclick"):][:700]
        self.assertIn("disabled", add)

    def test_today_card_has_complete_button_for_tasks(self):
        src = app()
        body = src[src.index("function renderDashboard"):][:6500]
        self.assertIn("data-dash-done", body)
        self.assertIn("data-dash-done", src[src.index("const doneBtn=e.target.closest"):][:300])

    def test_daily_cap_input_is_labeled_and_saves_setting(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="dailyCapInput"', html)
        tag = re.search(r'<input[^>]*id="dailyCapInput"[^>]*>', html).group(0)
        self.assertIn("aria-label=", tag)
        self.assertIn("setSetting('dailyTaskCap'", app())

    def _offer_body(self):
        src = app()
        body = src[src.index("async function offerSuggestion"):]
        return body[:body.index("\n}\n")]

    def test_funnel_card_has_named_maps_button(self):
        src = app()
        card = src[src.index("function renderKanban"):]
        card = card[:card.index("\n}\n")]
        self.assertIn('data-act="maps"', card)
        self.assertIn("Abrir {name} no Google Maps", card)
        # o clique no botao e tratado antes do clique do cartao (que abre a ficha)
        click = src[src.index("document.addEventListener('click'"):]
        self.assertLess(click.index("button[data-act]"), click.index("[data-card-id]"))

    def test_offer_suggestion_uses_task_suggestion_and_no_innerhtml(self):
        body = self._offer_body()
        self.assertIn("taskSuggestion(", body)
        self.assertNotIn("innerHTML", body)

    def test_complete_task_offers_suggestion(self):
        src = app()
        body = src[src.index("async function completeTaskUi"):]
        body = body[:body.index("\n}\n")]
        self.assertIn("offerSuggestion(", body)

    def test_offer_suggestion_is_guarded_against_double_accept(self):
        self.assertIn("suggestBusy", self._offer_body())

    def test_offer_suggestion_skips_missing_stage(self):
        body = self._offer_body()
        self.assertIn("suggestStageKey(", body)
        self.assertIn("if(target", body)

    def _after_stage_body(self):
        src = app()
        body = src[src.index("async function afterStageChange"):]
        return body[:body.index("\n}\n")]

    def test_move_lead_and_form_save_call_after_stage_change(self):
        src = app()
        move = src[src.index("async function moveLead"):][:900]
        self.assertIn("afterStageChange(", move)
        submit = src[src.index("$('leadForm').addEventListener('submit'"):][:1200]
        self.assertIn("afterStageChange(", submit)

    def test_after_stage_change_asks_return_date_only_for_nurture_kind(self):
        body = self._after_stage_body()
        self.assertIn("'nurture'", body)
        self.assertIn("taskReturnDue(", body)
        self.assertNotIn("innerHTML", body)

    def test_after_stage_change_cancel_keeps_lead_without_task(self):
        body = self._after_stage_body()
        self.assertLess(body.index("if(!v)return"), body.index("createTask("))

    def test_bdr_card_has_heading_and_no_innerhtml_for_task_text(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        card = html[html.index('id="bdrCard"'):][:900]
        self.assertIn("<h2>", card)
        self.assertIn('id="bdrRange"', card)
        self.assertIn("aria-label=", card)
        src = app()
        body = src[src.index("function renderBdr"):]
        body = body[:body.index("\n}\n")]
        self.assertNotIn("innerHTML", body)
        self.assertIn("taskMetrics(", body)

    def test_suggestion_after_completion_ignores_already_done_task(self):
        src = app()
        body = src[src.index("async function completeTaskUi"):]
        body = body[:body.index("\n}\n")]
        self.assertIn("startedAt", body)
        self.assertIn("offerSuggestion(r,l,r.outcome)", body)

    def test_findings_delete_buttons_exist_with_labels(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertRegex(html, r'<button[^>]*id="findingsDelete"[^>]*>\s*Apagar selecionados')
        self.assertRegex(html, r'<button[^>]*id="findingsDeleteAll"[^>]*>\s*Esvaziar esta aba')

    def test_findings_delete_only_on_approved_and_discarded_tabs(self):
        src = app()
        body = src[src.index("function renderFindings"):][:2600]
        self.assertIn("$('findingsDelete').hidden=fTab==='novo'", body)
        self.assertIn("$('findingsDeleteAll').hidden=fTab==='novo'", body)

    def _delete_body(self):
        src = app()
        body = src[src.index("async function deleteFindings"):]
        return body[:body.index("\n}\n")]

    def test_findings_delete_asks_confirmation_before_request(self):
        body = self._delete_body()
        self.assertLess(body.index("askConfirm("), body.index("api('DELETE'"))
        self.assertIn("danger:true", body)

    def test_findings_delete_all_sends_status_and_search(self):
        body = self._delete_body()
        self.assertIn("status:fTab", body)
        self.assertIn("Number(fSearch)", body)

    def test_search_history_rows_have_delete_button_except_running(self):
        src = app()
        body = src[src.index("function renderSearches"):]
        body = body[:body.index("\n}\n")]
        self.assertIn("data-delete-search", body)
        self.assertIn("running", body[body.index("data-delete-search") - 300:body.index("data-delete-search")])

    def test_search_delete_asks_confirmation_and_escapes_text(self):
        src = app()
        body = src[src.index("$('searchHistory').addEventListener('click'"):][:1200]
        self.assertLess(body.index("askConfirm("), body.index("api('DELETE'"))
        row = src[src.index("function renderSearches"):]
        row = row[:row.index("\n}\n")]
        self.assertIn("aria-label", row)
        self.assertIn("esc(t('Apagar busca')+': '+s.text)", row[row.index("data-delete-search"):])

    def _history_body(self):
        src = app()
        body = src[src.index("function renderHistory"):]
        return body[:body.index("\n}\n")]

    def test_history_items_have_edit_and_delete_buttons_with_labels(self):
        body = self._history_body()
        self.assertIn('data-hist-act="edit"', body)
        self.assertIn('data-hist-act="delete"', body)
        self.assertIn("aria-label", body)
        self.assertIn("esc(", body)

    def test_history_edit_uses_index_not_position_in_list(self):
        src = app()
        body = src[src.index("$('historyList').addEventListener('click'"):][:1800]
        self.assertIn("dataset.histIndex", body)
        self.assertNotIn("indexOf(", body)
        self.assertIn("i.index", self._history_body())

    def test_history_edit_rejects_empty_text(self):
        src = app()
        body = src[src.index("$('historyList').addEventListener('click'"):][:1800]
        self.assertIn("validate", body)

    def test_reset_card_is_labeled(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        card = html[html.index('id="resetCard"'):][:900]
        self.assertIn("<h2>", card)
        self.assertRegex(card, r'<button[^>]*id="resetBtn"[^>]*>\s*Apagar todos os leads, tarefas, achados e buscas')

    def test_reset_requires_typed_word_before_request(self):
        src = app()
        body = src[src.index("$('resetBtn').onclick"):][:1800]
        self.assertLess(body.index("t('APAGAR')"), body.index("api('POST','/api/reset'"))
        self.assertIn("confirm:true", body)
        self.assertIn("location.reload()", body)

    def test_task_server_messages_are_translatable_in_the_ui(self):
        import json
        with open(os.path.join(os.path.dirname(WEB), "leadpan", "tasks.py"), encoding="utf-8") as f:
            py = f.read()
        msgs = set(re.findall(r'TaskError\([^,]+, "([^"{]+)"\)', py)) | {"texto maior que 1000 caracteres", "lead inexistente",
                                                                        "tarefa inexistente", "tarefa ja concluida"}
        src = app()
        table = src[src.index("const SERVER_MSGS="):][:2500]
        table = table[:table.index("];")]
        with open(os.path.join(WEB, "locales", "en-US.json"), encoding="utf-8") as f:
            en = json.load(f)
        for m in msgs:
            self.assertIn(f"tk('{m}')", table, m)
            self.assertIn(m, en, m)

    def test_error_text_does_not_show_portuguese_to_english_users(self):
        src = app()
        body = src[src.index("function errText"):]
        body = body[:body.index("\n}\n")]
        self.assertIn("'pt-BR'", body)
        for call in ("errText(e,t('Não foi possível salvar a tarefa.'))", "errText(err,t('Não foi possível salvar o funil.'))"):
            self.assertIn(call, src)

    def test_focus_returns_to_the_list_after_history_search_and_task_actions(self):
        src = app()
        self.assertIn("function focusAfter(", src)
        hist = src[src.index("$('historyList').addEventListener('click'"):][:1800]
        self.assertIn("focusAfter($('historyList')", hist)
        search = src[src.index("$('searchHistory').addEventListener('click'"):][:900]
        self.assertIn("focusAfter($('searchHistory')", search)
        task = src[src.index("async function afterTaskChange"):]
        task = task[:task.index("\n}\n")]
        self.assertIn("focusAfter($('taskList')", task)

    def test_funnel_save_sends_moves_in_one_request(self):
        src = app()
        body = src[src.index("$('funnelForm').addEventListener('submit'"):][:2200]
        self.assertIn("moves", body)
        self.assertNotIn("commit(", body)          # mover leads e salvar o funil e uma operacao so, no servidor
        self.assertIn("addStage(fnDraft,t('Nova etapa'),funnel.stages.map(s=>s.key))", src)   # chaves ja usadas nao voltam

    def test_funnel_card_has_labeled_controls(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        card = html[html.index('id="funnelCard"'):]
        card = card[:card.index('id="profileCard"')]
        for ident in ("fnList", "fnAdd", "fnReset", "fnSave", "fnError"):
            self.assertIn(f'id="{ident}"', card)
        self.assertRegex(card, r'id="fnError"[^>]*role="alert"')
        for btn in re.findall(r"<button[^>]*>([^<]*)</button>", card):
            self.assertTrue(btn.strip())
        src = app()
        body = src[src.index("function drawFunnelList"):][:3000]
        self.assertGreaterEqual(body.count("aria-label"), 2)        # campos de nome e botoes (subir, descer, remover) ficam rotulados
        self.assertNotIn("innerHTML", body)                         # nome de etapa e texto do usuario: so textContent/value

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
