"""Live acceptance tests for CRM-UX-001 (the contact and firm workflow). Synthetic accounts only; run against crm-dev
from the repository root:

    export CRM_BASE_URL=http://<CRM_BIND_IP>:8180
    export CRM_TOOL_USERNAME=er-tooling  CRM_TOOL_SECRET_FILE=...      # never stored
    python3 -I -B -m unittest discover -s tests/acceptance -p test_ux_live.py -v

Skipped unless the three variables are set. Records made here are named ux-test-*; groups cannot be deleted, so they
remain. The accounts are named acc-ux-* and end deactivated. The browser side (the search, the windows, the
confirmations) is proved by journey J11; this proves what the server must hold for it:

  U1  adding several firms to a group is one guarded move each: N firms leave N audit records of their own; a firm that
      was moved by someone else meanwhile is refused (409) without stopping the others
  U2  a branch can be created with its head office (what the branches panel's Create does), by both user types, and
      leaves one audit record of the parent
  U3  a contact made with a firm is stored against that firm's FirmID, and its list shows the firm's group
  U4  the firm screen is served as two tabs (Overview, Account) with the branches panel
  U5  the contact's firm search (primary filter "active") does not offer a superseded firm
"""

import os
import secrets
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import account_setup  # noqa: E402
import crm_api  # noqa: E402

REQUIRED_ENV = (crm_api.ENV_BASE_URL, crm_api.ENV_USERNAME, crm_api.ENV_SECRET_FILE)
PREFIX = "ux-test-"

BASE = ADMIN = USER = None
CREATED_USERS = []


def status(fn):
    try:
        fn()
        return 200
    except crm_api.ApiError as err:
        return err.status


def setUpModule():
    global BASE, ADMIN, USER
    missing = [n for n in REQUIRED_ENV if not os.environ.get(n)]
    if missing:
        raise unittest.SkipTest(f"live CRM-UX-001 acceptance needs {', '.join(missing)}")
    BASE = os.environ[crm_api.ENV_BASE_URL]
    username, password = crm_api.credentials_from_env()
    ADMIN = crm_api.EspoClient(BASE, username, password)
    roles = ADMIN.list_all("Role", crm_api.where_params([("equals", "name", "ER User")]))
    if len(roles) != 1:
        raise AssertionError("the ER User role is not provisioned (scripts/provision_access.py)")
    name = "acc-ux-" + secrets.token_hex(3)
    temporary = account_setup.strong_password()
    record = ADMIN.create("User", {"userName": name, "password": temporary, "passwordConfirm": temporary,
                                   "type": "regular", "lastName": "Workflow", "isActive": True,
                                   "rolesIds": [roles[0]["id"]]})
    CREATED_USERS.append(record["id"])
    own, secret = account_setup.onboard(BASE, name, temporary)
    USER = crm_api.EspoClient(BASE, name, own, totp_secret=secret)


def tearDownModule():
    for user_id in CREATED_USERS:
        try:
            ADMIN.call("PUT", f"User/{user_id}", data={"isActive": False})
        except crm_api.ApiError:
            pass


def clients():
    return (("user", USER), ("administrator", ADMIN))


def tag():
    return secrets.token_hex(4)


def audits(firm_id):
    return ADMIN.call("GET", "IdentityAudit", params={
        "maxSize": 50, "where[0][type]": "equals", "where[0][attribute]": "recordId", "where[0][value]": firm_id,
        "where[1][type]": "equals", "where[1][attribute]": "relationship", "where[1][value]": "firmGroup"})["total"]


def move(client, firm, expected, group):
    return client.call("POST", "Account/action/moveToGroup",
                       data={"id": firm, "expectedGroupId": expected, "groupId": group})


