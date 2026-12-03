"""CRM-ACC-001C: passwords, forced change, second factor, recovery. Unit level: no network and no application.

The live behaviour (the gate on the real application, sessions, audit, the console recovery) is proved by
tests/acceptance/test_passwords_2fa.py against the development stack. Here: the code generator and client, the
set-up helpers, the real AccountGate and route allow-list run under php with the platform's own classes (and mutated,
to show each control matters), the release settings and their check, the recovery and tooling scripts, and that the
common UAT password and its documentation are gone.
"""

import base64
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import account_setup  # noqa: E402
import crm_api  # noqa: E402
import release_settings  # noqa: E402
import test_beta as tb  # noqa: E402
import totp  # noqa: E402
from tooling_env import SECRET, secret_file  # noqa: E402

CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")
HARNESS = os.path.join(os.path.dirname(__file__), "php", "account_gate_harness.php")
EXPECTED = os.path.join(os.path.dirname(__file__), "php", "account_gate_expected.txt")
REFERENCE = os.environ.get("CRM_PLATFORM_REFERENCE", "")
NEEDS_REFERENCE = unittest.skipUnless(
    bool(shutil.which("php")) and REFERENCE, "needs php and CRM_PLATFORM_REFERENCE (the pinned EspoCRM sources)")

BASE32 = "JBSWY3DPEHPK3PXP"


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


