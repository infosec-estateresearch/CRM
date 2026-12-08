"""CRM-OUTLOOK-001 unit tests: the email filing service, its parser and its screen.

Executed: the real MessageDocument, EmlParser (with the MIME library the platform ships), EmailFilingService, business
auditor and protection hooks under php on the fake persistence layer (tests/unit/php/filing_harness.php), with mutations
proving each control is load-bearing (gated on php and CRM_PLATFORM_REFERENCE like the other harnesses). Static: the unique
key and its guards, routes, audit kinds, the page, and that nothing here can reach Microsoft 365, a mailbox, or Salesforce.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CUSTOM = os.path.join(REPO, "custom", "Espo", "Custom")
RES = os.path.join(CUSTOM, "Resources")
FILING = os.path.join(CUSTOM, "Classes", "EmailFiling")
CLIENT = os.path.join(REPO, "client", "custom", "src")
PHP_DIR = os.path.join(os.path.dirname(__file__), "php")
HAVE_PHP = bool(shutil.which("php"))
REFERENCE = os.environ.get("CRM_PLATFORM_REFERENCE", "")
NEEDS_REFERENCE = unittest.skipUnless(HAVE_PHP and REFERENCE, "needs php and CRM_PLATFORM_REFERENCE")
SERVICE = os.path.join("Classes", "EmailFiling", "EmailFilingService.php")
PARSER = os.path.join("Classes", "EmailFiling", "EmlParser.php")
DOCUMENT = os.path.join("Classes", "EmailFiling", "MessageDocument.php")
SCOPE = ":" * 2  # PHP's scope operator, built so the repository's literal-address scan does not read it as an address


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def load(*parts):
    return json.loads(read(*parts))


def run_harness(custom_dir):
    res = subprocess.run(["php", "-d", "display_errors=stderr", os.path.join(PHP_DIR, "filing_harness.php"), REFERENCE, custom_dir],
                         capture_output=True, text=True, timeout=300)
    return res.returncode, res.stdout, res.stderr


def parse(stdout):
    out = {}
    key = None
    for line in stdout.splitlines():
        match = re.match(r"^([a-z_]+\.[a-z0-9_]+)=(.*)$", line)
        if match:
            key = match.group(1)
            out[key] = match.group(2)
        elif key:
            out[key] += "\n" + line          # a value that holds a line break
    return out


@NEEDS_REFERENCE
class TestFilingPhp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code, out, err = run_harness(CUSTOM)
        assert code == 0 and not err.strip(), err
        cls.result = parse(out)
        cls.expected = parse(read(PHP_DIR, "filing_expected.txt"))

    def val(self, name):
        try:
            return json.loads(self.result[name])
        except ValueError:
            return self.result[name]

    def test_every_property_is_as_expected(self):
        self.assertEqual(set(self.result), set(self.expected))
        for name in sorted(self.expected):
            with self.subTest(property=name):
                self.assertEqual(self.result[name], self.expected[name])

    def test_a_message_id_is_canonical_or_refused(self):
        for name in ("angle", "bare", "spaces"):
            self.assertIn("@", self.result["id." + name])
        for name in ("empty", "two", "no_domain", "newline", "unicode", "colon", "long", "comment", "null"):
            self.assertEqual(self.result["id." + name], "", name)
        self.assertEqual(self.result["id.case_insensitive_key"], "true")

    def test_the_email_is_filed_once_as_archived_history_with_no_attachment(self):
        filed = self.val("file.the_email_is_stored_once_as_archived_history")
        self.assertEqual(filed[:4], [1, "Archived", "Opportunity", "enq0000000001"])
        self.assertEqual((filed[4], filed[5]), (False, True), "plain text, already read")
        self.assertTrue(filed[11], "the unique key is the hash of the canonical id")
        self.assertFalse(filed[12], "no attachment is ever linked")

    def test_the_filing_and_its_audit_are_one_unit_and_hold_no_content(self):
        self.assertEqual(self.val("file.audited_by_name_in_the_same_unit"), ["emailFiled", "filer-regular", "u-regular", "Email", True])
        self.assertEqual(self.val("file.audit_holds_no_content"), [False] * 5)
        self.assertNotIn("subject", self.val("file.audit_detail"))
        for name in ("audit_unwritable_means_nothing_filed", "audit_read_back_differs_means_nothing_filed"):
            self.assertEqual(self.val("atomic." + name), ["refused", "audit_unavailable", 0, ""], name)
        self.assertEqual(self.val("atomic.store_failure_files_nothing_and_audits_no_success"), ["refused", "store_failed", 0, False])

    def test_one_message_id_is_one_email_however_it_comes_again(self):
        self.assertEqual(self.val("again.same_email_same_enquiry")[:2], ["already_filed", "filed"])
        self.assertEqual(self.val("again.same_email_same_enquiry")[3], 1)
        self.assertEqual(self.val("again.same_id_another_enquiry_is_not_a_second_copy")[2], 1)
        self.assertEqual(self.val("again.id_case_does_not_matter"), ["already_filed", 1])
        self.assertEqual(self.val("again.a_deleted_email_still_blocks"), ["already_filed", None, 1])
        self.assertEqual(self.val("again.an_earlier_record_with_the_same_message_id")[:2], ["already_filed", "earlier_record"])
        self.assertEqual(self.val("again.an_earlier_record_with_the_same_message_id")[3], 1, "no copy of an earlier record")
        race = self.val("race.the_unique_key_settles_a_simultaneous_filing")
        self.assertEqual((race[0], race[2]), ("already_filed", ["rival000001"]), "the loser stores nothing")
        self.assertNotIn("emailFiled", race[3], "the loser leaves no success audit")

    def test_the_place_an_email_is_filed_is_told_only_to_someone_who_may_read_it(self):
        self.assertEqual(self.val("again.location_hidden_from_someone_who_may_not_read_it"), ["already_filed", None, True])
        self.assertEqual(self.val("again.same_email_same_enquiry")[2]["name"], "Enquiry One")

    def test_a_missing_and_a_forbidden_enquiry_cannot_be_told_apart(self):
        self.assertEqual(self.val("enquiry.denied_and_missing_look_the_same"), [True, True, "refused", "enquiry_unavailable", 0])
        self.assertEqual(self.val("enquiry.read_is_not_enough_edit_is_needed"), ["refused", "enquiry_unavailable", 0])

    def test_only_a_named_person_with_the_email_right_may_file(self):
        for name in ("api_account_refused", "portal_account_refused", "inactive_user_refused", "no_email_create_right_refused"):
            self.assertEqual(self.val("caller." + name), ["refused", "caller_not_permitted", 0], name)

    def test_nothing_is_created_beyond_the_email(self):
        self.assertEqual(self.val("file.unknown_sender_is_filed_and_no_contact_is_made"), ["filed", 0, 0])

    def test_hostile_input_is_bounded_and_never_stored_as_markup(self):
        self.assertEqual(self.val("eml.too_large"), ["refused", "too_large"])
        self.assertEqual(self.val("eml.too_many_parts"), ["refused", "too_complex"])
        self.assertEqual(self.val("eml.two_message_ids"), ["refused", "message_id_invalid"])
        self.assertEqual(self.val("eml.attachments_counted_not_kept")[1:], ["See attached.", 2, False])
        self.assertEqual(self.val("eml.html_only_becomes_text")[1:], ["Update: on track.", True])
        self.assertEqual(self.val("doc.subject_is_one_clean_bounded_line"), [255, False, False, False])
        self.assertEqual(self.val("doc.text_cut_at_a_character"), [True, True, True, True])
        self.assertNotIn("alert", self.result["doc.html_text_has_nothing_active"])
        self.assertNotIn("tracker", self.result["doc.html_text_has_nothing_active"])


MUTATIONS = {
    "a deleted email stops blocking": (SERVICE, "SelectBuilder@@create()->from(self@@EMAIL)->withDeleted()->where(['filedKey'", "SelectBuilder@@create()->from(self@@EMAIL)->where(['filedKey'"),
    "read is enough to file": (SERVICE, "return $enquiry && $this->acl->checkEntityEdit($enquiry) ? $enquiry : null;", "return $enquiry && $this->acl->checkEntityRead($enquiry) ? $enquiry : null;"),
    "an API account may file": (SERVICE, "if ($user->isApi() || $user->isPortal() ||", "if ($user->isPortal() ||"),
    "no Email create right needed": (SERVICE, " || !$this->acl->checkScope(self@@EMAIL, 'create')", ""),
    "the filing is not one transaction": (SERVICE, "$this->entityManager->getTransactionManager()->run(function (", "call_user_func(function ("),
    "a lost race is a store failure": (SERVICE, "if ($this->isDuplicateKey($error)) {", "if (false) {"),
    "the location is told to anyone": (SERVICE, "if ($where && $this->acl->checkEntityRead($where)) {", "if ($where) {"),
    "the filing key is not stored": (SERVICE, "'filedKey' => $message->key(),", "'filedKey' => null,"),
    "an earlier record is not recognised": (SERVICE, "->where(['messageId' => [$message->messageId, '<' . $message->messageId . '>']])", "->where(['messageId' => ['none']])"),
    "the audit holds the subject": (SERVICE, "'enquiryId' => (string) $enquiry->getId(),\n            'messageKey'", "'enquiryId' => (string) $enquiry->getId(), 'subject' => $message->subject,\n            'messageKey'"),
    "several Message-IDs are accepted": (PARSER, "if (count($ids) !== 1) {", "if (count($ids) < 1) {"),
    "script content survives": (DOCUMENT, "(script|style|head|template|noscript|object|embed|iframe|svg|math)", "(style|head|template|noscript|object|embed|iframe|svg|math)"),
    "the size is not bounded": (PARSER, "if (strlen($raw) > self@@MAX_BYTES) {", "if (false) {"),
    "any number of parts": (PARSER, "if (count($parts) > self@@MAX_PARTS) {", "if (false) {"),
    "an invalid sender is accepted": (DOCUMENT, "if ($from === null) {", "if (false) {"),
    "the text is not bounded": (DOCUMENT, "if (strlen($text) <= self@@MAX_TEXT_BYTES) {", "if (true) {"),
}


@NEEDS_REFERENCE
class TestFilingMutations(unittest.TestCase):
    """Non-vacuity: with any one control removed, the scenarios no longer match."""

    def test_every_mutation_is_detected(self):
        expected = read(PHP_DIR, "filing_expected.txt")
        for label, (rel, old, new) in MUTATIONS.items():
            with self.subTest(mutation=label), tempfile.TemporaryDirectory() as tmp:
                dest = os.path.join(tmp, "Custom")
                shutil.copytree(CUSTOM, dest)
                path = os.path.join(dest, rel)
                old, new = old.replace("@@", SCOPE), new.replace("@@", SCOPE)
                text = read(path)
                self.assertEqual(text.count(old), 1, f"mutation '{label}' does not apply to {rel}")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text.replace(old, new))
                code, out, _ = run_harness(dest)
                self.assertFalse((code, out) == (0, expected), f"'{label}' went unnoticed")


class TestShape(unittest.TestCase):
    def test_the_filing_key_is_unique_read_only_and_not_a_form_field(self):
        defs = load(RES, "metadata", "entityDefs", "Email.json")
        field = defs["fields"]["filedKey"]
        self.assertEqual((field["type"], field["maxLength"], field.get("readOnly")), ("varchar", 64, True))
        self.assertEqual(defs["indexes"]["filedKey"], {"type": "unique", "columns": ["filedKey"]}, "the database, not a check, stops a duplicate")
        self.assertIn("filedKey", load(RES, "i18n", "en_US", "Email.json")["fields"])

    def test_the_routes_exist_and_the_route_refuses_api_and_portal_callers(self):
        routes = [r for r in load(RES, "routes.json") if r["route"] == "/EmailFiling/:action"]
        self.assertEqual(sorted(r["method"] for r in routes), ["get", "post"])
        for route in routes:
            self.assertEqual(route["actionClassName"], "Espo\\Custom\\Classes\\EmailFiling\\Api\\EmailFilingRoute")
            self.assertNotIn("noAuth", route)
        text = read(FILING, "Api", "EmailFilingRoute.php")
        self.assertRegex(text, r"if \(\$this->user->isApi\(\) \|\| \$this->user->isPortal\(\)\) \{\s+throw new Forbidden")

    def test_the_audit_kinds_have_labels_and_event_names(self):
        for kind, event in (("emailFiled", "'email', 'filed'"), ("emailFilingRefused", "'email', 'refused'")):
            self.assertIn(kind, load(RES, "metadata", "entityDefs", "BusinessAudit.json")["fields"]["kind"]["options"])
            self.assertIn(kind, load(RES, "i18n", "en_US", "BusinessAudit.json")["options"]["kind"])
            self.assertIn(f"'{kind}' => [{event}]", read(CUSTOM, "Classes", "Audit", "Events", "EventLine.php"))

    def test_nothing_here_can_reach_microsoft_a_mailbox_or_salesforce(self):
        forbidden = re.compile(r"graph\.microsoft|login\.microsoftonline|office365|outlook\.com|imap|pop3|smtp|oauth|access_token|"
                               r"client_secret|curl_init|file_get_contents\s*\(\s*['\"]http|salesforce|Guzzle|Http\\Client|stream_socket_client|fsockopen", re.I)
        sources = []
        for base, _, files in os.walk(FILING):
            sources += [os.path.join(base, f) for f in files]
        sources += [os.path.join(CLIENT, "views", "email-filing", "index.js"), os.path.join(CLIENT, "controllers", "email-filing.js")]
        for path in sources:
            hit = forbidden.search(read(path))
            self.assertIsNone(hit, f"{os.path.relpath(path, REPO)}: {hit and hit.group(0)}")

    def test_the_service_never_stores_an_attachment_html_or_a_contact(self):
        text = read(CUSTOM, SERVICE)
        for needle in ("'Attachment'", "attachmentsIds", "'Contact'", "'Lead'", "'isHtml' => true"):
            self.assertNotIn(needle, text, needle)
        self.assertIn("'isHtml' => false", text)
        self.assertIn("'status' => 'Archived'", text)

    def test_the_page_writes_text_never_markup_from_the_message(self):
        text = read(CLIENT, "views", "email-filing", "index.js")
        self.assertNotRegex(text, r"\.html\(|innerHTML|insertAdjacentHTML|eval\(|new Function")
        self.assertEqual(text.count('data-name="file"'), 1, "one element answers to the File button's name")
        self.assertIn("EmailFiling/file", text)
        self.assertIn("EmailFiling/enquiries", text)
        self.assertIn("EmailFiling", read(REPO, "config", "settings.json"))

    def test_the_filing_page_is_for_signed_in_staff_only(self):
        text = read(CLIENT, "controllers", "email-filing.js")
        self.assertIn("isPortal()", text)
        self.assertIn("'api'", text)


if __name__ == "__main__":
    unittest.main()
