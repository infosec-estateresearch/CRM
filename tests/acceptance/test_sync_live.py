"""Live acceptance tests for CRM-SYNC-001 (manual Salesforce Sync). Synthetic data only; run as root on the dev host from
the repository root against crm-dev:

    export CRM_BASE_URL=http://<CRM_BIND_IP>:8180
    export CRM_TOOL_USERNAME=er-tooling  CRM_TOOL_SECRET_FILE=...      # never stored
    python3 -I -B -m unittest discover -s tests/acceptance -p test_sync_live.py -v

Skipped unless the variables are set and the sync directories exist. Each test builds its own sealed synthetic snapshot
under /srv/CRM/runtime/dev/sync-snapshots (removed afterwards) and runs the real processor (scripts/sync.sh process
--once). Firms and contacts made here are named syt-* and are never deleted. The processor's API key is read from the
dev load.env to speak as the processor directly; it is never printed.

  S1  who may do what: administrators only on the admin routes, the processor account only on the processor routes
  S2  the whole cycle: preview changes nothing; confirm applies; every step is audited; a second preview is a no-op
  S3  a Salesforce change is applied, a local edit is kept, a change on both sides is held; ERm-owned fields survive
  S4  a record changed after the preview is held and the run is partial, never completed
  S5  the guarded write: expectations are required and checked, ownership is enforced, a repeat is not counted twice
  S6  one active run; a newer preview replaces an older; a wrong digest is refused; cancel works
  S7  an interrupted apply resumes without repeating or double-counting
  S8  duplicate Salesforce ids and unresolved parents are held, never written
  S9  the run records and the baseline cannot be changed through the application, by anyone
  S10 the processor's output and every audit detail carry counts and codes only
"""

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, REPO)

import account_setup  # noqa: E402
import crm_api  # noqa: E402
from tests.load import fixtures as fx  # noqa: E402  (puts load/lib on the path)

sys.path.insert(0, os.path.join(REPO, "sync", "lib"))
from crm_load.transport import LoopbackHttpTransport  # noqa: E402
from crm_sync.api import SyncApi  # noqa: E402
from crm_sync.canon import field_hash  # noqa: E402

REQUIRED_ENV = (crm_api.ENV_BASE_URL, crm_api.ENV_USERNAME, crm_api.ENV_SECRET_FILE)
RUNTIME = "/srv/CRM/runtime/dev"
SNAPS = RUNTIME + "/sync-snapshots"
PLANS = RUNTIME + "/sync"
INSTANCE = "processor-1"
ADMIN = USER = PROC = None
CREATED_USERS, BUILT = [], []


def status_of(fn):
    try:
        fn()
        return 200
    except crm_api.ApiError as err:
        return err.status


def setUpModule():
    global ADMIN, USER, PROC
    missing = [n for n in REQUIRED_ENV if not os.environ.get(n)]
    if missing:
        raise unittest.SkipTest(f"live CRM-SYNC-001 acceptance needs {', '.join(missing)}")
    for path in (SNAPS, PLANS, RUNTIME + "/load.env"):
        if not os.path.exists(path):
            raise unittest.SkipTest(f"{path} is not set up on this host")
    base = os.environ[crm_api.ENV_BASE_URL]
    ADMIN = crm_api.EspoClient(base, *crm_api.credentials_from_env())
    roles = ADMIN.list_all("Role", crm_api.where_params([("equals", "name", "ER User")]))
    name = "acc-syt-" + secrets.token_hex(3)
    temporary = account_setup.strong_password()
    record = ADMIN.create("User", {"userName": name, "password": temporary, "passwordConfirm": temporary, "type": "regular",
                                   "lastName": "Sync", "isActive": True, "rolesIds": [roles[0]["id"]]})
    CREATED_USERS.append(record["id"])
    own, secret = account_setup.onboard(base, name, temporary)
    USER = crm_api.EspoClient(base, name, own, totp_secret=secret)
    env = {}
    with open(RUNTIME + "/load.env", encoding="utf-8") as fh:
        for line in fh:
            if "=" in line and not line.startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                env[k] = v
    PROC = SyncApi(LoopbackHttpTransport(env["CRM_LOAD_HOST"], int(env["CRM_LOAD_PORT"]), env["CRM_LOAD_API_KEY"]))


