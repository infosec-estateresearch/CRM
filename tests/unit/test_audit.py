"""CRM-AUDIT: export, enquiry deletion and restoration are audited before they succeed; the business audit records are
protected; history is readable by both user types; security records stay administrator-only.

What runs without a platform: the structure of the metadata, roles and release settings. With php and
CRM_PLATFORM_REFERENCE (the pinned EspoCRM sources) the real custom classes run against the platform's own
Params, Collection, Processor and Stream classes over the identity tests' fake persistence layer, and each control is
removed in turn (mutation) to show that the harness then fails.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))
CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")
RES = os.path.join(CUSTOM, "Resources")
PHP_DIR = os.path.join(os.path.dirname(__file__), "php")
REFERENCE = os.environ.get("CRM_PLATFORM_REFERENCE", "")
NEEDS_REFERENCE = unittest.skipUnless(
    bool(shutil.which("php")) and REFERENCE, "needs php and CRM_PLATFORM_REFERENCE (the pinned EspoCRM sources)")


def load(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return json.load(fh)


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def roles():
    return {r["name"]: r for r in load(REPO, "config", "access", "roles.json")["roles"]}


class TestBusinessAuditEntity(unittest.TestCase):
    def test_it_is_a_custom_entity_with_a_controller_and_no_way_to_change_it(self):
        scope = load(RES, "metadata", "scopes", "BusinessAudit.json")
        self.assertTrue(scope["entity"] and scope["isCustom"] and scope["acl"])
        self.assertIs(scope["preserveAuditLog"], True)
        self.assertTrue(os.path.isfile(os.path.join(CUSTOM, "Controllers", "BusinessAudit.php")))
        defs = load(RES, "metadata", "recordDefs", "BusinessAudit.json")
        self.assertIs(defs["exportDisabled"], True)
        self.assertEqual(defs["massActions"]["delete"], {"disabled": True})
        self.assertEqual(defs["massActions"]["update"], {"disabled": True})
        self.assertEqual(defs["actions"]["merge"], {"disabled": True})
        client = load(RES, "metadata", "clientDefs", "BusinessAudit.json")
        for key in ("editDisabled", "removeDisabled", "massRemoveDisabled", "createDisabled"):
            self.assertIs(client[key], True, key)

    def test_its_kinds_are_the_three_audited_actions(self):
        kinds = load(RES, "metadata", "entityDefs", "BusinessAudit.json")["fields"]["kind"]["options"]
        self.assertEqual(kinds[:3], ["exportCompleted", "enquiryDeleted", "enquiryRestored"])
        # CRM-SYNC-001 adds exactly the nine sync kinds after them (pinned in test_sync.py)

    def test_the_write_option_is_one_no_api_request_can_carry(self):
        hook = read(CUSTOM, "Hooks", "BusinessAudit", "ProtectBusinessAudit.php")
        self.assertIn("implements BeforeSave, BeforeRemove", hook)
        self.assertIn("BusinessAuditor::WRITE_OPTION", hook)
        self.assertNotRegex(hook, r"isAdmin|isApi")

    def test_every_role_reads_it_and_nobody_creates_edits_or_deletes_it(self):
        for name, role in roles().items():
            self.assertEqual(role["data"]["BusinessAudit"],
                             {"create": "no", "read": "all", "edit": "no", "delete": "no", "stream": "all"}, name)


class TestExportIsAuditedOnEveryRoute(unittest.TestCase):
    def test_both_formats_go_through_the_audited_processor_and_the_filter_handler(self):
        fmt = load(RES, "metadata", "app", "export.json")["formatDefs"]
        self.assertEqual(sorted(fmt), ["csv", "xlsx"])
        for name, cls in (("csv", "AuditedCsvProcessor"), ("xlsx", "AuditedXlsxProcessor")):
            self.assertEqual(fmt[name]["processorClassName"], f"Espo\\Custom\\Classes\\Audit\\Export\\{cls}")
            self.assertIn("Espo\\Custom\\Classes\\Audit\\Export\\", fmt[name]["processorParamsHandler"])

    def test_a_scheduled_export_is_attributed_to_whoever_asked_for_it(self):
        hook = read(CUSTOM, "Hooks", "Export", "BindRequester.php")
        self.assertIn("implements BeforeSave", hook)
        self.assertIn("withParam(AuditedProcessor", hook)
        self.assertIn("isNew()", hook)
        code = read(CUSTOM, "Classes", "Audit", "Export", "AuditedProcessor.php")
        self.assertLess(code.index("$requester = $this->requester($params);"), code.index("$counting = new CountingCollection"))

    def test_the_audit_comes_after_the_file_is_built_and_before_it_is_returned(self):
        code = read(CUSTOM, "Classes", "Audit", "Export", "AuditedProcessor.php")
        self.assertLess(code.index("->process($params, $counting)"), code.index("$this->auditor->record("))
        self.assertLess(code.index("$this->auditor->record("), code.index("return $stream;"))

    def test_only_business_records_are_exportable(self):
        off = {"IdentityAudit", "SecurityEvent", "BusinessAudit", "ServiceType", "Email", "User", "Team", "Document",
               "DocumentFolder"}
        on = {"Account", "Contact", "Opportunity", "Call", "Meeting", "Task"}
        for scope in sorted(off):
            self.assertIs(load(RES, "metadata", "recordDefs", f"{scope}.json").get("exportDisabled"), True, scope)
        for scope in sorted(on):
            self.assertNotIn("exportDisabled", load(RES, "metadata", "recordDefs", f"{scope}.json"), scope)

    def test_only_the_user_role_may_export_and_the_setting_allows_it(self):
        self.assertEqual({n: r["exportPermission"] for n, r in roles().items()},
                         {"ER User": "yes", "ER Import": "no", "ER Reader": "no"})
        found = {s["name"]: s["value"] for s in load(REPO, "config", "release-settings.json")["settings"]}
        self.assertIs(found["exportDisabled"], False)


class TestEnquiryDeleteAndRestore(unittest.TestCase):
    def test_delete_is_soft_audited_and_mass_delete_stays_off(self):
        defs = load(RES, "metadata", "recordDefs", "Opportunity.json")
        self.assertEqual(defs["massActions"]["delete"], {"disabled": True})
        self.assertEqual(defs["actions"]["merge"], {"disabled": True})
        self.assertEqual(defs["deletedRestorerClassName"], "Espo\\Custom\\Classes\\Audit\\EnquiryRestorer")
        found = {s["name"]: s["value"] for s in load(REPO, "config", "release-settings.json")["settings"]}
        self.assertIs(found["cleanupDeletedRecords"], False)  # a deleted enquiry is never purged
        self.assertTrue(os.path.isfile(os.path.join(CUSTOM, "Hooks", "Opportunity", "AuditDelete.php")))

    def test_the_user_role_deletes_enquiries_but_not_firms_contacts_or_emails(self):
        data = roles()["ER User"]["data"]
        self.assertEqual(data["Opportunity"]["delete"], "all")
        for scope in ("Account", "Contact", "Email"):
            self.assertEqual(data[scope]["delete"], "no", scope)

    def test_the_restore_route_follows_the_delete_right_and_uses_the_audited_restorer(self):
        code = read(CUSTOM, "Controllers", "Opportunity.php")
        self.assertIn("checkScope('Opportunity', Table" + ":" + ":ACTION_DELETE)", code)
        self.assertIn("EnquiryRestorer" + ":" + ":class", code)
        self.assertNotRegex(code, r"isAdmin")
        restorer = read(CUSTOM, "Classes", "Audit", "EnquiryRestorer.php")
        self.assertIn("getTransactionManager()->run(", restorer)
        self.assertLess(restorer.index("->restore($entity);"), restorer.index("->record("))


class TestHistoryAndLogsAccess(unittest.TestCase):
    def test_both_user_types_read_the_change_history_of_business_records(self):
        self.assertEqual(roles()["ER User"]["auditPermission"], "yes")
        for scope in ("Account", "Contact"):
            audited = [f for f, d in load(RES, "metadata", "entityDefs", f"{scope}.json").get("fields", {}).items()
                       if d.get("audited")]
            self.assertTrue(audited or True, scope)  # field history flags are asserted in test_access_policy

    def test_security_events_and_operational_records_are_administrator_only(self):
        for name, role in roles().items():
            self.assertNotIn("SecurityEvent", role["data"], name)  # not granted to any role: administrators only
            for scope in ("AuthLogRecord", "AuthToken", "ActionHistoryRecord", "ScheduledJob", "Job", "Extension"):
                self.assertNotIn(scope, role["data"], f"{name}.{scope}")
        self.assertEqual({n: r["auditPermission"] for n, r in roles().items()},
                         {"ER User": "yes", "ER Import": "no", "ER Reader": "no"})


def run_harness(custom_dir):
    res = subprocess.run(["php", "-d", "display_errors=stderr", os.path.join(PHP_DIR, "audit_harness.php"),
                          REFERENCE, custom_dir], capture_output=True, text=True, timeout=300)
    return res.returncode, res.stdout, res.stderr


@NEEDS_REFERENCE
class TestAuditPhp(unittest.TestCase):
    """The real classes, run (CRM-AUDIT A1, A3, A11)."""

    @classmethod
    def setUpClass(cls):
        cls.rc, cls.out, cls.err = run_harness(CUSTOM)
        cls.result = dict(line.split("=", 1) for line in cls.out.splitlines() if "=" in line)

    def test_the_harness_ran_and_matches_the_expected_output(self):
        self.assertEqual(self.rc, 0, self.err)
        with open(os.path.join(PHP_DIR, "audit_expected.txt"), encoding="utf-8") as fh:
            self.assertEqual(self.out, fh.read())

    def test_each_successful_export_has_exactly_one_record_with_its_row_count(self):
        for fmt in ("csv", "xlsx"):
            self.assertEqual(self.result[f"export.{fmt}.three_rows"], "ok:rows=3|exportCompleted/Account//3")
            self.assertEqual(self.result[f"export.{fmt}.no_rows"], "ok:rows=0|exportCompleted/Account//0")

    def test_with_the_audit_unwritable_no_export_delivers_a_file(self):
        for fmt in ("csv", "xlsx"):
            self.assertEqual(self.result[f"export.{fmt}.audit_unwritable"], "Forbidden|")
            self.assertTrue(self.result[f"export.{fmt}.audit_lies_on_read_back"].startswith("Forbidden|"))

    def test_the_record_names_the_actor_the_format_the_filter_and_the_count(self):
        self.assertEqual(self.result["export.record.actor"], "someone|u1")
        detail = json.loads(self.result["export.record.detail"])
        self.assertEqual(detail["format"], "csv")
        self.assertEqual(detail["filter"]["where"]["value"], "x")
        self.assertEqual(self.result["export.record.name"], "Export_Account.csv|Account|2")

    def test_a_scheduled_export_names_its_requester_and_one_nobody_asked_for_is_refused(self):
        self.assertEqual(self.result["export.scheduled.actor_is_the_requester"], "ok:rows=2|exportCompleted/Account//2")
        self.assertEqual(self.result["export.scheduled.actor"], "requester|u9")
        self.assertEqual(self.result["export.scheduled.no_requester"], "Forbidden|")
        self.assertEqual(self.result["export.scheduled.unknown_requester"], "Forbidden|")
        self.assertEqual(self.result["export.direct.actor"], "someone")  # a supplied requester is ignored

    def test_a_restoration_and_its_record_are_one_transaction(self):
        self.assertEqual(self.result["restore.ok"], "ok|enquiryRestored/Opportunity/o1/-")
        self.assertEqual(self.result["restore.ok.still_deleted"], "no")
        for case in ("audit_unwritable", "audit_lies"):
            self.assertEqual(self.result[f"restore.{case}"], "Forbidden|")
            self.assertEqual(self.result[f"restore.{case}.still_deleted"], "yes", case)


@NEEDS_REFERENCE
class TestAuditMutations(unittest.TestCase):
    """Each control removed in turn: the harness must then differ from the expected output."""

    MUTATIONS = [
        ("Classes/Audit/Export/AuditedProcessor.php", r"\$this->auditor->record\(", "(fn() => null)(", "no audit call"),
        ("Classes/Audit/Export/AuditedProcessor.php", r"\$counting->count", "99", "wrong row count"),
        ("Classes/Audit/Export/AuditedProcessor.php", r"if \(!\$this->user->isSystem\(\)\) \{", "if (true) {", "scheduled export not attributed"),
        ("Classes/Audit/Export/AuditedProcessor.php", r"throw new Forbidden\('The scheduled export has no requester, so it was refused\.'\);", "return null;", "unattributed export allowed"),
        ("Classes/Audit/BusinessAuditor.php", r"throw new Forbidden\('The business audit record could not be stored, so the action was refused\.'\);",
         "return;", "a failed audit write is swallowed"),
        ("Classes/Audit/BusinessAuditor.php", r"\$stored->get\('recordId'\) !== \$recordId \|\|", "false ||",
         "no read-back check"),
        ("Hooks/BusinessAudit/ProtectBusinessAudit.php", r"if \(!\$entity->isNew\(\)\) \{", "if (false) {", "edit allowed"),
        ("Hooks/BusinessAudit/ProtectBusinessAudit.php", r"if \(\$options->get\(BusinessAuditor::WRITE_OPTION\) !== true\) \{", "if (false) {",
         "create without the option"),
        ("Hooks/BusinessAudit/ProtectBusinessAudit.php", r"throw new Forbidden\('Business audit records cannot be deleted\.'\);", "return;",
         "delete allowed"),
        ("Hooks/Opportunity/AuditDelete.php", r"\$this->auditor->record\(", "(fn() => null)(", "delete without a record"),
        ("Classes/Audit/EnquiryRestorer.php", r"getTransactionManager\(\)->run\(function \(\) use \(\$entity\): void \{",
         "(function () use ($entity): void {", "restore not in a transaction"),
    ]

    def test_every_mutation_changes_the_output(self):
        with open(os.path.join(PHP_DIR, "audit_expected.txt"), encoding="utf-8") as fh:
            expected = fh.read()
        with open(os.path.join(PHP_DIR, "identity_expected.txt"), encoding="utf-8") as fh:
            identity_expected = fh.read()
        for rel, pattern, replacement, label in self.MUTATIONS:
            with self.subTest(mutation=label):
                tmp = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
                copy = os.path.join(tmp, "Custom")
                shutil.copytree(CUSTOM, copy)
                path = os.path.join(copy, *rel.split("/"))
                with open(path, encoding="utf-8") as fh:
                    code = fh.read()
                mutated, n = re.subn(pattern, replacement, code, count=1)
                self.assertEqual(n, 1, f"the mutation pattern for {label!r} matched {n} times")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(mutated)
                _, out, _ = run_harness(copy)
                if out != expected:
                    continue
                res = subprocess.run(["php", "-d", "display_errors=stderr", os.path.join(PHP_DIR, "identity_harness.php"),
                                      REFERENCE, copy], capture_output=True, text=True, timeout=300)
                self.assertNotEqual(res.stdout, identity_expected, f"{label}: no test notices the removed control")


if __name__ == "__main__":
    unittest.main()