class TestAddingSeveralFirms(unittest.TestCase):
    def test_each_firm_is_one_guarded_move_with_its_own_audit_record(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                group = client.create("FirmGroup", {"name": PREFIX + tag()})["id"]
                other = client.create("FirmGroup", {"name": PREFIX + tag()})["id"]
                firms = [client.create("Account", {"name": PREFIX + "firm-" + tag()})["id"] for _ in range(3)]
                elsewhere = client.create("Account", {"name": PREFIX + "firm-" + tag(), "firmGroupId": other})["id"]
                before = {f: audits(f) for f in firms + [elsewhere]}
                for firm in firms:
                    move(client, firm, None, group)
                move(client, elsewhere, other, group)
                for firm in firms + [elsewhere]:
                    self.assertEqual(ADMIN.call("GET", f"Account/{firm}")["firmGroupId"], group)
                    self.assertEqual(audits(firm), before[firm] + 1, "one audit record for each move")

    def test_a_firm_moved_meanwhile_is_refused_and_the_others_still_move(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                group, rival = (client.create("FirmGroup", {"name": PREFIX + tag()})["id"] for _ in range(2))
                a, b, c = (client.create("Account", {"name": PREFIX + "firm-" + tag()})["id"] for _ in range(3))
                move(ADMIN, b, None, rival)  # someone else moves b after the picker read it as ungrouped
                move(client, a, None, group)
                self.assertEqual(status(lambda: move(client, b, None, group)), 409)
                move(client, c, None, group)
                self.assertEqual(ADMIN.call("GET", f"Account/{b}")["firmGroupId"], rival)
                self.assertEqual([ADMIN.call("GET", f"Account/{x}")["firmGroupId"] for x in (a, c)], [group, group])


class TestBranches(unittest.TestCase):
    def test_a_branch_is_created_with_its_head_office_and_audited(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                head = client.create("Account", {"name": PREFIX + "head-" + tag()})["id"]
                branch = client.create("Account", {"name": PREFIX + "branch-" + tag(), "parentId": head,
                                                   "billingAddressPostalCode": "BR2 2BR"})["id"]
                self.assertEqual(ADMIN.call("GET", f"Account/{branch}")["parentId"], head)
                listed = ADMIN.call("GET", f"Account/{head}/branches", params={"maxSize": 10})["list"]
                self.assertIn(branch, [row["id"] for row in listed])
                rows = ADMIN.call("GET", "IdentityAudit", params={
                    "maxSize": 20, "where[0][type]": "equals", "where[0][attribute]": "recordId",
                    "where[0][value]": branch, "where[1][type]": "equals", "where[1][attribute]": "relationship",
                    "where[1][value]": "parentFirm"})
                self.assertEqual(rows["total"], 1)


class TestContactAtAFirm(unittest.TestCase):
    def test_the_contact_is_stored_against_the_firm_and_its_list_shows_the_group(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                group = client.create("FirmGroup", {"name": PREFIX + tag()})["id"]
                firm = client.create("Account", {"name": PREFIX + "firm-" + tag(), "firmGroupId": group})["id"]
                last = PREFIX + "contact-" + tag()
                contact = client.create("Contact", {"firstName": "Ux", "lastName": last, "accountsIds": [firm],
                                                    "accountId": firm})["id"]
                stored = ADMIN.call("GET", f"Contact/{contact}")
                self.assertEqual((stored["accountId"], stored["accountsIds"], stored["groupId"]), (firm, [firm], group))
                listed = client.call("GET", "Contact", params={"select": "name,accountId,accountName,groupId,groupName",
                                                               "where[0][type]": "equals",
                                                               "where[0][attribute]": "lastName",
                                                               "where[0][value]": last})["list"]
                self.assertEqual([(r["accountId"], r["groupId"]) for r in listed], [(firm, group)])
                self.assertTrue(listed[0]["groupName"])


class TestFirmSearch(unittest.TestCase):
    def test_a_superseded_firm_is_not_offered_to_a_new_contact(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                marker = PREFIX + "search-" + tag()
                old = client.create("Account", {"name": marker + " old"})["id"]
                new = client.create("Account", {"name": marker + " new"})["id"]
                client.call("PUT", f"Account/{old}", data={"identityStatus": "superseded", "successorId": new})
                params = {"maxSize": 10, "select": "name,identityStatus", "primaryFilter": "active",
                          "where[0][type]": "startsWith", "where[0][attribute]": "name", "where[0][value]": marker}
                self.assertEqual([r["id"] for r in client.call("GET", "Account", params=params)["list"]], [new])


class TestFirmScreenLayout(unittest.TestCase):
    def test_two_tabs_with_the_branches_panel(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                layout = client.call("GET", "Account/layout/bottomPanelsDetail")
                breaks = sorted((v["index"], v["tabLabel"]) for v in layout.values() if v.get("tabBreak"))
                self.assertEqual(breaks, [(0, "Overview"), (2, "$Account")])
                panels = {k for k, v in layout.items() if not v.get("tabBreak")}
                self.assertEqual(panels, {"stream", "branches", "contacts", "opportunities", "documents"})


if __name__ == "__main__":
    unittest.main()
