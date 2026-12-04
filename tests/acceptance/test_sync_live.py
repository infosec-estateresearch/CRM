"""Live acceptance tests for CRM-SYNC-001 (manual Salesforce Sync). Synthetic data only; run as root on the dev host from
the repository root against crm-dev:

    export CRM_BASE_URL=http://<CRM_BIND_IP>:8180
    export CRM_TOOL_USERNAME=er-tooling  CRM_TOOL_SECRET_FILE=...      # never stored
    python3 -I -B -m unittest discover -s tests/acceptance -p test_sync_live.py -v

Skipped unless the variables are set and the sync directories exist. Each test builds its own sealed synthetic snapshot
under /srv/CRM/runtime/dev/sync-snapshots (removed afterwards). The suite stops the background worker service while it
runs (so that no test races it), drives the same processing code in-process as the sync account (er-sync, whose key is read
from the worker's own key file; never printed), and starts the service again afterwards. Firms and contacts made here are
named syt-* and are never deleted. S13 runs against the REAL service: no command is typed, the administrator routes only.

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
  S11 a checkpoint belongs to its source; another source starts empty; an unidentified source is full-only; an older extract is refused
  S12 a conflict is held until chosen; keep and use do what they say, only for the named record; refusals change nothing
  S13 the real worker: a preview and an apply complete with no command; a request made while it is stopped waits and is done on start;
      it is the service user, confined, enabled at boot, and its journal holds no key and no record content
"""

import hashlib
import io
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, REPO)

import account_setup  # noqa: E402
import crm_api  # noqa: E402
from tests.load import fixtures as fx  # noqa: E402  (puts load/lib on the path)

sys.path.insert(0, os.path.join(REPO, "sync", "lib"))
from crm_load.api import EspoClient  # noqa: E402
from crm_load.log import Log  # noqa: E402
from crm_sync.api import SyncApi  # noqa: E402
from crm_sync.canon import field_hash  # noqa: E402
from crm_sync.runner import Runner  # noqa: E402
from crm_sync.transport import AppTransport  # noqa: E402

REQUIRED_ENV = (crm_api.ENV_BASE_URL, crm_api.ENV_USERNAME, crm_api.ENV_SECRET_FILE)
RUNTIME = "/srv/CRM/runtime/dev"
SNAPS = RUNTIME + "/sync-snapshots"
PLANS = RUNTIME + "/sync"
INSTANCE = "processor-1"
SERVICE = "crm-sync-worker"
ADMIN = USER = PROC = TRANSPORT = None
WORKER_WAS_ACTIVE = False
CREATED_USERS, BUILT = [], []


def systemctl(*args):
    return subprocess.run(["systemctl", *args], capture_output=True, text=True, timeout=120)


def status_of(fn):
    try:
        fn()
        return 200
    except crm_api.ApiError as err:
        return err.status


def setUpModule():
    global ADMIN, USER, PROC, TRANSPORT, WORKER_WAS_ACTIVE
    missing = [n for n in REQUIRED_ENV if not os.environ.get(n)]
    if missing:
        raise unittest.SkipTest(f"live CRM-SYNC-001 acceptance needs {', '.join(missing)}")
    for path in (SNAPS, PLANS, RUNTIME + "/sync-worker.env"):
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
    with open(RUNTIME + "/sync-worker.env", encoding="utf-8") as fh:
        for line in fh:
            if "=" in line and not line.startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                env[k] = v
    TRANSPORT = AppTransport(env["CRM_SYNC_APP_HOST"], int(env["CRM_SYNC_APP_PORT"]), env["CRM_SYNC_API_KEY"])
    PROC = SyncApi(TRANSPORT)
    WORKER_WAS_ACTIVE = systemctl("is-active", SERVICE).stdout.strip() == "active"
    if WORKER_WAS_ACTIVE:
        systemctl("stop", SERVICE)


