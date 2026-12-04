"""CRM-ACC-001B item 9: restricted non-human tooling access.

Tooling signs in only as a named non-human account (config of the application's metadata app.toolingAccounts), with
its secret in a private file; no human administrator's password is read by any script or suite; the named accounts sign
in from the host only (the real ToolingAccountSources login hook, run under php with the platform's own classes); the
reporting account holds a role that changes nothing.
"""

import base64
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import crm_api  # noqa: E402
from tooling_env import SECRET, secret_file, tooling_env  # noqa: E402

CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")
HOOK = os.path.join(CUSTOM, "Classes", "Authentication", "ToolingAccountSources.php")
HARNESS = os.path.join(os.path.dirname(__file__), "php", "tooling_sources_harness.php")
EXPECTED = os.path.join(os.path.dirname(__file__), "php", "tooling_sources_expected.txt")
HAVE_PHP = bool(shutil.which("php"))
REFERENCE = os.environ.get("CRM_PLATFORM_REFERENCE", "")
NEEDS_REFERENCE = unittest.skipUnless(
    HAVE_PHP and REFERENCE, "needs php and CRM_PLATFORM_REFERENCE (the pinned EspoCRM sources)")


SELF = "self" + ":" + ":"  # the literal-address scan reads a bare PHP scope operator as an address


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


def accounts():
    return json.loads(read("custom", "Espo", "Custom", "Resources", "metadata", "app", "toolingAccounts.json"))


class TestCredentials(unittest.TestCase):
    def test_a_named_account_and_its_private_file_are_read(self):
        env = tooling_env("er-reader")
        self.assertEqual(crm_api.credentials_from_env(env), ("er-reader", SECRET))

    def test_the_key_file_the_provisioning_writes_is_accepted(self):
        path = secret_file("CRM_IMPORT_API_KEY=abc123key")
        self.assertEqual(crm_api.credentials_from_env({"CRM_TOOL_USERNAME": "er-import",
                                                       "CRM_TOOL_SECRET_FILE": path}), ("er-import", "abc123key"))

    def test_a_person_is_refused(self):
        for name in ("admin", "Matt", "staff.one", "er-tooling2", "", "ER-TOOLING "):
            with self.subTest(name=name):
                env = {"CRM_TOOL_USERNAME": name, "CRM_TOOL_SECRET_FILE": secret_file()}
                with self.assertRaises(crm_api.ConfigError):
                    crm_api.credentials_from_env(env)

    def test_the_old_password_variables_are_not_read(self):
        env = {"CRM_ADMIN_USERNAME": "admin", "CRM_ADMIN_PASSWORD": "pw"}
        with self.assertRaises(crm_api.ConfigError) as ctx:
            crm_api.credentials_from_env(env)
        self.assertIn("CRM_TOOL_USERNAME", str(ctx.exception))
        self.assertNotIn("pw", str(ctx.exception))

    def test_the_secret_file_must_be_private_regular_owned_and_outside_the_repository(self):
        good = secret_file()
        self.assertIsNone(crm_api.secret_file_problem(good))
        cases = {}
        for mode in (0o640, 0o604, 0o660, 0o666, 0o644):
            cases[f"mode {mode:o}"] = secret_file(mode=mode)
        cases["missing"] = good + ".missing"
        cases["relative"] = "secret"
        cases["a directory"] = tempfile.gettempdir()
        link = good + ".link"
        os.symlink(good, link)
        self.addCleanup(os.unlink, link)
        cases["a link"] = link
        inside = os.path.join(REPO, "tests", "unit", "inside-secret.tmp")
        with open(inside, "w") as fh:
            fh.write(SECRET + "\n")
        os.chmod(inside, 0o600)
        self.addCleanup(os.unlink, inside)
        cases["inside the repository"] = inside
        for name, path in cases.items():
            with self.subTest(case=name):
                self.assertIsNotNone(crm_api.secret_file_problem(path))
                with self.assertRaises(crm_api.ConfigError):
                    crm_api.credentials_from_env({"CRM_TOOL_USERNAME": "er-tooling", "CRM_TOOL_SECRET_FILE": path})

    def test_an_empty_or_ambiguous_secret_file_is_refused(self):
        for name, text in {"empty": "", "blank": "\n\n", "two keys": "CRM_IMPORT_API_KEY=a\nCRM_IMPORT_API_KEY=b\n",
                           "another name": "SOMETHING=a\n"}.items():
            with self.subTest(case=name):
                path = secret_file(text)
                with self.assertRaises(crm_api.ConfigError):
                    crm_api.credentials_from_env({"CRM_TOOL_USERNAME": "er-tooling", "CRM_TOOL_SECRET_FILE": path})

    def test_the_secret_is_never_in_an_error(self):
        path = secret_file(SECRET, mode=0o644)
        with self.assertRaises(crm_api.ConfigError) as ctx:
            crm_api.credentials_from_env({"CRM_TOOL_USERNAME": "er-tooling", "CRM_TOOL_SECRET_FILE": path})
        self.assertNotIn(SECRET, str(ctx.exception))


