"""Live acceptance tests for CRM-FG-001 (firm groups). Synthetic accounts only; run against crm-dev from the repository root:

    export CRM_BASE_URL=http://<CRM_BIND_IP>:8180
    export CRM_TOOL_USERNAME=er-tooling  CRM_TOOL_SECRET_FILE=...      # never stored
    python3 -I -B -m unittest discover -s tests/acceptance -p test_firmgroup.py -v

Skipped unless the three variables are set. Groups are never deleted (that is the product rule), so every run leaves
groups named fg-test-* and firms named fg-test-firm-*: that is the cost of proving it on a dev application. The
accounts made here are named acc-fg-* and end deactivated. Existing firms are only read.

What it proves:
  F1  a group has a permanent unique id; it cannot be changed, deleted or merged by either user type
  F2  a firm is in one group or none; the group can be chosen when the firm is created
  F3  membership changes only through the guarded move: every other route (edit, mass update, link, unlink from
      either side, group edit) is refused for both user types and changes nothing
  F4  a move is audited; a stale move changes nothing (409); simultaneous moves of one firm: exactly one wins
  F5  a retired or superseded group takes no members; a group with members cannot be retired
  F6  a contact's GroupID is its primary firm's group, never stored
  F7  the parent and branch graph of every existing firm is unchanged by all of it
  F8  ER Import and ER Reader users read groups and change nothing
"""

import os
import secrets
import subprocess
import sys
import threading
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import account_setup  # noqa: E402
import crm_api  # noqa: E402

REQUIRED_ENV = (crm_api.ENV_BASE_URL, crm_api.ENV_USERNAME, crm_api.ENV_SECRET_FILE)
STACK = os.environ.get("CRM_STACK", "crm-dev")
PREFIX = "fg-test-"

BASE = ADMIN = USER = IMPORT = READER = None
CREATED_USERS = []
FINGERPRINT = {}


def sql(statement):
    return subprocess.run(["docker", "exec", f"{STACK}-crm-db-1", "sh", "-c",
                           f'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" "$MARIADB_DATABASE" -N -e "{statement}"'],
                          capture_output=True, text=True, timeout=120)


def status(fn):
    try:
        fn()
        return 200
    except crm_api.ApiError as err:
        return err.status


def human(role_name, tag):
    roles = ADMIN.list_all("Role", crm_api.where_params([("equals", "name", role_name)]))
    if len(roles) != 1:
        raise AssertionError(f"the {role_name} role is not provisioned (scripts/provision_access.py)")
    name = f"acc-fg-{tag}-" + secrets.token_hex(3)
    temporary = account_setup.strong_password()
    record = ADMIN.create("User", {"userName": name, "password": temporary, "passwordConfirm": temporary,
                                   "type": "regular", "lastName": "Group", "isActive": True,
                                   "rolesIds": [roles[0]["id"]]})
    CREATED_USERS.append(record["id"])
    own, secret = account_setup.onboard(BASE, name, temporary)
    return crm_api.EspoClient(BASE, name, own, totp_secret=secret)


def fingerprint():
    rows = ADMIN.list_all("Account", {"select": "parentId,successorId,identityStatus"})
    return {r["id"]: (r.get("parentId"), r.get("successorId"), r.get("identityStatus")) for r in rows}


def setUpModule():
    global BASE, ADMIN, USER, IMPORT, READER
    missing = [n for n in REQUIRED_ENV if not os.environ.get(n)]
    if missing:
        raise unittest.SkipTest(f"live CRM-FG-001 acceptance needs {', '.join(missing)}")
    BASE = os.environ[crm_api.ENV_BASE_URL]
    username, password = crm_api.credentials_from_env()
    ADMIN = crm_api.EspoClient(BASE, username, password)
    USER = human("ER User", "user")
    IMPORT = human("ER Import", "import")
    READER = human("ER Reader", "reader")
    FINGERPRINT.update(fingerprint())


def tearDownModule():
    for user_id in CREATED_USERS:
        try:
            ADMIN.call("PUT", f"User/{user_id}", data={"isActive": False})
        except crm_api.ApiError:
            pass


def managers():
    return (("user", USER), ("administrator", ADMIN))


def mk_group(client, **extra):
    data = {"name": PREFIX + secrets.token_hex(4)}
    data.update(extra)
    return client.create("FirmGroup", data)["id"]


def mk_firm(client, group=None):
    data = {"name": PREFIX + "firm-" + secrets.token_hex(4)}
    if group:
        data["firmGroupId"] = group
    return client.create("Account", data)["id"]


def group_of(firm):
    return ADMIN.call("GET", f"Account/{firm}").get("firmGroupId")