def tearDownModule():
    for user_id in CREATED_USERS:
        try:
            ADMIN.call("PUT", f"User/{user_id}", data={"isActive": False})
        except crm_api.ApiError:
            pass
    for parent in BUILT:
        shutil.rmtree(parent, ignore_errors=True)


def token():
    return secrets.token_hex(3)


def sfid(prefix):
    return prefix + secrets.token_hex(8).upper()[:15]


def acct(sf, name, parent=None, stamp="2026-11-20T10:00:00.000+0000", **kw):
    row = dict(Id=sf, Name=name, ParentId=parent, Type="Tier 1", Industry="Solicitor", Website=f"https://{sf.lower()}.example.test",
               Description=f"About {name}", ShippingStreet="1 Street", ShippingCity="Town", TLP__c="TLP", OwnerId=None,
               IsDeleted=False, CreatedDate=fx.CREATED, SystemModstamp=stamp)
    row.update(kw)
    return row


def cont(sf, account, last, stamp="2026-11-20T10:00:00.000+0000", **kw):
    row = dict(Id=sf, AccountId=account, FirstName="Sam", LastName=last, Salutation="Mr.", Title="Partner",
               Email=f"{sf.lower()}@example.test", MailingStreet="1 Road", MailingCity="Town", OwnerId=None, IsDeleted=False,
               CreatedDate=fx.CREATED, SystemModstamp=stamp)
    row.update(kw)
    return row


def snapshot(accounts, contacts):
    """A sealed synthetic snapshot in the sync snapshot base; returns the source name the processor offers."""
    parent = os.path.join(SNAPS, "syt" + token() + "-selftest")
    BUILT.append(parent)
    fx.write_snapshot(parent, dict(fx.org(), Account=accounts, Contact=contacts))
    rc, out = process()                                  # the processor publishes what it can offer (nothing is pending)
    assert rc == 0, out
    return os.path.basename(parent) + ".run-1"


def find(entity, sf):
    rows = ADMIN.list_all(entity, crm_api.where_params([("equals", "sfId", sf)]))
    return rows[0] if rows else None


def process():
    """Run the real processor once; returns (exit code, its output)."""
    done = subprocess.run([os.path.join(REPO, "scripts", "sync.sh"), "process", "--once"], capture_output=True, text=True, timeout=600)
    return done.returncode, done.stdout + done.stderr


def state():
    return ADMIN.call("GET", "SalesforceSync/state")


def run_of(run_id):
    return next(r for r in state()["runs"] if r["id"] == run_id)


def preview(source, mode="full"):
    return ADMIN.call("POST", "SalesforceSync/preview", data={"source": source, "mode": mode})


def confirm(run):
    return ADMIN.call("POST", "SalesforceSync/confirm", data={"previewId": run["id"], "previewDigest": run["previewDigest"]})


class Base(unittest.TestCase):
    def setUp(self):
        for run in state()["runs"]:
            if run["status"] in ("requested", "previewed", "confirmed"):
                ADMIN.call("POST", "SalesforceSync/cancel", data={"runId": run["id"]})
        for run in state()["runs"]:                       # a run an earlier failed test left claimed: end it as its processor
            if run["status"] == "applying":
                PROC.finish(run["id"], INSTANCE, {"errorCode": "test_cleanup"})
            elif run["status"] == "running":
                PROC.preview_result(run["id"], INSTANCE, {"errorCode": "test_cleanup"})
        self.assertEqual([r["status"] for r in state()["runs"] if r["status"] in ("running", "applying")], [])
        self.tok = token()

    def previewed(self, source, mode="full"):
        requested = preview(source, mode)
        self.assertEqual(requested["status"], "requested")
        rc, out = process()
        self.assertEqual(rc, 0, out)
        run = run_of(requested["id"])
        self.assertEqual(run["status"], "previewed", run)
        return run

    def applied(self, run):
        confirmed = confirm(run)
        self.assertEqual(confirmed["status"], "confirmed")
        rc, out = process()
        self.assertEqual(rc, 0, out)
        return run_of(confirmed["id"])

    def cycle(self, accounts, contacts, expect="completed"):
        applied = self.applied(self.previewed(snapshot(accounts, contacts)))
        self.assertEqual(applied["status"], expect, applied)
        return applied

    def audit_kinds(self, *run_ids):
        rows = []
        for rid in run_ids:
            rows += ADMIN.list_all("BusinessAudit", crm_api.where_params([("equals", "recordId", rid)]))
        return sorted(r["kind"] for r in rows), rows


