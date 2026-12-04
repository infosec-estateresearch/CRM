"""Live acceptance tests for CRM-OUTLOOK-001 (filing an email against an enquiry). Synthetic .eml text only; run against crm-dev:

    export CRM_BASE_URL=http://<CRM_BIND_IP>:8180
    export CRM_TOOL_USERNAME=er-tooling  CRM_TOOL_SECRET_FILE=...      # never stored
    python3 -I -B -m unittest discover -s tests/acceptance -p test_email_filing_live.py -v

Skipped unless the three variables are set. Nothing here touches Microsoft 365, a mailbox or Salesforce: the messages are
text made in this file. Filed emails stay (an archived email is history); they, and the firms, contacts and enquiries made
here, are named acc-ef-*. The accounts made here end deactivated.

What it proves, as both user types (a standard user and an administrator) on the real application:
  E1  a message is filed once against an enquiry the person may edit; it is archived, plain, attributed to them, audited,
      and shows in the history of the enquiry, its firm and the contact whose address is on it
  E2  an unknown sender is filed and no contact, lead or firm is created; an attachment is counted and not stored; HTML
      is stored as text with nothing active
  E3  the same Message-ID is never stored twice: same enquiry, another enquiry, another letter case, after the first was
      deleted, and eight simultaneous filings (exactly one wins)
  E4  an invalid, missing, repeated or oversized message is refused and nothing is stored
  E5  a person who may not edit the enquiry, and a missing enquiry, get the same answer; API accounts cannot file
  E6  the enquiry search lists only enquiries the person may edit
  E7  the filing key cannot be set or changed through the ordinary Email API; an archived email stays read-only
"""

import datetime
import http.client
import json
import os
import secrets
import sys
import threading
import unittest
import urllib.parse

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import account_setup  # noqa: E402
import crm_api  # noqa: E402

REQUIRED_ENV = (crm_api.ENV_BASE_URL, crm_api.ENV_USERNAME, crm_api.ENV_SECRET_FILE)
PREFIX = "acc-ef-"
DOMAIN = "client.example.test"

BASE = ADMIN = USER = READER = None
CREATED_USERS = []


def status_of(fn):
    try:
        fn()
        return 200
    except crm_api.ApiError as err:
        return err.status


def human(role_name, tag):
    roles = ADMIN.list_all("Role", crm_api.where_params([("equals", "name", role_name)]))
    if len(roles) != 1:
        raise AssertionError(f"the {role_name} role is not provisioned (scripts/provision_access.py)")
    name = f"acc-ef-{tag}-" + secrets.token_hex(3)
    temporary = account_setup.strong_password()
    record = ADMIN.create("User", {"userName": name, "password": temporary, "passwordConfirm": temporary, "type": "regular",
                                   "lastName": "Filing", "isActive": True, "rolesIds": [roles[0]["id"]]})
    CREATED_USERS.append(record["id"])
    own, secret = account_setup.onboard(BASE, name, temporary)
    return crm_api.EspoClient(BASE, name, own, totp_secret=secret)


def setUpModule():
    global BASE, ADMIN, USER, READER
    missing = [n for n in REQUIRED_ENV if not os.environ.get(n)]
    if missing:
        raise unittest.SkipTest(f"live CRM-OUTLOOK-001 acceptance needs {', '.join(missing)}")
    BASE = os.environ[crm_api.ENV_BASE_URL]
    username, password = crm_api.credentials_from_env()
    ADMIN = crm_api.EspoClient(BASE, username, password)
    USER = human("ER User", "user")
    READER = human("ER Reader", "reader")


def tearDownModule():
    for user_id in CREATED_USERS:
        try:
            ADMIN.call("PUT", f"User/{user_id}", data={"isActive": False})
        except crm_api.ApiError:
            pass


def token():
    return secrets.token_hex(5)


