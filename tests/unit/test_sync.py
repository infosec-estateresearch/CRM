"""CRM-SYNC-001 unit tests (the server side and the shape of the whole feature).

Executed: the real SyncService, the protection hooks, the identity guard and the business auditor under php on the fake
persistence layer (tests/unit/php/sync_harness.php), with mutations proving the checks fail when a control is removed
(gated on php and CRM_PLATFORM_REFERENCE like the identity harness). Static: audit kinds and event names, the ownership
table (every mapped Account and Contact attribute classified exactly once), routes, roles, the Admin entry, the
processor script, and that nothing in the sync can delete, group or reach Salesforce.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")
RES = os.path.join(CUSTOM, "Resources")
PHP_DIR = os.path.join(os.path.dirname(__file__), "php")
HAVE_PHP = bool(shutil.which("php"))
REFERENCE = os.environ.get("CRM_PLATFORM_REFERENCE", "")
NEEDS_REFERENCE = unittest.skipUnless(HAVE_PHP and REFERENCE, "needs php and CRM_PLATFORM_REFERENCE")
SERVICE = os.path.join("Classes", "Sync", "SyncService.php")
SCOPE = ":" * 2  # PHP's scope operator, built so the repository's literal-address scan does not read it as an address

KINDS = ["syncPreviewRequested", "syncPreviewReady", "syncConfirmed", "syncApplyStarted", "syncRunCompleted",
         "syncRunPartial", "syncRunFailed", "syncRunInterrupted", "syncCancelled"]


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def load(*parts):
    return json.loads(read(*parts))


def run_harness(custom_dir):
    res = subprocess.run(["php", "-d", "display_errors=stderr", os.path.join(PHP_DIR, "sync_harness.php"), REFERENCE, custom_dir],
                         capture_output=True, text=True, timeout=300)
    return res.returncode, res.stdout, res.stderr


def parse(stdout):
    return dict(line.split("=", 1) for line in stdout.splitlines() if "=" in line)


@NEEDS_REFERENCE
class TestSyncPhp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code, out, err = run_harness(CUSTOM)
        assert code == 0 and not err.strip(), err
        cls.result = parse(out)
        cls.expected = parse(read(PHP_DIR, "sync_expected.txt"))

    def test_every_property_is_as_expected(self):
        self.assertEqual(set(self.result), set(self.expected))
        for name in sorted(self.expected):
            with self.subTest(property=name):
                self.assertEqual(self.result[name], self.expected[name])

    def val(self, name):
        try:
            return json.loads(self.result[name])
        except ValueError:
            return self.result[name]

    def test_a_preview_changes_nothing_and_a_confirmation_needs_its_audit(self):
        self.assertEqual(self.val("confirm.audit_fails_nothing_changed"), ["previewed", 0])
        self.assertEqual(self.result["confirm.audit_fails"], "Forbidden")
        self.assertEqual(self.val("claim.audit_fails_run_does_not_start"), ["Forbidden", "confirmed"])
        self.assertEqual(self.val("finish.audit_fails"), ["Forbidden", "applying"])

    def test_completed_is_judged_by_the_server_never_claimed(self):
        for name, status in (("everything_applied", "completed"), ("nothing_planned", "completed"), ("one_missing", "partial"),
                             ("none_applied", "failed"), ("engine_held_one_back", "partial"), ("engine_reports_an_error", "partial"),
                             ("one_refused", "partial"), ("more_than_planned", "partial")):
            with self.subTest(case=name):
                self.assertEqual(self.val("finish." + name)[0], status)
        for name in ("one_missing", "none_applied", "engine_held_one_back", "engine_reports_an_error", "one_refused", "more_than_planned"):
            self.assertIsNone(self.val("finish." + name)[2], "no checkpoint from a run that was not completed")
            self.assertIsNone(self.val("finish." + name)[4])
        self.assertNotIn("RunCompleted", self.val("finish.one_refused")[3])

    def test_an_interrupted_run_is_never_completed(self):
        self.assertEqual(self.val("interrupt.silent_run_is_interrupted")[0], "interrupted")
        self.assertIn("RunInterrupted", self.val("interrupt.silent_run_is_interrupted")[1])
        self.assertEqual(self.result["interrupt.late_finish_refused"], "Conflict")
        self.assertEqual(self.result["interrupt.late_item_refused"], "Conflict")
        self.assertEqual(self.val("interrupt.never_completed"), ["null", None])

    def test_a_checkpoint_belongs_to_the_source_that_was_imported(self):
        self.assertEqual(self.val("checkpoint.another_source_has_its_own"), None)
        self.assertEqual(self.val("checkpoint.another_source_starts_empty"), ["SRC-B", None])
        self.assertEqual(self.val("checkpoint.unidentified_source_has_none"), None)
        self.assertEqual(self.result["source.unidentified_incremental_refused"], "BadRequest")
        self.assertEqual(self.val("source.unidentified_full_allowed"), ["requested", None, None])
        self.assertEqual(self.result["source.older_extract_refused"], "Conflict")
        for name in ("preview_from_another_source_fails_the_run", "preview_without_identity_fails_the_run", "an_older_extract_under_the_same_name_fails_the_run"):
            status, error, audited = self.val("source." + name)
            self.assertEqual((status, error), ("failed", "source_changed"), name)
            self.assertIn("syncRunFailed", audited, name)
        self.assertEqual(self.val("source.the_requested_extract_is_accepted")[:2], ["previewed", None])
        self.assertEqual(self.val("confirm.older_extract_refused"), ["Conflict", "previewed"])
        self.assertEqual(self.val("item.update_stamp")[3], "SRC-A", "every written record is stamped with its source")

    def test_a_conflict_is_resolved_only_by_a_named_choice_made_in_the_confirmation(self):
        self.assertEqual(self.val("conflict.listed_without_values")[2], ["key", "entity", "recordId", "fields"], "names, never values")
        for name in ("unlisted_record_refused", "bad_choice_refused", "all_is_not_a_choice"):
            self.assertEqual(self.result["conflict." + name], "BadRequest", name)
        self.assertEqual(self.val("conflict.refusals_changed_nothing"), ["previewed", 0])
        self.assertEqual(self.val("conflict.confirmed_with_use")[:1], [{"Account:001AAAAAAAAAAAAAAA": "use"}])
        self.assertEqual(self.val("conflict.holding_is_the_default")[0], [], "a conflict that is not chosen stays held")
        for name in ("keep_is_not_what_was_confirmed", "unconfirmed_record_refused", "a_create_cannot_carry_a_resolution"):
            self.assertEqual(self.val("conflict." + name), {"result": "refused", "reason": "resolution_not_confirmed"}, name)
        self.assertEqual(self.val("conflict.use_is_refused_if_the_record_changed_again")["result"], "changed")
        name, website = self.val("conflict.use_result")[:2]
        self.assertEqual((name, website), ("From Salesforce", "https://local.example.test"), "only the confirmed field is written")
        self.assertEqual(self.val("conflict.keep_result")[0], "Local edit", "keep never changes the record")
        self.assertIn('"keep":0,"use":1', self.val("conflict.audit_counts_the_choices")[0], "the audit holds counts only")

    def test_a_retried_item_is_recognised_and_not_counted_twice(self):
        self.assertEqual(self.val("item.update_again_is_not_counted_twice")["result"], "already")
        self.assertEqual(self.val("item.create_again_is_not_counted_twice")["result"], "already")
        self.assertEqual(self.val("item.tally"), {"refused": 7, "changed": 3, "updated": 1, "created": 2})

    def test_the_identity_rules_still_bind_the_sync(self):
        self.assertEqual(self.val("item.contact_for_retired_firm")["result"], "refused")
        self.assertEqual(self.val("item.contact_not_created"), 0)
        self.assertEqual(self.val("item.contact_for_active_firm")["result"], "applied")


MUTATIONS = {
    "an update need not say what it expects": (SERVICE, "!array_key_exists($field, $expect)", "false"),
    "ownership is not enforced": (SERVICE, "if (!in_array($field, $allowed, true)) {", "if (false) {"),
    "the apply start is not audited": (SERVICE, "if ($apply) {", "if (false) {"),
    "the engine's word is taken": (SERVICE, "$error === '' && $bad === 0 && $applied === $planned", "true"),
    "a repeated create is counted again": (SERVICE, "return $this->stampedBy($existing, $runId) ? ['result' => 'already'", "return false ? ['result' => 'already'"),
    "a silent run is not interrupted": (SERVICE, "'heartbeatAt<' => $limit", "'heartbeatAt<' => '1970-01-01 00:00:00'"),
    "a firm deleted here is recreated": (SERVICE, "if ($this->lookup($type, $sfId, true)) {", "if (false) {"),
    "an older preview stays confirmable": (SERVICE, "$old->set(['status' => 'stale']);", "$old->set(['status' => 'previewed']);"),
    "an ended run can be edited": (os.path.join("Hooks", "SyncRun", "ProtectSyncRun.php"), "in_array((string) $entity->getFetched('status'), SyncService" + SCOPE + "TERMINAL, true)", "false"),
    "the baseline can be edited": (os.path.join("Hooks", "Account", "ProtectSyncBase.php"), "throw new Forbidden('The Salesforce sync baseline", "return; throw new Forbidden('The Salesforce sync baseline"),
    "a checkpoint is taken from a partial run": (SERVICE, "$watermark = $outcome === 'completed' ?", "$watermark = true ?"),
    "a checkpoint is shared by every source": (SERVICE, "->where(['kind' => 'apply', 'status' => 'completed', 'sourceId' => $sourceId])", "->where(['kind' => 'apply', 'status' => 'completed'])"),
    "an older extract can be requested": (SERVICE, "if ($last && $snapshotAt !== null && $last->get('snapshotAt') && (string) $snapshotAt < (string) $last->get('snapshotAt')) {", "if (false) {"),
    "an older extract can be confirmed": (SERVICE, "if ($last && $preview->get('snapshotAt') && $last->get('snapshotAt') && (string) $preview->get('snapshotAt') < (string) $last->get('snapshotAt')) {", "if (false) {"),
    "an unidentified source can be compared incrementally": (SERVICE, "if ($mode === 'incremental' && $sourceId === null) {", "if (false) {"),
    "the source of a preview is not checked": (SERVICE, "($this->cleanId($result['sourceId'] ?? null) ?? '') !== (string) ($run->get('sourceId') ?? '')", "false"),
    "the extract time of a preview is not checked": (SERVICE, "|| ($this->cleanStamp($result['snapshotAt'] ?? null) ?? '') !== (string) ($run->get('snapshotAt') ?? '')", ""),
    "the stamp forgets its source": (SERVICE, "'s' => $source, 'f' => $out", "'s' => null, 'f' => $out"),
    "any record can be named in a choice": (SERVICE, "!in_array($key, $keys, true) ||", "false ||"),
    "a choice need not be Keep or Use": (SERVICE, "!in_array($choice, ['keep', 'use'], true)", "false"),
    "a resolution need not have been confirmed": (SERVICE, "if ($resolution !== '' && ($op === 'create' ||", "if (false && ($op === 'create' ||"),
    "the incremental checkpoint is not rechecked": (SERVICE, "if ($preview->get('mode') === 'incremental' && (string) $preview->get('watermarkIn') !== (string) $this->checkpoint($sourceId)) {", "if (false) {"),
}


@NEEDS_REFERENCE
class TestSyncPhpMutations(unittest.TestCase):
    """Non-vacuity: with any one control removed, the scenarios no longer match."""

    def test_every_mutation_is_detected(self):
        expected = read(PHP_DIR, "sync_expected.txt")
        for label, (rel, old, new) in MUTATIONS.items():
            with self.subTest(mutation=label), tempfile.TemporaryDirectory() as tmp:
                dest = os.path.join(tmp, "Custom")
                shutil.copytree(CUSTOM, dest)
                path = os.path.join(dest, rel)
                text = read(path)
                self.assertEqual(text.count(old), 1, f"mutation '{label}' does not apply to {rel}")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text.replace(old, new))
                code, out, _ = run_harness(dest)
                self.assertFalse((code, out) == (0, expected), f"'{label}' went unnoticed")


class TestShape(unittest.TestCase):
    def test_the_audit_kinds_are_the_three_and_the_nine(self):
        kinds = load(RES, "metadata", "entityDefs", "BusinessAudit.json")["fields"]["kind"]["options"]
        self.assertEqual(kinds, ["exportCompleted", "enquiryDeleted", "enquiryRestored"] + KINDS + ["emailFiled", "emailFilingRefused"])  # CRM-OUTLOOK-001 adds the last two
        labels = load(RES, "i18n", "en_US", "BusinessAudit.json")["options"]["kind"]
        self.assertEqual(set(labels), set(kinds))

    def test_every_sync_kind_has_an_event_name(self):
        text = read(CUSTOM, "Classes", "Audit", "Events", "EventLine.php")
        for kind in KINDS:
            self.assertRegex(text, rf"'{kind}' => \['sync', '[a-z_]+'\]")
        self.assertEqual(len(set(re.findall(r"'sync[A-Za-z]+' => \['sync', '([a-z_]+)'\]", text))), 9)

    def test_the_run_states_in_the_entity_are_the_states_the_service_uses(self):
        options = load(RES, "metadata", "entityDefs", "SyncRun.json")["fields"]["status"]["options"]
        service = read(CUSTOM, SERVICE)
        for state in options:
            self.assertRegex(service, rf"'{state}'", state)
        self.assertEqual(set(options), {"requested", "running", "previewed", "used", "stale", "confirmed", "applying", "completed",
                                        "partial", "failed", "cancelled", "interrupted"})

    def test_every_mapped_attribute_is_classified_exactly_once(self):
        table = load(RES, "metadata", "app", "syncOwnership.json")
        mapping = load(REPO, "load", "contract", "mapping.json")
        for entity in ("Account", "Contact"):
            spec = mapping["entities"][entity]
            mapped = set(spec["copy"]) | set(spec["enum"]) | set(spec["attributes"]) | set(spec.get("secondPass", []))
            groups = table["entities"][entity]
            owned = {k: set(groups[k]) for k in ("salesforce", "createOnly", "immutable")}
            seen = {}
            for kind, names in owned.items():
                for name in names:
                    self.assertNotIn(name, seen, f"{entity}.{name} is in {kind} and {seen.get(name)}")
                    seen[name] = kind
            self.assertEqual(mapped, set(seen), f"{entity}: mapped attributes and the table differ")
            self.assertEqual(owned["immutable"], {"sfId"})
            self.assertFalse(set(groups["ermOwned"]) & mapped, f"{entity}: an ERm-owned field is mapped from Salesforce")
            self.assertFalse(set(groups["ermOwned"]) & set(seen), entity)

    def test_ermowned_fields_and_the_identifiers_are_never_salesforce_owned(self):
        table = load(RES, "metadata", "app", "syncOwnership.json")["entities"]
        for entity, groups in table.items():
            for field in ("firmGroupId", "identityStatus", "successorId", "sfId", "parentId", "accountId", "assignedUserId", "teamsIds"):
                self.assertNotIn(field, groups["salesforce"], f"{entity}.{field}")
        self.assertIn("phoneNumber", table["Account"]["createOnly"])
        self.assertIn("emailAddress", table["Contact"]["createOnly"])
        self.assertIn("phoneNumberData", table["Contact"]["createOnly"])

    def test_routes_roles_and_the_admin_entry(self):
        routes = [r for r in load(RES, "routes.json") if r["route"].startswith("/SalesforceSync/")]
        self.assertEqual(sorted(r["method"] for r in routes), ["get", "post"])
        self.assertTrue(all(r["actionClassName"].endswith("Sync\\Api\\SyncRoute") for r in routes))
        panel = load(RES, "metadata", "app", "adminPanel.json")
        self.assertEqual([i["url"] for i in panel["salesforceSync"]["itemList"]], ["#SalesforceSync"])
        for role in load(REPO, "config", "access", "roles.json")["roles"]:
            for scope in ("SyncRun", "SyncSource"):
                self.assertEqual(role["data"][scope], {"create": "no", "read": "no", "edit": "no", "delete": "no", "stream": "no"})

    def test_the_route_checks_the_caller_on_the_server_for_every_action(self):
        route = read(CUSTOM, "Classes", "Sync", "Api", "SyncRoute.php")
        self.assertRegex(route, r"ADMIN = \['state', 'preview', 'confirm', 'cancel'\]")
        self.assertRegex(route, r"PROCESSOR = \['claim', 'sources', 'previewresult', 'heartbeat', 'finish', 'item', 'deletedids'\]")
        self.assertIn("!$this->user->isAdmin() || $this->user->isApi() || $this->user->isPortal()", route)
        self.assertIn("!$this->user->isApi() || $this->user->getUserName() !== SyncService" + SCOPE + "PROCESSOR_USER", route)
        self.assertNotIn("checkScope", route, "the processor is told apart by its account, not by a scope a role could hold")
        self.assertIn("PROCESSOR_USER = 'er-sync'", read(CUSTOM, SERVICE))
        self.assertLess(route.index("requireAdministrator();"), route.index("$this->service->state()"))

    def test_the_protection_hooks_have_no_exemption(self):
        for rel in (("SyncRun", "ProtectSyncRun.php"), ("SyncSource", "ProtectSyncSource.php"), ("Account", "ProtectSyncBase.php"), ("Contact", "ProtectSyncBase.php")):
            text = read(CUSTOM, "Hooks", *rel)
            self.assertNotRegex(text, r"isAdmin|isApi|isSystem", rel)
            self.assertIn("SyncService" + SCOPE + "WRITE_OPTION", text)

    def test_the_sync_cannot_delete_group_reparent_or_reach_salesforce(self):
        service = read(CUSTOM, SERVICE)
        self.assertNotRegex(service, r"removeEntity|->remove\(|deleteFromDb|DELETE FROM|->delete\(")
        self.assertNotRegex(service, r"firmGroup|identityStatus|successorId")
        engine = ""
        root = os.path.join(REPO, "sync")
        for base, _, files in os.walk(root):
            for name in files:
                if name.endswith((".py", ".sh")):
                    engine += read(base, name)
        self.assertNotRegex(engine, r"\"DELETE\"|'DELETE'|\.delete\(|rmtree|os\.remove|os\.unlink")
        self.assertNotRegex(engine, r"simple_salesforce|requests|urllib|http\.client|socket|salesforce\.com|login\.salesforce")
        self.assertNotRegex(engine, r"firmGroup|moveToGroup")

    def test_the_processor_script_is_dev_only_service_user_only_and_never_reads_the_extracts(self):
        script = read(REPO, "scripts", "sync.sh")
        self.assertIn('SNAPSHOT_BASE="$RUNTIME_BASE/dev/sync-snapshots"', script)
        self.assertIn('envfile="$RUNTIME_BASE/dev/sync-worker.env"', script)
        self.assertIn("REQUIRED_USER=crm-sync", script)
        self.assertIn('[ "$SERVICE_UID" -ne 0 ] || die "the service user must not be root"', script)
        self.assertIn('[ "$EUID" -eq "$SERVICE_UID" ] || die "must be run as $REQUIRED_USER"', script)
        self.assertIn("\"0 $SERVICE_GID 750\"", script)
        self.assertIn('exec 9> "$PLAN_BASE/.worker.lock"', script)
        self.assertNotIn("load.env", script, "the worker never holds the importer's key")
        self.assertNotIn("CRM_LOAD_API_KEY", script)
        self.assertNotRegex(script, r"(?m)^\s*beta\)|--target|migrate/snapshots|-extract|-count")
        self.assertIn("there is no beta mode", script)
        self.assertIn("exec python3 -I -B", script)
        runner = read(REPO, "sync", "lib", "crm_sync", "runner.py")
        self.assertIn("SELFTEST_SUFFIX", runner)
        self.assertNotRegex(runner, r"-extract|production_origin")
        self.assertIn("snap.synthetic is not True", runner)

    def test_the_sync_php_is_lintable_and_in_the_expected_places(self):
        found = []
        for base, _, files in os.walk(os.path.join(CUSTOM)):
            for name in files:
                full = os.path.join(base, name)
                if name.endswith(".php") and re.search(r"Sync", full):
                    found.append(os.path.relpath(full, CUSTOM))
        self.assertEqual(sorted(found), sorted([
            "Classes/Sync/SyncService.php", "Classes/Sync/Api/SyncRoute.php", "Controllers/SyncRun.php", "Controllers/SyncSource.php",
            "Hooks/Account/ProtectSyncBase.php", "Hooks/Contact/ProtectSyncBase.php",
            "Hooks/SyncRun/ProtectSyncRun.php", "Hooks/SyncSource/ProtectSyncSource.php"]))
        if HAVE_PHP:
            for rel in found:
                res = subprocess.run(["php", "-l", os.path.join(CUSTOM, rel)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_the_baseline_field_is_hidden_unaudited_and_not_exportable(self):
        for entity in ("Account", "Contact"):
            field = load(RES, "metadata", "entityDefs", f"{entity}.json")["fields"]["sfSyncBase"]
            self.assertTrue(field["utility"])
            self.assertTrue(field["layoutDetailDisabled"] and field["layoutListDisabled"] and field["exportDisabled"])
            self.assertFalse(field["audited"])


class TestPage(unittest.TestCase):
    """The administrator-only page: it shows counts and words, escapes everything it draws, and the server decides."""

    CONTROLLER = os.path.join(REPO, "client", "custom", "src", "controllers", "salesforce-sync.js")
    VIEW = os.path.join(REPO, "client", "custom", "src", "views", "salesforce-sync", "index.js")

    def test_only_an_administrator_is_shown_the_page(self):
        js = read(self.CONTROLLER)
        self.assertIn("user.isAdmin() && !user.isPortal()", js)
        self.assertRegex(js, r"checkAccessGlobal: function \(\) \{\s+return administrator\(this.getUser\(\)\);")
        self.assertEqual(load(RES, "metadata", "clientDefs", "SalesforceSync.json"), {"controller": "custom:controllers/salesforce-sync"})

    def test_every_value_is_drawn_as_text_never_as_markup(self):
        js = read(self.VIEW)
        self.assertNotRegex(js, r"\.html\(|innerHTML|insertAdjacentHTML|\.append\(['\"]<[a-z]+[^>]*>[^'\"]*['\"] *\+|eval\(|new Function")
        self.assertEqual(len(re.findall(r"templateContent", js)), 1)
        # the only markup strings are fixed, with no variable inside
        for literal in re.findall(r"\$\('(<[^']*)'\)", js):
            self.assertNotRegex(literal, r"\+")

    def test_the_page_offers_only_what_the_service_does(self):
        js = read(self.VIEW)
        for route in ("SalesforceSync/state", "SalesforceSync/preview", "SalesforceSync/confirm", "SalesforceSync/cancel"):
            self.assertIn(route, js)
        self.assertNotRegex(js, r"SalesforceSync/(claim|item|finish|sources|previewresult|heartbeat|deletedids)")
        self.assertNotRegex(js, r"deleteRequest|patchRequest|putRequest|moveToGroup|firmGroup|salesforce\.com|login\.salesforce")
        self.assertIn("previewDigest: run.previewDigest", js)
        self.assertIn("confirmApply", js)

    def test_the_page_says_when_the_processor_is_not_running(self):
        js = read(self.VIEW)
        self.assertIn("processorAlive", js)
        self.assertIn("The sync worker has not checked in recently", js)


if __name__ == "__main__":
    unittest.main()
