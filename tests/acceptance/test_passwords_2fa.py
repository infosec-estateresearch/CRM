"""Live acceptance tests for CRM-ACC-001C (passwords, forced change, second factor). Synthetic accounts only.

Run against the crm-dev stack with the CRM-ACC-001C customisation and release settings in force, from the
repository root:

    export CRM_BASE_URL=http://<CRM_BIND_IP>:8180
    export CRM_TOOL_USERNAME=er-tooling  CRM_TOOL_SECRET_FILE=...      # never stored
    export CRM_ACCESS_OUTPUT_DIR=/root/crm-access/acc-out              # existing directory, mode 0700
    python3 -I -B -m unittest discover -s tests/acceptance -p test_passwords_2fa.py -v

The module is skipped unless the first three are set. The tests that look into the database, the logs and the
console need the stack's containers: they also need `docker` and run as the user that may use it (CRM_STACK
defaults to crm-dev); without it those tests fail, they are not skipped. Every account made here is named acc-c-*,
is created with a temporary password through the administrator tooling account and ends deactivated. Nothing secret
is printed; a failure shows status codes only.

What it proves (the criteria of CRM-ACC-001C):
  A3  after creation or reset an account can only change its password, enrol the second factor or sign out, on
      every route; once both are done the restriction is gone
  A4  earlier sessions are refused after a reset
  A5  a generated password appears nowhere in the database text, the logs or the audit
  A6  every sign-in route without the second factor is refused, for each human account kind
  A7  a password under 14 characters (or short of the strength rules) is refused on every route that sets one
  A17 each creation, reset, own change and second-factor change is audited with actor, target, time and kind,
      and the audit cannot be changed or deleted by an administrator or a user
  and the console recovery of an account, including an administrator, is tested end to end.
"""

import base64
import json
import os
import secrets
import stat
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
import totp  # noqa: E402

REQUIRED_ENV = (crm_api.ENV_BASE_URL, crm_api.ENV_USERNAME, crm_api.ENV_SECRET_FILE)
STACK = os.environ.get("CRM_STACK", "crm-dev")
MIN_LENGTH = 14

BASE = None
ADMIN = None
ROLE_ID = None
CREATED = []


def setUpModule():
    global BASE, ADMIN, ROLE_ID
    missing = [n for n in REQUIRED_ENV if not os.environ.get(n)]
    if missing:
        raise unittest.SkipTest(f"live CRM-ACC-001C acceptance needs {', '.join(missing)}")
    BASE = os.environ[crm_api.ENV_BASE_URL]
    username, password = crm_api.credentials_from_env()
    ADMIN = crm_api.EspoClient(BASE, username, password)
    roles = ADMIN.list_all("Role", crm_api.where_params([("equals", "name", "ER User")]))
    if len(roles) != 1:
        raise AssertionError("the ER User role is not provisioned (scripts/provision_access.py)")
    ROLE_ID = roles[0]["id"]


def tearDownModule():
    for user_id in CREATED:
        try:
            ADMIN.call("PUT", f"User/{user_id}", data={"isActive": False})
        except crm_api.ApiError:
            pass


