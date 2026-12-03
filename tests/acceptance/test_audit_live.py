"""Live acceptance tests for CRM-AUDIT. Synthetic accounts only; run against crm-dev, from the repository root:

    export CRM_BASE_URL=http://<CRM_BIND_IP>:8180
    export CRM_TOOL_USERNAME=er-tooling  CRM_TOOL_SECRET_FILE=...      # never stored
    python3 -I -B -m unittest discover -s tests/acceptance -p test_audit_live.py -v

The module is skipped unless the three variables are set. The tests that make audit storage unwritable need `docker`
and the stack's containers (CRM_STACK, default crm-dev): they rename the business audit table for a few seconds and
rename it back in every case (also before the first test, if an earlier run was interrupted); without docker they
fail, they are not skipped. The accounts made here are named acc-audit-* and end deactivated; the enquiries they make
are deleted (soft) again, and firms are only read.

What it proves (the criteria of CRM-AUDIT):
  A1  each export, enquiry deletion and enquiry restoration has exactly one record naming actor, kind, record type,
      record and (export) row count and filter
  A3  with audit storage unwritable no export delivers a file; a delivered export has exactly one record
  A4  nobody (user or administrator) can create, change or delete a business audit record through the application
  A11 each enquiry deletion and restoration has exactly one record, and with audit storage unwritable none succeeds
  and both user types export, delete and restore, read the change history, while security and operational records
  stay administrator-only.
"""

import base64
import contextlib
import datetime
import os
import secrets
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import account_setup  # noqa: E402
import crm_api  # noqa: E402

REQUIRED_ENV = (crm_api.ENV_BASE_URL, crm_api.ENV_USERNAME, crm_api.ENV_SECRET_FILE)
STACK = os.environ.get("CRM_STACK", "crm-dev")
TABLE, TABLE_OFF = "business_audit", "business_audit_off"

BASE = None
ADMIN = None
USER = None
USER_ID = None
FIRMS = []
CREATED_USERS = []
SECRETS = []   # (what it is, value): values that must never appear in a log, the audit or the database text


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=300)


def sql(statement):
    return docker("exec", f"{STACK}-crm-db-1", "sh", "-c",
                  f'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" "$MARIADB_DATABASE" -N -e "{statement}"')


def tables():
    result = sql("SHOW TABLES")
    if result.returncode != 0:
        raise AssertionError("the database could not be reached")
    return set(result.stdout.split())


def restore_table():
    present = tables()
    if TABLE_OFF in present and TABLE not in present:
        result = sql(f"RENAME TABLE {TABLE_OFF} TO {TABLE}")
        if result.returncode != 0:
            raise AssertionError("the business audit table could not be put back")


@contextlib.contextmanager
def audit_unwritable():
    """Audit storage unwritable: the table is renamed away (the dev database is synthetic and was backed up at
    deploy), and put back in every case."""
    restore_table()
    result = sql(f"RENAME TABLE {TABLE} TO {TABLE_OFF}")
    if result.returncode != 0:
        raise AssertionError("could not make the audit storage unwritable")
    try:
        yield
    finally:
        restore_table()
        if TABLE not in tables():
            raise AssertionError("THE BUSINESS AUDIT TABLE IS MISSING: restore it from the backup")


def status(fn):
    try:
        fn()
        return 200
    except crm_api.ApiError as err:
        return err.status