def tearDownModule():
    if WORKER_WAS_ACTIVE:
        systemctl("start", SERVICE)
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


def snapshot(accounts, contacts, source_id=None, t_start=None, stage=False):
    """A sealed synthetic snapshot in the sync snapshot base; returns the source name the processor offers. ``source_id`` is the
    identity its manifest declares (none by default); ``stage`` hands it to the service user for the real worker."""
    parent = os.path.join(SNAPS, "syt" + token() + "-selftest")
    BUILT.append(parent)
    extra = {}
    if source_id:
        extra["source_id"] = source_id
    if t_start:
        extra["t_start"] = t_start
    fx.write_snapshot(parent, dict(fx.org(), Account=accounts, Contact=contacts), extra=extra or None)
    if stage:
        subprocess.run(["chown", "-R", "crm-sync:crm-sync", parent], check=True)
        return os.path.basename(parent) + ".run-1"
    rc, out = process()                                  # the processor publishes what it can offer (nothing is pending)
    assert rc == 0, out
    name = os.path.basename(parent) + ".run-1"
    assert any(r["name"] == name and r["eligible"] for r in state()["sources"]), f"{name} was not offered by the processor: {out}"
    return name


def checkpoint(source_id):
    """The checkpoint the CRM keeps for one source (the same on every listing of it)."""
    for row in state()["sources"]:
        if row.get("sourceId") == source_id:
            return row.get("checkpoint")
    return None


def find(entity, sf):
    rows = ADMIN.list_all(entity, crm_api.where_params([("equals", "sfId", sf)]))
    return rows[0] if rows else None


def process():
    """Run the processing code once as the sync account; returns (exit code, its log output). The same code the worker runs."""
    stream = io.StringIO()
    log = Log(stream)
    runner = Runner(SyncApi(TRANSPORT), EspoClient(TRANSPORT), REPO, SNAPS, PLANS, INSTANCE, log)
    outcome = runner.process_once()
    log.event("done", outcome=outcome)
    return (0 if outcome in ("idle", "previewed", "applied") else 5), stream.getvalue()


def state():
    return ADMIN.call("GET", "SalesforceSync/state")


def run_of(run_id):
    return next(r for r in state()["runs"] if r["id"] == run_id)


def preview(source, mode="full"):
    return ADMIN.call("POST", "SalesforceSync/preview", data={"source": source, "mode": mode})


def confirm(run, resolutions=None, client=None):
    data = {"previewId": run["id"], "previewDigest": run["previewDigest"]}
    if resolutions is not None:
        data["resolutions"] = resolutions
    return (client or ADMIN).call("POST", "SalesforceSync/confirm", data=data)


class Base(unittest.TestCase):
    def tearDown(self):
        while BUILT:                                      # a test's snapshots go with it: the source list stays short
            shutil.rmtree(BUILT.pop(), ignore_errors=True)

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

    def applied(self, run, resolutions=None):
        confirmed = confirm(run, resolutions)
        self.assertEqual(confirmed["status"], "confirmed")
        rc, out = process()
        self.assertEqual(rc, 0, out)
        return run_of(confirmed["id"])

    def cycle(self, accounts, contacts, expect="completed", source_id=None, t_start=None):
        applied = self.applied(self.previewed(snapshot(accounts, contacts, source_id, t_start)))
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

    def test_no_other_api_account_is_the_processor_not_even_one_with_the_same_role_or_the_importer(self):
        """er-reader holds the same role as er-sync, and er-import is the importer: the routes still refuse both (by account)."""
        keys = {}
        for name in sorted(os.listdir("/root/crm-access")):
            if name.endswith(".er-reader.env"):
                keys["er-reader"] = name
        found = {}
        for who, path in (("er-reader", "/root/crm-access/" + keys.get("er-reader", "missing")), ("er-import", RUNTIME + "/load.env")):
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    for label in ("CRM_IMPORT_API_KEY=", "CRM_LOAD_API_KEY="):
                        if line.startswith(label):
                            found[who] = line.split("=", 1)[1].strip()
        self.assertEqual(sorted(found), ["er-import", "er-reader"], "both key files are needed for this check")
        for who, key in found.items():
            other = SyncApi(AppTransport(TRANSPORT.host, TRANSPORT.port, key))
            for action in ("claim", "sources", "previewresult", "item", "finish", "deletedids"):
                status, _ = other._call("POST", action, {"instance": "processor-1"})
                self.assertEqual(status, 403, (who, action))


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
        sid = "SRC-" + t
        first = self.cycle([acct(a[0], f"syt-{t} Old", stamp="2026-12-01T10:00:00.000+0000")], [], source_id=sid)
        mark = checkpoint(sid)
        self.assertEqual(mark, first["watermarkOut"])
        run = self.previewed(snapshot([acct(a[0], f"syt-{t} Old", stamp="2026-12-01T10:00:00.000+0000"),
                                       acct(a[1], f"syt-{t} New", stamp="2026-12-02T10:00:00.000+0000")], [], source_id=sid), "incremental")
        self.assertEqual((run["counts"]["create"], run["counts"]["mode_incremental"], run["watermarkIn"]), (1, 1, mark))


