"""Live acceptance tests for the structured event files of CRM-AUDIT. Synthetic accounts only; run against crm-dev from
the repository root:

    export CRM_BASE_URL=http://<CRM_BIND_IP>:8180
    export CRM_TOOL_USERNAME=er-tooling  CRM_TOOL_SECRET_FILE=...      # never stored
    python3 -I -B -m unittest discover -s tests/acceptance -p test_events_live.py -v

Skipped unless the three variables are set. It needs `docker` and the stack's app container (CRM_STACK, default crm-dev):
the job is run by hand (as root, as the daemon runs it) and the event files are read in the container. The test that
makes the directory unwritable puts it back in every case. Accounts made here are named acc-ev-* and end deactivated.

What it proves:
  E1  each business, identity, security and sign-in record has exactly one event line, with its named event
  E2  no secret the run holds (every password it set or tried, the authenticator secret) is in any event file
  E3  files are private (directory 0750, file 0640), one JSON object a line, one file a day, at most 90 files
  E4  a run that cannot write is logged by class name only, changes nothing, and the next run catches up exactly once
  E5  an action refused for want of its audit record leaves no event
"""

import contextlib
import json
import os
import secrets
import subprocess
import sys
import time
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import account_setup  # noqa: E402
import crm_api  # noqa: E402

REQUIRED_ENV = (crm_api.ENV_BASE_URL, crm_api.ENV_USERNAME, crm_api.ENV_SECRET_FILE)
STACK = os.environ.get("CRM_STACK", "crm-dev")
APP = f"{STACK}-crm-app-1"
EVENTS = "data/logs/events"

BASE = ADMIN = USER = None
USER_NAME = None
SECRETS = []
CREATED_USERS = []


def app(command, user=None):
    args = ["docker", "exec"] + (["-u", user] if user else []) + [APP, "sh", "-c", f"cd /var/www/html && {command}"]
    return subprocess.run(args, capture_output=True, text=True, timeout=300)


def run_job():
    result = app("php command.php run-job ErmEmitAuditEvents")
    if result.returncode != 0:
        raise AssertionError("the job did not run: " + result.stderr[-300:])


def events():
    """Every event line in every file: (file name, parsed event)."""
    listing = app(f"ls {EVENTS} 2>/dev/null | grep -E '^erm-events-.*[.]jsonl$'").stdout.split()
    found = []
    for name in listing:
        body = app(f"cat {EVENTS}/{name}").stdout
        for line in body.splitlines():
            found.append((name, json.loads(line)))
    return found


def events_for(record_id):
    return [e for _, e in events() if e["id"] == record_id]


def wait_for(record_id, seconds=150):
    deadline = time.time() + seconds
    while time.time() < deadline:
        run_job()
        found = events_for(record_id)
        if found:
            return found
        time.sleep(3)
    raise AssertionError("no event for the record")


def status(fn):
    try:
        fn()
        return 200
    except crm_api.ApiError as err:
        return err.status


def setUpModule():
    global BASE, ADMIN, USER, USER_NAME
    missing = [n for n in REQUIRED_ENV if not os.environ.get(n)]
    if missing:
        raise unittest.SkipTest(f"live event-file acceptance needs {', '.join(missing)}")
    BASE = os.environ[crm_api.ENV_BASE_URL]
    username, password = crm_api.credentials_from_env()
    ADMIN = crm_api.EspoClient(BASE, username, password)
    run_job()   # the first run only sets the cursor
    roles = ADMIN.list_all("Role", crm_api.where_params([("equals", "name", "ER User")]))
    USER_NAME = "acc-ev-" + secrets.token_hex(4)
    temporary = account_setup.strong_password()
    SECRETS.append(temporary)
    record = ADMIN.create("User", {"userName": USER_NAME, "password": temporary, "passwordConfirm": temporary,
                                   "type": "regular", "lastName": "Events", "isActive": True,
                                   "rolesIds": [roles[0]["id"]]})
    CREATED_USERS.append(record["id"])
    own, secret = account_setup.onboard(BASE, USER_NAME, temporary)
    SECRETS.extend([own, secret])
    USER = crm_api.EspoClient(BASE, USER_NAME, own, totp_secret=secret)


def tearDownModule():
    app(f"[ -d {EVENTS}.held ] && ! [ -d {EVENTS} ] && rm -f {EVENTS} && mv {EVENTS}.held {EVENTS}; "
        f"rm -f {EVENTS}/erm-events-2019-*.jsonl")
    for user_id in CREATED_USERS:
        with contextlib.suppress(crm_api.ApiError):
            ADMIN.call("PUT", f"User/{user_id}", data={"isActive": False})


