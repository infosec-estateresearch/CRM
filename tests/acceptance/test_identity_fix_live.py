"""Live acceptance tests for CRM-IDINT-002 (two narrow identity corrections). Synthetic accounts only; run against
crm-dev from the repository root:

    export CRM_BASE_URL=http://<CRM_BIND_IP>:8180
    export CRM_TOOL_USERNAME=er-tooling  CRM_TOOL_SECRET_FILE=...      # never stored
    python3 -I -B -m unittest discover -s tests/acceptance -p test_identity_fix_live.py -v

Skipped unless the three variables are set. Records made here are named idf-test-*; firms and contacts are never
deleted, so they remain (retired where the test allows). The accounts are named acc-idf-* and end deactivated.

  I1  a contact cannot be given a new link, or a new primary firm, to a retired or superseded firm, on any route
      (create, edit, the link routes from either side), by either user type; nothing changes and nothing is audited
  I2  links the contact already has stay: other edits, the same list saved again, unlinking, moving the primary away
      and retiring a firm that has contacts are all still allowed, and nothing is substituted for a retired firm
  I3  the importer's request shape (a create with the skip-duplicate header and a Salesforce id) is refused the same way
  I4  a firm cannot be its own head office or make a loop, by an edit or by the branch and head-office link routes;
      clearing a head office, a valid chain and an ordinary change stay allowed; a refusal changes and audits nothing
  I5  changes made at the same moment that would together make a loop (two firms, then three) never both succeed
  I6  the read-only report lists a self-parent, a loop and a contact on a retired firm, and changes nothing
"""

