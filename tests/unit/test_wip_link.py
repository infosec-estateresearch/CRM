"""CRM-WIP-LINK-001: the "Open WIP / Revenue" Account button.

No Node, browser or network here, so the handler is checked statically: the
metadata item, the client-code policy, the required elements, and a reference
model of the section 3.1 rules whose every rule must be visible in the handler
(a weakened handler is detected). JavaScript behaviour is NOT executed by this
suite; the operator's real-browser run asserts the behaviour table."""

import json
import os
import re
import shutil
import subprocess
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CLIENTDEFS = os.path.join(REPO, "custom", "Espo", "Custom", "Resources", "metadata", "clientDefs", "Account.json")
HANDLER_REL = "client/custom/src/handlers/account-open-wip.js"
# CRM-AUDIT adds one more handler: the Restore button on a business audit record of a deleted enquiry.
AUDIT_HANDLER_REL = "client/custom/src/handlers/audit-restore-enquiry.js"
HANDLER = os.path.join(REPO, HANDLER_REL)
BASE = "6e1766980e24d781d498727d4fe5db43cdeadbb7"

# The branches panel block, byte for byte.
# CRM-ACC-001A adds a contacts panel and unavailable-action settings beside it. CRM-UX-001 turns Select, Unlink and
# Remove off on the branches panel (decision D1 of the usability plan: a branch is made from the panel, an existing firm
# is attached by editing its Head Office, which the identity guard audits); Create stays, and presets the head office.
BASE_RELATIONSHIP_PANELS = '''        "branches": {
            "layout": "listForBranches",
            "create": true,
            "select": false,
            "selectDisabled": true,
            "unlinkDisabled": true,
            "removeDisabled": true
        }'''

ITEM_KEYS = {"name", "text", "handler", "actionFunction", "acl", "aclScope", "style"}
OPTIONAL_KEYS = {"iconClass", "configCheck"}
ALLOWED_PATHS = {
    "client/custom/src/handlers/account-open-wip.js",
    "custom/Espo/Custom/Resources/metadata/clientDefs/Account.json",
    "custom/Espo/Custom/Resources/i18n/en_US/Account.json",
    "scripts/deploy_custom.sh",
    "tests/unit/test_wip_link.py",
    "tests/unit/test_client_delivery.py",
    "tests/unit/test_scripts.py",
    "docs/BUILD.md",
    "docs/WIP-LINK.md",
}


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def strip_comments(js):
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$|(?<=[;{}\s])//[^\n]*$", "", js)


def check_metadata(doc, raw=None):
    """Problems with the Account clientDefs; [] when it is as the WO requires."""
    problems = []
    if raw is not None and BASE_RELATIONSHIP_PANELS not in raw:
        problems.append("relationshipPanels is not byte-identical to the base")
    # CRM-FG-001 adds bottomPanels: the one Group Members panel, and nothing else.
    if set(doc) != {"relationshipPanels", "menu", "removeDisabled", "massRemoveDisabled", "mergeDisabled",
                    "bottomPanels"}:
        problems.append(f"top-level keys: {sorted(doc)}")
    if doc.get("bottomPanels") != {"detail": [{"name": "groupMembers", "label": "Group Members",
                                               "view": "custom:views/account/panels/group-members", "index": 1.5}]}:
        problems.append("bottomPanels is not the Group Members panel")
    menu = doc.get("menu")
    if not isinstance(menu, dict) or set(menu) != {"detail"}:
        return problems + ["menu must be exactly {detail}"]
    detail = menu["detail"]
    if not isinstance(detail, dict) or set(detail) != {"buttons"}:
        return problems + ["menu.detail must be exactly {buttons}"]
    buttons = detail["buttons"]
    if not isinstance(buttons, list) or len(buttons) != 1:
        return problems + ["menu.detail.buttons must hold exactly one item"]
    item = buttons[0]
    keys = set(item)
    if not ITEM_KEYS <= keys or not keys <= ITEM_KEYS | OPTIONAL_KEYS:
        problems.append(f"item keys: {sorted(keys)}")
    for key, value in {"name": "openWip", "text": "Open WIP / Revenue", "actionFunction": "openWip",
                       "acl": "read", "aclScope": "Account", "style": "default",
                       "handler": "custom:handlers/account-open-wip",
                       # CRM-ACC-001A item 12: hidden for every user until the setting is set
                       "configCheck": "wipActionOffered"}.items():
        if item.get(key) != value:
            problems.append(f"item {key} is {item.get(key)!r}")
    for key in ("link", "url", "data"):
        if key in item:
            problems.append(f"item carries {key}")
    return problems