class TestEvents(unittest.TestCase):
    def test_a_business_audit_record_has_exactly_one_event(self):
        firm = ADMIN.call("GET", "Account", params={"maxSize": 1, "select": "name"})["list"][0]
        close = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400 * 30))
        me = USER.call("GET", "App/user")["user"]["id"]
        enquiry = USER.create("Opportunity", {"name": "acc-ev-" + secrets.token_hex(3), "accountId": firm["id"],
                                              "closeDate": close, "amount": 1, "assignedUserId": me})["id"]
        USER.delete("Opportunity", enquiry)
        audit = ADMIN.list_all("BusinessAudit", crm_api.where_params([("equals", "recordId", enquiry)]))
        self.assertEqual(len(audit), 1)
        found = wait_for(audit[0]["id"])
        run_job()
        found = events_for(audit[0]["id"])
        self.assertEqual(len(found), 1, found)
        self.assertEqual((found[0]["event"], found[0]["source"], found[0]["actor"]["name"], found[0]["object"]["id"]),
                         ("erm.enquiry.opportunity.deleted", "BusinessAudit", USER_NAME, enquiry))
        USER.call("POST", "Opportunity/action/restoreDeleted", data={"id": enquiry})
        restored = [r for r in ADMIN.list_all("BusinessAudit", crm_api.where_params([("equals", "recordId", enquiry)]))
                    if r["kind"] == "enquiryRestored"]
        self.assertEqual(len(restored), 1)
        self.assertEqual(wait_for(restored[0]["id"])[0]["event"], "erm.enquiry.opportunity.restored")

    def test_an_export_has_one_event_with_its_row_count(self):
        firms = ADMIN.call("GET", "Account", params={"maxSize": 2, "select": "name"})["list"]
        result = ADMIN.call("POST", "Export", data={"entityType": "Account", "format": "csv", "idle": False,
                                                    "ids": [f["id"] for f in firms]})
        self.assertIn("id", result)
        audit = [r for r in ADMIN.list_all("BusinessAudit", crm_api.where_params([("equals", "kind", "exportCompleted")]))
                 ][-1:]
        found = wait_for(audit[0]["id"])
        self.assertEqual((found[0]["event"], found[0]["detail"]["rowCount"]), ("erm.export.account.completed", 2))

    def test_an_identity_change_has_one_event_naming_the_relationship(self):
        group = ADMIN.create("FirmGroup", {"name": "fg-test-ev-" + secrets.token_hex(3)})["id"]
        firm = ADMIN.create("Account", {"name": "fg-test-firm-ev-" + secrets.token_hex(3)})["id"]
        ADMIN.call("POST", "Account/action/moveToGroup", data={"id": firm, "expectedGroupId": None, "groupId": group})
        audit = ADMIN.list_all("IdentityAudit", crm_api.where_params([("equals", "recordId", firm)]))
        self.assertEqual(len(audit), 1)
        found = wait_for(audit[0]["id"])
        self.assertEqual((found[0]["event"], found[0]["detail"]["new"], found[0]["detail"]["previous"]),
                         ("erm.identity.account.firm_group.changed", group, None))

    def test_a_security_event_and_a_refused_sign_in_each_have_one_event(self):
        wrong = "Wr0ng-" + secrets.token_urlsafe(12)
        SECRETS.append(wrong)
        bad = crm_api.EspoClient(BASE, USER_NAME, wrong)
        self.assertIn(status(lambda: bad.call("GET", "App/user")), (401, 403))
        denied = [r for r in ADMIN.list_all("AuthLogRecord", crm_api.where_params([("equals", "username", USER_NAME)]))
                  if r.get("isDenied")]
        self.assertTrue(denied)
        found = wait_for(denied[-1]["id"])
        self.assertEqual(found[0]["event"], "erm.auth.signin.denied")
        self.assertEqual(found[0]["actor"]["name"], USER_NAME)
        created = [r for r in ADMIN.list_all("SecurityEvent", crm_api.where_params([("equals", "targetName", USER_NAME)]))
                   if r["kind"] == "passwordCreated"]
        self.assertTrue(created)
        self.assertEqual(wait_for(created[0]["id"])[0]["event"], "erm.security.user.password_created")

    def test_no_secret_the_run_held_is_in_any_event_file(self):
        run_job()
        body = app(f"cat {EVENTS}/erm-events-*.jsonl {EVENTS}/.cursor.json").stdout
        self.assertTrue(body)
        for value in SECRETS:
            self.assertNotIn(value, body)

    def test_files_are_private_one_object_a_line_and_one_file_a_day(self):
        run_job()
        mode = app(f"stat -c '%a' {EVENTS} && stat -c '%a %n' {EVENTS}/erm-events-*.jsonl {EVENTS}/.cursor.json").stdout.split("\n")
        self.assertEqual(mode[0], "750")
        for line in [m for m in mode[1:] if m]:
            self.assertTrue(line.startswith("640 "), line)
        for name, event in events():
            self.assertEqual(name, "erm-events-" + event["ts"][:10] + ".jsonl")
            self.assertTrue(event["event"].startswith("erm."))
            self.assertEqual(set(event), {"ts", "event", "source", "id", "actor", "object", "detail"})

    def test_a_run_that_cannot_write_is_logged_and_the_next_run_catches_up_once(self):
        group = ADMIN.create("FirmGroup", {"name": "fg-test-ev-" + secrets.token_hex(3)})["id"]
        firm = ADMIN.create("Account", {"name": "fg-test-firm-ev-" + secrets.token_hex(3)})["id"]
        run_job()
        # The fault: the event directory is replaced by a plain file, so nothing can be written (root, as the daemon is,
        # ignores permissions; a file where the directory should be cannot be ignored).
        app(f"mv {EVENTS} {EVENTS}.held && touch {EVENTS}")
        try:
            ADMIN.call("POST", "Account/action/moveToGroup", data={"id": firm, "expectedGroupId": None, "groupId": group})
            audit = ADMIN.list_all("IdentityAudit", crm_api.where_params([("equals", "recordId", firm)]))
            self.assertEqual(len(audit), 1)
            before = app(f"cat {EVENTS}.held/.cursor.json").stdout
            run_job()
        finally:
            app(f"rm -f {EVENTS} && mv {EVENTS}.held {EVENTS}")
        self.assertEqual(events_for(audit[0]["id"]), [])
        self.assertEqual(app(f"cat {EVENTS}/.cursor.json").stdout, before)
        log = app("tail -n 400 data/logs/espo-$(date -u +%Y-%m-%d).log").stdout
        self.assertIn("Audit event files: a run failed (", log)
        run_job()
        run_job()
        self.assertEqual(len(events_for(audit[0]["id"])), 1)

    def test_at_most_ninety_files_are_kept(self):
        app(f"for i in $(seq 1 95); do d=$(printf '2019-%02d-%02d' $((1 + i / 28)) $((1 + i % 28))); "
            f"echo '{{}}' > {EVENTS}/erm-events-$d.jsonl; done")
        run_job()
        count = int(app(f"ls {EVENTS} | grep -c -E '^erm-events-.*[.]jsonl$'").stdout.strip())
        self.assertLessEqual(count, 90)
        names = app(f"ls {EVENTS}").stdout.split()
        self.assertTrue(any(n.startswith("erm-events-2026-") for n in names), "a current file was pruned")
        app(f"rm -f {EVENTS}/erm-events-2019-*.jsonl")

    def test_an_action_refused_for_want_of_its_audit_record_leaves_no_event(self):
        before = {e["id"] for _, e in events()}
        sql = lambda s: subprocess.run(["docker", "exec", f"{STACK}-crm-db-1", "sh", "-c",
                                        f'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" "$MARIADB_DATABASE" -N -e "{s}"'],
                                       capture_output=True, text=True, timeout=120)
        firm = ADMIN.call("GET", "Account", params={"maxSize": 1, "select": "name"})["list"][0]
        close = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400 * 30))
        me = USER.call("GET", "App/user")["user"]["id"]
        enquiry = USER.create("Opportunity", {"name": "acc-ev-" + secrets.token_hex(3), "accountId": firm["id"],
                                              "closeDate": close, "amount": 1, "assignedUserId": me})["id"]
        self.assertEqual(sql("RENAME TABLE business_audit TO business_audit_off").returncode, 0)
        try:
            self.assertEqual(status(lambda: USER.delete("Opportunity", enquiry)), 403)
        finally:
            self.assertEqual(sql("RENAME TABLE business_audit_off TO business_audit").returncode, 0)
        run_job()
        run_job()
        after = {e["id"] for _, e in events()}
        for row in ADMIN.list_all("BusinessAudit", crm_api.where_params([("equals", "recordId", enquiry)])):
            self.assertNotIn(row["id"], after - before)
        self.assertEqual(ADMIN.call("GET", f"Opportunity/{enquiry}").get("deleted"), False)


if __name__ == "__main__":
    unittest.main()
