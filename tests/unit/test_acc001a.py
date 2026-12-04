"""CRM-ACC-001A: unavailable actions are not offered (item 13), the Admin section (item 3),
the default enquiry owner (item 15), the hidden WIP action (item 12) and the two user types
(items 1, 2). Standard library only; platform names are cited from the platform reference."""

import json
import os
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
META = os.path.join(REPO, "custom", "Espo", "Custom", "Resources", "metadata")


def meta(*parts):
    with open(os.path.join(META, *parts), encoding="utf-8") as fh:
        return json.load(fh)


def config(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return json.load(fh)


class TestUnavailableActionsAreNotOffered(unittest.TestCase):
    # client/lib/original/espo-main.js: removeDisabled, massRemoveDisabled, mergeDisabled, editDisabled,
    # relationship panel removeDisabled and unlinkDisabled.
    def test_firm_and_contact_offer_no_delete_or_merge(self):
        for scope in ("Account", "Contact"):
            defs = meta("clientDefs", f"{scope}.json")
            for key in ("removeDisabled", "massRemoveDisabled", "mergeDisabled"):
                self.assertIs(defs.get(key), True, f"{scope} {key}")

    def test_enquiry_offers_no_merge(self):
        self.assertIs(meta("clientDefs", "Opportunity.json").get("mergeDisabled"), True)

    def test_identity_audit_offers_no_edit_or_delete(self):
        defs = meta("clientDefs", "IdentityAudit.json")
        for key in ("editDisabled", "removeDisabled", "massRemoveDisabled"):
            self.assertIs(defs.get(key), True, key)

    def test_contact_panels_offer_no_remove_or_unlink(self):
        panels = {"Account": "contacts", "Contact": "accounts"}
        for scope, link in panels.items():
            panel = meta("clientDefs", f"{scope}.json")["relationshipPanels"][link]
            self.assertIs(panel.get("removeDisabled"), True, scope)
            self.assertIs(panel.get("unlinkDisabled"), True, scope)

    def test_hiding_is_never_the_control_the_server_refusals_stay(self):
        for scope in ("Account", "Contact"):
            rd = meta("recordDefs", f"{scope}.json")
            self.assertIs(rd["actions"]["merge"]["disabled"], True)
            self.assertIs(rd["massActions"]["delete"]["disabled"], True)
            self.assertIn("Espo\\Custom\\Classes\\Identity\\RecordHooks\\BeforeDelete",
                          rd["beforeDeleteHookClassNameList"])
            self.assertIn("Espo\\Custom\\Classes\\Identity\\RecordHooks\\BeforeUnlink",
                          rd["beforeUnlinkHookClassNameList"])
        self.assertIs(meta("recordDefs", "Opportunity.json")["actions"]["merge"]["disabled"], True)
        ia = meta("recordDefs", "IdentityAudit.json")
        self.assertIn("Espo\\Custom\\Classes\\Identity\\RecordHooks\\BeforeDelete", ia["beforeDeleteHookClassNameList"])


class TestAdminSection(unittest.TestCase):
    def tab_list(self):
        return config("config", "settings.json")["settings"]["tabList"]

    def test_one_admin_group_with_exactly_one_users_entry_for_administrators(self):
        groups = [t for t in self.tab_list() if isinstance(t, dict) and t.get("type") == "group"]
        self.assertEqual([g["text"] for g in groups], ["Admin"])
        items = groups[0]["itemList"]
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual((item["type"], item["text"], item["url"], item["onlyAdmin"]),
                         ("url", "Users", "#Admin/users", True))
        self.assertTrue(item["iconClass"].startswith("fas fa-"))
        self.assertNotRegex(item["url"], r"^[a-z]+:|//")  # a relative route

    def test_the_existing_navigation_is_kept(self):
        tabs = [t for t in self.tab_list() if isinstance(t, str)]
        for scope in ("Account", "Contact", "Opportunity", "Meeting", "Call", "Task", "Email", "Calendar"):
            self.assertIn(scope, tabs)


class TestDefaultEnquiryOwner(unittest.TestCase):
    def test_the_create_screen_fills_assigned_user_with_the_signed_in_user(self):
        # client/lib/original/espo-main.js toFillAssignedUser: filled unless the preference
        # doNotFillAssignedUserIfNotRequired is set; the platform default (entityDefs/Preferences.json) is true.
        field = meta("entityDefs", "Preferences.json")["fields"]["doNotFillAssignedUserIfNotRequired"]
        self.assertIs(field["default"], False)

    def test_assigned_user_stays_editable_and_not_required(self):
        field = meta("entityDefs", "Opportunity.json")["fields"]["assignedUser"]
        self.assertNotIn("readOnly", field)
        self.assertNotIn("required", field)  # creation by API and import keeps its behaviour


class TestTwoUserTypes(unittest.TestCase):
    def test_only_er_user_import_and_reader_roles_exist(self):
        names = [r["name"] for r in config("config", "access", "roles.json")["roles"]]
        self.assertEqual(names, ["ER User", "ER Import", "ER Reader"])

    def test_er_user_has_no_administration_and_exports_deletes_and_reads_history_only_under_audit(self):
        # CRM-AUDIT supersedes CRM-ACC-001A item 2 for export, history and enquiry deletion; each is audited
        # (tests/unit/test_audit.py). Administration, user creation and firm deletion stay refused.
        role = config("config", "access", "roles.json")["roles"][0]
        self.assertEqual(role["exportPermission"], "yes")
        self.assertEqual(role["auditPermission"], "yes")
        self.assertEqual(role["data"]["User"]["create"], "no")
        self.assertEqual(role["data"]["Opportunity"]["delete"], "all")
        self.assertEqual(role["data"]["Account"]["delete"], "no")

    def test_no_old_role_name_remains_in_configuration(self):
        for rel in (("config", "access", "roles.json"), ("config", "access", "dashboards.json"),
                    ("load", "examples", "role-map.example.json"), ("tests", "browser", "accounts.json")):
            with open(os.path.join(REPO, *rel), encoding="utf-8") as fh:
                text = fh.read()
            for old in ("ER Staff", "ER Intake", "ER Manager", "er-staff", "er-intake", "er-manager"):
                self.assertNotIn(old, text, rel)


# ---- the journeys prove the server refusals by direct request (item 13) -------------------------------------

import sys  # noqa: E402
import types  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "scripts"))
import browser_assurance_journeys as journeys  # noqa: E402
import crm_api  # noqa: E402