def handler_path_for(handler):
    """EspoCRM's rule: custom:<path> is client/custom/src/<path>.js."""
    assert handler.startswith("custom:")
    return os.path.join(REPO, "client", "custom", "src", handler[len("custom:"):] + ".js")


# ---- reference model of WO section 3.1 (checked statically against the handler) ----
ID_PATTERN = "^[A-Za-z0-9]+$"


def model_base(value):
    """The base the handler must accept (without trailing '/'), or None."""
    from urllib.parse import urlsplit
    if not isinstance(value, str) or not value:
        return None
    if "?" in value or "#" in value or "@" in value:
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    return value[:-1] if value.endswith("/") else value


def model_target(base, ident):
    from urllib.parse import quote
    b = model_base(base)
    if b is None or not isinstance(ident, str) or not re.match(ID_PATTERN, ident):
        return None
    return f"{b}/crm/firm/{quote(ident, safe='')}"


BEHAVIOUR_TABLE = [
    ("http://wip.example:8310", "ID1", "http://wip.example:8310/crm/firm/ID1"),
    ("https://wip.example/app/", "ID1", "https://wip.example/app/crm/firm/ID1"),
    (None, "ID1", None), ("", "ID1", None), (42, "ID1", None),
    ("javascript:alert(1)", "ID1", None), ("data:text/html,x", "ID1", None), ("ftp://wip.example", "ID1", None),
    ("http://user:pass@wip.example", "ID1", None), ("http://wip.example?x=1", "ID1", None),
    ("http://wip.example/#x", "ID1", None),
    ("http://wip.example", "", None), ("http://wip.example", "a/b", None), ("http://wip.example", "a b", None),
    ("http://wip.example", "../x", None),
]

# Every rule of the model and the handler text that implements it.
HANDLER_RULES = {
    "protocol http": r"url\.protocol\s*!==\s*'http:'",
    "protocol https": r"url\.protocol\s*!==\s*'https:'",
    "protocol is a conjunction (both required)": r"!==\s*'http:'\s*&&\s*url\.protocol\s*!==\s*'https:'",
    "host required": r"!url\.host",
    "user-info username": r"url\.username\s*!==\s*''",
    "user-info password": r"url\.password\s*!==\s*''",
    "query": r"url\.search\s*!==\s*''",
    "fragment": r"url\.hash\s*!==\s*''",
    "raw query/fragment text": r"value\.indexOf\('\?'\)\s*!==\s*-1\s*\|\|\s*value\.indexOf\('#'\)\s*!==\s*-1",
    "raw user-info text": r"value\.indexOf\('@'\)\s*!==\s*-1",
    "string base only": r"typeof value !== 'string'",
    "empty base": r"value === ''",
    "trailing slash stripped once": r"value\.charAt\(value\.length - 1\) === '/'",
    "id pattern": r"ID_PATTERN\s*=\s*/\^\[A-Za-z0-9\]\+\$/",
    "id tested": r"ID_PATTERN\.test\(id\)",
    "id string only": r"typeof id !== 'string'",
    "target path": r"base \+ '/crm/firm/' \+ encodeURIComponent\(id\)",
    "new tab, noopener, noreferrer": r"window\.open\(target, '_blank', 'noopener,noreferrer'\)",
    "not configured warning": r"The WIP link is not configured\.",
    "invalid base stops": r"if \(base === null\) \{\s*this\.warn\(NOT_CONFIGURED\);\s*return;",
    "invalid id stops": r"if \(id === null\) \{\s*this\.warn\(BAD_ID\);\s*return;",
    "failure isolated": r"\} catch \(e\) \{\s*this\.warn\(FAILED\);",
    "inputs": r"this\.view\.model\.id.*?this\.view\.getConfig\(\)\.get\('wipBaseUrl'\)",
}

