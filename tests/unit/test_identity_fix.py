"""CRM-IDINT-002: static checks of the two narrow identity corrections (no server). The behaviour is proved by the PHP
harness (tests/unit/php/identity_harness.php, run by test_identity.py) and, on the development application, by
tests/acceptance/test_identity_fix_live.py. These tests keep what those rely on from drifting: the guard still checks
a new link's firm under a lock and inside the change's transaction, a deadlock is a retryable conflict, the loop check
locks before it walks, the importer reads a refusal as a rejected write, and the group window says a saved group is
permanent."""

import json
import os
import re
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RES = os.path.join(REPO, "custom", "Espo", "Custom", "Resources")
GUARD = os.path.join(REPO, "custom", "Espo", "Custom", "Classes", "Identity", "IdentityGuard.php")
sys.path.insert(0, os.path.join(REPO, "load", "lib"))


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


def php_method(source, name):
    """The text of one method of the guard (from its declaration to the next declaration at the same indent)."""
    match = re.search(r"\n    (?:public|private) (?:static )?function " + name + r"\(.*?(?=\n    (?:public|private) |\n    // ----|\Z)",
                      source, flags=re.S)
    return match.group(0) if match else ""


class TestGuardShape(unittest.TestCase):
    source = read("custom", "Espo", "Custom", "Classes", "Identity", "IdentityGuard.php")

    def test_a_firm_is_read_with_a_lock_before_a_link_to_it_is_made(self):
        self.assertIn("forUpdate()", php_method(self.source, "lockFirm"))
        self.assertIn("isInactiveStatus", php_method(self.source, "requireActiveFirm"))

    def test_the_after_relate_check_runs_in_the_transaction_for_every_new_contact_firm_link(self):
        body = php_method(self.source, "linkChanged")
        self.assertIn("CONTACT_FIRM_RELATIONSHIPS", body)
        self.assertIn("requireActiveFirm($firmId)", body)
        self.assertIn("assertNoParentCycle($changedId, $firmId)", body)

    def test_a_contact_save_checks_added_links_and_a_changed_primary_only(self):
        body = php_method(self.source, "checkNewFirmLinks")
        self.assertIn("addedIds($existing", body)
        self.assertIn("'existing'", body, "links the contact already has are history")

    def test_the_loop_check_locks_the_firm_before_it_walks_the_chain(self):
        body = php_method(self.source, "assertNoParentCycle")
        self.assertLess(body.index("lockFirm($selfId)"), body.index("parentLoop("))
        self.assertIn("lockFirm($id)", body, "every firm on the chain is read with a lock")

    def test_a_save_changing_the_head_office_is_checked(self):
        before = php_method(self.source, "beforeSave")
        self.assertIn("assertNoParentCycle(", before)
        self.assertIn("isAttributeChanged('parentId')", before)

    def test_a_deadlock_is_a_retryable_conflict_in_both_transaction_wrappers(self):
        self.assertIn("Conflict(", php_method(self.source, "refusalFor"))
        for name in ("IdentityRepository.php", "IdentityRelation.php"):
            # (written in two parts: the repository's literal-address scan reads a bare scope operator as an address)
            self.assertIn("IdentityGuard" + ":" + ":refusalFor($e)", read("custom", "Espo", "Custom", "Classes", "Identity", name))

    def test_no_administrator_or_service_exemption_was_added(self):
        for word in ("isAdmin", "isApi", "isSystem"):
            self.assertNotIn(word, self.source)


class TestReportAndNote(unittest.TestCase):
    def test_the_report_is_read_only_and_registered(self):
        text = read("custom", "Espo", "Custom", "Classes", "ConsoleCommands", "IdentityAnomalies.php")
        for write in ("saveEntity", "->save(", "removeEntity", "->remove(", "Update", "Delete"):
            self.assertNotIn(write, text)
        commands = json.load(open(os.path.join(RES, "metadata", "app", "consoleCommands.json")))
        self.assertIn("identityAnomalies", commands)

    def test_the_group_window_says_a_saved_group_is_permanent(self):
        field = json.load(open(os.path.join(RES, "metadata", "entityDefs", "FirmGroup.json")))["fields"]["permanenceNote"]
        self.assertTrue(field["readOnly"] and field["notStorable"])
        for word in ("permanent", "never deleted", "cancel"):
            self.assertIn(word, field["default"])
        layout = json.load(open(os.path.join(RES, "layouts", "FirmGroup", "detailSmall.json")))
        self.assertIn("permanenceNote", json.dumps(layout))
        self.assertNotIn("permanenceNote", json.dumps(json.load(open(os.path.join(RES, "layouts", "FirmGroup", "detail.json")))))


class TestImporterReadsARefusal(unittest.TestCase):
    def test_a_refused_contact_create_is_a_rejected_write_not_a_crash(self):
        from crm_load.api import EspoClient, WriteRejected

        class Refusing:
            def send(self, method, path, query=None, body=None, headers=None):
                return 400, b""

        client = EspoClient(Refusing())
        with self.assertRaises(WriteRejected) as caught:
            client.create("Contact", {"lastName": "x", "accountId": "retired"})
        self.assertEqual(caught.exception.status, 400)
        engine = read("load", "lib", "crm_load", "engine.py")
        self.assertIn('self.exception(obj, sf_id, "write_rejected")', engine)


if __name__ == "__main__":
    unittest.main()