class TestRefuseDirect(unittest.TestCase):
    def ctx(self, status):
        def call(method, path, params=None, data=None):
            if status == 200:
                return {}
            raise crm_api.ApiError(method, path, status, b"")
        return types.SimpleNamespace(admin=types.SimpleNamespace(call=call))

    def test_a_403_then_unchanged_data_is_accepted(self):
        called = []
        orig = journeys.prove_unchanged
        journeys.prove_unchanged = lambda c, e, ids, before: called.append((e, ids))
        try:
            journeys.refuse_direct(self.ctx(403), "Account", ["1"], {}, "DELETE", "Account/1")
        finally:
            journeys.prove_unchanged = orig
        self.assertEqual(called, [("Account", ["1"])])

    def test_an_accepted_request_or_another_status_fails_the_step(self):
        for status in (200, 400, 500):
            with self.subTest(status=status):
                with self.assertRaises(RuntimeError):
                    journeys.refuse_direct(self.ctx(status), "Account", ["1"], {}, "DELETE", "Account/1")

    def test_every_hidden_step_sends_its_request_directly(self):
        src = open(os.path.join(REPO, "scripts", "browser_assurance_journeys.py"), encoding="utf-8").read()
        self.assertGreaterEqual(src.count("refuse_direct("), 8)

    def test_the_enquiry_step_no_longer_assigns_by_hand(self):
        src = open(os.path.join(REPO, "scripts", "browser_assurance_journeys.py"), encoding="utf-8").read()
        body = src[src.index("def j1_create_enquiry"):src.index("# --- J2 edit")]
        self.assertNotIn("choose(", body.split("assignedUserName")[0].split("account")[-1])
        self.assertIn("assignedUserName", body)

    def test_the_admin_journey_steps_are_registered(self):
        self.assertEqual(sorted(journeys.JOURNEY_STEPS["J7"]),
                         ["admin-page-no-frame", "administer-users-request", "nav-entry", "other-host-name", "users-route"])


if __name__ == "__main__":
    unittest.main()


