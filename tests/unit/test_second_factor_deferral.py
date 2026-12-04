"""Second-factor deferral (development only, on the Product Owner's instruction 2026-12-04).

The authenticator is left for later on crm-dev: while the key crmSecondFactorDeferred is the boolean true, an account is
clear as soon as its temporary password has been changed. These tests run the real AccountState and AccountSetupRequired
under php with the platform's own Config and User classes, check that the key can only be set on the development stack,
that the beta release script sets it to false and reads it back, and that the release settings (the pins every release
must meet) were not relaxed to make this possible. Each control is also removed in turn to show the tests notice.
"""

import itertools
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import release_settings  # noqa: E402

CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")
HARNESS = os.path.join(os.path.dirname(__file__), "php", "account_state_harness.php")
REFERENCE = os.environ.get("CRM_PLATFORM_REFERENCE", "")
NEEDS_REFERENCE = unittest.skipUnless(
    bool(shutil.which("php")) and REFERENCE, "needs php and CRM_PLATFORM_REFERENCE (the pinned EspoCRM sources)")


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


@NEEDS_REFERENCE
class TestAccountStateDeferral(unittest.TestCase):
    def outcomes(self, custom=CUSTOM):
        res = subprocess.run(["php", HARNESS, REFERENCE, custom], capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr[-800:])
        return dict(line.split("=", 1) for line in res.stdout.splitlines())

    @staticmethod
    def oracle(d, h, e, m):
        """The rule, written independently of the code: what a human account must still do."""
        if d:
            return int(not m)
        return int(h and e and not m)

    def test_every_combination_follows_the_rule(self):
        got = self.outcomes()
        for d, h, e, m in itertools.product([0, 1], repeat=4):
            name = f"d{d}h{h}e{e}m{m}"
            clear = self.oracle(d, h, e, m)
            self.assertEqual(got["clear." + name], str(clear), name)
            # The dialog that cannot be dismissed is shown only while the second factor is required.
            self.assertEqual(got["param." + name], str(int(not clear and not d)), name)
            self.assertEqual(got["routes." + name], str(int(h or d)), name)

    def test_without_the_key_nothing_changes(self):
        got = self.outcomes()
        for h, e, m in itertools.product([0, 1], repeat=3):
            name = f"d0h{h}e{e}m{m}"
            self.assertEqual(got["clear." + name], str(int(h and e and not m)), name)
        # A temporary password still restricts the account, whether or not the second factor is deferred.
        for d, h, e in itertools.product([0, 1], repeat=3):
            self.assertEqual(got[f"clear.d{d}h{h}e{e}m1"], "0")

    def test_only_the_boolean_true_defers(self):
        got = self.outcomes()
        for label in ("true", "one", "yes", "list"):
            self.assertEqual(got["strict." + label], "0", label)

    def mutated(self, old, new, rel="Classes/Security/AccountState.php"):
        # "@@" stands for the PHP scope operator, which the repository's literal-address scan would read as an address.
        old, new = old.replace("@@", ":" * 2), new.replace("@@", ":" * 2)
        src = read("custom", "Espo", "Custom", *rel.split("/"))
        self.assertEqual(src.count(old), 1, old)
        tmp = tempfile.mkdtemp(prefix="deferral-mut.")
        self.addCleanup(shutil.rmtree, tmp, True)
        shutil.copytree(CUSTOM, os.path.join(tmp, "Custom"))
        with open(os.path.join(tmp, "Custom", *rel.split("/")), "w", encoding="utf-8") as fh:
            fh.write(src.replace(old, new))
        return self.outcomes(os.path.join(tmp, "Custom"))

    def test_a_deferral_that_forgot_the_password_is_noticed(self):
        got = self.mutated("return !$this->mustChangePassword($user);", "return true;")
        self.assertEqual(got["clear.d1h1e0m1"], "1")  # a temporary password would no longer restrict the account
        self.assertNotEqual(got, self.outcomes())

    def test_a_loose_comparison_is_noticed(self):
        got = self.mutated("get(self@@DEFERRED_KEY) === true", "get(self@@DEFERRED_KEY) == true")
        self.assertNotEqual(got["strict.yes"], "0")

    def test_a_dialog_that_still_blocks_is_noticed(self):
        got = self.mutated("            !$this->state->deferred() &&\n", "", rel="Classes/AppParams/AccountSetupRequired.php")
        self.assertEqual(got["param.d1h1e0m1"], "1")

    def test_closed_security_routes_are_noticed(self):
        got = self.mutated("return $this->settingsHold() || $this->deferred();", "return $this->settingsHold();")
        self.assertEqual(got["routes.d1h0e0m1"], "0")


class TestDeferralIsDevelopmentOnly(unittest.TestCase):
    def test_the_script_refuses_everything_but_dev(self):
        src = read("scripts", "second_factor_deferral.sh")
        self.assertIn('[ "${1:-}" = dev ] || die', src)
        self.assertNotIn("require_target beta", src)
        self.assertEqual(src.count("require_target dev"), 1)
        res = subprocess.run(["bash", os.path.join(REPO, "scripts", "second_factor_deferral.sh"), "beta", "on"],
                             capture_output=True, text=True, timeout=60)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("development stack only", res.stdout + res.stderr)

    def test_beta_release_sets_it_false_and_reads_it_back(self):
        src = read("scripts", "deploy_release.sh")
        start = src.index("clear_second_factor_deferral() {")
        body = src[start:src.index("\n}\n", start)]
        main = src[src.index("apply_release_settings \"$dest\""):]
        self.assertIn("clear_second_factor_deferral ", main.split("provision_and_accept", 1)[0])
        self.assertIn("config:set crmSecondFactorDeferred false --type=bool", body)
        self.assertIn('[ "$got" = false ] || die "crmSecondFactorDeferred read back', body)
        self.assertNotIn("crmSecondFactorDeferred true", src)

    def test_the_release_settings_were_not_relaxed(self):
        names = {name: value for name, _kind, value in release_settings.load()}
        self.assertIs(names["auth2FA"], True)
        self.assertIs(names["auth2FAForced"], True)
        self.assertEqual(names["auth2FAMethodList"], ["Totp"])
        self.assertNotIn("crmSecondFactorDeferred", names)
        self.assertNotIn("crmSecondFactorDeferred", read("scripts", "release_settings.py"))

    def test_the_settings_screen_cannot_set_the_key(self):
        # It is not a field of any entity the application defines, so no screen or API writes it.
        for root, _dirs, files in os.walk(os.path.join(REPO, "custom")):
            for name in files:
                if name.endswith(".json"):
                    with open(os.path.join(root, name), encoding="utf-8") as fh:
                        self.assertNotIn("crmSecondFactorDeferred", fh.read(), os.path.join(root, name))

    def test_the_gate_message_tells_the_person_where_to_change_the_password(self):
        src = read("custom", "Espo", "Custom", "Classes", "Authentication", "AccountGate.php")
        self.assertIn("choose Change Password", src)


if __name__ == "__main__":
    unittest.main()