class TestS4ChangedAfterPreview(Base):
    def test_a_record_edited_after_the_preview_is_held_and_the_run_is_partial(self):
        a = [sfid("001") for _ in range(2)]
        t = self.tok
        sid = "SRC-" + t
        self.cycle([acct(a[0], f"syt-{t} A0"), acct(a[1], f"syt-{t} A1")], [], source_id=sid)
        before = checkpoint(sid)
        run = self.previewed(snapshot([acct(a[0], f"syt-{t} A0 theirs", stamp="2026-11-26T10:00:00.000+0000"),
                                       acct(a[1], f"syt-{t} A1 theirs", stamp="2026-11-26T10:00:00.000+0000")], [], source_id=sid))
        self.assertEqual(run["counts"]["update"], 2)
        ADMIN.call("PUT", f"Account/{find('Account', a[0])['id']}", data={"name": f"syt-{t} A0 ours"})
        applied = self.applied(run)
        self.assertEqual(applied["status"], "partial", applied)
        self.assertEqual(applied["errorCode"], "items_not_applied")
        self.assertEqual(find("Account", a[0])["name"], f"syt-{t} A0 ours")
        self.assertEqual(find("Account", a[1])["name"], f"syt-{t} A1 theirs")
        self.assertEqual(checkpoint(sid), before, "a partial run does not move the checkpoint")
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


class TestS11Sources(Base):
    def test_a_checkpoint_belongs_to_its_source_and_an_older_extract_is_refused(self):
        t = self.tok
        sid_a, sid_b = "SRC-" + t + "-A", "SRC-" + t + "-B"
        a = [sfid("001") for _ in range(3)]
        first = self.cycle([acct(a[0], f"syt-{t} One", stamp="2026-12-01T10:00:00.000+0000")], [], source_id=sid_a)
        self.assertEqual(checkpoint(sid_a), first["watermarkOut"])
        self.assertIsNone(checkpoint(sid_b))
        other = self.previewed(snapshot([acct(a[1], f"syt-{t} Two", stamp="2026-12-02T10:00:00.000+0000")], [], source_id=sid_b), "incremental")
        self.assertEqual((other["sourceId"], other["watermarkIn"]), (sid_b, None), "another source starts from nothing")
        ADMIN.call("POST", "SalesforceSync/cancel", data={"runId": other["id"]})
        plain = snapshot([acct(a[2], f"syt-{t} Three")], [])
        self.assertEqual(status_of(lambda: preview(plain, "incremental")), 400, "a source with no identity is compared in full only")
        full = preview(plain, "full")
        self.assertEqual((full["status"], full["sourceId"], full["watermarkIn"]), ("requested", None, None))
        ADMIN.call("POST", "SalesforceSync/cancel", data={"runId": full["id"]})
        older = snapshot([acct(a[0], f"syt-{t} One")], [], source_id=sid_a, t_start="2026-10-01T00:00:00Z")
        self.assertEqual(status_of(lambda: preview(older, "full")), 409, "an older extract of the same source is refused")
        self.assertEqual(checkpoint(sid_a), first["watermarkOut"], "the refusals moved nothing")

    def test_a_record_stamped_by_one_source_is_held_when_another_source_is_compared(self):
        t = self.tok
        a = sfid("001")
        self.cycle([acct(a, f"syt-{t} Firm")], [], source_id="SRC-" + t + "-A")
        run = self.previewed(snapshot([acct(a, f"syt-{t} Firm renamed", stamp="2026-12-05T10:00:00.000+0000")], [], source_id="SRC-" + t + "-B"))
        self.assertEqual((run["counts"]["planned"], run["reasons"]), (0, {"source_changed": 1}))