class TestEnquiryDeletionAndNavigation(unittest.TestCase):
    """CRM-ACC-001A item 2 and item 3: enquiries are never deleted; the Admin group precedes the
    overflow delimiter so it is in the visible part of the left navigation."""

    def test_enquiry_delete_is_audited_by_hook_and_mass_delete_stays_off(self):  # CRM-AUDIT
        import json
        import os
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        res = os.path.join(repo, "custom", "Espo", "Custom")
        self.assertFalse(os.path.exists(os.path.join(res, "Hooks", "Opportunity", "ProtectFromDelete.php")))
        with open(os.path.join(res, "Hooks", "Opportunity", "AuditDelete.php")) as f:
            code = f.read()
        self.assertIn("implements BeforeRemove", code)
        self.assertIn("KIND_ENQUIRY_DELETED", code)
        self.assertNotRegex(code, r"isAdmin|\$options\s*->")
        meta = os.path.join(res, "Resources", "metadata")
        with open(os.path.join(meta, "clientDefs", "Opportunity.json")) as f:
            client = json.load(f)
        self.assertIs(client["removeDisabled"], False)  # CRM-AUDIT: the delete control is offered
        self.assertIs(client["massRemoveDisabled"], True)
        with open(os.path.join(meta, "recordDefs", "Opportunity.json")) as f:
            self.assertEqual(json.load(f)["massActions"]["delete"], {"disabled": True})

    def test_admin_group_is_before_the_overflow_delimiter(self):
        import json
        import os
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with open(os.path.join(repo, "config", "settings.json")) as f:
            tabs = json.load(f)["settings"]["tabList"]
        ids = [t.get("id") if isinstance(t, dict) else t for t in tabs]
        self.assertLess(ids.index("acc001a1"), ids.index("_delimiter_"))


class TestBulkExportOff(unittest.TestCase):
    """Item 2. Platform: application/Espo/Tools/Export/Service.php refuses a non-admin when the setting
    `exportDisabled` is true, and refuses EVERY account, an administrator included, when
    metadata recordDefs.<Entity>.exportDisabled is true (no admin bypass on that check)."""

    ENTITIES = ("IdentityAudit", "ServiceType", "Email", "User", "Team", "Document", "DocumentFolder",
                "BusinessAudit", "SecurityEvent")  # CRM-AUDIT: the business records are exportable (audited)

    def test_every_business_entity_is_export_disabled_for_every_account(self):
        for scope in self.ENTITIES:
            with self.subTest(scope=scope):
                self.assertIs(meta("recordDefs", f"{scope}.json").get("exportDisabled"), True)

    def test_the_setting_is_part_of_the_release_settings(self):
        found = {s["name"]: s["value"] for s in config("config", "release-settings.json")["settings"]}
        self.assertIs(found.get("exportDisabled"), False)  # CRM-AUDIT: the user type exports; every export is audited

    def test_removing_the_setting_from_the_release_file_is_refused(self):
        import sys
        sys.path.insert(0, os.path.join(REPO, "scripts"))
        import release_settings
        doc = config("config", "release-settings.json")
        doc["settings"] = [s for s in doc["settings"] if s["name"] != "exportDisabled"]
        with self.assertRaises(release_settings.SettingsError):
            release_settings.validate(doc)
        doc = config("config", "release-settings.json")
        for s in doc["settings"]:
            if s["name"] == "exportDisabled":
                s["value"] = True  # CRM-AUDIT: now the relaxed value is the old one; export must stay on
        with self.assertRaises(release_settings.SettingsError):
            release_settings.validate(doc)

    def test_only_the_user_role_has_export_permission(self):  # CRM-AUDIT
        roles = {r["name"]: r for r in config("config", "access", "roles.json")["roles"]}
        self.assertEqual({n: r["exportPermission"] for n, r in roles.items()},
                         {"ER User": "yes", "ER Import": "no", "ER Reader": "no"})


class TestOtherHostName(unittest.TestCase):
    """A2: the Admin entry under a second name of the same application, on the run network only."""

    def test_the_run_network_gives_the_app_a_second_name_and_nothing_is_published(self):
        with open(os.path.join(REPO, "scripts", "browser_assurance.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('"aliases": ["crm-app", "crm-app-alt"]', src)
        self.assertEqual(src.count("crm-app-alt"), src.count('"aliases": ["crm-app", "crm-app-alt"]') + 1)
        self.assertNotIn('"ports"', src.split('"crm-app": {', 1)[1].split('"volumes"', 1)[0])

    def test_the_step_is_declared_for_both_types_and_registered(self):
        steps = {s["id"]: s for s in config("tests", "browser", "expectations.json")["journeys"]["J7"]["steps"]}
        self.assertEqual(steps["other-host-name"]["expect"], {"administrator": "performed", "user": "not offered"})
        self.assertEqual(steps["other-host-name"]["declarations"], {})

    def test_the_step_signs_in_afresh_and_fails_on_a_foreign_request(self):
        with open(os.path.join(REPO, "scripts", "browser_assurance_journeys.py"), encoding="utf-8") as fh:
            src = fh.read().split("def other_host_name", 1)[1].split("\ndef ", 1)[0]
        for needle in ("new_context", "crm-app-alt", "#Admin/users", "page.reload", "foreign", "raise RuntimeError"):
            self.assertIn(needle, src)