def eml(msg_id, sender="alex@" + DOMAIN, to="fiona@firm.example.test", cc=None, subject="Question about the engagement", body="Please confirm the timetable.",
        headers=None, content_type="text/plain; charset=UTF-8", date="Mon, 30 Nov 2026 09:15:00 +0000", raw_body=None):
    lines = [f"From: Sender <{sender}>", f"To: {to}", f"Subject: {subject}", f"Date: {date}", "MIME-Version: 1.0", f"Content-Type: {content_type}"]
    if cc:
        lines.append(f"Cc: {cc}")
    if msg_id is not None:
        lines.append(f"Message-ID: <{msg_id}>")
    lines += list(headers or [])
    return "\r\n".join(lines) + "\r\n\r\n" + (body if raw_body is None else raw_body)


def new_id():
    return f"{PREFIX}{token()}@{DOMAIN}"


def mk_firm():
    return ADMIN.create("Account", {"name": PREFIX + "firm-" + token()})["id"]


def mk_contact(firm, address):
    return ADMIN.create("Contact", {"firstName": "Ef", "lastName": PREFIX + token(), "accountsIds": [firm], "accountId": firm,
                                    "emailAddress": address})["id"]


def mk_enquiry(client, firm):
    close = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    assignee = client.call("GET", "App/user")["user"]["id"]
    return client.create("Opportunity", {"name": PREFIX + "enquiry-" + token(), "accountId": firm, "closeDate": close, "amount": 1,
                                         "assignedUserId": assignee})["id"]


def file_it(client, enquiry, raw):
    return client.call("POST", "EmailFiling/file", data={"enquiryId": enquiry, "eml": raw})


def emails_with(msg_id):
    return ADMIN.list_all("Email", crm_api.where_params([("equals", "messageId", f"<{msg_id}>")]))


def history_ids(client, scope, record):
    answer = client.call("GET", f"Activities/{scope}/{record}/history", params={"maxSize": 200, "offset": 0})
    return [row["id"] for row in answer.get("list", [])]


def audits_for(email_id):
    return ADMIN.list_all("BusinessAudit", crm_api.where_params([("equals", "recordId", email_id)]))


def count(entity):
    return ADMIN.call("GET", entity, params={"maxSize": 1}).get("total")


def managers():
    return (("user", USER), ("administrator", ADMIN))


def api_key_status(key, method, path, data=None):
    parsed = urllib.parse.urlsplit(BASE)
    conn = http.client.HTTPConnection(parsed.netloc, timeout=60)
    body = json.dumps(data) if data is not None else None
    conn.request(method, "/api/v1/" + path, body=body, headers={"X-Api-Key": key, "Content-Type": "application/json"})
    code = conn.getresponse().status
    conn.close()
    return code


class TestE1Filing(unittest.TestCase):
    def test_a_message_is_filed_once_archived_attributed_audited_and_in_the_histories(self):
        for who, client in managers():
            with self.subTest(who=who):
                firm = mk_firm()
                known = f"{PREFIX}known-{token()}@{DOMAIN}"
                other = f"{PREFIX}other-{token()}@{DOMAIN}"
                contact, bystander = mk_contact(firm, known), mk_contact(firm, other)
                enquiry = mk_enquiry(client, firm)
                msg_id = new_id()
                before = (count("Contact"), count("Lead"), count("Account"))
                answer = file_it(client, enquiry, eml(msg_id, sender=known, subject=f"{PREFIX}subject {token()}"))
                self.assertEqual(answer["result"], "filed", answer)
                self.assertEqual(answer["enquiry"]["id"], enquiry)
                email = ADMIN.call("GET", f"Email/{answer['emailId']}")
                self.assertEqual((email["status"], email["parentType"], email["parentId"], email["isHtml"]), ("Archived", "Opportunity", enquiry, False))
                self.assertEqual(email["accountId"], firm, "the firm follows the enquiry")
                self.assertEqual(email["createdById"], client.call("GET", "App/user")["user"]["id"], "attributed to the named person")
                self.assertEqual(email["messageId"], f"<{msg_id}>")
                self.assertEqual(email["dateSent"][:19], "2026-11-30 09:15:00")
                self.assertEqual(len(emails_with(msg_id)), 1)
                self.assertEqual((count("Contact"), count("Lead"), count("Account")), before, "nothing but the email was created")
                self.assertIn(answer["emailId"], history_ids(client, "Opportunity", enquiry))
                self.assertIn(answer["emailId"], history_ids(client, "Account", firm))
                self.assertIn(answer["emailId"], history_ids(client, "Contact", contact), "the contact whose address is on the message sees it")
                self.assertNotIn(answer["emailId"], history_ids(client, "Contact", bystander), "a contact whose address is not on it does not")
                rows = audits_for(answer["emailId"])
                self.assertEqual([r["kind"] for r in rows], ["emailFiled"])
                self.assertEqual(rows[0]["actorId"], client.call("GET", "App/user")["user"]["id"])
                detail = json.loads(rows[0]["detail"])
                self.assertEqual(sorted(detail), ["attachmentsIgnored", "bytes", "cc", "enquiryId", "htmlReduced", "messageKey", "to", "truncated"])
                self.assertNotIn("subject", rows[0]["detail"])
                self.assertNotIn(known, json.dumps(rows[0]))

    def test_an_archived_email_stays_read_only_to_the_person_who_filed_it(self):
        firm = mk_firm()
        enquiry = mk_enquiry(USER, firm)
        answer = file_it(USER, enquiry, eml(new_id()))
        self.assertEqual(status_of(lambda: USER.call("PUT", f"Email/{answer['emailId']}", data={"name": "changed"})), 403)
        self.assertEqual(ADMIN.call("GET", f"Email/{answer['emailId']}")["status"], "Archived")