class TestClientHeaders(unittest.TestCase):
    def sent_headers(self, name):
        seen = []

        class Transport:
            def request(self, method, url, headers, body):
                seen.append(headers)
                return 200, b"{}"

        crm_api.EspoClient("http://127.0.0.1:8180", name, SECRET, Transport()).call("GET", "App/user")
        return seen[0]

    def test_an_api_account_signs_in_with_its_key_only(self):
        headers = self.sent_headers("er-reader")
        self.assertEqual(headers.get("X-Api-Key"), SECRET)
        self.assertNotIn("Espo-Authorization", headers)

    def test_the_administrator_tooling_account_signs_in_with_its_password(self):
        headers = self.sent_headers("er-tooling")
        self.assertEqual(base64.b64decode(headers["Espo-Authorization"]).decode(), f"er-tooling:{SECRET}")
        self.assertNotIn("X-Api-Key", headers)


class TestTheList(unittest.TestCase):
    def test_every_account_is_one_administrator_and_api_users_that_exist(self):
        listed = accounts()
        self.assertEqual(sorted(a for a, v in listed.items() if v["kind"] == "admin"), ["er-tooling"])
        api_users = {u["userName"]: u for u in json.loads(read("config", "access", "api_users.json"))["apiUsers"]}
        roles = {r["name"] for r in json.loads(read("config", "access", "roles.json"))["roles"]}
        self.assertEqual(sorted(a for a, v in listed.items() if v["kind"] == "api"), sorted(api_users))
        for name, spec in listed.items():
            self.assertTrue(spec["purpose"] and spec["controls"], name)
            if spec["kind"] == "api":
                self.assertEqual(api_users[name]["roles"], [spec["role"]], name)
                self.assertIn(spec["role"], roles)
            else:
                self.assertIsNone(spec["role"])
                self.assertNotIn(name, api_users)

    def test_the_reader_role_is_the_one_the_reporting_account_holds(self):
        self.assertEqual(accounts()["er-reader"]["role"], "ER Reader")

    def test_the_hook_is_registered_on_the_login_path_and_appends_to_the_platform_list(self):
        meta = json.loads(read("custom", "Espo", "Custom", "Resources", "metadata", "app", "authentication.json"))
        # CRM-ACC-001C appends the account gate after it: the host rule first, then what the account may do.
        self.assertEqual(meta, {"onLoginHookClassNameList": [
            "__APPEND__", "Espo\\Custom\\Classes\\Authentication\\ToolingAccountSources",
            "Espo\\Custom\\Classes\\Authentication\\AccountGate"]})

    def test_the_hook_has_no_exemption(self):
        text = read("custom", "Espo", "Custom", "Classes", "Authentication", "ToolingAccountSources.php")
        for word in ("isAdmin", "isSuperAdmin", "isPortal", "ExcludedUser", "restrictedMode", "X-Forwarded", "HTTP_"):
            self.assertNotIn(word, text)