class TestS1Authority(Base):
    def test_only_administrators_use_the_admin_routes(self):
        for method, path, data in (("GET", "SalesforceSync/state", None), ("POST", "SalesforceSync/preview", {"source": "x", "mode": "full"}),
                                   ("POST", "SalesforceSync/confirm", {"previewId": "x", "previewDigest": "y"}),
                                   ("POST", "SalesforceSync/cancel", {"runId": "x"})):
            self.assertEqual(status_of(lambda: USER.call(method, path, data=data)), 403, (method, path))
        import http.client
        import urllib.parse
        netloc = urllib.parse.urlsplit(os.environ[crm_api.ENV_BASE_URL]).netloc
        conn = http.client.HTTPConnection(netloc, timeout=30)
        conn.request("GET", "/api/v1/SalesforceSync/state")
        self.assertEqual(conn.getresponse().status, 401)
        conn.close()

    def test_only_the_processor_account_uses_the_processor_routes(self):
        for action in ("claim", "sources", "previewresult", "heartbeat", "finish", "item", "deletedids"):
            self.assertEqual(status_of(lambda: ADMIN.call("POST", "SalesforceSync/" + action, data={"instance": "x"})), 403, action)
            self.assertEqual(status_of(lambda: USER.call("POST", "SalesforceSync/" + action, data={"instance": "x"})), 403, action)
        self.assertEqual(status_of(lambda: ADMIN.call("POST", "SalesforceSync/nothing", data={})), 400)
        status, _ = PROC._call("GET", "state")
        self.assertEqual(status, 403)                   # the processor account has no admin screen either


class TestS2Cycle(Base):
    def test_preview_changes_nothing_confirm_applies_and_everything_is_audited(self):
        a = [sfid("001") for _ in range(3)]
        c = [sfid("003") for _ in range(2)]
        t = self.tok
        source = snapshot([acct(a[2], f"syt-{t} Branch", a[1]), acct(a[0], f"syt-{t} Head"), acct(a[1], f"syt-{t} Mid", a[0])],
                          [cont(c[0], a[2], f"syt-{t}-One"), cont(c[1], None, f"syt-{t}-Two")])
        run = self.previewed(source)
        self.assertEqual((run["counts"]["planned"], run["counts"]["create"]), (5, 5))
        self.assertRegex(run["previewDigest"], r"^[0-9a-f]{64}$")
        self.assertIsNone(find("Account", a[0]), "a preview must change nothing")
        self.assertIsNone(find("Contact", c[0]))
        applied = self.applied(run)
        self.assertEqual(applied["status"], "completed", applied)
        self.assertEqual((applied["tally"]["created"], applied["tally"]["applied"]), (5, 5))
        head, mid, branch = (find("Account", sf) for sf in a)
        self.assertEqual((head["name"], mid["parentId"], branch["parentId"]), (f"syt-{t} Head", head["id"], mid["id"]))
        self.assertEqual(find("Contact", c[0])["accountId"], branch["id"])
        self.assertIsNone(find("Contact", c[1])["accountId"])
        for record in (head, mid, branch):
            self.assertNotIn(t, record["sfSyncBase"])      # the baseline holds hashes, no content
            self.assertEqual(json.loads(record["sfSyncBase"])["run"], applied["id"])
        kinds, rows = self.audit_kinds(run["id"], applied["id"])
        self.assertEqual(kinds, sorted(["syncPreviewRequested", "syncPreviewReady", "syncConfirmed", "syncApplyStarted", "syncRunCompleted"]))
        self.assertEqual(applied["watermarkOut"], "2026-11-20 10:00:00")
        again = self.previewed(source)
        self.assertEqual((again["counts"]["planned"], again["counts"]["unchanged"]), (0, 5))

    def test_a_second_apply_of_nothing_changes_nothing(self):
        a = sfid("001")
        source = snapshot([acct(a, f"syt-{self.tok} Only")], [])
        self.applied(self.previewed(source))
        before = find("Account", a)
        noop = self.applied(self.previewed(source))
        self.assertEqual((noop["status"], noop["tally"].get("applied")), ("completed", 0))
        self.assertEqual(find("Account", a)["modifiedAt"], before["modifiedAt"])