class TestE2Content(unittest.TestCase):
    def test_an_unknown_sender_attachments_and_html(self):
        firm = mk_firm()
        enquiry = mk_enquiry(USER, firm)
        before = (count("Contact"), count("Lead"))
        unknown = file_it(USER, enquiry, eml(new_id(), sender=f"{PREFIX}stranger-{token()}@nowhere.example.test"))
        self.assertEqual(unknown["result"], "filed")
        self.assertEqual((count("Contact"), count("Lead")), before, "no contact is created for an unknown sender")

        b = "bb" + token()
        mixed = eml(new_id(), content_type=f'multipart/mixed; boundary="{b}"', raw_body=(
            f"--{b}\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\nSee attached.\r\n--{b}\r\nContent-Type: application/pdf; name=\"s.pdf\"\r\n"
            f"Content-Disposition: attachment; filename=\"s.pdf\"\r\nContent-Transfer-Encoding: base64\r\n\r\nU0VDUkVU\r\n--{b}--\r\n"))
        answer = file_it(USER, enquiry, mixed)
        self.assertEqual((answer["result"], answer["notes"]["attachmentsIgnored"]), ("filed", 1))
        email = ADMIN.call("GET", f"Email/{answer['emailId']}")
        self.assertFalse(email.get("hasAttachment"))
        self.assertEqual(ADMIN.call("GET", f"Email/{answer['emailId']}/attachments").get("total", 0), 0)

        html = eml(new_id(), content_type="text/html; charset=UTF-8", raw_body="<p>Hello <b>all</b></p><script>alert(1)</script><img src=\"http://t.example.test/p.gif\">")
        answer = file_it(USER, enquiry, html)
        self.assertEqual((answer["result"], answer["notes"]["htmlReduced"]), ("filed", True))
        stored = ADMIN.call("GET", f"Email/{answer['emailId']}")
        self.assertFalse(stored["isHtml"])
        for field in ("body", "bodyPlain"):
            self.assertNotIn("<script", stored[field] or "")
            self.assertNotIn("alert(1)", stored[field] or "")
            self.assertNotIn("t.example.test", stored[field] or "")