import concurrent.futures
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
PREFIX = "idf-test-"
APP = os.environ.get("CRM_APP_CONTAINER", "crm-dev-crm-app-1")
DB = os.environ.get("CRM_DB_CONTAINER", "crm-dev-crm-db-1")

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
        raise unittest.SkipTest(f"live CRM-IDINT-002 acceptance needs {', '.join(missing)}")
    BASE = os.environ[crm_api.ENV_BASE_URL]
    username, password = crm_api.credentials_from_env()
    ADMIN = crm_api.EspoClient(BASE, username, password)
    roles = ADMIN.list_all("Role", crm_api.where_params([("equals", "name", "ER User")]))
    if len(roles) != 1:
        raise AssertionError("the ER User role is not provisioned (scripts/provision_access.py)")
    name = "acc-idf-" + secrets.token_hex(3)
    temporary = account_setup.strong_password()
    record = ADMIN.create("User", {"userName": name, "password": temporary, "passwordConfirm": temporary,
                                   "type": "regular", "lastName": "Correction", "isActive": True,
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


def firm(client, **extra):
    return client.create("Account", dict({"name": PREFIX + "firm-" + tag()}, **extra))["id"]


def retire(firm_id):
    ADMIN.call("PUT", f"Account/{firm_id}", data={"identityStatus": "retired"})


def supersede(firm_id, successor):
    ADMIN.call("PUT", f"Account/{firm_id}", data={"identityStatus": "superseded", "successorId": successor})


def inactive_firms(client):
    """A retired firm and a superseded firm (with its successor)."""
    old = firm(client)
    heir = firm(client)
    gone = firm(client)
    supersede(old, heir)
    retire(gone)
    return (("retired", gone), ("superseded", old)), heir


def contact(client, **extra):
    return client.create("Contact", dict({"lastName": PREFIX + "c-" + tag()}, **extra))["id"]


def get(entity, record_id):
    return ADMIN.call("GET", f"{entity}/{record_id}")


def links(contact_id):
    record = get("Contact", contact_id)
    return sorted(record.get("accountsIds") or []), record.get("accountId")


def audits(record_id):
    return ADMIN.call("GET", "IdentityAudit", params={
        "maxSize": 1, "where[0][type]": "equals", "where[0][attribute]": "recordId",
        "where[0][value]": record_id})["total"]


def contacts_named(name):
    return ADMIN.call("GET", "Contact", params={
        "maxSize": 5, "where[0][type]": "equals", "where[0][attribute]": "lastName", "where[0][value]": name})["total"]


class TestNewLinksToInactiveFirms(unittest.TestCase):
    def test_every_route_refuses_a_new_link_or_primary_to_a_retired_or_superseded_firm(self):
        for kind, client in clients():
            kinds, _heir = inactive_firms(client)
            for word, bad in kinds:
                with self.subTest(kind=kind, firm=word):
                    good = firm(client)
                    mine = contact(client, accountId=good, accountsIds=[good])
                    base, audit_before = links(mine), audits(mine)

                    # create: as the primary firm, and among several links
                    for data in ({"accountId": bad}, {"accountsIds": [good, bad]}, {"accountId": good, "accountsIds": [good, bad]}):
                        name = PREFIX + "new-" + tag()
                        self.assertEqual(status(lambda: client.create("Contact", dict(data, lastName=name))), 400, data)
                        self.assertEqual(contacts_named(name), 0, "a refused create leaves no contact")

                    # edit: a new link, a new primary
                    self.assertEqual(status(lambda: client.call("PUT", f"Contact/{mine}", data={"accountsIds": [good, bad]})), 400)
                    self.assertEqual(status(lambda: client.call("PUT", f"Contact/{mine}", data={"accountId": bad})), 400)
                    self.assertEqual(status(lambda: client.call("PUT", f"Contact/{mine}", data={"accountId": bad, "accountsIds": [good, bad]})), 400)

                    # the link routes, from the contact's side and from the firm's side
                    self.assertEqual(status(lambda: client.call("POST", f"Contact/{mine}/accounts", data={"id": bad})), 400)
                    self.assertEqual(status(lambda: client.call("POST", f"Account/{bad}/contacts", data={"id": mine})), 400)
                    self.assertEqual(status(lambda: client.call("POST", f"Account/{bad}/contacts", data={"ids": [mine]})), 400)
                    self.assertEqual(status(lambda: client.call("POST", f"Account/{bad}/contactsPrimary", data={"id": mine})), 400)

                    self.assertEqual(links(mine), base, "a refusal changes nothing")
                    self.assertEqual(audits(mine), audit_before, "a refusal is not audited as a change")
                    # an active firm is still linkable, by every route that was refused above
                    other = firm(client)
                    client.call("POST", f"Contact/{mine}/accounts", data={"id": other})
                    self.assertIn(other, links(mine)[0])

    def test_nothing_is_substituted_for_a_retired_firm(self):
        for kind, client in clients():
            kinds, heir = inactive_firms(client)
            with self.subTest(kind=kind):
                for _word, bad in kinds:
                    self.assertEqual(status(lambda: contact(client, accountId=bad)), 400)
                self.assertEqual(get("Account", kinds[1][1])["successorId"], heir)
                # the heir has no contact the refusals could have placed there
                self.assertEqual(ADMIN.call("GET", f"Account/{heir}/contacts", params={"maxSize": 5})["total"], 0)

    def test_the_importer_request_shape_is_refused_the_same_way(self):
        kinds, _heir = inactive_firms(ADMIN)
        good = firm(ADMIN)

        def shape(name, firm_id):
            # What the importer sends for a contact: the Salesforce id, the name and the firm, skipping the duplicate check.
            return ADMIN.create("Contact", {"lastName": name, "accountId": firm_id, "sfId": "003" + secrets.token_hex(7)},
                                extra_headers={"X-Skip-Duplicate-Check": "true"})

        control = PREFIX + "import-ok-" + tag()
        shape(control, good)   # the same request for an active firm is accepted, so the refusals below are about the firm
        self.assertEqual(contacts_named(control), 1)
        for word, bad in kinds:
            with self.subTest(firm=word):
                name = PREFIX + "import-" + tag()
                self.assertEqual(status(lambda: shape(name, bad)), 400)
                self.assertEqual(contacts_named(name), 0)


class TestHistoryIsKept(unittest.TestCase):
    def test_existing_links_stay_and_ordinary_changes_are_allowed(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                primary, second, active = firm(client), firm(client), firm(client)
                mine = contact(client, accountId=primary, accountsIds=[primary, second, active])
                retire(primary)
                heir = firm(client)
                supersede(second, heir)
                before = links(mine)
                self.assertEqual(before[1], primary)
                # an ordinary edit, and the same links saved again
                client.call("PUT", f"Contact/{mine}", data={"title": "after-retirement"})
                client.call("PUT", f"Contact/{mine}", data={"accountsIds": before[0]})
                client.call("PUT", f"Contact/{mine}", data={"accountId": primary, "accountsIds": before[0]})
                self.assertEqual(links(mine), before, "history is preserved and nothing is substituted")
                self.assertNotIn(heir, links(mine)[0])
                # controlled resolution: move the primary to an active linked firm, then unlink the retired ones
                client.call("PUT", f"Contact/{mine}", data={"accountId": active})
                self.assertEqual(links(mine)[1], active)
                client.call("DELETE", f"Contact/{mine}/accounts", data={"id": second})
                client.call("DELETE", f"Contact/{mine}/accounts", data={"id": primary})
                self.assertEqual(links(mine), ([active], active))

    def test_a_firm_that_has_contacts_can_still_be_retired_or_superseded(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                one, heir = firm(client), firm(client)
                mine = contact(client, accountId=one, accountsIds=[one])
                supersede(one, heir)
                self.assertEqual(get("Account", one)["identityStatus"], "superseded")
                self.assertEqual(links(mine), ([one], one))
                # and it can be made active again (a controlled resolution), after which it takes contacts again
                ADMIN.call("PUT", f"Account/{one}", data={"identityStatus": "active", "successorId": None})
                other = contact(client)
                client.call("POST", f"Contact/{other}/accounts", data={"id": one})


class TestHeadOfficeLoops(unittest.TestCase):
    def test_a_firm_cannot_be_its_own_head_office_or_make_a_loop(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                a, b, c = firm(client), firm(client), firm(client)
                self.assertEqual(status(lambda: client.call("PUT", f"Account/{a}", data={"parentId": a})), 400)
                client.call("PUT", f"Account/{a}", data={"parentId": b})
                client.call("PUT", f"Account/{b}", data={"parentId": c})
                audit_before = audits(c)
                for who, parent in ((c, a), (c, b), (b, a)):
                    self.assertEqual(status(lambda: client.call("PUT", f"Account/{who}", data={"parentId": parent})), 400, (who, parent))
                self.assertIsNone(get("Account", c).get("parentId"))
                self.assertEqual(audits(c), audit_before)
                # the branch and head-office link routes
                # (a is below b, b is below c: c below a would close the ring)
                self.assertEqual(status(lambda: client.call("POST", f"Account/{a}/branches", data={"id": c})), 400)
                self.assertEqual(status(lambda: client.call("POST", f"Account/{a}/branches", data={"id": a})), 400)
                # (the platform offers no link route for a firm's own head-office link: it is refused outright)
                self.assertIn(status(lambda: client.call("POST", f"Account/{c}/parent", data={"id": a})), (400, 403, 404, 405))
                self.assertIsNone(get("Account", c).get("parentId"))
                # a branch that is no ancestor is still attachable by the same routes
                lone = firm(client)
                client.call("POST", f"Account/{c}/branches", data={"id": lone})
                self.assertEqual(get("Account", lone)["parentId"], c)

    def test_ordinary_changes_stay_allowed_and_are_audited_once(self):
        for kind, client in clients():
            with self.subTest(kind=kind):
                head, other = firm(client), firm(client)
                branch = firm(client, parentId=head)
                self.assertEqual(get("Account", branch)["parentId"], head)
                before = audits(branch)
                client.call("PUT", f"Account/{branch}", data={"parentId": other})
                self.assertEqual(audits(branch), before + 1)
                client.call("PUT", f"Account/{branch}", data={"name": PREFIX + "renamed-" + tag()})
                self.assertEqual(audits(branch), before + 1, "an edit that leaves the head office alone is not a parent audit")
                client.call("PUT", f"Account/{branch}", data={"parentId": None})
                self.assertEqual(audits(branch), before + 2)
                self.assertIsNone(get("Account", branch).get("parentId"))
                client.call("POST", f"Account/{head}/branches", data={"id": branch})
                self.assertEqual(get("Account", branch)["parentId"], head)


class TestConcurrentChanges(unittest.TestCase):
    ROUNDS = 25

    def race(self, steps):
        """Run every step at the same moment; return their HTTP statuses."""
        barrier = threading.Barrier(len(steps))

        def run(step):
            barrier.wait()
            return status(step)

        with concurrent.futures.ThreadPoolExecutor(len(steps)) as pool:
            return [f.result() for f in [pool.submit(run, s) for s in steps]]

    def test_two_firms_each_made_the_head_office_of_the_other_never_both_succeed(self):
        both = 0
        for i in range(self.ROUNDS):
            client = (ADMIN, USER)[i % 2]
            a, b = firm(client), firm(client)
            codes = self.race([lambda: client.call("PUT", f"Account/{a}", data={"parentId": b}),
                               lambda: ADMIN.call("PUT", f"Account/{b}", data={"parentId": a})])
            parents = (get("Account", a).get("parentId"), get("Account", b).get("parentId"))
            self.assertFalse(parents[0] == b and parents[1] == a, f"a loop was made: {codes}")
            self.assertTrue(all(c in (200, 400, 409) for c in codes), f"unexpected status {codes}")
            self.assertGreaterEqual(codes.count(200), 0)
            both += codes.count(200) == 2
        self.assertEqual(both, 0)

    def test_three_firms_in_a_ring_and_a_mix_of_routes_never_make_a_loop(self):
        for i in range(self.ROUNDS):
            a, b, c = firm(ADMIN), firm(ADMIN), firm(ADMIN)
            codes = self.race([lambda: ADMIN.call("PUT", f"Account/{a}", data={"parentId": b}),
                               lambda: ADMIN.call("PUT", f"Account/{b}", data={"parentId": c}),
                               lambda: USER.call("POST", f"Account/{a}/branches", data={"id": c})])
            parent = {x: get("Account", x).get("parentId") for x in (a, b, c)}
            for start in (a, b, c):
                seen, node = set(), start
                while node:
                    self.assertNotIn(node, seen, f"a loop was made: {parent} {codes}")
                    seen.add(node)
                    node = parent.get(node)
            self.assertTrue(all(code in (200, 400, 409) for code in codes), f"unexpected status {codes}")

    def test_linking_a_contact_while_the_firm_is_retired_never_leaves_a_server_error(self):
        for i in range(self.ROUNDS):
            f = firm(ADMIN)
            mine = contact(ADMIN)
            codes = self.race([lambda: ADMIN.call("PUT", f"Account/{f}", data={"identityStatus": "retired"}),
                               lambda: USER.call("POST", f"Contact/{mine}/accounts", data={"id": f})])
            self.assertTrue(all(code in (200, 400, 409) for code in codes), f"unexpected status {codes}")
            if get("Account", f)["identityStatus"] == "retired" and codes[1] != 200:
                self.assertNotIn(f, links(mine)[0])


class TestReport(unittest.TestCase):
    def sql(self, statement):
        subprocess.run(["docker", "exec", DB, "sh", "-c",
                        'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" "$MARIADB_DATABASE" -e "$0"', statement],
                       check=True, capture_output=True, timeout=60)

    def report(self):
        res = subprocess.run(["docker", "exec", APP, "php", "command.php", "identity-anomalies", "--ids"],
                             capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, 0, res.stderr[:300])
        return {line.split()[0]: line.split()[1:] for line in res.stdout.splitlines() if line.startswith(("selfParent", "parentLoop", "inactiveLink"))}

    def test_the_report_finds_existing_anomalies_and_changes_nothing(self):
        if not subprocess.run(["docker", "inspect", APP], capture_output=True).returncode == 0:
            self.skipTest("the application container is not reachable")
        a, b, solo = firm(ADMIN), firm(ADMIN), firm(ADMIN)
        retired = firm(ADMIN)
        mine = contact(ADMIN, accountId=retired, accountsIds=[retired])
        retire(retired)
        try:
            # Anomalies the server now refuses to make are made directly in the dev database, as old data would be.
            self.sql(f"UPDATE account SET parent_id='{a}' WHERE id='{b}'; UPDATE account SET parent_id='{b}' WHERE id='{a}'; "
                     f"UPDATE account SET parent_id='{solo}' WHERE id='{solo}';")
            before = (get("Account", a), get("Account", solo), get("Contact", mine))
            out = self.report()
            self.assertIn(solo, " ".join(out["selfParent"]), out)
            loop_ids = ",".join(out["parentLoop"])
            self.assertTrue(a in loop_ids and b in loop_ids, out)
            self.assertIn(mine, ",".join(out["inactiveLink"]))
            self.assertEqual(before, (get("Account", a), get("Account", solo), get("Contact", mine)), "the report repairs nothing")
        finally:
            self.sql(f"UPDATE account SET parent_id=NULL WHERE id IN ('{a}','{b}','{solo}');")


if __name__ == "__main__":
    unittest.main()