POLICY = {
    "remote URL literal": r"""['"`]\s*(?:[a-z][a-z0-9+.-]*:)?//""",
    "any http(s) URL text": r"https?://",
    "eval": r"\beval\s*\(",
    "new Function": r"\bnew\s+Function\b",
    "document.write": r"document\s*\.\s*write",
    "innerHTML assignment": r"\b(?:inner|outer)HTML\b|insertAdjacentHTML",
    "network API": r"\bfetch\s*\(|XMLHttpRequest|\$\.ajax|Espo\.Ajax|sendBeacon|WebSocket|EventSource|importScripts",
    "storage API": r"localStorage|sessionStorage|indexedDB|document\s*\.\s*cookie|\.cookie\b|\bcaches\b",
    "import/export": r"(?m)^\s*(?:import|export)\b",
    "location navigation": r"\blocation\s*(?:\.|=)",
}
REQUIRED = {
    "AMD define": r"^define\(\[",
    "encodeURIComponent": r"encodeURIComponent",
    "http protocol check": r"'http:'",
    "https protocol check": r"'https:'",
    "noopener": r"noopener",
    "noreferrer": r"noreferrer",
    "openWip": r"prototype\.openWip\s*=\s*function",
    "returns the class": r"return Handler;",
}


def handler_problems(js):
    code = strip_comments(js)
    problems = []
    for name, pattern in POLICY.items():
        if re.search(pattern, code):
            problems.append(f"policy: {name}")
    for name, pattern in REQUIRED.items():
        if not re.search(pattern, code, flags=re.M):
            problems.append(f"required element missing: {name}")
    for name, pattern in HANDLER_RULES.items():
        if not re.search(pattern, code, flags=re.S):
            problems.append(f"rule not implemented: {name}")
    opens = re.findall(r"window\.open\(([^)]*)\)", code)
    if opens != ["target, '_blank', 'noopener,noreferrer'"]:
        problems.append(f"window.open calls: {opens}")
    if len(re.findall(r"'/crm/firm/'", code)) != 1:
        problems.append("the route literal must appear exactly once")
    literals = re.findall(r"""'([^'\n]*)'""", code)
    if [x for x in literals if x.startswith("/") and x not in ("/", "/crm/firm/")]:
        problems.append("a path literal other than /crm/firm/")
    return problems


class TestClientDefs(unittest.TestCase):
    def test_metadata_is_as_required(self):
        raw = read(CLIENTDEFS)
        self.assertEqual(check_metadata(json.loads(raw), raw), [])

    def test_relationship_panels_is_byte_identical(self):
        self.assertIn(BASE_RELATIONSHIP_PANELS, read(CLIENTDEFS))
        if shutil.which("git"):
            res = subprocess.run(["git", "-C", REPO, "show",
                                  f"{BASE}:custom/Espo/Custom/Resources/metadata/clientDefs/Account.json"],
                                 capture_output=True, text=True)
            if res.returncode == 0:  # the base commit is present in this checkout
                self.assertIn(BASE_RELATIONSHIP_PANELS, res.stdout)
                self.assertEqual(json.loads(res.stdout)["relationshipPanels"]["branches"],
                                 json.loads(read(CLIENTDEFS))["relationshipPanels"]["branches"])

    def test_handler_resolves_to_the_new_file(self):
        item = json.loads(read(CLIENTDEFS))["menu"]["detail"]["buttons"][0]
        self.assertEqual(handler_path_for(item["handler"]), HANDLER)
        self.assertTrue(os.path.isfile(HANDLER))

    def test_the_action_is_hidden_because_its_setting_is_absent(self):
        """CRM-ACC-001A item 12: configCheck (client/lib/original/espo-main.js checkActionAvailability)
        hides the item when the setting is falsy; no file of the product sets it."""
        item = json.loads(read(CLIENTDEFS))["menu"]["detail"]["buttons"][0]
        self.assertEqual(item["configCheck"], "wipActionOffered")
        for rel in ("config/settings.json", "config/release-settings.json"):
            with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
                self.assertNotIn("wipActionOffered", fh.read())
        doc = json.loads(read(CLIENTDEFS))
        del doc["menu"]["detail"]["buttons"][0]["configCheck"]
        self.assertNotEqual(check_metadata(doc), [])  # offering it again is detected

    def test_item_carries_no_url(self):
        text = read(CLIENTDEFS)
        self.assertNotRegex(text, r"https?:|//")

    # non-vacuity of the metadata check (e)
    def test_removing_the_item_is_detected(self):
        doc = json.loads(read(CLIENTDEFS))
        del doc["menu"]
        self.assertNotEqual(check_metadata(doc), [])
        doc = json.loads(read(CLIENTDEFS))
        doc["menu"]["detail"]["buttons"] = []
        self.assertNotEqual(check_metadata(doc), [])

    def test_a_changed_or_extended_item_is_detected(self):
        for mutate in (lambda i: i.update(link="x"), lambda i: i.update(url="x"),
                       lambda i: i.update(acl="edit"), lambda i: i.update(aclScope="Contact"),
                       lambda i: i.update(handler="custom:handlers/other"),
                       lambda i: i.update(data={"url": "x"}), lambda i: i.pop("acl"),
                       lambda i: i.update(actionFunction="other")):
            doc = json.loads(read(CLIENTDEFS))
            mutate(doc["menu"]["detail"]["buttons"][0])
            self.assertNotEqual(check_metadata(doc), [], mutate)
        doc = json.loads(read(CLIENTDEFS))
        doc["menu"]["detail"]["buttons"].append(dict(doc["menu"]["detail"]["buttons"][0]))
        self.assertNotEqual(check_metadata(doc), [])

    def test_a_changed_relationship_panels_text_is_detected(self):
        raw = read(CLIENTDEFS).replace('"selectDisabled": true', '"selectDisabled": false')
        self.assertNotEqual(check_metadata(json.loads(raw), raw), [])