class TestS3ThreeWay(Base):
    def test_salesforce_change_applied_local_edit_kept_conflict_held_ermowned_untouched(self):
        a = [sfid("001") for _ in range(3)]
        t = self.tok
        self.cycle([acct(a[0], f"syt-{t} A0", stamp="2026-11-20T10:00:00.000+0000"), acct(a[1], f"syt-{t} A1", stamp="2026-11-20T11:00:00.000+0000"),
                    acct(a[2], f"syt-{t} A2", stamp="2026-11-20T12:00:00.000+0000")], [])
        ids = [find("Account", sf)["id"] for sf in a]
        ADMIN.call("PUT", f"Account/{ids[0]}", data={"identityStatus": "retired"})          # ERm-owned
        ADMIN.call("PUT", f"Account/{ids[1]}", data={"website": "https://mine.example.test"})  # a local edit
        ADMIN.call("PUT", f"Account/{ids[2]}", data={"description": "local words"})            # and Salesforce also changes it
        v2 = [acct(a[0], f"syt-{t} A0 renamed", stamp="2026-11-25T10:00:00.000+0000"), acct(a[1], f"syt-{t} A1", stamp="2026-11-20T11:00:00.000+0000"),
              acct(a[2], f"syt-{t} A2", stamp="2026-11-21T10:00:00.000+0000", Description="their words")]
        run = self.previewed(snapshot(v2, []))
        c = run["counts"]
        self.assertEqual((c["update"], c["held"], c["local_edit_kept"]), (1, 1, 1))
        self.assertEqual(run["reasons"], {"conflict": 1})
        applied = self.applied(run)
        self.assertEqual(applied["status"], "completed", applied)
        zero, one, two = (find("Account", sf) for sf in a)
        self.assertEqual(zero["name"], f"syt-{t} A0 renamed")
        self.assertEqual(zero["identityStatus"], "retired")
        self.assertEqual(one["website"], "https://mine.example.test")
        self.assertEqual(two["description"], "local words")
        self.assertEqual(applied["watermarkOut"], "2026-11-21 10:00:00")        # stops at the held conflict
        again = self.previewed(snapshot(v2, []))
        self.assertEqual((again["counts"]["planned"], again["reasons"]), (0, {"conflict": 1}))

    def test_incremental_reads_only_after_the_checkpoint(self):
        a = [sfid("001") for _ in range(2)]
        t = self.tok
        first = self.cycle([acct(a[0], f"syt-{t} Old", stamp="2026-12-01T10:00:00.000+0000")], [])
        checkpoint = state()["checkpoint"]
        self.assertEqual(checkpoint, first["watermarkOut"])
        run = self.previewed(snapshot([acct(a[0], f"syt-{t} Old", stamp="2026-12-01T10:00:00.000+0000"),
                                       acct(a[1], f"syt-{t} New", stamp="2026-12-02T10:00:00.000+0000")], []), "incremental")
        self.assertEqual((run["counts"]["create"], run["counts"]["mode_incremental"], run["watermarkIn"]), (1, 1, checkpoint))


class TestS4ChangedAfterPreview(Base):
    def test_a_record_edited_after_the_preview_is_held_and_the_run_is_partial(self):
        a = [sfid("001") for _ in range(2)]
        t = self.tok
        self.cycle([acct(a[0], f"syt-{t} A0"), acct(a[1], f"syt-{t} A1")], [])
        before = state()["checkpoint"]
        run = self.previewed(snapshot([acct(a[0], f"syt-{t} A0 theirs", stamp="2026-11-26T10:00:00.000+0000"),
                                       acct(a[1], f"syt-{t} A1 theirs", stamp="2026-11-26T10:00:00.000+0000")], []))
        self.assertEqual(run["counts"]["update"], 2)
        ADMIN.call("PUT", f"Account/{find('Account', a[0])['id']}", data={"name": f"syt-{t} A0 ours"})
        applied = self.applied(run)
        self.assertEqual(applied["status"], "partial", applied)
        self.assertEqual(applied["errorCode"], "items_not_applied")
        self.assertEqual(find("Account", a[0])["name"], f"syt-{t} A0 ours")
        self.assertEqual(find("Account", a[1])["name"], f"syt-{t} A1 theirs")
        self.assertEqual(state()["checkpoint"], before, "a partial run does not move the checkpoint")
        self.assertIn("syncRunPartial", self.audit_kinds(applied["id"])[0])
        self.assertNotIn("syncRunCompleted", self.audit_kinds(applied["id"])[0])