def move(client, firm, expected, target):
    return client.call("POST", "Account/action/moveToGroup",
                       data={"id": firm, "expectedGroupId": expected, "groupId": target})


def audit(firm):
    return ADMIN.list_all("IdentityAudit", crm_api.where_params(
        [("equals", "recordId", firm), ("equals", "relationship", "firmGroup")]))


class TestGroups(unittest.TestCase):
    def test_both_user_types_create_and_edit_groups_and_the_id_is_permanent(self):
        for who, client in managers():
            with self.subTest(who=who):
                group = mk_group(client, description="d")
                self.assertRegex(group, r"^[0-9a-z]{17}$")
                record = client.call("GET", f"FirmGroup/{group}")
                self.assertEqual((record["identityStatus"], record["successorId"]), ("active", None))
                client.call("PUT", f"FirmGroup/{group}", data={"name": PREFIX + "renamed-" + secrets.token_hex(3)})
                client.call("PUT", f"FirmGroup/{group}", data={"id": "x" * 17})
                self.assertEqual(client.call("GET", f"FirmGroup/{group}")["id"], group)

    def test_the_name_is_required_and_a_new_group_is_active_with_no_members(self):
        for who, client in managers():
            with self.subTest(who=who):
                self.assertIn(status(lambda: client.create("FirmGroup", {"description": "no name"})), (400, 422))
                self.assertEqual(status(lambda: mk_group(client, identityStatus="retired")), 400)
                self.assertEqual(status(lambda: mk_group(client, membersIds=[mk_firm(client)])), 403)

    def test_a_group_is_never_deleted_or_merged_or_mass_changed(self):
        for who, client in managers():
            group = mk_group(client)
            with self.subTest(who=who):
                self.assertEqual(status(lambda: client.delete("FirmGroup", group)), 403)
                self.assertEqual(status(lambda: client.call("POST", "MassAction", data={
                    "entityType": "FirmGroup", "action": "delete", "params": {"ids": [group]}})), 403)
                self.assertIn(status(lambda: client.call("POST", "MassAction", data={
                    "entityType": "FirmGroup", "action": "update",
                    "params": {"ids": [group]}, "data": {"description": "x"}})), (400, 403))
                self.assertEqual(status(lambda: client.call("POST", "Action", data={
                    "action": "merge", "entityType": "FirmGroup", "id": group, "sourceIdList": [group]})), 403)
                self.assertEqual(client.call("GET", f"FirmGroup/{group}")["id"], group)

    def test_import_and_reader_users_read_groups_and_change_nothing(self):
        group = mk_group(USER)
        for who, client in (("import", IMPORT), ("reader", READER)):
            with self.subTest(who=who):
                self.assertEqual(client.call("GET", f"FirmGroup/{group}")["id"], group)
                self.assertEqual(status(lambda: mk_group(client)), 403)
                self.assertEqual(status(lambda: client.call("PUT", f"FirmGroup/{group}", data={"description": "x"})), 403)
                self.assertEqual(status(lambda: client.delete("FirmGroup", group)), 403)
                firm = mk_firm(USER)
                self.assertEqual(status(lambda: move(client, firm, None, group)), 403)
                self.assertIsNone(group_of(firm))


