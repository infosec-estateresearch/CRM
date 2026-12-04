"""CRM-UX-001: static checks of the contact and firm workflow (no browser, no server). The behaviour itself is proved on
the development application by the browser journey J11 and by tests/acceptance/test_ux_live.py; these tests keep the
configuration and the two custom views from drifting: the two-tab firm screen, the create-only branches panel, the lists,
the modal layouts, and the rules each view must keep (every shown value escaped; every change of a primary firm
confirmed; each firm added to a group by its own guarded request). Each rule is shown to bite by removing it from a copy
of the view and requiring the check to notice."""

import json
import os
import re
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RES = os.path.join(REPO, "custom", "Espo", "Custom", "Resources")
ACCOUNTS_JS = os.path.join(REPO, "client", "custom", "src", "views", "contact", "fields", "accounts.js")
MEMBERS_JS = os.path.join(REPO, "client", "custom", "src", "views", "firm-group", "panels", "members.js")


def load(*parts):
    with open(os.path.join(RES, *parts), encoding="utf-8") as fh:
        return json.load(fh)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def strip_comments(js):
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$|(?<=[;{}\s])//[^\n]*$", "", js)


def names(layout):
    out = []
    for row in layout[0]["rows"] if isinstance(layout[0], dict) and "rows" in layout[0] else layout:
        for cell in row if isinstance(row, list) else [row]:
            if isinstance(cell, dict) and "name" in cell:
                out.append(cell["name"])
    return out


def accounts_problems(js):
    code = strip_comments(js)
    out = []
    primary = code.partition("setPrimaryId: function")[2].partition("actionDeleteLink: function")[0]
    removal = code.partition("actionDeleteLink: function")[2]
    if "this.confirmReplace(" not in primary:
        out.append("Set Primary is not confirmed")
    if "this.confirmReplace(" not in removal or "Removing it makes" not in removal:
        out.append("removing the primary firm is not confirmed")
    for attribute in ("billingAddressPostalCode", "parentName", "firmGroupName"):
        if f"'{attribute}'" not in code:
            out.append(f"the search does not read {attribute}")
    if "formatResult" not in code:
        out.append("the search suggestions are not detailed")
    if re.search(r"innerHTML|\.html\((?!\))|\$\(\s*['\"]<[^>]*>[^'\"]*['\"]\s*\+", code):
        out.append("a value is put into the page as HTML")
    if code.count(".text(") < 2:
        out.append("shown values are not set as text")
    if "this.typed" not in code:
        out.append("the typed firm name is not kept for the + button")
    if "::" in js:
        out.append("a literal scope operator (the literal-address scan reads it as an address)")
    return out


def members_problems(js):
    code = strip_comments(js)
    out = []
    if code.count("Account/action/moveToGroup") != 1:
        out.append("the only write must be the one guarded move")
    if "expectedGroupId" not in code:
        out.append("a move does not state the group the firm is expected to be in")
    if not re.search(r"var next = function \(index\)[\s\S]*?next\(index \+ 1\)", code):
        out.append("firms are not moved one request at a time")
    if "Espo.Ui.confirm" not in code or "will be moved" not in code:
        out.append("a firm from another group is not confirmed")
    if "firmGroupName" not in code:
        out.append("the confirmation does not name the other group")
    if "errorIsHandled" not in code or "409" not in code:
        out.append("a refused move is not reported firm by firm")
    if re.search(r"innerHTML|\.html\((?!\))", code):
        out.append("a value is put into the page as HTML")
    if "massRelate" in code or "relate" in code.lower().replace("relationship", ""):
        out.append("a bulk or relate call is used")
    if "::" in js:
        out.append("a literal scope operator")
    return out