# CRM-IDINT-001 (3.9): the scope guard measures the delivery it was written to
# protect (CRM-WIP-LINK-001, from BASE to its last commit), not "BASE to whatever
# is checked out", which failed on every later change outside that order's list.
# Later orders are bounded by their own work orders.
DELIVERY_HEAD = "5c56fcd8c1fe7b6257e11aae2276ce0878f9be20"


def delivery_changed_paths(repo, base, head):
    """Paths changed between two commits, or None when git or either commit is absent."""
    if not shutil.which("git"):
        return None
    res = subprocess.run(["git", "-C", repo, "diff", "--name-only", base, head],
                         capture_output=True, text=True)
    if res.returncode != 0:
        return None
    return set(res.stdout.split())


class TestDiffScope(unittest.TestCase):
    def changed_paths(self):
        return delivery_changed_paths(REPO, BASE, DELIVERY_HEAD)

    def test_only_allowlisted_paths_changed_and_no_php_added(self):
        paths = self.changed_paths()
        if paths is None:  # no Git metadata (an export): the PHP check below still runs
            paths = set()
        self.assertEqual(sorted(paths - ALLOWED_PATHS), [])
        self.assertFalse([p for p in paths if p.endswith(".php")])

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_the_guard_still_detects_an_out_of_scope_change_in_the_delivery(self):
        """Same function, a throw-away repository: a delivery that touches a path outside
        the allowlist, or adds PHP, is reported; later commits are not part of it."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                res = subprocess.run(["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                      "-c", "commit.gpgsign=false", *args], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stderr)
                return res.stdout.strip()

            def write(rel, text):
                path = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)

            git("init", "-q")
            write("README.md", "base\n")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            base = git("rev-parse", "HEAD")
            write("docs/WIP-LINK.md", "in scope\n")
            write("custom/Espo/Custom/Hooks/X.php", "<?php\n")
            git("add", "-A")
            git("commit", "-q", "-m", "delivery")
            head = git("rev-parse", "HEAD")
            write("deploy/later.txt", "a later order\n")
            git("add", "-A")
            git("commit", "-q", "-m", "later")
            later = git("rev-parse", "HEAD")

            paths = delivery_changed_paths(tmp, base, head)
            self.assertEqual(sorted(paths - ALLOWED_PATHS), ["custom/Espo/Custom/Hooks/X.php"])
            self.assertTrue([p for p in paths if p.endswith(".php")])
            # A later commit is outside the delivery and is not measured against this list.
            self.assertEqual(delivery_changed_paths(tmp, base, later) - paths, {"deploy/later.txt"})
            self.assertEqual(delivery_changed_paths(tmp, base, head), paths)
            # An unknown commit is not silently treated as "nothing changed" by the helper.
            self.assertIsNone(delivery_changed_paths(tmp, base, "0" * 40))

    def test_no_php_or_other_asset_under_client(self):
        found = []
        for root, _, files in os.walk(os.path.join(REPO, "client")):
            found += [os.path.relpath(os.path.join(root, f), REPO) for f in files]
        # CRM-FG-001 adds one view: the Group Members panel of a firm.
        # CRM-UX-001 adds the contact's Firms field view.
        self.assertEqual(sorted(found), sorted([HANDLER_REL, AUDIT_HANDLER_REL,
                                                "client/custom/src/views/account/panels/group-members.js",
                                                "client/custom/src/views/contact/fields/accounts.js",
                                                # ... and the group's Members panel (add many firms).
                                                "client/custom/src/views/firm-group/panels/members.js",
                                                # CRM-SYNC-001: the administrator-only Salesforce Sync page.
                                                "client/custom/src/controllers/salesforce-sync.js",
                                                "client/custom/src/views/salesforce-sync/index.js",
                                                # CRM-OUTLOOK-001: the signed-in staff "File email" page.
                                                "client/custom/src/controllers/email-filing.js",
                                                "client/custom/src/views/email-filing/index.js",
                                                # CRM-INT-001: first sign-in shows the platform's own Change Password dialog.
                                                "client/custom/src/controllers/home.js",
                                                "client/custom/src/views/account-setup/index.js",
                                                # CRM-RPT-001: the signed-in staff Reports page.
                                                "client/custom/src/controllers/reports.js",
                                                "client/custom/src/views/reports/index.js"]))

    def test_the_allowlist_check_detects_a_stray_file(self):
        self.assertNotEqual(sorted({"custom/Espo/Custom/Hooks/X.php"} - ALLOWED_PATHS), [])


class TestHandlerPolicy(unittest.TestCase):
    def test_handler_meets_policy_and_rules(self):
        self.assertEqual(handler_problems(read(HANDLER)), [])

    def test_handler_is_amd_without_import_export(self):
        js = read(HANDLER)
        self.assertTrue(js.lstrip().startswith("define(["))
        self.assertNotRegex(js, r"(?m)^\s*(import|export)\b")

    def test_no_url_or_host_anywhere_in_the_new_files(self):
        for path in (HANDLER, CLIENTDEFS):
            self.assertNotRegex(read(path), r"https?://|\b\d{1,3}(?:\.\d{1,3}){3}\b", path)

    MUTATIONS = {
        "drop the protocol check": lambda s: s.replace("url.protocol !== 'http:' && url.protocol !== 'https:'", "false"),
        "allow any protocol via ||": lambda s: s.replace("url.protocol !== 'http:' && url.protocol", "url.protocol !== 'http:' || url.protocol"),
        "drop the user-info check": lambda s: s.replace("url.username !== '' || url.password !== ''", "false"),
        "drop the password check": lambda s: s.replace(" || url.password !== ''", ""),
        "drop the query check": lambda s: s.replace("url.search !== '' || url.hash !== ''", "url.hash !== ''"),
        "drop the fragment check": lambda s: s.replace("url.search !== '' || url.hash !== ''", "url.search !== ''"),
        "drop the raw query/fragment check": lambda s: s.replace("value.indexOf('?') !== -1 || value.indexOf('#') !== -1", "false"),
        "drop encodeURIComponent": lambda s: s.replace("encodeURIComponent(id)", "id"),
        "drop noopener": lambda s: s.replace("'noopener,noreferrer'", "''"),
        "drop noreferrer": lambda s: s.replace("noopener,noreferrer", "noopener"),
        "hard-code a host": lambda s: s.replace("var target = base +", "var target = 'wip.example' +"),
        "fallback host": lambda s: s.replace("if (base === null) {\n                this.warn(NOT_CONFIGURED);\n\n                return;\n            }",
                                            "if (base === null) {\n                base = 'wip.example';\n            }"),
        "drop the id check": lambda s: s.replace("!ID_PATTERN.test(id)", "false"),
        "loosen the id pattern": lambda s: s.replace("/^[A-Za-z0-9]+$/", "/^.+$/"),
        "drop the host check": lambda s: s.replace("!url.host || !url.hostname", "false"),
        "no longer isolate failures": lambda s: s.replace("this.warn(FAILED);", "throw e;"),
        "remote URL literal": lambda s: s.replace("var ID_PATTERN", "var X = 'https://x.example';\n    var ID_PATTERN"),
        "network request": lambda s: s.replace("var target =", "fetch('x'); var target ="),
        "storage": lambda s: s.replace("var target =", "localStorage.setItem('a', id); var target ="),
        "innerHTML": lambda s: s.replace("var target =", "document.body.innerHTML = id; var target ="),
        "eval": lambda s: s.replace("var target =", "eval(id); var target ="),
        "second window.open": lambda s: s.replace("var target =", "window.open(id); var target ="),
        "second route literal": lambda s: s.replace("encodeURIComponent(id);", "encodeURIComponent(id) + '/crm/firm/';"),
    }

    def test_every_mutation_of_the_handler_is_detected(self):
        original = read(HANDLER)
        self.assertEqual(handler_problems(original), [])
        for name, mutate in self.MUTATIONS.items():
            with self.subTest(mutation=name):
                mutated = mutate(original)
                self.assertNotEqual(mutated, original, "the mutation did not apply")
                self.assertNotEqual(handler_problems(mutated), [], f"not detected: {name}")


class TestReferenceModel(unittest.TestCase):
    def test_behaviour_table(self):
        for base, ident, want in BEHAVIOUR_TABLE:
            with self.subTest(base=base, ident=ident):
                self.assertEqual(model_target(base, ident), want)

    def test_encoding_of_an_id_cannot_inject_a_path(self):
        self.assertIsNone(model_target("http://wip.example", "a/b"))
        self.assertIsNone(model_target("http://wip.example", "a?b"))

    def test_the_handler_id_pattern_is_the_models(self):
        m = re.search(r"ID_PATTERN\s*=\s*/(.*)/;", read(HANDLER))
        self.assertEqual(m.group(1), ID_PATTERN)

    def test_the_handler_names_every_row_of_the_behaviour_table_rule(self):
        # Each rejection class of the table maps to a rule that the handler carries.
        needed = {"javascript:/data:/ftp:": "protocol is a conjunction (both required)",
                  "user:pass@": "user-info username", "?x=1": "query", "#x": "fragment",
                  "missing/empty/non-string": "string base only", "empty id": "id pattern"}
        code = strip_comments(read(HANDLER))
        for row, rule in needed.items():
            with self.subTest(row=row):
                self.assertRegex(code, HANDLER_RULES[rule])


# CRM-WIP-LINK-001R2: the written rule is "wipBaseUrl is rejected if it contains '@' anywhere
# (user-info or otherwise), a query or a fragment; a path prefix without '@' is allowed".
AT_SIGN_ROWS = [
    ("http://user:pass@wip.example", "user-info with a password"),
    ("http://user@wip.example", "user-info without a password"),
    ("http://@wip.example", "empty user-info"),
    ("http://wip.example@evil.example", "'@' that turns the host into user-info"),
    ("http://wip.example:8310@", "'@' at the end of the authority"),
    ("http://wip.example/app@v2", "'@' in a path prefix"),
    ("https://wip.example/a/@b/", "'@' in a path segment"),
    ("http://wip.example/app@v2?x=1", "'@' in the path with a query"),
    ("http://wip.example/app@v2#x", "'@' in the path with a fragment"),
    ("http://wip.example/app%40v2@", "encoded and raw '@'"),
]


class TestAtSignRule(unittest.TestCase):
    def test_every_at_sign_row_is_rejected_by_the_reference_model(self):
        for base, why in AT_SIGN_ROWS:
            with self.subTest(base=base, why=why):
                self.assertIsNone(model_base(base))
                self.assertIsNone(model_target(base, "ID1"))

    def test_a_path_prefix_without_at_sign_is_still_accepted(self):
        self.assertEqual(model_target("https://wip.example/app/v2/", "ID1"), "https://wip.example/app/v2/crm/firm/ID1")
        self.assertEqual(model_target("http://wip.example:8310/a-b_c", "ID1"), "http://wip.example:8310/a-b_c/crm/firm/ID1")

    def test_query_and_fragment_are_still_rejected(self):
        for base in ("http://wip.example/app?x=1", "http://wip.example/app#x", "http://wip.example?", "http://wip.example#"):
            with self.subTest(base=base):
                self.assertIsNone(model_base(base))

    def test_the_handler_rejects_an_at_sign_anywhere(self):
        code = strip_comments(read(HANDLER))
        self.assertRegex(code, HANDLER_RULES["raw user-info text"])
        # the check is on the whole raw value and returns null (not a warning or a partial strip)
        self.assertRegex(code, r"if \(value\.indexOf\('@'\) !== -1\) \{\s*return null;\s*\}")

    def test_deleting_the_handlers_at_sign_check_is_detected(self):
        original = read(HANDLER)
        self.assertEqual(handler_problems(original), [])
        for name, mutated in (
            ("check removed", original.replace("value.indexOf('@') !== -1", "false")),
            ("check limited to user-info", original.replace("value.indexOf('@') !== -1", "url.username !== ''")),
        ):
            with self.subTest(mutation=name):
                self.assertNotEqual(mutated, original, "the mutation did not apply")
                self.assertNotEqual(handler_problems(mutated), [], name)


if __name__ == "__main__":
    unittest.main()
