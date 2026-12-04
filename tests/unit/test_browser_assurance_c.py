"""CRM-ACC-001C: the browser assurance run signs in with the second factor, makes its accounts set themselves up,
and carries the new journey J8 (a generated password, the forced change, a reset, the second factor). Everything here is
executable without Docker, a browser or a platform runtime: the page is a recording stand-in."""

import contextlib
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))
import account_setup  # noqa: E402
import browser_assurance as ba  # noqa: E402
import browser_assurance_core as core  # noqa: E402
import browser_assurance_journeys as journeys  # noqa: E402
import browser_assurance_runner as runner  # noqa: E402
import crm_api  # noqa: E402
import release_settings  # noqa: E402
import totp  # noqa: E402

KINDS = ["administrator", "user"]
SECRET32 = "JBSWY3DPEHPK3PXP"


class Page:
    """Records what the sign-in does; answers selectors from a script."""

    def __init__(self):
        self.calls = []

    def goto(self, url, **kw):
        self.calls.append(("goto", url))

    def fill(self, selector, value):
        self.calls.append(("fill", selector, value))

    def press(self, selector, key):
        self.calls.append(("press", selector, key))

    def wait_for_selector(self, selector, **kw):
        self.calls.append(("wait", selector, kw.get("state")))


class TestSignIn(unittest.TestCase):
    def test_a_password_alone_signs_in_an_account_without_an_authenticator(self):
        page = Page()
        runner.sign_in(page, "http://app", "u", "plain-password")
        self.assertEqual([c[0] for c in page.calls], ["goto", "goto", "fill", "fill", "press", "wait"])
        self.assertEqual(page.calls[0], ("goto", "about:blank"))
        self.assertEqual(page.calls[-1], ("wait", "#field-userName", "detached"))

    def test_an_account_with_an_authenticator_enters_the_code_of_the_second_step(self):
        page = Page()
        runner.sign_in(page, "http://app", "u", crm_api.ToolSecret("plain-password", SECRET32))
        waits = [c for c in page.calls if c[0] == "wait"]
        self.assertEqual([w[1] for w in waits], ["#field-code", "#login"])
        code = [c for c in page.calls if c[:2] == ("fill", "#field-code")][0][2]
        self.assertRegex(code, r"^\d{6}$")
        near = {totp.code(SECRET32, now=time.time() + d) for d in (-30, 0, 30)}
        self.assertIn(code, near)
        order = [c[1] for c in page.calls if c[0] in ("fill", "wait")]
        self.assertLess(order.index("#field-password"), order.index("#field-code"))

    def test_the_password_text_is_what_is_typed_not_its_repr(self):
        page = Page()
        runner.sign_in(page, "http://app", "u", crm_api.ToolSecret("typed-password-1", SECRET32))
        self.assertIn(("fill", "#field-password", "typed-password-1"), page.calls)


class FakeClient:
    base_url = "http://app"

    def __init__(self):
        self.created = []

    def create(self, entity, data):
        self.created.append((entity, data))
        return {"id": "id1"}


class TestSetUpOfTheRunsAccounts(unittest.TestCase):
    def setUp(self):
        core.SECRET_VALUES.clear()
        self.addCleanup(core.SECRET_VALUES.clear)

    def test_each_new_account_is_created_with_a_strong_temporary_password_and_then_set_up(self):
        client, onboarded = FakeClient(), []

        def onboard(base, user, temporary, new=None, transport=None):
            onboarded.append((base, user, temporary))
            return "own-password-A1-" + user, SECRET32

        accounts = [{"kind": "administrator", "userName": "br-admin", "roles": [], "teams": []},
                    {"kind": "user", "userName": "br-user", "roles": ["ER User"], "teams": ["Enquiries"]}]
        with mock.patch.object(runner.provision_access, "load_config", lambda: {}), \
                mock.patch.object(runner.provision_access, "load_settings", lambda: {}), \
                mock.patch.object(runner.provision_access, "provision", lambda *a: None), \
                mock.patch.object(runner.provision_access, "name_ids", lambda c, e, names: {n: "i" for n in names}), \
                mock.patch.object(runner.account_setup, "onboard", onboard):
            passwords = runner.provision(client, accounts)
        self.assertEqual(list(passwords), ["user"])
        self.assertEqual(len(client.created), 1)
        temporary = client.created[0][1]["password"]
        self.assertGreaterEqual(len(temporary), 14)
        self.assertEqual(onboarded, [("http://app", "br-user", temporary)])
        self.assertEqual(str(passwords["user"]), "own-password-A1-br-user")
        self.assertEqual(passwords["user"].totp_secret, SECRET32)
        self.assertIn(temporary, core.SECRET_VALUES)
        self.assertIn(SECRET32, core.SECRET_VALUES)

    def test_the_runs_administrator_sets_itself_up_first_and_the_client_sends_its_code(self):
        cfg = {"base_url": "http://app", "admin_user": "br-admin", "admin_password": "temporary-password-A1"}
        with mock.patch.object(runner.account_setup, "onboard", lambda *a, **k: ("own-password-A1-xyz", SECRET32)):
            admin = runner.onboard_admin(cfg, object())
        self.assertEqual((str(cfg["admin_password"]), cfg["admin_password"].totp_secret),
                         ("own-password-A1-xyz", SECRET32))
        self.assertEqual(admin._totp_secret, SECRET32)
        self.assertTrue({"temporary-password-A1", "own-password-A1-xyz", SECRET32} <= core.SECRET_VALUES)