def setUpModule():
    global BASE, ADMIN, USER, USER_ID
    missing = [n for n in REQUIRED_ENV if not os.environ.get(n)]
    if missing:
        raise unittest.SkipTest(f"live CRM-AUDIT acceptance needs {', '.join(missing)}")
    BASE = os.environ[crm_api.ENV_BASE_URL]
    username, password = crm_api.credentials_from_env()
    ADMIN = crm_api.EspoClient(BASE, username, password)
    restore_table()
    roles = ADMIN.list_all("Role", crm_api.where_params([("equals", "name", "ER User")]))
    if len(roles) != 1:
        raise AssertionError("the ER User role is not provisioned (scripts/provision_access.py)")
    name = "acc-audit-" + secrets.token_hex(4)
    temporary = account_setup.strong_password()
    SECRETS.append(("temporary password", temporary))
    record = ADMIN.create("User", {"userName": name, "password": temporary, "passwordConfirm": temporary,
                                   "type": "regular", "lastName": "Audit", "isActive": True,
                                   "rolesIds": [roles[0]["id"]]})
    CREATED_USERS.append(record["id"])
    own, secret = account_setup.onboard(BASE, name, temporary)
    SECRETS.extend([("own password", own), ("authenticator secret", secret)])
    USER = crm_api.EspoClient(BASE, name, own, totp_secret=secret)
    USER_ID = record["id"]
    firms = ADMIN.call("GET", "Account", params={"maxSize": 4, "select": "name", "orderBy": "createdAt"})["list"]
    if len(firms) < 3:
        raise AssertionError("the dev application holds fewer than three firms")
    FIRMS.extend(firms)


def tearDownModule():
    restore_table()
    for user_id in CREATED_USERS:
        try:
            ADMIN.call("PUT", f"User/{user_id}", data={"isActive": False})
        except crm_api.ApiError:
            pass


def audit_rows(kind=None, actor=None, record_id=None):
    where = []
    if kind:
        where.append(("equals", "kind", kind))
    if actor:
        where.append(("equals", "actorName", actor))
    if record_id:
        where.append(("equals", "recordId", record_id))
    rows = ADMIN.list_all("BusinessAudit", crm_api.where_params(where)) if where else ADMIN.list_all("BusinessAudit")
    return rows


def both():
    return (("user", USER, USER.username if hasattr(USER, "username") else None), ("administrator", ADMIN, None))


def is_deleted(client, record):
    """A deleted enquiry is not found for a user; an administrator can still read it, flagged deleted."""
    try:
        return bool(client.call("GET", f"Opportunity/{record}").get("deleted"))
    except crm_api.ApiError as err:
        return err.status == 404


def actor_name(client):
    return client.call("GET", "App/user")["user"]["userName"]


def mk_enquiry(client):
    close = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    assignee = client.call("GET", "App/user")["user"]["id"]
    return client.create("Opportunity", {"name": "acc-audit-" + secrets.token_hex(4), "accountId": FIRMS[0]["id"],
                                         "closeDate": close, "amount": 1, "assignedUserId": assignee})["id"]


def export(client, fmt, idle, ids, **extra):
    data = {"entityType": "Account", "format": fmt, "ids": ids, "idle": idle}
    data.update(extra)
    return client.call("POST", "Export", data=data)


def wait_export(client, result, seconds=180):
    if "id" in result:
        return result["id"]
    deadline = time.time() + seconds
    while time.time() < deadline:
        st = client.call("GET", f"Export/{result['exportId']}/status")
        if st.get("status") == "Success" and st.get("attachmentId"):
            return st["attachmentId"]
        if st.get("status") == "Failed":
            return None
        time.sleep(3)
    raise AssertionError("the scheduled export did not finish")