class TestTotp(unittest.TestCase):
    """RFC 6238 appendix B (SHA-1), the codes the platform's own authenticator method accepts."""

    RFC_SECRET = base64.b32encode(b"12345678901234567890").decode()  # the RFC 6238 test key
    VECTORS = ((59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"),
               (1234567890, "89005924"), (2000000000, "69279037"), (20000000000, "65353130"))

    def test_the_rfc_vectors(self):
        for when, eight in self.VECTORS:
            with self.subTest(time=when):
                self.assertEqual(totp.code(self.RFC_SECRET, now=when, digits=8), eight)
                self.assertEqual(totp.code(self.RFC_SECRET, now=when), eight[-6:])

    def test_the_step_is_thirty_seconds_and_codes_are_six_digits(self):
        self.assertEqual(totp.code(self.RFC_SECRET, now=30), totp.code(self.RFC_SECRET, now=59))
        self.assertNotEqual(totp.code(self.RFC_SECRET, now=29), totp.code(self.RFC_SECRET, now=30))
        for when in range(0, 3000, 30):
            self.assertRegex(totp.code(BASE32, now=when), r"^\d{6}$")

    def test_a_secret_is_read_whatever_its_spacing_and_case(self):
        self.assertEqual(totp.code("jbsw y3dp ehpk 3pxp", now=90), totp.code(BASE32, now=90))


class FakeTransport:
    def __init__(self, responses=None):
        self.calls = []
        self.responses = responses or {}

    def request(self, method, url, headers, body):
        path = url.split("/api/v1/", 1)[1]
        self.calls.append({"method": method, "path": path, "headers": dict(headers),
                           "body": json.loads(body) if body else None})
        key = f"{method} {path}"
        status, payload = self.responses.get(key, (200, {}))
        return status, json.dumps(payload).encode()


class TestClientSendsTheCode(unittest.TestCase):
    URL = "http://127.0.0.1:8180"

    def sent(self, username="er-tooling", password=SECRET, **kw):
        transport = FakeTransport()
        crm_api.EspoClient(self.URL, username, password, transport, **kw).call("GET", "App/user")
        return transport.calls[0]["headers"]

    def test_a_current_code_is_sent_with_every_request(self):
        headers = self.sent(totp_secret=BASE32)
        self.assertIn(headers["Espo-Authorization-Code"], {totp.code(BASE32, now=t) for t in
                                                           range(int(__import__("time").time()) - 30,
                                                                 int(__import__("time").time()) + 31, 30)})

    def test_no_code_without_a_secret(self):
        self.assertNotIn("Espo-Authorization-Code", self.sent())

    def test_a_secret_carried_by_the_password_is_used(self):
        headers = self.sent(password=crm_api.ToolSecret(SECRET, BASE32))
        self.assertRegex(headers["Espo-Authorization-Code"], r"^\d{6}$")

    def test_an_api_account_sends_its_key_and_no_code_header_of_its_own(self):
        headers = self.sent(username="er-reader")
        self.assertEqual(headers["X-Api-Key"], SECRET)
        self.assertNotIn("Espo-Authorization-Code", headers)


class TestSecretFile(unittest.TestCase):
    def read(self, text):
        return crm_api.read_secret(secret_file(text.rstrip("\n")))

    def test_the_single_line_form_has_no_authenticator(self):
        secret = self.read("only-a-password")
        self.assertEqual(str(secret), "only-a-password")
        self.assertIsNone(secret.totp_secret)

    def test_the_two_line_form_holds_both(self):
        secret = self.read(f"CRM_TOOL_SECRET=the-password\n{crm_api.TOTP_LINE_NAME}={BASE32}\n")
        self.assertEqual((str(secret), secret.totp_secret), ("the-password", BASE32))

    def test_two_authenticator_lines_are_refused(self):
        with self.assertRaises(crm_api.ConfigError):
            self.read(f"CRM_TOOL_SECRET=p\n{crm_api.TOTP_LINE_NAME}={BASE32}\n{crm_api.TOTP_LINE_NAME}={BASE32}\n")

    def test_an_authenticator_line_alone_is_not_a_secret(self):
        with self.assertRaises(crm_api.ConfigError):
            self.read(f"{crm_api.TOTP_LINE_NAME}={BASE32}\n")

    def test_the_credentials_carry_the_authenticator(self):
        path = secret_file(f"CRM_TOOL_SECRET=pw\n{crm_api.TOTP_LINE_NAME}={BASE32}")
        username, password = crm_api.credentials_from_env(
            {"CRM_TOOL_USERNAME": "er-tooling", "CRM_TOOL_SECRET_FILE": path})
        self.assertEqual((username, str(password), password.totp_secret), ("er-tooling", "pw", BASE32))


class TestStrongPassword(unittest.TestCase):
    def test_every_generated_password_meets_the_rules(self):
        seen = set()
        for _ in range(500):
            password = account_setup.strong_password()
            seen.add(password)
            self.assertGreaterEqual(len(password), 14)
            self.assertTrue(any(c.islower() for c in password))
            self.assertTrue(any(c.isupper() for c in password))
            self.assertTrue(any(c.isdigit() for c in password))
        self.assertEqual(len(seen), 500)

    def test_the_shortest_allowed_is_fourteen(self):
        self.assertEqual(len(account_setup.strong_password(14)), 14)
        for length in (0, 8, 13):
            with self.assertRaises(account_setup.SetupError):
                account_setup.strong_password(length)


class TestSetUpRoutes(unittest.TestCase):
    URL = "http://127.0.0.1:8180"

    def transport(self):
        return FakeTransport({
            "GET App/user": (200, {"user": {"id": "u1"}, "token": "t"}),
            "POST UserSecurity/action/getTwoFactorUserSetupData": (200, {"auth2FATotpSecret": BASE32}),
        })

    def test_enrolment_asks_for_the_setup_data_then_confirms_with_a_code(self):
        persisted, transport = [], self.transport()
        secret = account_setup.enrol(self.URL, "acc", "SYNTHETIC-temp-password-A1", transport, persist=persisted.append)
        self.assertEqual(secret, BASE32)
        self.assertEqual(persisted, [BASE32])
        self.assertEqual([(c["method"], c["path"]) for c in transport.calls],
                         [("GET", "App/user"), ("POST", "UserSecurity/action/getTwoFactorUserSetupData"),
                          ("PUT", "UserSecurity/u1")])
        self.assertEqual(transport.calls[1]["body"], {"id": "u1", "password": "SYNTHETIC-temp-password-A1",
                                                      "auth2FAMethod": "Totp"})
        put = transport.calls[2]["body"]
        self.assertEqual({k: v for k, v in put.items() if k != "code"},
                         {"password": "SYNTHETIC-temp-password-A1", "auth2FA": True, "auth2FAMethod": "Totp"})
        self.assertRegex(put["code"], r"^\d{6}$")

    def test_the_secret_is_kept_before_the_platform_is_asked_to_switch_the_factor_on(self):
        order = []
        transport = self.transport()
        original = transport.request

        def request(method, url, headers, body):
            order.append(method)
            return original(method, url, headers, body)

        transport.request = request
        account_setup.enrol(self.URL, "acc", "SYNTHETIC-temp-password-A1", transport, persist=lambda s: order.append("kept"))
        self.assertEqual(order, ["GET", "POST", "kept", "PUT"])

    def test_the_own_change_sends_the_current_password_and_the_code(self):
        transport = FakeTransport()
        account_setup.change_password(self.URL, "acc", "SYNTHETIC-old-password-A1", "SYNTHETIC-new-password-A1",
                                      totp_secret=BASE32, transport=transport)
        call = transport.calls[0]
        self.assertEqual((call["method"], call["path"]), ("PUT", "UserSecurity/password"))
        self.assertEqual(call["body"], {"password": "SYNTHETIC-new-password-A1", "currentPassword": "SYNTHETIC-old-password-A1"})
        self.assertRegex(call["headers"]["Espo-Authorization-Code"], r"^\d{6}$")

    def test_onboarding_enrols_then_changes_and_returns_the_new_credentials(self):
        transport = self.transport()
        new, secret = account_setup.onboard(self.URL, "acc", "SYNTHETIC-temp-password-A1", new="SYNTHETIC-own-password-A1",
                                            transport=transport)
        self.assertEqual((new, secret), ("SYNTHETIC-own-password-A1", BASE32))
        self.assertEqual([c["path"] for c in transport.calls][-1], "UserSecurity/password")
        self.assertGreater(len(transport.calls), 3)


class TestToolingSecretFileRewrite(unittest.TestCase):
    def test_the_file_is_rewritten_in_place_with_both_lines_and_stays_private(self):
        path = secret_file("the-password")
        before = os.stat(path)
        account_setup.write_tooling_secret_file(path, "the-password", BASE32)
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(os.stat(path).st_uid, before.st_uid)
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), f"CRM_TOOL_SECRET=the-password\n{crm_api.TOTP_LINE_NAME}={BASE32}\n")
        self.assertEqual([n for n in os.listdir(os.path.dirname(path)) if n.startswith(".tooling-secret-")], [])

    def test_a_file_that_is_not_private_is_refused_and_left_alone(self):
        path = secret_file("the-password", mode=0o644)
        with self.assertRaises(account_setup.SetupError):
            account_setup.write_tooling_secret_file(path, "the-password", BASE32)
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "the-password\n")

    def environ(self, account="er-tooling", text="the-password"):
        path = secret_file(text)
        return path, {"CRM_BASE_URL": "http://127.0.0.1:8180", "CRM_TOOL_USERNAME": account,
                      "CRM_TOOL_SECRET_FILE": path}

    def test_enrolling_the_tooling_account_keeps_the_secret_in_its_file_before_confirming(self):
        path, environ = self.environ()
        seen = []
        transport = TestSetUpRoutes().transport()
        original = transport.request

        def request(method, url, headers, body):
            if method == "PUT":
                with open(path, encoding="utf-8") as fh:
                    seen.append(fh.read())
            return original(method, url, headers, body)

        transport.request = request
        self.assertEqual(account_setup.enrol_tooling_account(environ, transport), "er-tooling")
        self.assertEqual(seen, [f"CRM_TOOL_SECRET=the-password\n{crm_api.TOTP_LINE_NAME}={BASE32}\n"])
        self.assertEqual(crm_api.read_secret(path).totp_secret, BASE32)

    def test_an_api_account_and_an_enrolled_account_are_refused(self):
        _, environ = self.environ("er-reader")
        with self.assertRaises(account_setup.SetupError):
            account_setup.enrol_tooling_account(environ, FakeTransport())
        path, environ = self.environ(text=f"CRM_TOOL_SECRET=pw\n{crm_api.TOTP_LINE_NAME}={BASE32}")
        transport = FakeTransport()
        with self.assertRaises(account_setup.SetupError):
            account_setup.enrol_tooling_account(environ, transport)
        self.assertEqual(transport.calls, [])

    def test_the_command_reports_a_refusal_and_never_prints_a_secret(self):
        path, environ = self.environ()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, environ), mock.patch("sys.stdout", out), mock.patch("sys.stderr", err), \
                mock.patch.object(account_setup.crm_api.UrllibTransport, "request", return_value=(401, b"")):
            code = account_setup.main(["enrol-tooling"])
        self.assertEqual(code, 1)
        for text in (out.getvalue(), err.getvalue()):
            self.assertNotIn("the-password", text)
        self.assertEqual(account_setup.main(["something-else"]), 2)