class TestMembership(unittest.TestCase):
    def test_a_group_can_be_chosen_when_a_firm_is_created_and_is_audited(self):
        for who, client in managers():
            with self.subTest(who=who):
                group = mk_group(client)
                firm = mk_firm(client, group)
                self.assertEqual(group_of(firm), group)
                rows = audit(firm)
                self.assertEqual(len(rows), 1, rows)
                self.assertEqual((rows[0]["previousValue"], rows[0]["newValue"]), ("", group))
                independent = mk_firm(client)
                self.assertIsNone(group_of(independent))
                self.assertEqual(audit(independent), [])

    def test_creation_into_a_missing_or_retired_group_is_refused_and_creates_nothing(self):
        for who, client in managers():
            with self.subTest(who=who):
                retired = mk_group(client)
                client.call("PUT", f"FirmGroup/{retired}", data={"identityStatus": "retired"})
                name = PREFIX + "never-" + secrets.token_hex(3)
                self.assertEqual(status(lambda: client.create("Account", {"name": name, "firmGroupId": retired})), 400)
                self.assertIn(status(lambda: client.create("Account", {"name": name, "firmGroupId": "doesnotexist12345"})),
                              (400, 403, 404))
                found = ADMIN.list_all("Account", crm_api.where_params([("equals", "name", name)]))
                self.assertEqual(found, [])

    def test_a_move_in_between_and_out_is_audited_each_time(self):
        for who, client in managers():
            with self.subTest(who=who):
                a, b = mk_group(client), mk_group(client)
                firm = mk_firm(client)
                self.assertTrue(move(client, firm, None, a))
                self.assertTrue(move(client, firm, a, b))
                self.assertTrue(move(client, firm, b, None))
                self.assertIsNone(group_of(firm))
                trail = sorted((r["previousValue"], r["newValue"]) for r in audit(firm))
                self.assertEqual(trail, sorted([("", a), (a, b), (b, "")]))

    def test_a_move_to_the_group_it_is_already_in_changes_nothing(self):
        group, firm = mk_group(USER), None
        firm = mk_firm(USER, group)
        before = len(audit(firm))
        self.assertFalse(move(USER, firm, group, group))
        self.assertEqual(len(audit(firm)), before)

    def test_a_stale_move_changes_nothing(self):
        a, b, c = mk_group(USER), mk_group(USER), mk_group(USER)
        firm = mk_firm(USER, a)
        self.assertEqual(status(lambda: move(ADMIN, firm, None, b)), 409)
        self.assertEqual(status(lambda: move(ADMIN, firm, c, b)), 409)
        self.assertEqual(group_of(firm), a)
        self.assertEqual(len(audit(firm)), 1)

    def test_a_move_must_state_what_it_expects_and_where_it_goes(self):
        firm, group = mk_firm(USER), mk_group(USER)
        for body in ({"id": firm, "groupId": group}, {"id": firm, "expectedGroupId": None},
                     {"expectedGroupId": None, "groupId": group},
                     {"id": firm, "expectedGroupId": 5, "groupId": group},
                     {"id": firm, "expectedGroupId": None, "groupId": ["x"]}):
            with self.subTest(body=body):
                self.assertEqual(status(lambda: USER.call("POST", "Account/action/moveToGroup", data=body)), 400)
        self.assertEqual(status(lambda: move(USER, "nosuchfirm1234567", None, group)), 404)
        self.assertIn(status(lambda: move(USER, firm, None, "nosuchgroup123456")), (400, 404))
        self.assertIsNone(group_of(firm))

    def test_every_other_route_to_a_firms_group_is_refused_and_changes_nothing(self):
        for who, client in managers():
            with self.subTest(who=who):
                a, b = mk_group(client), mk_group(client)
                firm, other = mk_firm(client, a), mk_firm(client)
                trail = len(audit(firm))
                routes = {
                    "edit firm": lambda: client.call("PUT", f"Account/{firm}", data={"firmGroupId": b}),
                    "clear by edit": lambda: client.call("PUT", f"Account/{firm}", data={"firmGroupId": None}),
                    "put other": lambda: client.call("PUT", f"Account/{other}", data={"firmGroupId": a}),
                    "mass update": lambda: client.call("POST", "MassAction", data={
                        "entityType": "Account", "action": "update", "params": {"ids": [firm]},
                        "data": {"firmGroupId": b}}),
                    "link from firm": lambda: client.call("POST", f"Account/{other}/firmGroup", data={"id": a}),
                    "unlink from firm": lambda: client.call("DELETE", f"Account/{firm}/firmGroup", data={"id": a}),
                    "link from group": lambda: client.call("POST", f"FirmGroup/{a}/members", data={"id": other}),
                    "unlink from group": lambda: client.call("DELETE", f"FirmGroup/{a}/members", data={"id": firm}),
                    "mass link from group": lambda: client.call("POST", f"FirmGroup/{a}/members", data={
                        "massRelate": True, "where": [{"type": "equals", "attribute": "id", "value": other}]}),
                    "group edit": lambda: client.call("PUT", f"FirmGroup/{a}", data={"membersIds": [other]}),
                }
                for name, route in routes.items():
                    with self.subTest(route=name):
                        self.assertIn(status(route), (400, 403, 404, 405), name)
                self.assertEqual(group_of(firm), a)
                self.assertIsNone(group_of(other))
                self.assertEqual(len(audit(firm)), trail)

    def test_a_direct_database_style_change_of_the_group_without_the_move_is_refused(self):
        # An edit that states the stored column name instead of the attribute is the same attribute: still refused.
        for who, client in managers():
            a = mk_group(client)
            firm = mk_firm(client)
            self.assertEqual(status(lambda: client.call("PUT", f"Account/{firm}", data={"firmGroupId": a, "name": PREFIX + "x" + secrets.token_hex(2)})), 403)
            self.assertIsNone(group_of(firm))

    def test_import_and_reader_cannot_choose_a_group_at_all_so_nothing_is_grouped_from_legacy_data(self):
        a = mk_group(USER)
        for who, client in (("import", IMPORT), ("reader", READER)):
            with self.subTest(who=who):
                name = PREFIX + "never-" + secrets.token_hex(3)
                self.assertIn(status(lambda: client.create("Account", {"name": name, "firmGroupId": a})), (403,))
                self.assertEqual(ADMIN.list_all("Account", crm_api.where_params([("equals", "name", name)])), [])
        # but ER Import still creates a firm with no group, as the legacy load does
        self.assertIsNone(group_of(mk_firm(IMPORT)))

    def test_import_and_reader_cannot_move_and_the_firm_is_unchanged(self):
        a = mk_group(USER)
        firm = mk_firm(USER)
        for who, client in (("import", IMPORT), ("reader", READER)):
            with self.subTest(who=who):
                self.assertEqual(status(lambda: move(client, firm, None, a)), 403)
                self.assertEqual(status(lambda: client.call("PUT", f"Account/{firm}", data={"firmGroupId": a})), 403)
        self.assertIsNone(group_of(firm))

    def test_simultaneous_moves_of_one_firm_exactly_one_wins(self):
        rounds, workers = 6, 8
        for n in range(rounds):
            groups = [mk_group(USER) for _ in range(workers)]
            firm = mk_firm(USER)
            barrier = threading.Barrier(workers)
            results = [None] * workers

            def run(i):
                client = USER if i % 2 == 0 else ADMIN
                barrier.wait()
                results[i] = status(lambda: move(client, firm, None, groups[i]))

            threads = [threading.Thread(target=run, args=(i,)) for i in range(workers)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(results.count(200), 1, (n, results))
            self.assertEqual(results.count(409), workers - 1, (n, results))
            winner = groups[results.index(200)]
            self.assertEqual(group_of(firm), winner)
            self.assertEqual([(r["previousValue"], r["newValue"]) for r in audit(firm)], [("", winner)])

    def test_a_move_races_the_retirement_of_the_target_group(self):
        for n in range(4):
            group = mk_group(USER)
            firm = mk_firm(USER)
            barrier = threading.Barrier(2)
            out = {}

            def mover():
                barrier.wait()
                out["move"] = status(lambda: move(USER, firm, None, group))

            def retire():
                barrier.wait()
                out["retire"] = status(lambda: ADMIN.call("PUT", f"FirmGroup/{group}", data={"identityStatus": "retired"}))

            threads = [threading.Thread(target=mover), threading.Thread(target=retire)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            now = ADMIN.call("GET", f"FirmGroup/{group}")["identityStatus"]
            members = ADMIN.list_all("Account", crm_api.where_params([("equals", "firmGroupId", group)]))
            # Never a retired group that has a member.
            self.assertFalse(now != "active" and members, (n, out, now, len(members)))


class TestLifecycle(unittest.TestCase):
    def test_a_group_with_members_cannot_be_retired_or_superseded(self):
        for who, client in managers():
            with self.subTest(who=who):
                group, heir = mk_group(client), mk_group(client)
                mk_firm(client, group)
                self.assertEqual(status(lambda: client.call("PUT", f"FirmGroup/{group}", data={"identityStatus": "retired"})), 400)
                self.assertEqual(status(lambda: client.call("PUT", f"FirmGroup/{group}", data={
                    "identityStatus": "superseded", "successorId": heir})), 400)
                self.assertEqual(client.call("GET", f"FirmGroup/{group}")["identityStatus"], "active")

    def test_an_empty_group_is_retired_or_superseded_and_takes_no_members_after(self):
        for who, client in managers():
            with self.subTest(who=who):
                old, heir, plain = mk_group(client), mk_group(client), mk_group(client)
                client.call("PUT", f"FirmGroup/{old}", data={"identityStatus": "superseded", "successorId": heir})
                client.call("PUT", f"FirmGroup/{plain}", data={"identityStatus": "retired"})
                firm = mk_firm(client)
                for dead in (old, plain):
                    self.assertEqual(status(lambda: move(client, firm, None, dead)), 400)
                    self.assertEqual(status(lambda: mk_firm(client, dead)), 400)
                self.assertTrue(move(client, firm, None, heir))
                # the superseded group's identifier still resolves
                self.assertEqual(client.call("GET", f"FirmGroup/{old}")["successorId"], heir)

    def test_supersession_rules_status_successor_self_cycle_and_retired_successor(self):
        a, b, c = mk_group(USER), mk_group(USER), mk_group(USER)
        put = lambda g, d: USER.call("PUT", f"FirmGroup/{g}", data=d)
        self.assertEqual(status(lambda: put(a, {"identityStatus": "superseded"})), 400)            # no successor
        self.assertEqual(status(lambda: put(a, {"identityStatus": "active", "successorId": b})), 400)  # successor on active
        self.assertEqual(status(lambda: put(a, {"identityStatus": "superseded", "successorId": a})), 400)
        self.assertIn(status(lambda: put(a, {"identityStatus": "superseded", "successorId": "nosuchgroup123456"})), (400, 403, 404))
        put(a, {"identityStatus": "superseded", "successorId": b})
        self.assertEqual(status(lambda: put(b, {"identityStatus": "superseded", "successorId": a})), 400)  # cycle
        put(c, {"identityStatus": "retired"})
        d = mk_group(USER)
        self.assertEqual(status(lambda: put(d, {"identityStatus": "superseded", "successorId": c})), 400)  # retired successor


class TestContactGroup(unittest.TestCase):
    def mk_contact(self, firm):
        return ADMIN.create("Contact", {"lastName": PREFIX + secrets.token_hex(3), "accountId": firm})["id"]

    def test_a_contacts_group_follows_its_primary_firm_and_is_never_stored(self):
        a, b = mk_group(USER), mk_group(USER)
        firm = mk_firm(USER, a)
        contact = self.mk_contact(firm)
        for client in (USER, ADMIN, READER):
            record = client.call("GET", f"Contact/{contact}")
            self.assertEqual((record["groupId"], record["groupName"]),
                             (a, ADMIN.call("GET", f"FirmGroup/{a}")["name"]))
        move(USER, firm, a, b)
        self.assertEqual(USER.call("GET", f"Contact/{contact}")["groupId"], b)
        move(USER, firm, b, None)
        record = USER.call("GET", f"Contact/{contact}")
        self.assertEqual((record["groupId"], record["groupName"]), (None, None))
        # in a list too
        move(USER, firm, None, a)
        rows = USER.list_all("Contact", crm_api.where_params([("equals", "id", contact)]))
        self.assertEqual([r["groupId"] for r in rows], [a])

    def test_a_contact_with_no_primary_firm_has_no_group_and_cannot_be_given_one(self):
        contact = ADMIN.create("Contact", {"lastName": PREFIX + secrets.token_hex(3)})["id"]
        self.assertIsNone(USER.call("GET", f"Contact/{contact}")["groupId"])
        group = mk_group(USER)
        for client in (USER, ADMIN):
            status(lambda: client.call("PUT", f"Contact/{contact}", data={"groupId": group, "groupName": "x"}))
            self.assertIsNone(client.call("GET", f"Contact/{contact}")["groupId"])

    def test_no_contact_table_column_holds_a_group(self):
        result = sql("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() "
                     "AND table_name = 'contact' AND column_name REGEXP 'group'")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "0")

    def test_a_contact_in_a_branch_takes_the_group_of_its_own_primary_firm_not_the_head_office(self):
        a = mk_group(USER)
        head = mk_firm(USER, a)
        branch = USER.create("Account", {"name": PREFIX + "branch-" + secrets.token_hex(3), "parentId": head})["id"]
        contact = self.mk_contact(branch)
        self.assertIsNone(group_of(branch))
        self.assertIsNone(USER.call("GET", f"Contact/{contact}")["groupId"])
        self.assertEqual(group_of(head), a)


class TestRegression(unittest.TestCase):
    def test_zz_the_parent_successor_and_status_of_every_existing_firm_is_unchanged(self):
        after = fingerprint()
        for firm, shape in FINGERPRINT.items():
            self.assertEqual(after[firm], shape, firm)

    def test_no_legacy_group_assignment(self):
        if os.environ.get("CRM_FG_EXPECT_NO_LEGACY") != "1":
            self.skipTest("set CRM_FG_EXPECT_NO_LEGACY=1 on a dev application nobody has put real groups into")
        groups = ADMIN.list_all("FirmGroup")
        self.assertEqual([g["name"] for g in groups if not g["name"].startswith(PREFIX)], [])
        for firm in ADMIN.list_all("Account", {"select": "firmGroupId"}):
            if firm.get("firmGroupId"):
                self.assertTrue(any(g["id"] == firm["firmGroupId"] for g in groups))
        name = {g["id"]: g["name"] for g in groups}
        for firm in ADMIN.list_all("Account", {"select": "firmGroupId,name"}):
            if firm.get("firmGroupId"):
                self.assertTrue(firm["name"].startswith(PREFIX), firm["name"])


if __name__ == "__main__":
    unittest.main()