class TestExport(unittest.TestCase):
    def test_each_export_has_exactly_one_record_for_both_user_types_formats_and_routes(self):
        ids = [FIRMS[0]["id"], FIRMS[1]["id"]]
        for who, client, _ in both():
            actor = actor_name(client)
            for fmt in ("csv", "xlsx"):
                for idle in (False, True):
                    with self.subTest(who=who, fmt=fmt, idle=idle):
                        before = {r["id"] for r in audit_rows("exportCompleted", actor)}
                        attachment = wait_export(client, export(client, fmt, idle, ids))
                        self.assertTrue(attachment, "no file was delivered")
                        new = [r for r in audit_rows("exportCompleted", actor) if r["id"] not in before]
                        self.assertEqual(len(new), 1, new)
                        self.assertEqual((new[0]["entityType"], new[0]["rowCount"]), ("Account", 2))
                        self.assertIn(f'"format":"{fmt}"', new[0]["detail"])
                        self.assertEqual(new[0]["actorName"], actor)

    def test_the_filter_of_the_request_is_in_the_record(self):
        actor = actor_name(USER)
        before = {r["id"] for r in audit_rows("exportCompleted", actor)}
        name = FIRMS[0]["name"]
        result = USER.call("POST", "Export", data={"entityType": "Account", "format": "csv", "idle": False,
                                                     "where": [{"type": "equals", "attribute": "name", "value": name}]})
        self.assertIn("id", result)
        new = [r for r in audit_rows("exportCompleted", actor) if r["id"] not in before]
        self.assertEqual(len(new), 1)
        self.assertIn("equals", new[0]["detail"])
        self.assertIn("name", new[0]["detail"])
        self.assertGreaterEqual(new[0]["rowCount"], 1)

    def test_records_that_are_not_business_records_are_not_exportable(self):
        before = len(audit_rows("exportCompleted"))
        for who, client, _ in both():
            for scope in ("User", "Email", "BusinessAudit", "IdentityAudit", "SecurityEvent", "Team"):
                with self.subTest(who=who, scope=scope):
                    code = status(lambda: client.call("POST", "Export", data={"entityType": scope, "format": "csv",
                                                                               "idle": False, "ids": []}))
                    self.assertEqual(code, 403)
        self.assertEqual(len(audit_rows("exportCompleted")), before)

    def test_with_audit_storage_unwritable_no_export_delivers_a_file(self):
        ids = [FIRMS[0]["id"], FIRMS[1]["id"]]
        with audit_unwritable():
            for who, client, _ in both():
                for fmt in ("csv", "xlsx"):
                    with self.subTest(who=who, fmt=fmt, route="direct"):
                        result = {}
                        code = status(lambda: result.update(export(client, fmt, False, ids)))
                        self.assertNotEqual(code, 200, "an export succeeded without its audit record")
                        self.assertNotIn("id", result)
                with self.subTest(who=who, route="scheduled"):
                    started = export(client, "csv", True, ids)
                    self.assertIsNone(wait_export(client, started), "a scheduled export delivered a file")
        # nothing was recorded either, and the storage is back
        self.assertIn(TABLE, tables())


class TestEnquiryDeleteAndRestore(unittest.TestCase):
    def cycle(self, client):
        actor = actor_name(client)
        enquiry = mk_enquiry(client)
        client.call("DELETE", f"Opportunity/{enquiry}")
        deleted = audit_rows("enquiryDeleted", actor, enquiry)
        self.assertEqual(len(deleted), 1, deleted)
        self.assertEqual(deleted[0]["entityType"], "Opportunity")
        self.assertTrue(is_deleted(client, enquiry))
        self.assertTrue(client.call("POST", "Opportunity/action/restoreDeleted", data={"id": enquiry}))
        restored = audit_rows("enquiryRestored", actor, enquiry)
        self.assertEqual(len(restored), 1, restored)
        self.assertFalse(is_deleted(client, enquiry))
        self.assertEqual(status(lambda: client.call("POST", "Opportunity/action/restoreDeleted", data={"id": enquiry})), 409)
        self.assertEqual(len(audit_rows("enquiryRestored", actor, enquiry)), 1, "a refused restore left a record")
        client.call("DELETE", f"Opportunity/{enquiry}")  # leave it deleted
        self.assertEqual(len(audit_rows("enquiryDeleted", actor, enquiry)), 2)

    def test_the_user_deletes_and_restores_an_enquiry_with_one_record_each(self):
        self.cycle(USER)

    def test_the_administrator_deletes_and_restores_an_enquiry_with_one_record_each(self):
        self.cycle(ADMIN)

    def test_with_audit_storage_unwritable_neither_deletion_nor_restoration_succeeds(self):
        for who, client, _ in both():
            enquiry = mk_enquiry(client)
            deleted = mk_enquiry(client)
            client.call("DELETE", f"Opportunity/{deleted}")
            with self.subTest(who=who), audit_unwritable():
                self.assertEqual(status(lambda: client.call("DELETE", f"Opportunity/{enquiry}")), 403)
                self.assertEqual(status(lambda: client.call("POST", "Opportunity/action/restoreDeleted",
                                                            data={"id": deleted})), 403)
            self.assertFalse(is_deleted(client, enquiry), "the delete went through")
            self.assertTrue(is_deleted(client, deleted), "the restore went through")
            self.assertEqual(len(audit_rows("enquiryDeleted", None, enquiry)), 0)
            self.assertEqual(len(audit_rows("enquiryRestored", None, deleted)), 0)
            client.call("DELETE", f"Opportunity/{enquiry}")

    def test_mass_delete_and_merge_and_firm_or_contact_deletion_stay_refused(self):
        enquiry = mk_enquiry(USER)
        # The platform's mass-action body: {entityType, action, params: {ids}}. A 400 would mean the request was
        # malformed, not that the control held, so only a refusal counts.
        for path, data in (("MassAction", {"entityType": "Opportunity", "action": "delete", "params": {"ids": [enquiry]}}),
                           ("Opportunity/action/massDelete", {"ids": [enquiry]})):
            self.assertIn(status(lambda: USER.call("POST", path, data=data)), (403, 404))
        self.assertEqual(USER.call("GET", f"Opportunity/{enquiry}")["id"], enquiry)
        for scope in ("Account", "Contact"):
            self.assertEqual(status(lambda: USER.call("DELETE", f"{scope}/{FIRMS[0]['id']}")), 403)
        USER.call("DELETE", f"Opportunity/{enquiry}")