class TestS12ConflictReview(Base):
    def setup_conflicts(self, sid, names=3):
        t = self.tok
        a = [sfid("001") for _ in range(names)]
        self.cycle([acct(a[i], f"syt-{t} F{i}", stamp="2026-12-01T10:00:00.000+0000") for i in range(names)], [], source_id=sid)
        for i in range(names):
            ADMIN.call("PUT", f"Account/{find('Account', a[i])['id']}", data={"name": f"syt-{t} F{i} ours"})
        theirs = [acct(a[i], f"syt-{t} F{i} theirs", stamp="2026-12-05T10:00:00.000+0000") for i in range(names)]
        return a, self.previewed(snapshot(theirs, [], source_id=sid, t_start="2026-11-02T00:00:00Z"))

    def test_a_conflict_is_held_until_chosen_and_each_choice_does_what_it_says(self):
        t, sid = self.tok, "SRC-" + self.tok
        a, run = self.setup_conflicts(sid)
        self.assertEqual((run["counts"]["planned"], run["reasons"]), (0, {"conflict": 3}))
        self.assertEqual(sorted(c["key"] for c in run["conflicts"]), sorted("Account:" + x for x in a))
        self.assertTrue(all(c["fields"] == ["name"] for c in run["conflicts"]))
        shown = json.dumps(run) + json.dumps(state())
        self.assertNotIn("theirs", shown)
        self.assertNotIn("ours", shown)
        for bad in ({"Account:001ZZZZZZZZZZZZZZZ": "use"}, {"Account:" + a[0]: "overwrite"}, {"all": "use"}):
            self.assertEqual(status_of(lambda: confirm(run, bad)), 400, bad)
        self.assertEqual(status_of(lambda: confirm(run, {"Account:" + a[0]: "use"}, USER)), 403, "only an administrator confirms")
        self.assertEqual(run_of(run["id"])["status"], "previewed", "refusals changed nothing")
        applied = self.applied(run, {"Account:" + a[0]: "use", "Account:" + a[1]: "keep"})
        self.assertEqual((applied["status"], applied["counts"]["resolved_use"], applied["counts"]["resolved_keep"]), ("completed", 1, 1), applied)
        self.assertEqual(find("Account", a[0])["name"], f"syt-{t} F0 theirs")
        self.assertEqual(find("Account", a[1])["name"], f"syt-{t} F1 ours")
        self.assertEqual(find("Account", a[2])["name"], f"syt-{t} F2 ours", "a conflict nobody chose is untouched")
        kinds, rows = self.audit_kinds(applied["id"], run["id"])
        detail = next(r["detail"] for r in rows if r["kind"] == "syncConfirmed")
        self.assertIn('"keep":1', detail)
        self.assertIn('"use":1', detail)
        self.assertNotIn("theirs", detail)
        theirs = [acct(a[i], f"syt-{t} F{i} theirs", stamp="2026-12-05T10:00:00.000+0000") for i in range(3)]
        again = self.previewed(snapshot(theirs, [], source_id=sid, t_start="2026-11-03T00:00:00Z"))
        self.assertEqual([c["key"] for c in again["conflicts"]], ["Account:" + a[2]], "only the record nobody chose is still in conflict")
        self.assertEqual(again["counts"]["planned"], 0)

    def test_a_choice_is_refused_for_a_record_that_changed_again_after_the_preview(self):
        t, sid = self.tok, "SRC-" + self.tok
        a, run = self.setup_conflicts(sid, 1)
        confirmed = confirm(run, {"Account:" + a[0]: "use"})
        ADMIN.call("PUT", f"Account/{find('Account', a[0])['id']}", data={"name": f"syt-{t} F0 edited again"})
        rc, out = process()
        done = run_of(confirmed["id"])
        self.assertEqual((done["status"], done["errorCode"], done["tally"]["applied"]), ("failed", "items_not_applied", 0), done)
        self.assertEqual(find("Account", a[0])["name"], f"syt-{t} F0 edited again", "the newer local edit is never overwritten")


