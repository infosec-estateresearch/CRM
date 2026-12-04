"""First sign-in with a temporary password (Product Owner testing, 2026-12-04).

A restricted session (temporary password not yet changed) used to land on a native Home page whose requests the server
refused, with no guidance. The Home page now shows the platform's own Change Password dialog instead. These tests pin the
parts: the platform's own dialog is the one used (no password request or rule is written here), the Home controller falls
back to the platform's Home for everyone else, the server parameter, and the two navigation-bar reads a restricted session
may make.
"""

import itertools
import json
import os
import re
import shutil
import subprocess
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REFERENCE = os.environ.get("CRM_PLATFORM_REFERENCE", "")
HARNESS = os.path.join(os.path.dirname(__file__), "php", "account_state_harness.php")
CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


class TestFunnelFiles(unittest.TestCase):
    def test_home_is_routed_to_the_custom_controller(self):
        self.assertEqual(json.loads(read("custom", "Espo", "Custom", "Resources", "metadata", "clientDefs", "Home.json")),
                         {"controller": "custom:controllers/home"})

    def test_the_controller_shows_the_funnel_only_while_the_parameter_is_true(self):
        src = read("client", "custom", "src", "controllers", "home.js")
        self.assertIn("define('custom:controllers/home', ['controllers/home']", src)
        self.assertIn("getAppParam('passwordChangeRequired')", src)
        self.assertIn("custom:views/account-setup/index", src)
        # everyone else gets the platform's own Home page
        self.assertIn("Dep.prototype.actionIndex.call(this)", src)
        self.assertEqual(src.count("this.main("), 1)

    def test_the_view_uses_the_platforms_own_change_password_dialog_and_writes_no_password_logic(self):
        src = read("client", "custom", "src", "views", "account-setup", "index.js")
        self.assertIn("'views/modals/change-password'", src)
        self.assertIn("userId: this.getUser().id", src)
        self.assertIn("getBaseController().logout()", src)  # as the platform's own profile does after a change
        for forbidden in ("Ajax", "UserSecurity", "password:", "currentPassword", "putRequest", "postRequest", "fetch("):
            self.assertNotIn(forbidden, src, forbidden)

    def test_the_parameters_are_declared(self):
        params = json.loads(read("custom", "Espo", "Custom", "Resources", "metadata", "app", "appParams.json"))
        self.assertEqual(params["passwordChangeRequired"]["className"],
                         "Espo\\Custom\\Classes\\AppParams\\PasswordChangeRequired")
        self.assertEqual(params["auth2FARequired"]["className"],
                         "Espo\\Custom\\Classes\\AppParams\\AccountSetupRequired")

    def test_the_dialog_text_does_not_send_the_person_to_find_a_menu(self):
        text = read("custom", "Espo", "Custom", "Resources", "i18n", "en_US", "User.json")
        self.assertNotIn("Open your profile", text)

    def test_the_two_polls_are_allowed_and_nothing_else_of_notifications(self):
        src = read("custom", "Espo", "Custom", "Classes", "Security", "RestrictedSessionRoutes.php")
        self.assertIn("'GET /Notification/action/notReadCount'", src)
        self.assertIn("'GET /PopupNotification/action/grouped'", src)
        self.assertEqual(len(re.findall(r"'[A-Z]+ /(?:Popup)?Notification", src)), 2)


@unittest.skipUnless(bool(shutil.which("php")) and REFERENCE, "needs php and CRM_PLATFORM_REFERENCE")
class TestPasswordChangeParameter(unittest.TestCase):
    def outcomes(self):
        res = subprocess.run(["php", HARNESS, REFERENCE, CUSTOM], capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr[-800:])
        return dict(line.split("=", 1) for line in res.stdout.splitlines())

    def test_true_exactly_while_the_password_is_temporary(self):
        got = self.outcomes()
        for d, h, e, m in itertools.product([0, 1], repeat=4):
            self.assertEqual(got[f"pwparam.d{d}h{h}e{e}m{m}"], str(m), f"d{d}h{h}e{e}m{m}")


if __name__ == "__main__":
    unittest.main()