class TestS5GuardedWrite(Base):
    def claimed_apply(self, accounts):
        """An apply run, confirmed and claimed by this test acting as the processor, for direct item calls."""
        run = self.previewed(snapshot(accounts, []))
        confirmed = confirm(run)
        status, doc = PROC.claim(INSTANCE)
        self.assertEqual((status, doc["run"]["id"]), (200, confirmed["id"]))
        return confirmed

    def test_expectations_ownership_and_repeats(self):
        a = [sfid("001") for _ in range(3)]
        t = self.tok
        self.cycle([acct(a[0], f"syt-{t} A0"), acct(a[1], f"syt-{t} A1"), acct(a[2], f"syt-{t} A2")], [])
        rec = [find("Account", sf) for sf in a[:2]]
        new = sfid("001")
        run = self.claimed_apply([acct(a[0], f"syt-{t} A0 v2", stamp="2026-11-27T10:00:00.000+0000"), acct(a[1], f"syt-{t} A1", stamp="2026-11-27T10:00:00.000+0000"),
                                  acct(a[2], f"syt-{t} A2", stamp="2026-11-27T10:00:00.000+0000"), acct(new, f"syt-{t} Fresh", stamp="2026-11-27T10:00:00.000+0000")])
        base = {"name": field_hash(a[0], "name", f"syt-{t} A0 v2")}

        def item(**kw):
            body = {"entity": "Account", "op": "update", "sfId": a[0], "id": rec[0]["id"], "set": {"name": f"syt-{t} A0 v2"},
                    "expect": {"name": f"syt-{t} A0"}, "base": base, "mapping": 2}
            body.update(kw)
            return PROC.item(run["id"], INSTANCE, body)

        self.assertEqual(item(expect={})[1]["reason"], "expect_missing")
        self.assertEqual(item(set={"sfOwnerId": "x"}, expect={"sfOwnerId": ""})[1]["reason"], "field_not_allowed")
        self.assertEqual(item(set={"sfId": "001AAAAAAAAAAAAAAA"}, expect={"sfId": a[0]})[1]["reason"], "field_not_allowed")
        self.assertEqual(item(set={"identityStatus": "retired"}, expect={"identityStatus": "active"})[1]["reason"], "field_not_allowed")
        self.assertEqual(item(set={"parentId": rec[1]["id"]}, expect={"parentId": ""})[1]["reason"], "field_not_allowed")
        self.assertEqual(item(expect={"name": "something else"})[1], {"result": "changed", "reason": "changed_after_preview"})
        self.assertEqual(find("Account", a[0])["name"], f"syt-{t} A0")
        self.assertEqual(item(set={"name": "x" * 400})[1]["result"], "refused")                       # the platform's own validation
        self.assertEqual(item()[1]["result"], "applied")
        self.assertEqual(find("Account", a[0])["name"], f"syt-{t} A0 v2")
        self.assertEqual(item()[1]["result"], "already")                                              # a lost reply, sent again
        self.assertEqual(item(sfId=a[1], id=rec[1]["id"], set={"name": "y"}, expect={"name": f"syt-{t} A1"})[1]["result"], "applied")
        self.assertEqual(PROC.item(run["id"], INSTANCE, {"entity": "Account", "op": "create", "sfId": a[2], "set": {"name": "dup"},
                                                         "base": {}, "mapping": 2})[1]["reason"], "record_appeared")
        self.assertEqual(PROC.item(run["id"], INSTANCE, {"entity": "Account", "op": "create", "sfId": a[1], "set": {"name": "dup"},
                                                         "base": {}, "mapping": 2})[1]["result"], "already", "this run wrote it")
        self.assertEqual(PROC.item(run["id"], INSTANCE, {"entity": "Account", "op": "create", "sfId": new, "set": {"name": f"syt-{t} Fresh", "sfOwnerId": "u1"},
                                                         "base": {}, "mapping": 2})[1]["result"], "applied")
        self.assertEqual(PROC.item(run["id"], "someone-else", {"entity": "Account"})[0], 409)
        done = PROC.finish(run["id"], INSTANCE, {"watermarkOut": "2099-01-01 00:00:00"})[1]
        self.assertEqual(done["status"], "partial", done)                       # the server judges, the processor's word is not taken
        self.assertEqual(done["tally"]["applied"], 3)
        self.assertEqual((done["tally"]["refused"], done["tally"]["changed"]), (6, 2))
        self.assertIsNone(done["watermarkOut"])
        self.assertEqual(PROC.finish(run["id"], INSTANCE, {})[1]["status"], "partial")      # asking again is answered, not redone
        kinds = self.audit_kinds(run["id"])[0]
        self.assertEqual(kinds.count("syncRunPartial"), 1)

    def test_a_contact_cannot_be_given_a_retired_firm_by_the_sync(self):
        a, c = sfid("001"), sfid("003")
        t = self.tok
        self.cycle([acct(a, f"syt-{t} Firm")], [])
        firm = find("Account", a)
        ADMIN.call("PUT", f"Account/{firm['id']}", data={"identityStatus": "retired"})
        extra = sfid("001")
        run = self.claimed_apply([acct(extra, f"syt-{t} Extra")])
        result = PROC.item(run["id"], INSTANCE, {"entity": "Contact", "op": "create", "sfId": c, "set": {"lastName": f"syt-{t}", "accountId": firm["id"]},
                                                 "base": {}, "mapping": 2})
        self.assertEqual((result[0], result[1]["result"]), (200, "refused"))
        self.assertIsNone(find("Contact", c))
        self.assertEqual(PROC.finish(run["id"], INSTANCE, {})[1]["status"], "failed")