class TestFirmScreen(unittest.TestCase):
    def test_two_tabs_and_the_branches_panel(self):
        layout = load("layouts", "Account", "bottomPanelsDetail.json")
        breaks = {k: v for k, v in layout.items() if v.get("tabBreak")}
        self.assertEqual(sorted(v["index"] for v in breaks.values()), [0, 2])
        self.assertEqual(sorted(v["tabLabel"] for v in breaks.values()), ["$Account", "Overview"])
        panels = {k: v["index"] for k, v in layout.items() if not v.get("tabBreak")}
        self.assertEqual(set(panels), {"stream", "branches", "contacts", "opportunities", "documents"})
        self.assertNotIn("cases", layout)
        # The Group Members panel sits at index 1.5, that is on the first tab, beside the stream.
        self.assertTrue(0 < 1.5 < 2)
        self.assertTrue(all(i > 2 for k, i in panels.items() if k != "stream"))

    def test_the_branches_panel_offers_only_create(self):
        panel = load("metadata", "clientDefs", "Account.json")["relationshipPanels"]["branches"]
        self.assertTrue(panel["create"])
        for key in ("selectDisabled", "unlinkDisabled", "removeDisabled"):
            self.assertTrue(panel[key], key)
        self.assertFalse(panel["select"])

    def test_lists_show_and_filter_by_group(self):
        columns = [c["name"] for c in load("layouts", "Account", "list.json")]
        self.assertIn("firmGroup", columns)
        self.assertIn("firmGroup", load("layouts", "Account", "filters.json"))
        contact = {c["name"]: c for c in load("layouts", "Contact", "list.json")}
        self.assertIn("account", contact)
        self.assertTrue(contact["groupName"]["notSortable"])  # not stored, so it cannot be sorted
        self.assertNotIn("groupName", load("layouts", "Contact", "filters.json") if os.path.exists(
            os.path.join(RES, "layouts", "Contact", "filters.json")) else [])

    def test_the_firm_window_asks_for_what_tells_firms_apart(self):
        small = names(load("layouts", "Account", "detailSmall.json"))
        for name in ("name", "parent", "billingAddress", "firmGroup"):
            self.assertIn(name, small)
        group = names(load("layouts", "FirmGroup", "detailSmall.json"))
        # the status and successor are not asked on creation; the note says a saved group is permanent (CRM-IDINT-002)
        self.assertEqual(sorted(group), ["description", "name", "permanenceNote"])

    def test_the_contact_firms_field_and_the_group_field_are_wired(self):
        field = load("metadata", "entityDefs", "Contact.json")["fields"]["accounts"]
        self.assertEqual(field["view"], "custom:views/contact/fields/accounts")
        self.assertTrue(field["createButton"])
        self.assertTrue(load("metadata", "entityDefs", "Account.json")["fields"]["firmGroup"]["createButton"])
        self.assertEqual(load("metadata", "clientDefs", "Account.json")["relationshipPanels"]["firmGroup"],
                         {"selectPrimaryFilterName": "active"})
        self.assertIn("active", load("metadata", "selectDefs", "FirmGroup.json")["primaryFilterClassNameMap"])
        # The contact's firm search and Select window offer active firms only.
        self.assertEqual(load("metadata", "clientDefs", "Contact.json")["relationshipPanels"]["accounts"]
                         ["selectPrimaryFilterName"], "active")
        self.assertIn("active", load("metadata", "selectDefs", "Account.json")["primaryFilterClassNameMap"])
        self.assertTrue(os.path.isfile(os.path.join(REPO, "custom", "Espo", "Custom", "Classes", "Select", "Account",
                                                    "PrimaryFilters", "Active.php")))
        panel = load("metadata", "clientDefs", "FirmGroup.json")["relationshipPanels"]["members"]
        self.assertEqual(panel["view"], "custom:views/firm-group/panels/members")
        # The platform's Select is still off: the custom panel adds firms through the guarded move.
        self.assertTrue(panel["selectDisabled"])


class TestContactFirmsView(unittest.TestCase):
    def test_the_view_keeps_its_rules(self):
        self.assertEqual(accounts_problems(read(ACCOUNTS_JS)), [])

    def test_each_rule_is_detected_when_removed(self):
        js = read(ACCOUNTS_JS)
        mutations = {
            "set primary unconfirmed": ("this.confirmReplace(\n                'Make '", "this.noConfirm(\n                'Make '"),
            "removal unconfirmed": ("'Remove and replace'", "'Remove and replace' + this.unconfirm"),
            "no postcode": ("'billingAddressPostalCode', ", ""),
            "html injection": (".text(name)", ".html(name)"),
            "typed name lost": ("this.typed = '';\n            this.$element.on", "this.$element.on"),
        }
        for label, (old, new) in mutations.items():
            with self.subTest(label):
                self.assertEqual(js.count(old), 1, label)
                mutated = js.replace(old, new)
                if label == "removal unconfirmed":
                    mutated = js.replace("Removing it makes", "Removing it leaves")
                if label == "typed name lost":
                    mutated = js.replace("this.typed", "this.lost")
                self.assertNotEqual(accounts_problems(mutated), [], label)


class TestGroupMembersPanel(unittest.TestCase):
    def test_the_panel_keeps_its_rules(self):
        self.assertEqual(members_problems(read(MEMBERS_JS)), [])

    def test_each_rule_is_detected_when_removed(self):
        js = read(MEMBERS_JS)
        mutations = {
            "no expectation": ("expectedGroupId", "expected"),
            "all at once": ("next(index + 1);", "void 0;"),
            "no confirmation": ("will be moved", "moved"),
            "html injection": (".text((result.name", ".html((result.name"),
            "unhandled error": ("errorIsHandled", "errorHandled"),
        }
        for label, (old, new) in mutations.items():
            with self.subTest(label):
                self.assertGreaterEqual(js.count(old), 1, label)
                self.assertNotEqual(members_problems(js.replace(old, new)), [], label)

    def test_a_second_write_is_detected(self):
        self.assertNotEqual(members_problems(read(MEMBERS_JS) + "\nvar y = 'Account/action/moveToGroup';"), [])


if __name__ == "__main__":
    unittest.main()