class TestNoPersonalAdministratorPath(unittest.TestCase):
    """No script, suite or document asks for a human administrator's password. The container installer's own
    administrator (deploy/*, the browser assurance's throwaway stack) is bootstrap, not tooling, and is listed."""

    PATTERN = re.compile(r"(?<![A-Z])CRM_ADMIN_(USERNAME|PASSWORD)|ENV_PASSWORD")
    ALLOWED = {
        "deploy/compose.json", "deploy/beta/compose.json", "deploy/env.example", "deploy/beta/env.example",
    }

    def test_nothing_reads_an_administrators_password(self):
        found = []
        for base in ("scripts", "tests/acceptance", "docs", "deploy", "config"):
            for root, _, files in os.walk(os.path.join(REPO, base)):
                for name in files:
                    path = os.path.join(root, name)
                    rel = os.path.relpath(path, REPO)
                    if rel in self.ALLOWED or name.endswith(".pyc"):
                        continue
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        for number, line in enumerate(fh, 1):
                            if self.PATTERN.search(line):
                                found.append(f"{rel}:{number}")
        self.assertEqual(found, [])


@NEEDS_REFERENCE
class TestHostOnlyHook(unittest.TestCase):
    def harness(self, custom=CUSTOM):
        res = subprocess.run(["php", HARNESS, REFERENCE, custom], capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr[-800:])
        return res.stdout

    def test_every_case(self):
        with open(EXPECTED, encoding="utf-8") as fh:
            self.assertEqual(self.harness(), fh.read())

    def test_the_expected_answers_are_what_the_rule_says(self):
        want = {}
        with open(EXPECTED, encoding="utf-8") as fh:
            for line in fh:
                name, value = line.strip().split("=")
                want[name] = value
        for name, value in want.items():
            who = name.split(".")[0]
            if who in ("person", "lookalike"):
                self.assertEqual(value, "ok", name)
            elif name in ("tooling.loopback4", "tooling.loopback6", "tooling.listed", "tooling.listed_range",
                          "reader.loopback", "import.loopback"):
                self.assertEqual(value, "ok", name)
            else:
                self.assertEqual(value, "Forbidden", name)

    def mutate(self, old, new):
        tmp = tempfile.mkdtemp(prefix="crm-hook-mut-")
        self.addCleanup(shutil.rmtree, tmp, True)
        custom = os.path.join(tmp, "Custom")
        shutil.copytree(CUSTOM, custom)
        path = os.path.join(custom, "Classes", "Authentication", "ToolingAccountSources.php")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(text.count(old), 1, old)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text.replace(old, new))
        return self.harness(custom)

    def test_each_control_matters(self):
        with open(EXPECTED, encoding="utf-8") as fh:
            expected = fh.read()
        mutations = {
            "no loopback": (f"[...{SELF}LOOPBACK, ...$sources]", "[...$sources]"),
            "sources ignored": (f"[...{SELF}LOOPBACK, ...$sources]", f"[...{SELF}LOOPBACK]"),
            "everyone allowed from anywhere": ("throw new Forbidden(", "return; throw new Forbidden("),
            "case-sensitive list": ("in_array(strtolower($name), array_map('strtolower', array_keys($accounts)), true)",
                                    "array_key_exists($name, $accounts)"),
            "typed name instead of stored": ("$name = $user ? $user->getUserName() : $data->getUsername();",
                                             "$name = $data->getUsername();"),
            "a missing address allowed": ("if ($ipAddress && $this->ipAddressUtil", "if (!$ipAddress || $this->ipAddressUtil"),
        }
        for name, (old, new) in mutations.items():
            with self.subTest(mutation=name):
                self.assertNotEqual(self.mutate(old, new), expected, f"the harness does not notice: {name}")


if __name__ == "__main__":
    unittest.main()
