"""CRM-ACC-001B unit tests (item 2): mass update cannot change identity relationships or status.

Executed here: the real MassUpdateGuard, IdentityPolicy::massUpdateProtected and the MassUpdate action under php, with
the platform's real Data, Params, Result and Forbidden classes from the pinned reference (CRM_PLATFORM_REFERENCE; gated
on php and that variable); mutations of the PHP prove each control matters; static checks of the route, the record
definitions, the screen metadata and the identity matrix.
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")
RES = os.path.join(CUSTOM, "Resources")
PHP_DIR = os.path.join(os.path.dirname(__file__), "php")

_spec = importlib.util.spec_from_file_location("identity_matrix_under_test",
                                               os.path.join(REPO, "tests", "acceptance", "identity_matrix.py"))
matrix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(matrix)

HAVE_PHP = bool(shutil.which("php"))
REFERENCE = os.environ.get("CRM_PLATFORM_REFERENCE", "")
NEEDS_REFERENCE = unittest.skipUnless(
    HAVE_PHP and REFERENCE, "needs php and CRM_PLATFORM_REFERENCE (the pinned EspoCRM sources)")

ENTITIES = ("Account", "Contact", "Opportunity")
ACTION = "Espo\\Custom\\Classes\\Identity\\MassAction\\MassUpdate"
SELF = "self" + ":" + ":"  # the literal-address scan reads a bare PHP scope operator as an address
ROUTE_CLASS = "Espo\\Custom\\Classes\\Identity\\Api\\PostMassAction"


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def load(*parts):
    return json.loads(read(*parts))


def run_php(root):
    res = subprocess.run(["php", "-d", "display_errors=stderr", os.path.join(PHP_DIR, "mass_update_harness.php"),
                          REFERENCE, root], capture_output=True, text=True, timeout=120)
    return res.stdout, res.stderr, res.returncode


@NEEDS_REFERENCE
class TestMassUpdatePhp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out, cls.err, cls.rc = run_php(CUSTOM)
        cls.lines = dict(line.split("=", 1) for line in cls.out.splitlines() if "=" in line and line[0] != " ")

    def test_the_php_runs_clean(self):
        self.assertEqual((self.rc, self.err), (0, ""))

    def test_the_output_is_the_reviewed_output(self):
        self.assertEqual(self.out, read(PHP_DIR, "mass_update_expected.txt"))

    def test_every_protected_attribute_is_refused_for_each_entity_and_each_input_shape(self):
        for name in ("Account.parentId", "Account.parentName", "Account.identityStatus", "Account.successorId",
                     "Account.successorName", "Account.branchesIds", "Account.predecessorsIds",
                     "Account.contactsIds", "Account.opportunitiesIds", "Account.action_only", "Account.mixed",
                     "Account.flat_parentId", "Account.flat_status", "Contact.accountId", "Contact.accountName",
                     "Contact.accountsIds", "Contact.accountsColumns", "Contact.accountsNames",
                     "Contact.identityStatus", "Contact.successorId", "Contact.predecessorsIds",
                     "Contact.flat_accountId", "Opportunity.accountId", "Opportunity.accountName",
                     "Opportunity.flat_accountId"):
            self.assertEqual(self.lines["guard." + name], "Forbidden", name)

    def test_ordinary_fields_are_still_mass_updatable(self):
        for name in ("Account.ordinary", "Account.flat_ordinary", "Contact.ordinary", "Opportunity.ordinary",
                     "Account.no_data", "Account.empty", "Lead.parentId"):
            self.assertEqual(self.lines["guard." + name], "ok", name)

    def test_the_action_refuses_before_it_hands_over_and_hands_over_the_right_action(self):
        out = self.out
        for entity, delegate in (("Account", "platform"), ("Contact", "platform"), ("Opportunity", "enquiry")):
            self.assertIn(f"  delegate={delegate}\naction.{entity}.ordinary=ok\n", out)
            self.assertEqual(self.lines[f"action.{entity}.protected"], "Forbidden")
        self.assertEqual(out.count("delegate="), 3, "a refused request reached a delegate")


@NEEDS_REFERENCE
class TestMassUpdateControlsMatter(unittest.TestCase):
    """Non-vacuity: with any one control removed from a copy of the PHP the output changes."""

    MUTATIONS = {
        "guard no longer throws": ("Classes/Identity/MassUpdateGuard.php", "if ($protected !== []) {",
                                   "if (false) {"),
        "status is not protected": ("Classes/Identity/IdentityPolicy.php", "$stems[] = 'identityStatus';", ""),
        # A foreign key is protected twice (by its own stem and by its link); both are removed together.
        "foreign keys and their links are not protected": [
            ("Classes/Identity/IdentityPolicy.php",
             "foreach (array_keys(" + SELF + "FOREIGN_KEYS[$entityType]) as $attribute) {",
             "foreach ([] as $attribute) {"),
            ("Classes/Identity/IdentityPolicy.php",
             "foreach (array_keys(" + SELF + "LINKS[$entityType] ?? []) as $link) {", "foreach ([] as $link) {")],
        "link lists are not protected": ("Classes/Identity/IdentityPolicy.php",
                                         "foreach (array_keys(" + SELF + "LINKS[$entityType] ?? []) as $link) {",
                                         "foreach ([] as $link) {"),
        "suffixes are not stripped": ("Classes/Identity/IdentityPolicy.php", "(Ids|Id|Names|Name|Columns)", "(Zz)"),
        "the flat input is not read": ("Classes/Identity/MassUpdateGuard.php",
                                       "$attributes = array_keys(get_object_vars($data));", "$attributes = [];"),
        "actions are not read": ("Classes/Identity/MassUpdateGuard.php",
                                 "$attributes = array_merge($attributes, array_keys(get_object_vars($actions)));", ""),
        "the action does not guard": ("Classes/Identity/MassAction/MassUpdate.php",
                                      "$this->guard->refuse($entityType, $data->getRaw());", ""),
        "the enquiry action is skipped": ("Classes/Identity/MassAction/MassUpdate.php",
                                          "$entityType === 'Opportunity'", "false"),
    }

    def test_each_mutation_changes_the_output(self):
        expected = read(PHP_DIR, "mass_update_expected.txt")
        for name, edits in self.MUTATIONS.items():
            if isinstance(edits, tuple):
                edits = [edits]
            with tempfile.TemporaryDirectory() as tmp:
                root = os.path.join(tmp, "Custom")
                shutil.copytree(CUSTOM, root)
                for path, old, new in edits:
                    text = read(root, path)
                    self.assertIn(old, text, name)
                    with open(os.path.join(root, path), "w", encoding="utf-8") as fh:
                        fh.write(text.replace(old, new, 1))
                out, err, rc = run_php(root)
                self.assertNotEqual(out, expected, f"{name}: output unchanged ({rc} {err[:200]})")


class TestMassUpdateWiring(unittest.TestCase):
    def test_the_three_entities_use_the_guarded_action(self):
        for entity in ENTITIES:
            defs = load(RES, "metadata", "recordDefs", f"{entity}.json")
            self.assertEqual(defs["massActions"]["update"], {"implementationClassName": ACTION}, entity)

    def test_the_firm_and_contact_mass_delete_stays_disabled(self):
        for entity in ("Account", "Contact"):
            self.assertEqual(load(RES, "metadata", "recordDefs", f"{entity}.json")["massActions"]["delete"],
                             {"disabled": True}, entity)

    def test_the_request_route_is_the_refusing_route_and_comes_from_custom(self):
        routes = load(RES, "routes.json")
        # The other custom routes are the password routes CRM-ACC-001C switches off (test_passwords_2fa.py).
        self.assertEqual([r for r in routes if r["route"] == "/MassAction"],
                         [{"route": "/MassAction", "method": "post", "actionClassName": ROUTE_CLASS}])

    def test_the_route_refuses_before_it_hands_to_the_platform(self):
        src = read(CUSTOM, "Classes", "Identity", "Api", "PostMassAction.php")
        refuse = src.index("$this->guard->refuse(")
        hand = src.index("return $this->platform->process($request);")
        self.assertLess(refuse, hand)
        self.assertIn("$action === 'update'", src)
        self.assertIn("Espo\\Core\\MassAction\\Api\\PostProcess", src)

    def test_the_guard_has_no_exemption(self):
        for rel in ("Classes/Identity/MassUpdateGuard.php", "Classes/Identity/MassAction/MassUpdate.php",
                    "Classes/Identity/Api/PostMassAction.php"):
            src = read(CUSTOM, rel)
            for word in ("isAdmin", "isSuperAdmin", "isApi", "getUser", "Acl"):
                self.assertNotIn(word, src, f"{rel}: {word}")

    def test_the_protected_fields_are_hidden_from_the_mass_update_screen(self):
        hidden = {"Account": ["parent", "identityStatus", "successor", "branches", "predecessors"],
                  "Contact": ["account", "accounts", "identityStatus", "successor", "predecessors"],
                  "Opportunity": ["account"]}
        for entity, fields in hidden.items():
            defs = load(RES, "metadata", "entityDefs", f"{entity}.json")["fields"]
            for field in fields:
                self.assertIs(defs[field].get("layoutMassUpdateDisabled"), True, f"{entity}.{field}")

    def test_the_route_exists_in_the_pinned_platform_with_the_same_shape(self):
        if not REFERENCE:
            self.skipTest("needs CRM_PLATFORM_REFERENCE")
        routes = load(REFERENCE, "application", "Espo", "Resources", "routes.json")
        mine = [r for r in routes if r["route"] == "/MassAction" and r["method"] == "post"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["actionClassName"], "Espo\\Core\\MassAction\\Api\\PostProcess")


class TestMassUpdateMatrix(unittest.TestCase):
    def test_every_mass_update_cell_is_refused_for_every_kind_and_none_is_removed(self):
        for rel in matrix.RELATIONSHIPS:
            for kind in matrix.KINDS:
                self.assertEqual(matrix.expectation(rel, "mass_update", kind)[0], "refused", (rel, kind))
        self.assertEqual(len(matrix.cells()), len(matrix.RELATIONSHIPS) * len(matrix.ROUTES) * len(matrix.KINDS))
        self.assertEqual(matrix.problems(), [])

    def test_the_firm_link_cell_is_driven_not_skipped(self):
        self.assertNotIn(("contactFirmLink", "mass_update"), matrix.NA)
        self.assertIn('"contactFirmLink": {"accountsIds"', read(REPO, "tests", "acceptance", "test_identity.py")
                      .replace("\n                ", " "))

    def test_the_reason_names_the_work_order(self):
        self.assertIn("CRM-ACC-001B", matrix.expectation("parentFirm", "mass_update", "admin")[1])


if __name__ == "__main__":
    unittest.main()
