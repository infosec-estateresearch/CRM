"""First sign-in with a temporary password (Product Owner testing, 2026-12-04).

A restricted session (temporary password not yet changed) used to land on a native Home page whose requests the server
refused, with no guidance. The Home page now shows the platform's own Change Password dialog instead. These tests pin the
parts: the platform's own dialog is the one used (no password request or rule is written here), the Home controller falls
back to the platform's Home for everyone else, the field it reads, and the two navigation-bar reads a restricted session
may make.
"""

import json
import os
import re
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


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
        self.assertIn("this.getUser().get('passwordChangeRequired') === true", src)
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

    def test_the_field_the_page_reads_is_the_server_set_read_only_flag(self):
        fields = json.loads(read("custom", "Espo", "Custom", "Resources", "metadata", "entityDefs", "User.json"))["fields"]
        self.assertIs(fields["passwordChangeRequired"]["readOnly"], True)
        self.assertEqual(fields["passwordChangeRequired"]["type"], "bool")
        params = json.loads(read("custom", "Espo", "Custom", "Resources", "metadata", "app", "appParams.json"))
        self.assertEqual(list(params), ["auth2FARequired"])

    def test_the_dialog_text_does_not_send_the_person_to_find_a_menu(self):
        text = read("custom", "Espo", "Custom", "Resources", "i18n", "en_US", "User.json")
        self.assertNotIn("Open your profile", text)

    def test_the_two_polls_are_allowed_and_nothing_else_of_notifications(self):
        src = read("custom", "Espo", "Custom", "Classes", "Security", "RestrictedSessionRoutes.php")
        self.assertIn("'GET /Notification/action/notReadCount'", src)
        self.assertIn("'GET /PopupNotification/action/grouped'", src)
        self.assertEqual(len(re.findall(r"'[A-Z]+ /(?:Popup)?Notification", src)), 2)


if __name__ == "__main__":
    unittest.main()