class TestAuditRecordsAreProtected(unittest.TestCase):
    def test_nobody_creates_changes_or_deletes_a_business_audit_record(self):
        rows = audit_rows()
        self.assertTrue(rows, "no business audit record exists to try against")
        record = rows[0]["id"]
        before = ADMIN.call("GET", f"BusinessAudit/{record}")
        for who, client, _ in both():
            with self.subTest(who=who):
                self.assertEqual(status(lambda: client.call("PUT", f"BusinessAudit/{record}", data={"rowCount": 99})), 403)
                self.assertEqual(status(lambda: client.call("DELETE", f"BusinessAudit/{record}")), 403)
                # A complete, well-formed record (so only the control can refuse it), made by hand.
                forged = {"name": "forged", "kind": "exportCompleted", "entityType": "Account", "rowCount": 1,
                          "actorId": USER_ID, "actorName": "forged", "recordId": "x", "recordName": "x",
                          "occurredAt": "2026-01-01 00:00:00", "detail": "forged"}
                self.assertEqual(status(lambda: client.call("POST", "BusinessAudit", data=forged)), 403)
                self.assertEqual(status(lambda: client.call("POST", "MassAction", data={
                    "entityType": "BusinessAudit", "action": "delete", "params": {"ids": [record]}})), 403)
                self.assertEqual(status(lambda: client.call("POST", "MassAction", data={
                    "entityType": "BusinessAudit", "action": "update", "params": {"ids": [record]},
                    "data": {"rowCount": 99}})), 403)
        self.assertEqual([r for r in audit_rows(actor="forged")], [], "a forged record was stored")
        self.assertEqual(ADMIN.call("GET", f"BusinessAudit/{record}"), before)

    def test_both_user_types_read_them_and_the_actor_is_the_signed_in_account(self):
        actor = actor_name(USER)
        self.assertEqual(USER.call("GET", "BusinessAudit", params={"maxSize": 1})["total"] >= 1, True)
        for row in audit_rows(actor=actor):
            self.assertEqual(row["actorName"], actor)


def attempt_sign_in(name, credential):
    """A sign-in that fails (the credential is wrong): the HTTP status."""
    token = base64.b64encode(f"{name}:{credential}".encode()).decode()
    request = urllib.request.Request(BASE.rstrip("/") + "/api/v1/App/user", headers={"Espo-Authorization": token})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as err:
        return err.code