class TestEvidenceHoldsNoSecret(unittest.TestCase):
    def setUp(self):
        core.SECRET_VALUES.clear()
        self.addCleanup(core.SECRET_VALUES.clear)
        self.out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.out, ignore_errors=True)

    def put(self, rel, data):
        path = pathlib.Path(self.out, rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())

    def test_a_noted_secret_in_any_evidence_file_is_found_by_name_only(self):
        core.note_secret("Generated-Pass-12345", SECRET32)
        self.put("J8/administrator/a.json", json.dumps({"reasons": ["failed with Generated-Pass-12345 typed"]}))
        self.put("J8/user/b.json", "{}")
        self.put("J8/user/c.png", b"\x89PNG" + SECRET32.encode() + b"tail")
        self.assertEqual(core.leaks(self.out), ["J8/administrator/a.json", "J8/user/c.png"])
        self.assertNotIn("Generated-Pass", json.dumps(core.leaks(self.out)))

    def test_short_values_are_not_registered_and_clean_evidence_passes(self):
        core.note_secret("pw", "", None, 12)
        self.assertEqual(core.SECRET_VALUES, set())
        core.note_secret("long-enough-secret")
        self.put("J1/administrator/x.json", "{}")
        self.assertEqual(core.leaks(self.out), [])

    def test_a_run_whose_evidence_holds_a_secret_fails_and_names_the_file_not_the_value(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        cfg = {"base_url": "http://x", "admin_user": "u", "admin_password": "p", "proof_url": "/p",
               "proof_sha256": "s", "journeys": ["J1"]}
        pathlib.Path(tmp, "c.json").write_text(json.dumps(cfg))
        out = os.path.join(tmp, "o")

        def leaking_run(cfg_, out_, accounts, exp, pw, admin, results, state):
            core.note_secret("a-secret-that-leaked-1")
            pathlib.Path(out_, "J1").mkdir(parents=True)
            pathlib.Path(out_, "J1", "x.json").write_text('{"reasons": ["a-secret-that-leaked-1"]}')
            return "v"

        err = io.StringIO()
        with mock.patch.object(runner, "run_journeys", leaking_run), mock.patch.object(runner, "early_proof", lambda *a: True), \
                mock.patch.object(runner, "wait_ready", lambda *a: None), mock.patch.object(runner, "provision", lambda *a: {}), \
                mock.patch.object(runner, "onboard_admin", lambda cfg, admin: admin), \
                mock.patch.object(runner.crm_api, "EspoClient", lambda *a: None), contextlib.redirect_stderr(err):
            rc = runner.main(["--config", os.path.join(tmp, "c.json"), "--out", out])
        self.assertEqual(rc, 1)
        result = json.loads(pathlib.Path(out, "results.json").read_text())
        self.assertIn("J1/x.json", result["error"])
        self.assertNotIn("a-secret-that-leaked-1", result["error"] + err.getvalue())
        core.SECRET_VALUES.clear()


class TestJourneyEight(unittest.TestCase):
    def doc(self):
        return core.load_expectations(KINDS)["journeys"]["J8"]

    def test_the_four_topics_are_there_for_both_kinds_and_implemented(self):
        steps = {s["id"]: s for s in self.doc()["steps"]}
        self.assertEqual(list(steps), ["generate-for-new-user", "create-user-generated", "first-sign-in-change",
                                       "reset-ends-sessions", "second-factor"])
        for sid, step in steps.items():
            self.assertEqual(sorted(step["expect"]), sorted(KINDS))
            self.assertIn(sid, journeys.JOURNEY_STEPS["J8"])
        for sid in ("first-sign-in-change", "second-factor"):  # every kind goes through these
            self.assertEqual(set(steps[sid]["expect"].values()), {"performed"})
        for sid in ("generate-for-new-user", "create-user-generated", "reset-ends-sessions"):
            self.assertEqual(steps[sid]["expect"], {"administrator": "performed", "user": "not offered"})

    def test_the_run_command_includes_the_journey_by_default(self):
        self.assertIn("J8", core.load_expectations(KINDS)["journeys"])

    def test_the_settings_the_run_applies_include_every_type_and_survive_the_shell(self):
        rows = list(ba._release_settings())
        names = [r[0] for r in rows]
        self.assertEqual(set(release_settings.REQUIRED) - set(names), set())
        by_name = {n: (k, v) for n, k, v in rows}
        self.assertEqual(by_name["passwordStrengthLength"], ("int", "14"))
        self.assertEqual(by_name["auth2FA"], ("bool", "true"))
        self.assertEqual(by_name["auth2FAMethodList"][0], "json")
        self.assertEqual(json.loads(shlex.split(by_name["auth2FAMethodList"][1])[0]), ["Totp"])
        self.assertEqual(shlex.split(by_name["cleanupActionHistoryPeriod"][1]), ["6 months"])

    def test_the_new_steps_screenshot_only_screens_that_show_no_secret(self):
        src = pathlib.Path(REPO, "scripts", "browser_assurance_journeys.py").read_text()
        j8 = src[src.index("# --- J8 passwords"):]
        labels = set(re.findall(r'c\.shot\(page, "([a-z-]+)"\)', j8))
        self.assertEqual(labels, {"restricted", "signed-out-after-change", "signed-in", "code-asked"})
        for forbidden in ("print(", "logging", "repr("):
            self.assertNotIn(forbidden, j8)
        # the helpers that handle a password or a secret take no screenshot
        for helper in ("def generated_in_form", "def enrol_in_dialog", "def change_own_password"):
            body = j8.split(helper)[1].split("\ndef ")[0]
            self.assertNotIn("shot(", body, helper)
            self.assertNotIn("screenshot", body, helper)

    def test_every_step_that_makes_or_changes_a_password_notes_it_for_the_evidence_check(self):
        src = pathlib.Path(REPO, "scripts", "browser_assurance_journeys.py").read_text()
        for helper, secret in (("def generated_in_form", "first"), ("def enrol_in_dialog", "secret"),
                               ("def human_fixture", "temporary")):
            self.assertIn(f"core.note_secret({secret}", src.split(helper)[1].split("\ndef ")[0], helper)
        self.assertIn("core.note_secret(own)", src.split("def j8_first_sign_in_change")[1].split("\ndef ")[0])


class RecordingPage:
    def __init__(self, first="Aa1" + "b" * 16, second=None, count=1):
        self.first, self.second = first, first if second is None else second
        self.clicks = []

    def locator(self, selector):
        page = self

        class Loc:
            first = None

            def click(self, **kw):
                page.clicks.append(selector)

            def input_value(self):
                return page.first if "passwordConfirm" not in selector else page.second

        loc = Loc()
        loc.first = loc
        return loc

    def wait_for_timeout(self, ms):
        pass


class TestGeneratedPasswordIsChecked(unittest.TestCase):
    def setUp(self):
        core.SECRET_VALUES.clear()
        self.addCleanup(core.SECRET_VALUES.clear)

    def run_check(self, first, second=None):
        return journeys.generated_in_form(types.SimpleNamespace(page=RecordingPage(first, second)))

    def test_a_policy_password_is_returned_and_noted(self):
        value = "Aa1" + "b" * 14
        self.assertEqual(self.run_check(value), value)
        self.assertIn(value, core.SECRET_VALUES)

    def test_a_short_weak_or_unconfirmed_password_fails_the_step(self):
        for label, first, second in (("short", "Aa1" + "b" * 10, None), ("one case", "a1" * 10, None),
                                     ("no digit", "Ab" * 10, None), ("differs", "Aa1" + "b" * 14, "Aa1" + "c" * 14)):
            with self.subTest(case=label), self.assertRaises(RuntimeError):
                self.run_check(first, second)


class TestStepsWithoutTheControls(unittest.TestCase):
    """A kind that is not offered the user screens is recorded as not offered and nothing is changed."""

    def ctx(self):
        calls = []
        admin = types.SimpleNamespace(call=lambda *a, **k: calls.append(a) or {}, create=lambda *a, **k: calls.append(a))
        return types.SimpleNamespace(admin=admin, calls=calls, kind="user", tag="t", base="http://app", fx={},
                                     page=None), calls

    def test_denied_screens_give_not_offered(self):
        c, calls = self.ctx()
        with mock.patch.object(journeys, "open_screen", lambda *a: "denied"), \
                mock.patch.object(journeys, "human_fixture", lambda *a, **k: {"id": "u1", "name": "n"}):
            for step in ("generate-for-new-user", "create-user-generated", "reset-ends-sessions"):
                with self.subTest(step=step):
                    self.assertEqual(journeys.JOURNEY_STEPS["J8"][step](c)[0], "not offered")
        self.assertEqual(calls, [], "a denied kind must change nothing")


class TestTheSecondHostNameStepSignsInWithTheCode(unittest.TestCase):
    def test_it_uses_the_same_login_as_every_other_sign_in(self):
        src = pathlib.Path(REPO, "scripts", "browser_assurance_journeys.py").read_text()
        step = src.split("def other_host_name")[1].split("\ndef ")[0]
        self.assertIn("login(page, alt, c.user, c.password, STEP_MS)", step)
        self.assertNotIn('page.fill("#field-password"', step)


class TestFixturesAreHumanAccountsOfTheKind(unittest.TestCase):
    def setUp(self):
        core.SECRET_VALUES.clear()
        self.addCleanup(core.SECRET_VALUES.clear)

    def test_an_administrator_kind_gets_an_administrator_and_a_user_kind_a_regular_user_with_the_role(self):
        made = []

        class Admin:
            def create(self, entity, data):
                made.append(data)
                return {"id": "new1"}

            def call(self, method, path, **kw):
                return {"list": [{"id": "role1"}]}

        for kind, want_type, want_roles in (("administrator", "admin", None), ("user", "regular", ["role1"])):
            c = types.SimpleNamespace(admin=Admin(), kind=kind, tag="t", base="http://app")
            acct = journeys.human_fixture(c, "x")
            data = made[-1]
            self.assertEqual((data["type"], data.get("rolesIds")), (want_type, want_roles))
            self.assertGreaterEqual(len(data["password"]), 14)
            self.assertEqual(data["password"], acct["temporary"])
            self.assertTrue(data["userName"].startswith("br-x-"))

    def test_onboarding_a_fixture_sets_it_up_through_the_application_and_keeps_both_secrets_for_the_check(self):
        class Admin:
            def create(self, entity, data):
                return {"id": "new1"}

            def call(self, *a, **k):
                return {"list": [{"id": "role1"}]}

        c = types.SimpleNamespace(admin=Admin(), kind="administrator", tag="t", base="http://app")
        with mock.patch.object(journeys.account_setup, "onboard", lambda base, user, temporary: ("own-password-A1-x", SECRET32)):
            acct = journeys.human_fixture(c, "y", onboard=True)
        self.assertEqual((acct["password"], acct["secret"]), ("own-password-A1-x", SECRET32))
        self.assertTrue({"own-password-A1-x", SECRET32, acct["temporary"]} <= core.SECRET_VALUES)
        self.assertEqual(journeys.credentials(acct).totp_secret, SECRET32)


class TestSharedHostScriptUsesTheSameSettings(unittest.TestCase):
    def test_the_run_still_applies_each_setting_with_its_type(self):
        src = pathlib.Path(REPO, "scripts", "browser_assurance.py").read_text()
        self.assertIn("config:set {name} {value} --type={kind}", src)


if __name__ == "__main__":
    unittest.main()