def wait_for(condition, seconds=60):
    """A setting changed by the console takes a moment to reach every request (the platform caches settings)."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        if condition():
            return
        time.sleep(1)
    raise AssertionError("the application did not settle")


FAILURES = []


def throttle():
    """The platform refuses an address after 10 failed sign-ins within 60 seconds. The tests that must see a failed
    sign-in count them and wait, so that the run never blocks the host's own address (other tooling signs in from
    it too)."""
    now = time.time()
    FAILURES[:] = [t for t in FAILURES if now - t < 65]
    if len(FAILURES) >= 6:
        time.sleep(max(0.0, 66 - (now - FAILURES[0])))
        FAILURES[:] = [t for t in FAILURES if time.time() - t < 65]
    FAILURES.append(time.time())


def status(fn):
    """The HTTP status of a call (200 when it succeeds)."""
    try:
        fn()
        return 200
    except crm_api.ApiError as err:
        return err.status


def make_account(kind="regular", with_role=True, password=None):
    """A new account with a temporary password, through the administrator tooling account."""
    name = "acc-c-" + secrets.token_hex(4)
    temporary = password or account_setup.strong_password()
    data = {"userName": name, "password": temporary, "passwordConfirm": temporary, "type": kind,
            "lastName": "Acceptance", "isActive": True}
    if with_role and kind == "regular":
        data["rolesIds"] = [ROLE_ID]
    record = ADMIN.create("User", data)
    CREATED.append(record["id"])
    return {"name": name, "id": record["id"], "temporary": temporary, "kind": kind}


def onboarded(kind="regular", with_role=True):
    """An account that has done what it must: authenticator enrolled and a password of its own."""
    account = make_account(kind, with_role)
    account["password"], account["secret"] = account_setup.onboard(BASE, account["name"], account["temporary"])
    return account


def client(account, password=None, secret="default"):
    secret = account.get("secret") if secret == "default" else secret
    return crm_api.EspoClient(BASE, account["name"], password or account.get("password") or account["temporary"],
                              totp_secret=secret)


def raw_get(path, account_name, credential, headers=None):
    """A request outside the client: the HTTP status for a path under the site root."""
    token = base64.b64encode(f"{account_name}:{credential}".encode()).decode()
    request_headers = {"Espo-Authorization": token}
    request_headers.update(headers or {})
    request = urllib.request.Request(BASE.rstrip("/") + path, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as err:
        return err.code


def session_token(account, password):
    return client(account, password=password).call("GET", "App/user")["token"]


def token_status(account, token, path="App/user"):
    return raw_get(f"/api/v1/{path}", account["name"], token, {"Espo-Authorization-By-Token": "true"})


def events_for(name):
    rows = ADMIN.call("GET", "SecurityEvent", params={"maxSize": 200, "orderBy": "occurredAt", "order": "desc"})["list"]
    return [r for r in rows if r["targetName"] == name]


# What a restricted account must not reach, whatever the route: business data, user administration, settings.
BLOCKED = ("Account", "Contact", "Opportunity", "User", "Role", "Team", "Settings", "Preferences/x", "Notification",
           "Stream", "AuthToken", "SecurityEvent", "IdentityAudit")


class TestRestrictedAccounts(unittest.TestCase):
    """A3: after creation or reset the account can do nothing but change its password, enrol or sign out."""

    def assert_restricted(self, account, password):
        c = client(account, password=password, secret=None)
        self.assertEqual(status(lambda: c.call("GET", "App/user")), 200)
        for path in BLOCKED:
            with self.subTest(path=path):
                self.assertEqual(status(lambda: c.call("GET", path)), 403)
        self.assertEqual(status(lambda: c.call("POST", "Account", data={"name": "x"})), 403)
        self.assertEqual(status(lambda: c.call("PUT", f"User/{account['id']}", data={"title": "x"})), 403)
        self.assertEqual(status(lambda: c.call("POST", "MassAction", data={"entityType": "Account"})), 403)
        # Entry points sign in through the same hook.
        for entry in ("download&id=x", "avatar&id=x", "image&id=x", "attachment&id=x"):
            with self.subTest(entry=entry):
                self.assertEqual(raw_get(f"/?entryPoint={entry}", account["name"], password), 403)
        # A token the restricted account was given is just as restricted.
        token = session_token({**account, "secret": None}, password)
        self.assertEqual(token_status(account, token, "App/user"), 200)
        self.assertEqual(token_status(account, token, "Account"), 403)
        self.assertEqual(token_status(account, token, "User"), 403)

    def test_a_new_regular_account_can_only_set_itself_up(self):
        account = make_account("regular")
        self.assertTrue(ADMIN.call("GET", f"User/{account['id']}").get("passwordChangeRequired"))
        self.assert_restricted(account, account["temporary"])

    def test_a_new_administrator_account_can_only_set_itself_up(self):
        account = make_account("admin", with_role=False)
        self.assert_restricted(account, account["temporary"])
        c = client(account, password=account["temporary"], secret=None)
        # An administrator in this state cannot use the administrator's powers on another account either.
        other = make_account("regular")
        setup = {"id": other["id"], "password": account["temporary"], "auth2FAMethod": "Totp", "reset": True}
        self.assertEqual(status(lambda: c.call("POST", "UserSecurity/action/getTwoFactorUserSetupData", data=setup)), 403)
        self.assertEqual(status(lambda: c.call("PUT", f"UserSecurity/{other['id']}",
                                               data={"password": account["temporary"], "auth2FA": False})), 403)
        self.assertEqual(status(lambda: c.call("POST", "User", data={"userName": "x"})), 403)

    def test_changing_the_password_alone_is_not_enough(self):
        account = make_account("regular")
        own = account_setup.strong_password()
        account_setup.change_password(BASE, account["name"], account["temporary"], own)
        self.assertFalse(ADMIN.call("GET", f"User/{account['id']}").get("passwordChangeRequired"))
        self.assert_restricted(account, own)

    def test_enrolling_alone_is_not_enough_and_both_clear_the_restriction(self):
        account = make_account("regular")
        secret = account_setup.enrol(BASE, account["name"], account["temporary"])
        enrolled_only = client({**account, "secret": secret}, password=account["temporary"])
        self.assertEqual(status(lambda: enrolled_only.call("GET", "App/user")), 200)
        self.assertEqual(status(lambda: enrolled_only.call("GET", "Account")), 403)
        own = account_setup.strong_password()
        account_setup.change_password(BASE, account["name"], account["temporary"], own, totp_secret=secret)
        clear = client({**account, "secret": secret}, password=own)
        self.assertEqual(status(lambda: clear.call("GET", "Account", params={"maxSize": 1})), 200)
        self.assertEqual(status(lambda: clear.call("GET", "App/user")), 200)

    def test_an_administrator_cannot_clear_the_flag(self):
        account = make_account("regular")
        ADMIN.call("PUT", f"User/{account['id']}", data={"passwordChangeRequired": False})
        self.assertTrue(ADMIN.call("GET", f"User/{account['id']}").get("passwordChangeRequired"))
        created = ADMIN.create("User", {
            "userName": "acc-c-" + secrets.token_hex(4), "password": account_setup.strong_password(),
            "passwordChangeRequired": False, "type": "regular", "lastName": "x"})
        CREATED.append(created["id"])
        self.assertTrue(ADMIN.call("GET", f"User/{created['id']}").get("passwordChangeRequired"))

    def test_an_administrators_reset_makes_the_password_temporary_again(self):
        account = onboarded("regular")
        temporary = account_setup.strong_password()
        ADMIN.call("PUT", f"User/{account['id']}", data={"password": temporary, "passwordConfirm": temporary})
        self.assertTrue(ADMIN.call("GET", f"User/{account['id']}").get("passwordChangeRequired"))
        c = client(account, password=temporary)
        self.assertEqual(status(lambda: c.call("GET", "App/user")), 200)
        self.assertEqual(status(lambda: c.call("GET", "Account")), 403)
        own = account_setup.strong_password()
        account_setup.change_password(BASE, account["name"], temporary, own, totp_secret=account["secret"])
        self.assertEqual(status(lambda: client(account, password=own).call("GET", "Account", params={"maxSize": 1})), 200)

    def test_removing_the_second_factor_restricts_the_account_again(self):
        account = onboarded("regular")
        c = client(account)
        self.assertEqual(status(lambda: c.call("GET", "Account", params={"maxSize": 1})), 200)
        c.call("PUT", f"UserSecurity/{account['id']}", data={"password": account["password"], "auth2FA": False})
        plain = client(account, secret=None)
        self.assertEqual(status(lambda: plain.call("GET", "App/user")), 200)
        self.assertEqual(status(lambda: plain.call("GET", "Account")), 403)


class TestSessions(unittest.TestCase):
    """A4: earlier sessions are refused after a reset (and after the account's own change)."""

    def test_a_reset_ends_earlier_sessions(self):
        account = onboarded("regular")
        token = session_token(account, account["password"])
        self.assertEqual(token_status(account, token, "Account?maxSize=1"), 200)
        temporary = account_setup.strong_password()
        ADMIN.call("PUT", f"User/{account['id']}", data={"password": temporary, "passwordConfirm": temporary})
        throttle()
        self.assertEqual(token_status(account, token, "App/user"), 401)
        throttle()
        self.assertEqual(token_status(account, token, "Account?maxSize=1"), 401)
        throttle()
        self.assertEqual(status(lambda: client(account, password=account["password"]).call("GET", "App/user")), 401)

    def test_the_own_change_ends_earlier_sessions(self):
        account = onboarded("regular")
        token = session_token(account, account["password"])
        own = account_setup.strong_password()
        account_setup.change_password(BASE, account["name"], account["password"], own, totp_secret=account["secret"])
        throttle()
        self.assertEqual(token_status(account, token, "App/user"), 401)

    def test_a_reset_of_the_second_factor_ends_earlier_sessions(self):
        account = onboarded("regular")
        token = session_token(account, account["password"])
        c = client(account)
        c.call("PUT", f"UserSecurity/{account['id']}", data={"password": account["password"], "auth2FA": False})
        throttle()
        self.assertEqual(token_status(account, token, "App/user"), 401)


class TestSignInRoutes(unittest.TestCase):
    """A6: each sign-in route without the second factor is refused, for each human account kind."""

    def test_password_without_the_code_is_refused_for_each_kind(self):
        for kind in ("regular", "admin"):
            with self.subTest(kind=kind):
                account = onboarded(kind, with_role=False)
                throttle()
                self.assertEqual(status(lambda: client(account, secret=None).call("GET", "App/user")), 401)
                wrong = f"{(int(totp.code(account['secret'])) + 1) % 1000000:06d}"
                no_code = crm_api.EspoClient(BASE, account["name"], account["password"])
                throttle()
                self.assertEqual(status(lambda: no_code.call(
                    "GET", "App/user", extra_headers={"Espo-Authorization-Code": wrong})), 401)
                self.assertEqual(status(lambda: client(account).call("GET", "App/user")), 200)

    def test_a_session_token_is_only_issued_after_the_code(self):
        account = onboarded("regular", with_role=False)
        body = account["name"] + ":" + account["password"]
        request = urllib.request.Request(BASE.rstrip("/") + "/api/v1/App/user", headers={
            "Espo-Authorization": base64.b64encode(body.encode()).decode()})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=30)
        throttle()
        self.assertEqual(caught.exception.code, 401)

    def test_a_person_does_not_sign_in_with_an_api_key(self):
        account = onboarded("regular", with_role=False)
        for headers in ({"X-Api-Key": secrets.token_hex(16)}, {"X-Api-Key": account["password"]}):
            request = urllib.request.Request(BASE.rstrip("/") + "/api/v1/App/user", headers=headers)
            throttle()
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request, timeout=30)
            self.assertIn(caught.exception.code, (401, 403))

    def test_recovery_and_mailed_password_routes_are_off(self):
        account = onboarded("regular", with_role=False)
        for path, data in (("User/passwordChangeRequest", {"userName": account["name"], "emailAddress": "x@example.test"}),
                           ("User/changePasswordByRequest", {"requestId": "x", "password": account_setup.strong_password()}),
                           ("UserSecurity/password/recovery", {"id": account["id"]}),
                           ("UserSecurity/password/generate", {"id": account["id"]})):
            with self.subTest(path=path):
                self.assertEqual(status(lambda: ADMIN.call("POST", path, data=data)), 403)
                if path.startswith("User/"):  # the two routes that need no sign-in answer the same without one
                    request = urllib.request.Request(BASE.rstrip("/") + "/api/v1/" + path, data=json.dumps(data).encode(),
                                                     headers={"Content-Type": "application/json"}, method="POST")
                    with self.assertRaises(urllib.error.HTTPError) as caught:
                        urllib.request.urlopen(request, timeout=30)
                    self.assertEqual(caught.exception.code, 403)

    def test_the_tooling_administrator_needs_its_code_too(self):
        username, password = crm_api.credentials_from_env()
        self.assertIsNotNone(getattr(password, "totp_secret", None), "the tooling account has no authenticator")
        throttle()
        self.assertEqual(status(lambda: crm_api.EspoClient(BASE, username, str(password)).call("GET", "App/user")), 401)
        self.assertEqual(status(lambda: ADMIN.call("GET", "App/user")), 200)

    def test_no_human_account_signs_in_while_the_second_factor_settings_do_not_hold(self):
        """An administrator can switch the second factor off in the settings screen. While it is off, no human
        account is clear: the platform would no longer ask for the code, so the gate does not let anyone in."""
        account = onboarded("regular")
        self.assertEqual(status(lambda: client(account).call("GET", "Account", params={"maxSize": 1})), 200)
        console("config:set", "auth2FA", "false", "--type=bool")
        console("clear-cache")
        try:
            wait_for(lambda: status(lambda: ADMIN.call("GET", "User", params={"maxSize": 1})) == 403)
            self.assertEqual(status(lambda: client(account, secret=None).call("GET", "Account")), 403)
            self.assertEqual(status(lambda: client(account).call("GET", "Account")), 403)
            self.assertEqual(status(lambda: ADMIN.call("GET", "User")), 403)
            self.assertEqual(status(lambda: client(account, secret=None).call("GET", "App/user")), 200)
        finally:
            console("config:set", "auth2FA", "true", "--type=bool")
            console("clear-cache")
            wait_for(lambda: status(lambda: ADMIN.call("GET", "User", params={"maxSize": 1})) == 200)
        self.assertEqual(status(lambda: client(account).call("GET", "Account", params={"maxSize": 1})), 200)