class TestNoSecretsInLogs(unittest.TestCase):
    """A2: after wrong sign-ins and account creation, none of the secrets the run held is in a log or in the database
    text, except the authenticator secret in the platform's own user_data table (it must be stored to check codes)."""

    def test_secrets_are_in_no_log_and_not_in_the_database_text(self):
        canary = account_setup.strong_password()
        SECRETS.append(("canary password", canary))
        self.assertIn(attempt_sign_in("nobody-" + secrets.token_hex(3), canary), (401, 403))
        self.assertIn(attempt_sign_in(actor_name(USER), canary), (401, 403))
        made = ADMIN.create("User", {"userName": "acc-audit-" + secrets.token_hex(4), "password": canary,
                                     "passwordConfirm": canary, "type": "regular", "lastName": "Canary",
                                     "isActive": True})
        CREATED_USERS.append(made["id"])
        stack = STACK
        texts = {}
        logs = docker("exec", f"{stack}-crm-app-1", "sh", "-c", "find /var/www/html/data/logs -type f -exec cat {} + 2>/dev/null")  # also the event files (CRM-AUDIT-EV)
        self.assertEqual(logs.returncode, 0)
        texts["application log files"] = logs.stdout
        for service in ("crm-app", "crm-daemon", "crm-db"):
            out = docker("logs", f"{stack}-{service}-1")
            texts[f"{service} container log"] = out.stdout + out.stderr
        dump = docker("exec", f"{stack}-crm-db-1", "sh", "-c",
                      'mariadb-dump --skip-extended-insert -uroot -p"$MARIADB_ROOT_PASSWORD" "$MARIADB_DATABASE"')
        self.assertEqual(dump.returncode, 0, "the database could not be dumped")
        texts["database text"] = dump.stdout
        for where, text in texts.items():
            self.assertTrue(len(text) > 0 or where.startswith("crm-daemon"), f"{where} was empty: nothing was scanned")
            for label, value in SECRETS:
                with self.subTest(where=where, secret=label):
                    found = [line.split("`")[1] if "`" in line else "?" for line in text.splitlines() if value in line]
                    # The one known platform property: the authenticator secret must be stored to check codes, in the
                    # platform's own user_data table and nowhere else (never in a log, the audit or any other table).
                    allowed = ["user_data"] if (label == "authenticator secret" and where == "database text") else []
                    self.assertEqual(sorted(set(found)), allowed,
                                     f"the {label} appears in the {where} (table or line: {found[:3]})")
        self.assertGreaterEqual(len(SECRETS), 4)


class TestHistoryAndLogAccess(unittest.TestCase):
    def test_both_user_types_read_the_change_history_of_business_records(self):
        enquiry = mk_enquiry(USER)
        try:
            for who, client, _ in both():
                for path in (f"Account/{FIRMS[0]['id']}/updateStream", f"Opportunity/{enquiry}/updateStream"):
                    with self.subTest(who=who, path=path):
                        self.assertEqual(status(lambda: client.call("GET", path)), 200)
        finally:
            USER.call("DELETE", f"Opportunity/{enquiry}")

    def test_security_and_operational_records_are_administrator_only(self):
        for scope in ("SecurityEvent", "AuthLogRecord", "AuthToken", "Job", "ScheduledJob", "Extension", "Role"):
            with self.subTest(scope=scope):
                self.assertEqual(status(lambda: USER.call("GET", scope, params={"maxSize": 1})), 403)
        # The platform lets a user read their own action history; here it is administrator-only too
        # (custom metadata app/acl.json).
        self.assertEqual(status(lambda: USER.call("GET", "ActionHistoryRecord", params={"maxSize": 1})), 403)
        self.assertEqual(status(lambda: ADMIN.call("GET", "ActionHistoryRecord", params={"maxSize": 1})), 200)
        self.assertEqual(status(lambda: USER.call("PUT", "Settings", data={"siteUrl": "http://x"})), 403)
        self.assertEqual(status(lambda: ADMIN.call("GET", "SecurityEvent", params={"maxSize": 1})), 200)
        self.assertEqual(status(lambda: ADMIN.call("GET", "AuthLogRecord", params={"maxSize": 1})), 200)


if __name__ == "__main__":
    unittest.main()