@NEEDS_REFERENCE
class TestAccountGate(unittest.TestCase):
    """The real AccountGate and RestrictedSessionRoutes under php with the platform's own classes."""

    def harness(self, custom=CUSTOM):
        res = subprocess.run(["php", HARNESS, REFERENCE, custom], capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr[-800:])
        return res.stdout

    def outcomes(self):
        return dict(line.split("=", 1) for line in self.harness().splitlines())

    def test_every_case(self):
        with open(EXPECTED, encoding="utf-8") as fh:
            self.assertEqual(self.harness(), fh.read())

    def test_the_expected_answers_are_what_the_rule_says(self):
        for name, outcome in self.outcomes().items():
            if name.startswith(("restricted.allows.", "clear.")):
                want = "ok"
            elif name in ("api_or_system.not_human", "failed_sign_in.passes_through", "settings_off.screen",
                          "settings_off.sign_out", "direct.screen_with_no_user"):
                want = "ok"
            elif name == "portal.refused":
                want = "Forbidden"
            elif name.startswith("direct."):
                want = "refused"
            else:
                want = "403"
            self.assertEqual(outcome, want, name)

    def test_a_refusal_is_never_a_failed_sign_in(self):
        # The platform counts a Forbidden raised by a login hook against the caller's address.
        self.assertNotIn("Forbidden", {o for n, o in self.outcomes().items() if n.startswith(("restricted.", "settings_off."))})

    def test_an_administrator_is_as_restricted_as_anyone(self):
        outcomes = self.outcomes()
        for name in ("restricted.admin.user_list", "restricted.admin.settings", "restricted.admin.roles"):
            self.assertEqual(outcomes[name], "403")

    def mutate(self, relative, old, new):
        tmp = tempfile.mkdtemp(prefix="crm-gate-mut-")
        self.addCleanup(shutil.rmtree, tmp, True)
        custom = os.path.join(tmp, "Custom")
        shutil.copytree(CUSTOM, custom)
        path = os.path.join(custom, *relative)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(text.count(old), 1, old)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text.replace(old, new))
        return self.harness(custom)

    def test_each_control_matters(self):
        with open(EXPECTED, encoding="utf-8") as fh:
            expected = fh.read()
        gate = ("Classes", "Authentication", "AccountGate.php")
        routes = ("Classes", "Security", "RestrictedSessionRoutes.php")
        mutations = {
            "nothing is refused": (gate, "if (!$permitted) {", "if (false) {"),
            "a clear account is not recognised": (gate, "if ($this->state->isClear($user)) {", "if (true) {"),
            "every account is gated, API keys too": (gate, "$user === null || !$this->state->isHuman($user)",
                                                     "$user === null"),
            "portal accounts allowed": (gate, "if ($user->isPortal()) {", "if (false) {"),
            "the refusal counts as a failed sign-in": (gate, "throw new ServiceUnavailable(", "throw new Forbidden("),
            "entry points allowed": (routes, "if ($entryPoint) {", "if (false) {"),
            "another account's setup data allowed": (
                routes, "return $bodyUserId !== null && hash_equals($userId, $bodyUserId);", "return true;"),
            "security routes open while the settings fail": (
                routes, "if (!$securityRoutes || $userId === '') {", "if ($userId === '') {"),
            "own id not compared for the security record": (
                routes, "in_array(strtoupper($method), ['GET', 'PUT'], true) &&", "true &&"),
            "the sign-in screen is not allowed": (routes, "'GET /App/user',", ""),
            "sign-out is not allowed": (routes, "'POST /App/destroyAuthToken',", ""),
            "the password change is not allowed": (routes, "'PUT /UserSecurity/password',", ""),
        }
        for name, (relative, old, new) in mutations.items():
            with self.subTest(mutation=name):
                self.assertNotEqual(self.mutate(relative, old, new), expected, f"the harness does not notice: {name}")