def wait_for(check, seconds, what):
    """Poll until check() is truthy; returns its value. A worker answers within seconds; this is the only waiting a test does."""
    end = time.time() + seconds
    while time.time() < end:
        value = check()
        if value:
            return value
        time.sleep(2)
    raise AssertionError(f"timed out after {seconds}s waiting for {what}")


class TestS13RealWorker(Base):
    """The real background service: no command is typed. Staged snapshots are owned by the service user; the worker offers
    them within half a minute."""

    def setUp(self):
        super().setUp()
        self.assertEqual(systemctl("start", SERVICE).returncode, 0)
        self.addCleanup(lambda: systemctl("stop", SERVICE))

    def offered(self, source):
        return wait_for(lambda: any(r["name"] == source and r["eligible"] for r in state()["sources"]), 60, f"{source} to be offered")

    def run_status(self, run_id):
        return lambda: (lambda r: r if r["status"] not in ("requested", "running", "confirmed", "applying") else None)(run_of(run_id))

    def test_a_preview_and_an_apply_complete_with_no_command(self):
        t, sid = self.tok, "SRC-" + self.tok
        a = sfid("001")
        wait_for(lambda: state()["processorAlive"], 60, "the worker to check in")
        source = snapshot([acct(a, f"syt-{t} Firm")], [], source_id=sid, stage=True)
        self.offered(source)
        requested = preview(source, "full")
        previewed = wait_for(self.run_status(requested["id"]), 60, "the preview")
        self.assertEqual((previewed["status"], previewed["counts"]["create"]), ("previewed", 1), previewed)
        confirmed = confirm(previewed)
        done = wait_for(self.run_status(confirmed["id"]), 60, "the apply")
        self.assertEqual((done["status"], done["tally"]["created"]), ("completed", 1), done)
        self.assertEqual(find("Account", a)["name"], f"syt-{t} Firm")
        self.assertEqual(checkpoint(sid), done["watermarkOut"])

    def test_a_request_made_while_the_worker_is_stopped_waits_and_is_done_when_it_starts(self):
        t, sid = self.tok, "SRC-" + self.tok
        source = snapshot([acct(sfid("001"), f"syt-{t} Waiting")], [], source_id=sid, stage=True)
        self.offered(source)
        self.assertEqual(systemctl("stop", SERVICE).returncode, 0)
        requested = preview(source, "full")
        time.sleep(8)
        self.assertEqual(run_of(requested["id"])["status"], "requested", "nothing runs without the worker; nothing is lost either")
        self.assertEqual(systemctl("start", SERVICE).returncode, 0)
        self.assertEqual(wait_for(self.run_status(requested["id"]), 60, "the preview after the restart")["status"], "previewed")

    def test_it_is_the_service_user_confined_enabled_at_boot_and_its_journal_holds_no_secret_or_content(self):
        t = self.tok
        wait_for(lambda: state()["processorAlive"], 60, "the worker to check in")
        pid = systemctl("show", "-p", "MainPID", "--value", SERVICE).stdout.strip()
        self.assertTrue(pid.isdigit() and int(pid) > 1)
        uid = subprocess.run(["id", "-u", "crm-sync"], capture_output=True, text=True).stdout.strip()
        with open(f"/proc/{pid}/status", encoding="utf-8") as fh:
            self.assertIn(f"Uid:\t{uid}\t{uid}\t{uid}\t{uid}", fh.read())
        with open(f"/proc/{pid}/cmdline", "rb") as fh:
            argv = fh.read().split(b"\0")[:-1]
        self.assertTrue(argv[-2].decode().endswith("/sync/bin/crm-sync.py"))
        self.assertEqual((argv[-1].decode(), len(argv)), ("worker", 5), "python3 -I -B <script> worker: one fixed command line")
        self.assertEqual(systemctl("is-enabled", SERVICE).stdout.strip(), "enabled", "it starts again after a reboot")
        shown = {k: v for k, v in (line.split("=", 1) for line in systemctl("show", SERVICE, "-p", "NoNewPrivileges", "-p", "ProtectSystem",
                                                                         "-p", "IPAddressDeny", "-p", "RestrictAddressFamilies", "-p", "User",
                                                                         "-p", "Restart").stdout.splitlines() if "=" in line)}
        self.assertEqual((shown["NoNewPrivileges"], shown["ProtectSystem"], shown["User"], shown["Restart"]), ("yes", "strict", "crm-sync", "always"))
        self.assertIn("0.0.0.0/0", shown["IPAddressDeny"])
        self.assertEqual(shown["RestrictAddressFamilies"], "AF_INET")
        def as_worker(*cmd):
            return subprocess.run(["nsenter", "-t", pid, "-m", "--", "setpriv", f"--reuid={uid}", "--regid=" + subprocess.run(
                ["id", "-g", "crm-sync"], capture_output=True, text=True).stdout.strip(), "--clear-groups", *cmd], capture_output=True, text=True)
        self.assertNotEqual(as_worker("ls", "/root").returncode, 0, "the worker cannot see root's files")
        self.assertEqual(as_worker("ls", "/srv").stdout.split(), ["CRM"], "only what is bound in is visible under /srv")
        self.assertNotEqual(as_worker("touch", "/srv/CRM/runtime/dev/sync-snapshots/x").returncode, 0, "it cannot write to the snapshots")
        self.assertNotEqual(as_worker("sh", "-c", "echo x > /srv/CRM/runtime/dev/sync-worker.env").returncode, 0, "nor to its key file")
        self.assertEqual(as_worker("sh", "-c", "touch /srv/CRM/runtime/dev/sync/.probe && rm /srv/CRM/runtime/dev/sync/.probe").returncode, 0,
                         "its own work directory is writable")
        mode = os.stat(RUNTIME + "/sync-worker.env")
        self.assertEqual((oct(mode.st_mode & 0o777), mode.st_uid), ("0o600", int(uid)))
        with open(RUNTIME + "/sync-worker.env", encoding="utf-8") as fh:
            key = next(line.split("=", 1)[1].strip() for line in fh if line.startswith("CRM_SYNC_API_KEY="))
        journal = subprocess.run(["journalctl", "-u", SERVICE, "--no-pager", "-o", "cat", "--since", "-30min"], capture_output=True, text=True).stdout
        self.assertTrue(journal.strip(), "it logs")
        self.assertNotIn(key, journal)
        self.assertNotIn("syt-", journal)
        self.assertNotRegex(journal, r"\b001[A-Za-z0-9]{12,15}\b", "no Salesforce identifier either")


if __name__ == "__main__":
    unittest.main()