class TestE3NoDuplicates(unittest.TestCase):
    def test_the_same_message_id_is_never_stored_twice(self):
        for who, client in managers():
            with self.subTest(who=who):
                firm = mk_firm()
                one, two = mk_enquiry(client, firm), mk_enquiry(client, firm)
                msg_id = new_id()
                first = file_it(client, one, eml(msg_id))
                self.assertEqual(first["result"], "filed")
                again = file_it(client, one, eml(msg_id))
                self.assertEqual((again["result"], again["origin"], again["location"]["id"]), ("already_filed", "filed", one))
                elsewhere = file_it(client, two, eml(msg_id, subject="Different subject"))
                self.assertEqual((elsewhere["result"], elsewhere["location"]["id"]), ("already_filed", one), "no second copy, no re-link")
                upper = file_it(client, two, eml(msg_id.upper()))
                self.assertEqual(upper["result"], "already_filed", "the id is not case sensitive")
                self.assertEqual(len(emails_with(msg_id)), 1)
                self.assertNotIn(first["emailId"], history_ids(client, "Opportunity", two))

    def test_a_deleted_email_still_blocks_a_second_copy(self):
        firm = mk_firm()
        enquiry = mk_enquiry(ADMIN, firm)
        msg_id = new_id()
        first = file_it(ADMIN, enquiry, eml(msg_id))
        ADMIN.call("DELETE", f"Email/{first['emailId']}")
        again = file_it(ADMIN, enquiry, eml(msg_id))
        self.assertEqual((again["result"], again["location"]), ("already_filed", None))
        self.assertEqual(emails_with(msg_id), [])

    def test_simultaneous_filings_of_one_message_store_exactly_one(self):
        firm = mk_firm()
        enquiry = mk_enquiry(USER, firm)
        msg_id = new_id()
        raw = eml(msg_id)
        results, lock = [], threading.Lock()

        def go(client):
            try:
                answer = file_it(client, enquiry, raw)
            except crm_api.ApiError as err:
                answer = {"result": "http", "status": err.status}
            with lock:
                results.append(answer)

        threads = [threading.Thread(target=go, args=(USER if i % 2 == 0 else ADMIN,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        outcomes = sorted(r["result"] for r in results)
        self.assertEqual(outcomes.count("filed"), 1, results)
        self.assertTrue(all(o in ("filed", "already_filed", "refused") for o in outcomes), results)
        self.assertEqual(len(emails_with(msg_id)), 1, "exactly one email exists")
        stored = emails_with(msg_id)[0]
        self.assertEqual([r["kind"] for r in audits_for(stored["id"])], ["emailFiled"], "and one success audit")


class TestE4Refused(unittest.TestCase):
    def setUp(self):
        self.enquiry = mk_enquiry(USER, mk_firm())

    def refused(self, raw, reason):
        answer = file_it(USER, self.enquiry, raw)
        self.assertEqual((answer["result"], answer["reason"]), ("refused", reason), answer)

    def test_a_message_that_cannot_be_protected_from_duplicates_is_refused(self):
        self.refused(eml(None), "message_id_invalid")
        self.refused(eml("not-an-id"), "message_id_invalid")
        self.refused(eml("<>"), "message_id_invalid")
        self.refused(eml(new_id(), headers=[f"Message-ID: <{new_id()}>"]), "message_id_invalid")

    def test_a_message_that_is_not_a_valid_email_is_refused(self):
        self.refused("this is not an email at all", "parse_failed")
        self.refused(eml(new_id(), sender="not an address"), "sender_invalid")
        self.refused(eml(new_id(), date="not a date"), "date_invalid")

    def test_an_oversized_message_is_refused_and_nothing_is_stored(self):
        msg_id = new_id()
        try:
            answer = file_it(USER, self.enquiry, eml(msg_id, body="x" * (1024 * 1024 + 10)))
            self.assertEqual((answer["result"], answer["reason"]), ("refused", "too_large"))
        except crm_api.ApiError as err:
            self.assertIn(err.status, (400, 413))
        self.assertEqual(emails_with(msg_id), [])

    def test_a_long_text_is_cut_and_the_cut_is_disclosed(self):
        answer = file_it(USER, self.enquiry, eml(new_id(), body="Line of text.\r\n" * 12000))
        self.assertEqual((answer["result"], answer["notes"]["truncated"]), ("filed", True))
        body = ADMIN.call("GET", f"Email/{answer['emailId']}")["bodyPlain"]
        self.assertLessEqual(len(body.encode("utf-8")), 100000 + 200)
        self.assertIn("not filed", body[-120:])

    def test_a_request_with_both_or_neither_form_is_refused_in_plain_words(self):
        for data in ({"enquiryId": self.enquiry}, {"enquiryId": self.enquiry, "eml": eml(new_id()), "message": {}}):
            answer = USER.call("POST", "EmailFiling/file", data=data)
            self.assertEqual((answer["result"], answer["reason"]), ("refused", "request_invalid"))


class TestE5WhoMayFile(unittest.TestCase):
    def test_a_person_who_may_not_edit_the_enquiry_is_told_the_same_as_for_a_missing_one(self):
        enquiry = mk_enquiry(ADMIN, mk_firm())
        msg_id = new_id()
        raw = eml(msg_id)
        denied = file_it(READER, enquiry, raw)
        missing = file_it(READER, "0" * 17, raw)
        self.assertEqual(denied, missing)
        self.assertEqual((denied["result"], denied["reason"]), ("refused", "enquiry_unavailable"))
        self.assertEqual(emails_with(msg_id), [])

    def test_a_reader_is_not_told_where_an_email_is_filed_unless_they_may_read_it(self):
        enquiry = mk_enquiry(USER, mk_firm())
        msg_id = new_id()
        file_it(USER, enquiry, eml(msg_id))
        denied = file_it(READER, enquiry, eml(msg_id))
        self.assertEqual(denied["reason"], "enquiry_unavailable", "a reader cannot even learn that it is a duplicate")

    def test_api_accounts_cannot_file(self):
        enquiry = mk_enquiry(ADMIN, mk_firm())
        keys = {}
        path = os.environ.get("CRM_IMPORT_KEY_FILE", "/srv/CRM/runtime/dev/load.env")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    for label in ("CRM_IMPORT_API_KEY=", "CRM_LOAD_API_KEY="):
                        if line.startswith(label):
                            keys["er-import"] = line.split("=", 1)[1].strip()
        if not keys:
            self.skipTest("no API key file is readable here")
        for name, key in keys.items():
            self.assertEqual(api_key_status(key, "POST", "EmailFiling/file", {"enquiryId": enquiry, "eml": eml(new_id())}), 403, name)
            self.assertEqual(api_key_status(key, "GET", "EmailFiling/enquiries?q=acc"), 403, name)

    def test_an_unauthenticated_request_is_refused(self):
        parsed = urllib.parse.urlsplit(BASE)
        conn = http.client.HTTPConnection(parsed.netloc, timeout=30)
        conn.request("POST", "/api/v1/EmailFiling/file", body="{}", headers={"Content-Type": "application/json"})
        self.assertEqual(conn.getresponse().status, 401)
        conn.close()


class TestE6Search(unittest.TestCase):
    def test_the_search_lists_only_enquiries_the_person_may_edit(self):
        firm = mk_firm()
        enquiry = mk_enquiry(ADMIN, firm)
        name = ADMIN.call("GET", f"Opportunity/{enquiry}")["name"]
        mine = USER.call("GET", "EmailFiling/enquiries", params={"q": name})["enquiries"]
        self.assertEqual([e["id"] for e in mine], [enquiry])
        self.assertEqual(READER.call("GET", "EmailFiling/enquiries", params={"q": name})["enquiries"], [])
        self.assertEqual(USER.call("GET", "EmailFiling/enquiries", params={"q": "a"})["enquiries"], [], "a one-letter search lists nothing")


class TestE7TheKey(unittest.TestCase):
    def test_the_filing_key_cannot_be_set_or_changed_through_the_ordinary_email_api(self):
        made = USER.create("Email", {"name": PREFIX + "plain " + token(), "status": "Archived", "filedKey": "f" * 64,
                                     "parentType": "Opportunity", "parentId": mk_enquiry(USER, mk_firm())})
        self.assertIn(ADMIN.call("GET", f"Email/{made['id']}").get("filedKey"), (None, ""), "ignored on create")
        enquiry = mk_enquiry(USER, mk_firm())
        filed = file_it(USER, enquiry, eml(new_id()))
        key = ADMIN.call("GET", f"Email/{filed['emailId']}")["filedKey"]
        self.assertRegex(key, r"^[0-9a-f]{64}$")
        for client in (USER, ADMIN):
            client.call("PUT", f"Email/{filed['emailId']}", data={"filedKey": "0" * 64})
            self.assertEqual(ADMIN.call("GET", f"Email/{filed['emailId']}")["filedKey"], key, "ignored on update")


if __name__ == "__main__":
    unittest.main()