class TestPasswordStrength(unittest.TestCase):
    """A7: a password under 14 characters, or short of the strength rules, is refused on every route that sets one."""

    SHORT = "Abcdefghij123"          # 13 characters
    NO_DIGIT = "Abcdefghijklmnop"    # 16 characters, no number
    NO_UPPER = "abcdefghij1234567"   # no capital letter
    NO_LETTER = "12345678901234567"  # no letter
    GOOD = "Abcdefghijkl123"         # 15 characters

    def test_the_stored_minimum_is_fourteen(self):
        settings = ADMIN.call("GET", "Settings")
        self.assertEqual(settings.get("passwordStrengthLength"), MIN_LENGTH)
        self.assertGreaterEqual(settings.get("passwordGenerateLength"), MIN_LENGTH)

    def test_creation_refuses_weak_passwords(self):
        for weak in (self.SHORT, self.NO_DIGIT, self.NO_UPPER, self.NO_LETTER):
            with self.subTest(length=len(weak)):
                self.assertEqual(status(lambda: ADMIN.create("User", {
                    "userName": "acc-c-" + secrets.token_hex(4), "password": weak, "passwordConfirm": weak,
                    "type": "regular", "lastName": "x"})), 403)

    def test_an_administrators_reset_refuses_weak_passwords(self):
        account = make_account("regular")
        for weak in (self.SHORT, self.NO_DIGIT, self.NO_UPPER, self.NO_LETTER):
            with self.subTest(length=len(weak)):
                self.assertEqual(status(lambda: ADMIN.call("PUT", f"User/{account['id']}",
                                                           data={"password": weak, "passwordConfirm": weak})), 403)

    def test_the_own_change_refuses_weak_passwords(self):
        account = onboarded("regular", with_role=False)
        c = client(account)
        for weak in (self.SHORT, self.NO_DIGIT, self.NO_UPPER, self.NO_LETTER):
            with self.subTest(length=len(weak)):
                self.assertEqual(status(lambda: c.call("PUT", "UserSecurity/password", data={
                    "password": weak, "currentPassword": account["password"]})), 403)
        self.assertEqual(status(lambda: c.call("PUT", "UserSecurity/password", data={
            "password": self.GOOD, "currentPassword": account["password"]})), 200)

    def test_the_console_recovery_refuses_weak_passwords(self):
        account = onboarded("regular", with_role=False)
        result = console("admin-recovery", account["name"], stdin=self.SHORT + "\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(status(lambda: client(account).call("GET", "App/user")), 200, "nothing may have changed")

    def test_the_generated_passwords_meet_the_rules(self):
        for _ in range(20):
            generated = account_setup.strong_password()
            self.assertGreaterEqual(len(generated), MIN_LENGTH)
            self.assertEqual(status(lambda: ADMIN.create("User", {
                "userName": "acc-c-" + secrets.token_hex(4), "password": generated, "passwordConfirm": generated,
                "type": "regular", "lastName": "x"})), 200)


class TestAudit(unittest.TestCase):
    """A17: password and second-factor events are audited with actor, target, time and kind; never a secret."""

    def test_each_event_is_recorded_with_actor_target_time_and_kind(self):
        account = make_account("regular")
        self.assertEqual([e["kind"] for e in events_for(account["name"])], ["passwordCreated"])
        secret = account_setup.enrol(BASE, account["name"], account["temporary"])
        own = account_setup.strong_password()
        account_setup.change_password(BASE, account["name"], account["temporary"], own, totp_secret=secret)
        temporary = account_setup.strong_password()
        ADMIN.call("PUT", f"User/{account['id']}", data={"password": temporary, "passwordConfirm": temporary})
        kinds = [(e["kind"], e["actorName"]) for e in reversed(events_for(account["name"]))]
        tooling = crm_api.credentials_from_env()[0]
        self.assertEqual(kinds, [("passwordCreated", tooling), ("secondFactorEnrolled", account["name"]),
                                 ("passwordOwnChange", account["name"]), ("passwordReset", tooling)])
        for event in events_for(account["name"]):
            self.assertEqual(event["targetId"], account["id"])
            self.assertTrue(event["occurredAt"].startswith("20"))
            text = json.dumps(event)
            for secret_text in (account["temporary"], own, temporary, secret):
                self.assertNotIn(secret_text, text)

    def test_nobody_edits_or_deletes_the_audit(self):
        account = make_account("regular")
        event = events_for(account["name"])[0]
        self.assertEqual(status(lambda: ADMIN.call("PUT", f"SecurityEvent/{event['id']}", data={"name": "x"})), 403)
        self.assertEqual(status(lambda: ADMIN.call("DELETE", f"SecurityEvent/{event['id']}")), 403)
        self.assertEqual(status(lambda: ADMIN.create("SecurityEvent", {
            "name": "x", "kind": "passwordReset", "occurredAt": "2026-12-03 10:00:00", "targetName": "x"})), 403)
        self.assertIn(status(lambda: ADMIN.call("POST", "SecurityEvent/action/massDelete",
                                                data={"ids": [event["id"]]})), (403, 404))
        self.assertEqual(events_for(account["name"])[0]["id"], event["id"])
        user = onboarded("regular")
        reader = client(user)
        for call in (lambda: reader.call("GET", "SecurityEvent"), lambda: reader.call("GET", f"SecurityEvent/{event['id']}"),
                     lambda: reader.call("PUT", f"SecurityEvent/{event['id']}", data={"name": "x"}),
                     lambda: reader.call("DELETE", f"SecurityEvent/{event['id']}"),
                     lambda: reader.create("SecurityEvent", {"name": "x"})):
            self.assertEqual(status(call), 403)


def docker(*args, stdin=None, check=False):
    return subprocess.run(["docker", *args], input=stdin, capture_output=True, text=True, check=check, timeout=300)


def console(*args, stdin=None):
    """A platform console command inside the application container (the server's own control)."""
    return docker("exec", "-i", "-u", "www-data", "-w", "/var/www/html", f"{STACK}-crm-app-1",
                  "php", "bin/command", *args, stdin=stdin or "")


class TestNoSecretsStored(unittest.TestCase):
    """A5: a generated password appears 0 times in the database text, the logs and the audit."""

    def database_text(self):
        result = docker("exec", f"{STACK}-crm-db-1", "sh", "-c",
                        'mariadb-dump --skip-extended-insert -uroot -p"$MARIADB_ROOT_PASSWORD" "$MARIADB_DATABASE"')
        self.assertEqual(result.returncode, 0, "the database could not be dumped")
        return result.stdout

    def log_text(self):
        parts = []
        for container in ("crm-app", "crm-daemon", "crm-db"):
            result = docker("logs", f"{STACK}-{container}-1")
            parts.append(result.stdout + result.stderr)
        files = docker("exec", f"{STACK}-crm-app-1", "sh", "-c", "cat /var/www/html/data/logs/* 2>/dev/null || true")
        parts.append(files.stdout)
        return "\n".join(parts)

    def test_a_generated_password_is_stored_nowhere_in_the_clear(self):
        created = make_account("regular")                       # created with a temporary password
        reset_to = account_setup.strong_password()               # reset by an administrator
        ADMIN.call("PUT", f"User/{created['id']}", data={"password": reset_to, "passwordConfirm": reset_to})
        own, secret = account_setup.onboard(BASE, created["name"], reset_to)    # and then changed by its owner
        wrong = account_setup.strong_password()
        status(lambda: crm_api.EspoClient(BASE, created["name"], wrong).call("GET", "App/user"))   # a failed sign-in
        passwords = [created["temporary"], reset_to, own, wrong]
        dump, logs = self.database_text(), self.log_text()
        self.assertGreater(len(dump), 1000)
        for password in passwords:
            self.assertEqual(dump.count(password), 0, "a password is in the database text")
            self.assertEqual(logs.count(password), 0, "a password is in a log")
        # The authenticator secret is held by the platform for the account, and only there.
        audit_lines = [line for line in dump.splitlines() if "INSERT INTO `security_event`" in line]
        auth_lines = [line for line in dump.splitlines() if "INSERT INTO `auth_log_record`" in line
                      or "INSERT INTO `action_history_record`" in line or "INSERT INTO `auth_token`" in line]
        self.assertTrue(audit_lines)
        for line in audit_lines + auth_lines:
            self.assertNotIn(secret, line)
        self.assertEqual(logs.count(secret), 0)


class TestConsoleRecovery(unittest.TestCase):
    """The recovery of an account that cannot sign in, including an administrator, from the server console."""

    def recover(self, account, tmp_name):
        path = os.path.join(os.environ.get("CRM_ACCESS_OUTPUT_DIR") or "/tmp", tmp_name + secrets.token_hex(4))
        script = os.path.join(REPO, "scripts", "admin_recovery.sh")
        target = "dev" if STACK == "crm-dev" else "beta"
        result = subprocess.run([script, target, account["name"], "--password-file", path], capture_output=True,
                                text=True, stdin=subprocess.DEVNULL, timeout=300)
        self.assertEqual(result.returncode, 0, "the recovery failed")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        with open(path, encoding="utf-8") as fh:
            temporary = fh.read().strip()
        os.unlink(path)
        self.assertNotIn(temporary, result.stdout + result.stderr, "the recovery printed the password")
        return temporary

    def test_an_administrator_who_lost_the_password_and_the_authenticator_is_recovered(self):
        account = onboarded("admin", with_role=False)
        self.assertEqual(status(lambda: client(account).call("GET", "User", params={"maxSize": 1})), 200)
        token = session_token(account, account["password"])
        temporary = self.recover(account, "recovery-")
        self.assertEqual(token_status(account, token, "App/user"), 401, "the earlier session survived")
        self.assertEqual(status(lambda: client(account).call("GET", "App/user")), 401, "the old credentials still work")
        # The recovered account can sign in with the temporary password only far enough to set itself up.
        c = client(account, password=temporary, secret=None)
        self.assertEqual(status(lambda: c.call("GET", "App/user")), 200)
        self.assertEqual(status(lambda: c.call("GET", "User")), 403)
        own, secret = account_setup.onboard(BASE, account["name"], temporary)
        again = crm_api.EspoClient(BASE, account["name"], own, totp_secret=secret)
        self.assertEqual(status(lambda: again.call("GET", "User", params={"maxSize": 1})), 200)
        kinds = [e["kind"] for e in events_for(account["name"])]
        self.assertIn("passwordConsole", kinds)
        self.assertIn("secondFactorRemoved", kinds)
        actors = {e["actorName"] for e in events_for(account["name"]) if e["kind"] == "passwordConsole"}
        self.assertEqual(actors, {"system"})

    def test_recovery_of_an_account_that_does_not_exist_changes_nothing(self):
        path = os.path.join(os.environ.get("CRM_ACCESS_OUTPUT_DIR") or "/tmp", "recovery-none-" + secrets.token_hex(4))
        result = subprocess.run([os.path.join(REPO, "scripts", "admin_recovery.sh"),
                                 "dev" if STACK == "crm-dev" else "beta", "acc-c-none", "--password-file", path],
                                capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(os.path.exists(path), "the password file was left behind")

    def test_the_recovery_does_not_work_for_api_accounts(self):
        result = console("admin-recovery", "er-reader", stdin=account_setup.strong_password() + "\n")
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