class TestS6RunRules(Base):
    def test_one_run_at_a_time_newer_preview_replaces_older_wrong_digest_refused_cancel(self):
        a = sfid("001")
        source = snapshot([acct(a, f"syt-{self.tok} Firm")], [])
        first = preview(source)
        self.assertEqual(status_of(lambda: preview(source)), 409)
        self.assertEqual(ADMIN.call("POST", "SalesforceSync/cancel", data={"runId": first["id"]})["status"], "cancelled")
        process()
        self.assertEqual(run_of(first["id"])["status"], "cancelled", "a cancelled request is never run")
        one = self.previewed(source)
        two = self.previewed(source)
        self.assertEqual(run_of(one["id"])["status"], "stale")
        self.assertEqual(status_of(lambda: confirm(one)), 409)
        self.assertEqual(status_of(lambda: ADMIN.call("POST", "SalesforceSync/confirm", data={"previewId": two["id"], "previewDigest": "0" * 64})), 409)
        confirmed = confirm(two)
        self.assertEqual(status_of(lambda: preview(source)), 409, "an apply is in progress")
        self.assertEqual(status_of(lambda: confirm(two)), 409, "a preview is confirmed once")
        self.assertEqual(ADMIN.call("POST", "SalesforceSync/cancel", data={"runId": confirmed["id"]})["status"], "cancelled")
        self.assertEqual(status_of(lambda: ADMIN.call("POST", "SalesforceSync/cancel", data={"runId": confirmed["id"]})), 409)
        self.assertEqual(status_of(lambda: preview("not-a-source.run-1")), 400)
        self.assertEqual(status_of(lambda: preview(source, "everything")), 400)

    def test_snapshot_or_plan_replaced_after_the_preview_stops_the_apply_before_any_write(self):
        a = sfid("001")
        source = snapshot([acct(a, f"syt-{self.tok} Firm")], [])
        run = self.previewed(source)
        confirmed = confirm(run)
        plan = os.path.join(PLANS, run["id"], "plan.json")
        with open(plan, encoding="utf-8") as fh:
            doc = json.load(fh)
        doc["document"]["items"] = []
        with open(plan, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        rc, out = process()
        applied = run_of(confirmed["id"])
        self.assertEqual((applied["status"], applied["errorCode"]), ("failed", "preview_mismatch"), out)
        self.assertIsNone(find("Account", a))


class TestS7Resume(Base):
    def test_an_apply_interrupted_part_way_resumes_without_repeating(self):
        a = [sfid("001") for _ in range(4)]
        t = self.tok
        run = self.previewed(snapshot([acct(sf, f"syt-{t} F{i}") for i, sf in enumerate(a)], []))
        confirmed = confirm(run)
        status, doc = PROC.claim(INSTANCE)
        self.assertEqual(doc["run"]["id"], confirmed["id"])
        for i, sf in enumerate(a[:2]):                          # the processor writes two, then stops without finishing
            body = {"entity": "Account", "op": "create", "sfId": sf, "set": {"name": f"syt-{t} F{i}"},
                    "base": {"name": field_hash(sf, "name", f"syt-{t} F{i}")}, "mapping": 2}
            self.assertEqual(PROC.item(confirmed["id"], INSTANCE, body)[1]["result"], "applied")
        self.assertEqual(run_of(confirmed["id"])["status"], "applying")
        rc, out = process()
        self.assertEqual(rc, 0, out)
        done = run_of(confirmed["id"])
        self.assertEqual((done["status"], done["tally"]["created"], done["tally"]["applied"]), ("completed", 4, 4), done)
        self.assertEqual(sorted(find("Account", sf)["name"] for sf in a), sorted(f"syt-{t} F{i}" for i in range(4)))
        kinds = self.audit_kinds(confirmed["id"])[0]
        self.assertEqual((kinds.count("syncApplyStarted"), kinds.count("syncRunCompleted")), (1, 1))


class TestS8Held(Base):
    def test_duplicate_ids_and_unresolved_parents_are_held_never_written(self):
        a = [sfid("001") for _ in range(4)]
        t = self.tok
        missing = sfid("001")
        source = snapshot([acct(a[0], f"syt-{t} Dup 1"), acct(a[0], f"syt-{t} Dup 2"), acct(a[1], f"syt-{t} Orphan", missing),
                           acct(a[2], f"syt-{t} Loop A", a[3]), acct(a[3], f"syt-{t} Loop B", a[2]), acct(sfid("001"), f"syt-{t} Fine")], [])
        run = self.previewed(source)
        self.assertEqual((run["counts"]["planned"], run["reasons"]), (1, {"duplicate_id": 2, "parent_unresolved": 3}))
        applied = self.applied(run)
        self.assertEqual(applied["status"], "completed")
        for sf in a:
            self.assertIsNone(find("Account", sf))
        self.assertEqual(len(ADMIN.list_all("Account", crm_api.where_params([("equals", "name", f"syt-{t} Fine")]))), 1)


class TestS9Protected(Base):
    def test_run_records_and_baseline_cannot_be_changed_through_the_application(self):
        a = sfid("001")
        applied = self.cycle([acct(a, f"syt-{self.tok} Firm")], [])
        for client in (ADMIN, USER):
            self.assertIn(status_of(lambda: client.call("PUT", f"SyncRun/{applied['id']}", data={"status": "failed"})), (403,))
            self.assertIn(status_of(lambda: client.call("DELETE", f"SyncRun/{applied['id']}")), (403,))
            self.assertIn(status_of(lambda: client.call("POST", "SyncRun", data={"name": "forged", "status": "completed"})), (403,))
            self.assertIn(status_of(lambda: client.call("POST", "SyncSource", data={"name": "forged", "eligible": True})), (403,))
        firm = find("Account", a)
        self.assertEqual(status_of(lambda: ADMIN.call("PUT", f"Account/{firm['id']}", data={"sfSyncBase": "{}"})), 403)
        self.assertEqual(status_of(lambda: USER.call("PUT", f"Account/{firm['id']}", data={"sfSyncBase": "{}"})), 403)
        self.assertEqual(find("Account", a)["sfSyncBase"], firm["sfSyncBase"])
        status_of(lambda: ADMIN.call("PUT", f"Account/{firm['id']}", data={"sfId": "001ZZZZZZZZZZZZZZZ"}))
        self.assertEqual(find("Account", a)["sfId"], a, "the Salesforce id never changes")


class TestS10NoContent(Base):
    def test_output_and_audit_details_hold_counts_and_codes_only(self):
        a = [sfid("001") for _ in range(2)]
        t = self.tok
        run = self.previewed(snapshot([acct(a[0], f"syt-{t} Secret Name Ltd"), acct(a[1], f"syt-{t} Other")], []))
        confirmed = confirm(run)
        rc, out = process()
        self.assertEqual(rc, 0)
        for text in (out, json.dumps(state()), json.dumps(self.audit_kinds(run["id"], confirmed["id"])[1])):
            self.assertNotIn(t, text)
            self.assertNotIn("Secret", text)
            self.assertNotIn(a[0], text)
        with open(os.path.join(PLANS, run["id"], "plan.json"), encoding="utf-8") as fh:
            self.assertNotIn(t, fh.read())
        self.assertEqual(oct(os.stat(os.path.join(PLANS, run["id"], "plan.json")).st_mode & 0o777), "0o600")


if __name__ == "__main__":
    unittest.main()