class TestReleaseSettingsCheck(unittest.TestCase):
    """A9: the configuration check fails on each deliberate change (the file's validation here; the read-back of
    what the platform stores is in test_identity.TestApplyReleaseSettings)."""

    def doc(self):
        with open(os.path.join(REPO, "config", "release-settings.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_the_shipped_file_is_valid_and_holds_every_required_setting(self):
        names = [n for n, _, _ in release_settings.load()]
        self.assertEqual(set(release_settings.REQUIRED) - set(names), set())

    def test_each_required_value_changed_fails(self):
        for name, (kind, value) in release_settings.REQUIRED.items():
            if kind == "bool":
                other = [not value]
            elif kind == "int":
                other = [value + 1, max(value - 1, 0) if value else 1]
            elif kind == "json":
                other = [["Totp", "Email"], ["Email"]]
            else:
                other = [value + "x"]
            for changed in other:
                with self.subTest(setting=name, value=changed):
                    doc = self.doc()
                    [s for s in doc["settings"] if s["name"] == name][0]["value"] = changed
                    with self.assertRaises(release_settings.SettingsError):
                        release_settings.validate(doc)

    def test_each_required_setting_removed_fails(self):
        for name in release_settings.REQUIRED:
            with self.subTest(setting=name):
                doc = self.doc()
                doc["settings"] = [s for s in doc["settings"] if s["name"] != name]
                with self.assertRaises(release_settings.SettingsError):
                    release_settings.validate(doc)

    def test_a_changed_type_fails(self):
        for name, (kind, _) in release_settings.REQUIRED.items():
            with self.subTest(setting=name):
                doc = self.doc()
                [s for s in doc["settings"] if s["name"] == name][0]["type"] = "string" if kind != "string" else "bool"
                with self.assertRaises(release_settings.SettingsError):
                    release_settings.validate(doc)

    def test_a_setting_listed_twice_fails(self):
        doc = self.doc()
        doc["settings"].append(dict(doc["settings"][0]))
        with self.assertRaises(release_settings.SettingsError):
            release_settings.validate(doc)

    def test_the_password_and_second_factor_values(self):
        values = {n: v for n, _, v in release_settings.load()}
        self.assertGreaterEqual(values["passwordStrengthLength"], 14)
        self.assertGreaterEqual(values["passwordGenerateLength"], 14)
        self.assertEqual(values["auth2FAMethodList"], ["Totp"])
        for name in ("auth2FA", "auth2FAForced", "passwordRecoveryDisabled", "passwordRecoveryForAdminDisabled",
                     "passwordRecoveryForInternalUsersDisabled"):
            self.assertIs(values[name], True, name)
        self.assertIs(values["auth2FAInPortal"], False)

    def test_the_int_and_json_rows_read_back_as_the_platform_prints_them(self):
        lines = list(release_settings.lines(release_settings.load()))
        self.assertIn("passwordStrengthLength\tint\t14\t14", lines)
        self.assertIn('auth2FAMethodList\tjson\t["Totp"]\t["Totp"]', lines)

    def test_bad_int_and_json_values_are_refused(self):
        for kind, value in (("int", "14"), ("int", 14.5), ("int", True), ("int", -1), ("int", 1001),
                            ("json", "Totp"), ("json", []), ("json", [1]), ("json", ["a b; rm"])):
            with self.subTest(kind=kind, value=value):
                doc = {"settings": [{"name": "somethingElse", "type": kind, "value": value}]}
                with self.assertRaises(release_settings.SettingsError):
                    release_settings.validate(doc)


class TestRecoveryScript(tb.BetaStackEnv):
    """scripts/admin_recovery.sh: a recovery that never shows or keeps a password it did not hand over."""

    SCRIPT = "admin_recovery.sh"

    def setUp(self):
        super().setUp()
        self.stdin_copy = os.path.join(self.tmp, "stdin-seen")
        # The stack's fake docker, wrapped: the recovery command alone reads and keeps its standard input.
        os.rename(os.path.join(self.bin, "docker"), os.path.join(self.bin, "docker-orig"))
        path = os.path.join(self.bin, "docker")
        with open(path, "w") as fh:
            fh.write('#!/usr/bin/env bash\ncase "$*" in\n'
                     '  *admin-recovery*) cat > "$FAKE_STDIN"; echo "$*" >> "$FAKE_DOCKER_LOG"; exit "${FAKE_RC:-0}" ;;\n'
                     'esac\nexec "$(dirname "$0")/docker-orig" "$@"\n')
        os.chmod(path, 0o700)
        self.out = os.path.join(self.tmp, "out")
        os.mkdir(self.out)

    def recover(self, account="acc.lost", file=None, rc=0, extra_args=()):
        file = file or os.path.join(self.out, "temporary-password")
        return file, self.run_beta(self.SCRIPT, account, "--password-file", file, *extra_args,
                                   extra={"FAKE_STDIN": self.stdin_copy, "FAKE_RC": str(rc)})

    def test_the_new_password_is_strong_private_and_only_in_the_file_and_the_commands_input(self):
        file, res = self.recover()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(stat.S_IMODE(os.stat(file).st_mode), 0o600)
        with open(file, encoding="utf-8") as fh:
            password = fh.read().strip()
        self.assertGreaterEqual(len(password), 14)
        self.assertTrue(any(c.islower() for c in password) and any(c.isupper() for c in password)
                        and any(c.isdigit() for c in password))
        with open(self.stdin_copy, encoding="utf-8") as fh:
            self.assertEqual(fh.read().strip(), password)
        self.assertNotIn(password, res.stdout + res.stderr)
        calls = [c for c in self.docker_calls() if "admin-recovery" in c]
        self.assertEqual(len(calls), 1)
        self.assertIn("php bin/command admin-recovery acc.lost", calls[0])
        for call in self.docker_calls():
            self.assertNotIn(password, call)

    def test_a_failed_recovery_leaves_no_file(self):
        file, res = self.recover(rc=1)
        self.assertNotEqual(res.returncode, 0)
        self.assertFalse(os.path.lexists(file))
        self.assertIn("nothing was changed", res.stderr)

    def test_bad_requests_are_refused_before_anything_is_run(self):
        existing = os.path.join(self.out, "exists")
        with open(existing, "w") as fh:
            fh.write("x")
        inside_repo = os.path.join(REPO, "never-written")
        cases = {
            "an existing file": ("acc.lost", existing),
            "a relative path": ("acc.lost", "relative-file"),
            "inside the repository": ("acc.lost", inside_repo),
            "a missing directory": ("acc.lost", os.path.join(self.out, "no", "such", "file")),
            "a bad account name": ("acc lost; rm -rf /", os.path.join(self.out, "f1")),
            "no account": ("", os.path.join(self.out, "f2")),
        }
        for label, (account, file) in cases.items():
            with self.subTest(case=label):
                _, res = self.recover(account, file)
                self.assertNotEqual(res.returncode, 0)
        self.assertEqual([c for c in self.docker_calls() if "admin-recovery" in c], [])
        self.assertFalse(os.path.lexists(inside_repo))
        with open(existing) as fh:
            self.assertEqual(fh.read(), "x")

    def test_a_link_is_never_followed(self):
        target = os.path.join(self.out, "target")
        link = os.path.join(self.out, "link")
        os.symlink(target, link)
        _, res = self.recover(file=link)
        self.assertNotEqual(res.returncode, 0)
        self.assertFalse(os.path.exists(target))

    def test_the_script_never_prints_or_passes_the_password_by_argument(self):
        text = read("scripts", "admin_recovery.sh")
        self.assertIn("< \"$file\"", text)
        self.assertNotRegex(text, r"echo[^\n]*\$\(cat")
        self.assertEqual(subprocess.run(["bash", "-n", os.path.join(REPO, "scripts", self.SCRIPT)]).returncode, 0)


class TestToolingScripts(tb.BetaStackEnv):
    def test_enrol_needs_the_application_address_and_its_file(self):
        res = self.run_beta("tooling_account.sh", "enrol", "--secret-file", os.path.join(self.tmp, "none"))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("CRM_BASE_URL", res.stderr)
        res = self.run_beta("tooling_account.sh", "enrol", extra={"CRM_BASE_URL": "http://127.0.0.1:8280"})
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("usage", res.stderr)
        res = self.run_beta("tooling_account.sh", "enrol", "--secret-file", os.path.join(self.tmp, "none"),
                            extra={"CRM_BASE_URL": "http://127.0.0.1:8280"})
        self.assertNotEqual(res.returncode, 0)  # the file does not exist: refused before any request
        self.assertIn("secret file does not exist", res.stderr)

    def test_the_scripts_are_valid_shell_and_name_the_new_commands(self):
        for name in ("tooling_account.sh", "admin_recovery.sh", "apply_settings.sh"):
            self.assertEqual(subprocess.run(["bash", "-n", os.path.join(REPO, "scripts", name)]).returncode, 0, name)
        text = read("scripts", "tooling_account.sh")
        self.assertIn("account_setup.py\" enrol-tooling", text)
        self.assertIn("CRM_TOOL_USERNAME=$ACCOUNT", text)

    def test_apply_settings_uses_the_same_check_as_the_release(self):
        text = read("scripts", "apply_settings.sh")
        for needle in ("release_settings.py", "config:set", "known_setting_php", "stored_setting_php",
                       "check_setting_value", "require_target"):
            self.assertIn(needle, text)


class TestNothingAboutACommonPasswordRemains(unittest.TestCase):
    def test_no_code_script_or_current_document_offers_one(self):
        found = []
        for base in ("scripts", "docs", "deploy", "config", "custom"):
            for root, _, files in os.walk(os.path.join(REPO, base)):
                for name in files:
                    path = os.path.join(root, name)
                    if name.endswith(".pyc") or os.path.abspath(path) == os.path.abspath(__file__):
                        continue
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        text = fh.read()
                    for number, line in enumerate(text.splitlines(), 1):
                        if re.search(r"common[-_ ]password[-_ ]file|read_common_password|COMMON_PASSWORD", line,
                                     re.IGNORECASE) and "removed" not in line.lower():
                            found.append(f"{os.path.relpath(path, REPO)}:{number}")
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
