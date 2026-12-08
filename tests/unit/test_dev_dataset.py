"""CRM-DATA-001 unit tests: the clean development data set is invented, valid for the data model, deterministic and loaded
only through the API (no network here: a fake client records what would be sent)."""

import datetime
import importlib.util
import json
import os
import re
import sys
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

TODAY = datetime.date(2026, 12, 8)
# The Ofcom drama blocks the data may use (each holds numbers xxx 0000 to xxx 0999), written out independently of the data.
DRAMA_PREFIXES = ("+442079460", "+441134960", "+441614960", "+441214960", "+441174960", "+441144960", "+441154960",
                  "+441164960", "+442920180", "+442896496", "+441314960", "+441414960", "+441514960", "+441914980",
                  "+441632960", "+447700900")
MARKERS = re.compile(r"(?i)demo|sentinel|probe|lorem|ipsum|\btest\b|acc-|br-|ux-|synthetic|tmp-|dummy|placeholder")


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(REPO, "scripts", filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def entity_fields(entity):
    path = os.path.join(REPO, "custom", "Espo", "Custom", "Resources", "metadata", "entityDefs", f"{entity}.json")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["fields"]


seed = load("seed_dev_dataset", "seed_dev_dataset.py")
data = load("dev_dataset_data", "dev_dataset_data.py")
DS = seed.build(TODAY)


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


class TestDataSet(unittest.TestCase):
    def test_it_is_deterministic_for_a_given_day(self):
        self.assertEqual(json.dumps(seed.build(TODAY), sort_keys=True), json.dumps(seed.build(TODAY), sort_keys=True))

    def test_sizes_are_those_of_a_small_working_system(self):
        n = seed.counts(DS)
        self.assertEqual(n["staff"], 7)
        self.assertGreaterEqual(n["groups"], 5)
        self.assertTrue(30 <= n["firms"] <= 45, n)
        self.assertTrue(45 <= n["contacts"] <= 80, n)
        self.assertTrue(40 <= n["enquiries"] <= 60, n)
        self.assertGreaterEqual(n["tasks"], 40)
        self.assertGreaterEqual(n["calls"], 15)
        self.assertGreaterEqual(n["meetings"], 8)
        self.assertGreaterEqual(n["emails"], 10)
        self.assertGreaterEqual(n["service_types"], 8)

    def test_nothing_looks_like_a_test_artefact(self):
        texts = [s["firstName"] + " " + s["lastName"] for s in DS["staff"]] + DS["service_types"] + DS["groups"]
        for f in DS["firms"]:
            texts += [f["name"], f["street"], f["city"], f["domain"]]
        for c in DS["contacts"]:
            texts += [c["first"], c["last"], c["title"], c["email"]]
        for e in DS["enquiries"]:
            texts += [e["name"], e["deceased"], e["key_info"], e["description"], e["reference"], e["case"]]
        for t in DS["tasks"] + DS["calls"] + DS["meetings"]:
            texts.append(t["name"])
        for em in DS["emails"]:
            texts.append(em["subject"])
        for text in texts:
            self.assertIsNone(MARKERS.search(text.replace(".example.test", "")), text)
            self.assertNotRegex(text, r"[0-9a-f]{10,}", text)

    def test_names_are_unique(self):
        for key, label in (("firms", "name"), ("enquiries", "name")):
            names = [r[label] for r in DS[key]]
            self.assertEqual(len(names), len(set(names)), key)
        emails = [c["email"] for c in DS["contacts"]]
        self.assertEqual(len(emails), len(set(emails)))
        people = [(c["first"], c["last"]) for c in DS["contacts"]]
        self.assertEqual(len(people), len(set(people)))
        for key in ("service_types", "groups"):
            self.assertEqual(len(DS[key]), len(set(DS[key])), key)

    def test_contact_details_use_only_reserved_ranges_and_domains(self):
        for f in DS["firms"]:
            plain = f["phone"].replace(" ", "")
            self.assertTrue(plain.startswith(DRAMA_PREFIXES), f["phone"])
            self.assertRegex(f["phone"], r"^\+44 [0-9 ]+$")
            self.assertRegex(plain, r"^\+44\d{9,10}$")
            self.assertRegex(f["domain"], r"^[a-z0-9-]+\.example\.test$")
        for c in DS["contacts"]:
            self.assertTrue(c["phone"].replace(" ", "").startswith(DRAMA_PREFIXES), c["phone"])
            self.assertRegex(c["email"], r"^[a-z.-]+@[a-z0-9-]+\.example\.test$")
        for s in DS["staff"]:
            self.assertTrue(s["emailAddress"].endswith("@estate-research.example.test"))
        # a firm's number and a person's direct line never share a number
        numbers = [f["phone"] for f in DS["firms"]] + [c["phone"] for c in DS["contacts"]]
        self.assertEqual(len(numbers), len(set(numbers)))

    def test_addresses_have_uk_postcode_shape_and_no_unit_postcodes_for_the_deceased(self):
        for f in DS["firms"]:
            self.assertRegex(f["postcode"], r"^[A-Z]{1,2}[0-9][0-9A-Z]? [0-9][A-Z]{2}$")
            self.assertNotIn("ZZ", f["postcode"])
        for e in DS["enquiries"]:
            self.assertRegex(e["postcode"], r"^[A-Z]{1,2}[0-9][0-9A-Z]? [0-9]$")  # sector only, never a full postcode

    def test_values_are_valid_for_the_data_model(self):
        account, opp = entity_fields("Account"), entity_fields("Opportunity")
        tiers = set(account["type"]["options"])
        industries = set(account["industry"]["options"])
        learning = set(account["learningPlatformAccess"]["options"])
        for f in DS["firms"]:
            self.assertIn(f["tier"], tiers)
            self.assertIn(f["industry"], industries)
            self.assertIn(f["learning"], learning)
            self.assertLessEqual(len(f["name"]), 249)
        stages = set(opp["stage"]["options"])
        for e in DS["enquiries"]:
            self.assertIn(e["stage"], stages)
            self.assertIn(e["category"], set(opp["enquiryCategory"]["options"]))
            self.assertIn(e["business"], set(opp["businessType"]["options"]))
            if e["stage"] == "Lost":
                self.assertIn(e["loss_reason"], set(opp["lossReason"]["options"]))
            else:
                self.assertIsNone(e["loss_reason"])
        task = {"Not Started", "Started", "Completed", "Canceled", "Deferred"}
        call = {"Planned", "Held", "Not Held"}
        for t in DS["tasks"]:
            self.assertIn(t["status"], task)
            self.assertIn(t["priority"], {"Low", "Normal", "High", "Urgent"})
        for c in DS["calls"]:
            self.assertIn(c["status"], call)
            self.assertIn(c["direction"], {"Inbound", "Outbound"})
        for m in DS["meetings"]:
            self.assertIn(m["status"], call)

    def test_groups_branches_and_links_are_consistent(self):
        firms = {f["name"]: f for f in DS["firms"]}
        names = list(firms)
        for f in DS["firms"]:
            if f["group"]:
                self.assertIn(f["group"], DS["groups"])
            if f["parent"]:
                parent = firms[f["parent"]]
                self.assertIsNone(parent["parent"], "a branch's head office is itself a head office")
                self.assertEqual(parent["group"], f["group"], "a branch is in its head office's group")
        for g in DS["groups"]:
            self.assertGreaterEqual(sum(1 for f in DS["firms"] if f["group"] == g), 2, g)
        self.assertTrue(any(f["group"] and not f["parent"] and not any(b["parent"] == f["name"] for b in DS["firms"]) for f in DS["firms"]),
                        "one group has members that are not branches of one head office")
        self.assertTrue(any(not f["group"] for f in DS["firms"]), "some firms are independent")
        for c in DS["contacts"]:
            self.assertIn(c["firm"], names)
            if c["second"]:
                self.assertIn(c["second"], names)
                self.assertNotEqual(c["second"], c["firm"])
        self.assertTrue(any(c["second"] for c in DS["contacts"]))

    def test_the_enquiries_cover_every_stage_with_sensible_fees_and_dates(self):
        by = {}
        for e in DS["enquiries"]:
            by.setdefault(e["stage"], []).append(e)
            self.assertIn(e["firm"], [f["name"] for f in DS["firms"]])
            self.assertIn(e["service"], DS["service_types"])
            self.assertIn(e["owner"], [s["key"] for s in DS["staff"]])
            contact = [c for c in DS["contacts"] if (c["first"], c["last"]) == tuple(e["contact"])][0]
            self.assertEqual(contact["firm"], e["firm"], "an enquiry's contact works at its firm")
            close = datetime.date.fromisoformat(e["close"])
            if e["stage"] in ("Enquiry", "Quoted"):
                self.assertGreater(close, TODAY)
            else:
                self.assertLess(close, TODAY)
            if e["stage"] == "Enquiry":
                self.assertIsNone(e["amount"])
            else:
                self.assertTrue(400 <= e["amount"] <= 15000, e["amount"])
                self.assertEqual(e["amount"] % 50, 0)
        self.assertEqual(sorted(by), ["Enquiry", "Instructed", "Lost", "Quoted"])
        extra = {}
        for row in data.EXTRA_ENQUIRIES:
            extra[row[1]] = extra.get(row[1], 0) + 1
        for stage, n in data.STAGE_COUNTS:
            self.assertEqual(len(by[stage]), n + extra.get(stage, 0))
        self.assertGreaterEqual(len({e["firm"] for e in DS["enquiries"]}), 30)

    def test_activities_belong_to_enquiries_and_fit_their_dates(self):
        names = {e["name"] for e in DS["enquiries"]}
        owners = {s["key"] for s in DS["staff"]}
        for t in DS["tasks"]:
            self.assertIn(t["enquiry"], names)
            self.assertIn(t["owner"], owners)
            if t["status"] == "Completed":
                self.assertLess(t["due"][:10], TODAY.isoformat())
        for c in DS["calls"] + DS["meetings"]:
            self.assertIn(c["enquiry"], names)
            if c["status"] == "Held":
                self.assertLess(c["start"][:10], TODAY.isoformat())
            else:
                self.assertGreater(c["start"][:10], TODAY.isoformat())
            self.assertLess(c["start"], c["end"])
        self.assertTrue(any(t["status"] != "Completed" for t in DS["tasks"]), "some tasks are open")
        for em in DS["emails"]:
            self.assertIn(em["enquiry"], names)
            self.assertLess(em["day"], TODAY.isoformat())

    def test_staff_input_is_what_the_provisioner_accepts(self):
        provision = load("provision_users", "provision_users.py")
        users = seed.staff_json()
        self.assertEqual(len(users), 7)
        for u in users:
            self.assertEqual(tuple(u), provision.INPUT_KEYS)
            self.assertRegex(u["sfId"], provision.SF_ID)
            self.assertRegex(u["userName"], provision.USER_NAME)
            self.assertTrue(u["isActive"])
            self.assertEqual(u["roles"], ["ER User"])
            for team in u["teams"]:
                self.assertIn(team, {"Enquiries", "Ancillary intake", "Firm management"})
        self.assertEqual(len({u["sfId"] for u in users}), 7)
        # development-only ids, plainly not Salesforce user ids
        for u in users:
            self.assertTrue(u["sfId"].startswith("005DEV"))


class FakeClient:
    """An in-memory stand-in for the API that enforces the rules the product enforces."""

    def __init__(self, staff_sf_ids):
        self.rows = {}
        self.calls = []
        self.n = 0
        self.rows["User"] = {}
        self.contains = False
        self.layout = [{"name": "My Espo", "layout": [{"id": "default-activities", "name": "Activities"}, {"id": "default-stream", "name": "Stream"}]}]
        for i, sf in enumerate(staff_sf_ids):
            self.add("User", {"sfId": sf, "userName": f"u{i}"})
        for name in ("er-tooling", "er-import", "er-sync", "er-reader"):
            self.add("User", {"userName": name})

    def add(self, entity, payload):
        self.n += 1
        rid = f"id{self.n:05d}"
        self.rows.setdefault(entity, {})[rid] = dict(payload, id=rid)
        return {"id": rid}

    def call(self, method, path, params=None, data=None, extra_headers=None):
        self.calls.append((method, path, data))
        if method == "GET" and path == "Settings":
            return {"defaultCurrency": "GBP", "dashboardLayout": self.layout, "textFilterUseContainsForVarchar": self.contains}
        if method == "PUT" and path == "Settings":
            if "dashboardLayout" in data:
                self.layout = data["dashboardLayout"]
            if "textFilterUseContainsForVarchar" in data:
                self.contains = data["textFilterUseContainsForVarchar"]
            return {}
        if method == "GET" and "/" in path:
            entity, rid = path.split("/")
            return dict(self.rows[entity][rid])
        if method == "PUT":
            entity, rid = path.split("/")
            row = self.rows[entity][rid]
            if entity == "Opportunity":
                step = data
                if step.get("stage") == "Lost" and not step.get("lossReason"):
                    raise AssertionError("a lost enquiry needs a loss reason")
                order = ["Enquiry", "Quoted", "Instructed"]
                if step.get("stage") in order and row["stage"] in order and order.index(step["stage"]) < order.index(row["stage"]):
                    raise AssertionError("stage moved backwards")
                if step.get("stage") == "Quoted" and not (step.get("amount") or row.get("amount")):
                    raise AssertionError("a quoted enquiry needs a fee")
            row.update(data)
            return row
        raise AssertionError(f"unexpected {method} {path}")

    def create(self, entity, payload, extra_headers=None):
        self.calls.append(("POST", entity, payload))
        if entity == "Opportunity":
            assert payload["accountId"] in self.rows["Account"], "unknown firm"
            assert payload["serviceTypeId"] in self.rows["ServiceType"]
            payload = dict(payload, stage="Enquiry")
        if entity == "Account":
            if payload.get("parentId"):
                assert payload["parentId"] in self.rows["Account"], "branch before head office"
            if payload.get("firmGroupId"):
                assert payload["firmGroupId"] in self.rows["FirmGroup"]
        if entity == "Contact":
            for a in payload["accountsIds"]:
                assert a in self.rows["Account"]
        if entity in ("Task", "Call", "Meeting", "Email"):
            assert payload["parentId"] in self.rows["Opportunity" if payload.get("parentType", "Opportunity") == "Opportunity" else "Account"]
            assert payload["assignedUserId"] in self.rows["User"]
        return self.add(entity, payload)

    def list_all(self, path, params=None):
        want = {}
        i = 0
        while f"where[{i}][attribute]" in (params or {}):
            want[params[f"where[{i}][attribute]"]] = params.get(f"where[{i}][value]")
            i += 1
        out = []
        for row in self.rows.get(path, {}).values():
            if all(row.get(k) == v for k, v in want.items()):
                out.append(row)
        return out


class TestLoader(unittest.TestCase):
    def run_load(self, client=None):
        client = client or FakeClient([s["sfId"] for s in DS["staff"]])
        loader = seed.Loader(client)
        loader.prepare(DS)
        loader.service_account_names()
        loader.staff_titles(DS)
        loader.load(DS)
        loader.dashboard()
        loader.search_contains()
        return client, loader

    def test_everything_is_created_in_an_order_the_rules_allow(self):
        client, loader = self.run_load()
        n = seed.counts(DS)
        self.assertEqual(loader.made["ServiceType"], n["service_types"])
        self.assertEqual(loader.made["FirmGroup"], n["groups"])
        self.assertEqual(loader.made["Account"], n["firms"])
        self.assertEqual(loader.made["Contact"], n["contacts"])
        self.assertEqual(loader.made["Opportunity"], n["enquiries"])
        self.assertEqual(loader.made["Task"], n["tasks"])
        self.assertEqual(loader.made["Call"], n["calls"])
        self.assertEqual(loader.made["Meeting"], n["meetings"] + n["events"])
        self.assertEqual(loader.made["Email"], 2 * n["emails"])

    def test_enquiries_end_in_their_stage_having_moved_through_the_ones_before(self):
        client, _ = self.run_load()
        by_name = {r["name"]: r for r in client.rows["Opportunity"].values()}
        for e in DS["enquiries"]:
            row = by_name[e["name"]]
            self.assertEqual(row["stage"], e["stage"], e["name"])
            if e["stage"] == "Lost":
                self.assertEqual(row["lossReason"], e["loss_reason"])
        steps = [c for c in client.calls if c[0] == "PUT" and c[1].startswith("Opportunity/")]
        self.assertTrue(any(s[2].get("stage") == "Quoted" for s in steps))
        self.assertTrue(any(s[2].get("stage") == "Instructed" for s in steps))

    def test_the_home_page_is_set_once_and_a_changed_layout_is_never_touched(self):
        client, loader = self.run_load()
        self.assertTrue(loader.dashboard() is False, "already set by the first run, so nothing to do")
        ids = {d["id"] for tab in client.layout for d in tab["layout"]}
        self.assertTrue({"er-pipeline", "er-by-stage", "er-open"} <= ids)
        client.layout = [{"name": "Mine", "layout": [{"id": "custom-1", "name": "Stream"}]}]
        before = json.dumps(client.layout)
        self.assertFalse(seed.Loader(client).dashboard())
        self.assertEqual(json.dumps(client.layout), before)

    def test_a_second_run_creates_no_second_copy_of_the_mail_even_when_the_platform_rewrites_message_ids(self):
        client, _ = self.run_load()
        original_create = client.create

        def rewriting(entity, payload, extra_headers=None):
            if entity == "Email":
                payload = dict(payload, messageId="dummy:" + str(client.n))
            return original_create(entity, payload, extra_headers)
        client.create = rewriting
        before = len(client.rows["Email"])
        _, again = self.run_load(client)
        self.assertEqual(len(client.rows["Email"]), before)
        self.assertNotIn("Email", again.made)

    def test_searching_matches_anywhere_in_a_name_and_a_chosen_setting_is_left_alone(self):
        client, loader = self.run_load()
        self.assertTrue(client.contains)
        self.assertFalse(seed.Loader(client).search_contains(), "already on: nothing to do")

    def test_every_record_carries_an_original_creation_date_in_the_past(self):
        client, _ = self.run_load()
        today = DS["today"]
        for entity in ("Opportunity", "Task", "Call", "Meeting"):
            for row in client.rows[entity].values():
                self.assertTrue(row.get("sfCreatedAt"), f"{entity} {row.get('name')}")
                self.assertLess(row["sfCreatedAt"][:10], today, f"{entity} {row.get('name')}")

    def test_an_original_date_is_filled_in_where_blank_and_never_replaced(self):
        client, loader = self.run_load()
        for entity in ("Opportunity", "Task"):
            first = next(iter(client.rows[entity].values()))
            first["sfCreatedAt"] = None
        keep = next(iter(client.rows["Call"].values()))
        keep["sfCreatedAt"] = "2020-01-01 09:00:00"
        loader2 = seed.Loader(client)
        loader2.prepare(DS)
        loader2.load(DS)
        for entity in ("Opportunity", "Task"):
            self.assertTrue(next(iter(client.rows[entity].values()))["sfCreatedAt"])
        self.assertEqual(keep["sfCreatedAt"], "2020-01-01 09:00:00")

    def test_presentations_and_bag_drops_are_held_with_firms_and_have_a_type(self):
        client, _ = self.run_load()
        kinds = {}
        for row in client.rows["Meeting"].values():
            if row.get("parentType") == "Account":
                kinds[row["meetingType"]] = kinds.get(row["meetingType"], 0) + 1
        self.assertGreaterEqual(kinds.get("Presentation", 0), 4)
        self.assertGreaterEqual(kinds.get("Bag Drop", 0), 2)
        self.assertGreaterEqual(kinds.get("Meeting", 0), 1)

    def test_the_second_region_is_in_the_data_and_the_earlier_draw_is_not_moved(self):
        pe = [e for e in DS["enquiries"] if e["postcode"].startswith("PE")]
        ng = [e for e in DS["enquiries"] if e["postcode"].startswith("NG")]
        self.assertGreaterEqual(len(pe), 5)
        self.assertGreaterEqual(len(ng), 3)
        main = DS["enquiries"][:48]
        self.assertFalse([e for e in main if e["firm"] in seed.data.EXTRA_FIRM_NAMES], "the extra firms are not in the main draw")
        self.assertEqual(len(DS["enquiries"]), 48 + len(seed.data.EXTRA_ENQUIRIES))

    def test_a_second_run_creates_nothing(self):
        client, _ = self.run_load()
        before = {k: len(v) for k, v in client.rows.items()}
        _, again = self.run_load(client)
        self.assertEqual(again.made, {})
        self.assertEqual({k: len(v) for k, v in client.rows.items()}, before)

    def test_a_missing_staff_user_stops_the_load_before_anything_is_written(self):
        client = FakeClient([s["sfId"] for s in DS["staff"]][:-1])
        loader = seed.Loader(client)
        with self.assertRaises(RuntimeError):
            loader.prepare(DS)
        self.assertEqual([c for c in client.calls if c[0] == "POST"], [])

    def test_service_accounts_get_presentable_names_and_nothing_else_changes(self):
        client, _ = self.run_load()
        puts = [c for c in client.calls if c[0] == "PUT" and c[1].startswith("User/")]
        named = [c for c in puts if set(c[2]) == {"firstName", "lastName"}]
        self.assertEqual(len(named), 4)
        titled = [c for c in puts if set(c[2]) == {"title"}]
        self.assertEqual(len(titled), 7)


class TestScript(unittest.TestCase):
    def test_the_script_only_creates_and_never_deletes(self):
        text = read("scripts", "seed_dev_dataset.py") + read("scripts", "dev_dataset_data.py")
        self.assertNotRegex(text, r'"DELETE"|\.delete\(|DELETE FROM|TRUNCATE|DROP ')
        self.assertIn("--dry-run", text)
        self.assertIn("base_url_problem", text)

    def test_dry_run_sends_nothing(self):
        crm = sys.modules["crm_api"]
        original = crm.EspoClient
        crm.EspoClient = lambda *a, **k: (_ for _ in ()).throw(AssertionError("a dry run must not build a client"))
        try:
            self.assertEqual(seed.main(["--dry-run"]), 0)
        finally:
            crm.EspoClient = original

    def test_new_files_hold_no_literal_addresses_or_service_commands(self):
        for parts in (("scripts", "seed_dev_dataset.py"), ("scripts", "dev_dataset_data.py"), ("docs", "DEV-DATASET.md"),
                      ("tests", "unit", "test_dev_dataset.py")):
            text = read(*parts)
            for ip in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text):
                self.assertTrue(ip.startswith("127.") or ip == "0.0.0.0", f"{parts}: {ip}")
            self.assertNotRegex(text, r"[0-9a-fA-F]::|::[0-9a-fA-F]", parts)
            self.assertNotIn("system" + "ctl", text)

    def test_phone_numbers_are_written_the_way_people_write_them(self):
        self.assertEqual(seed.display_phone("+442079460011"), "+44 20 7946 0011")
        self.assertEqual(seed.display_phone("+441134960011"), "+44 113 496 0011")
        self.assertEqual(seed.display_phone("+442920180123"), "+44 29 2018 0123")
        self.assertEqual(seed.display_phone("+442896496401"), "+44 28 9649 6401")
        self.assertEqual(seed.display_phone("+441632960410"), "+44 1632 960410")
        self.assertEqual(seed.display_phone("+447700900371"), "+44 7700 900371")

    def test_replies_do_not_stack_re_prefixes(self):
        client, _ = TestLoader().run_load()
        for row in client.rows["Email"].values():
            self.assertNotIn("Re: Re:", row["subject"])

    def test_the_next_fortnight_has_planned_work_on_most_working_days(self):
        days = {a["start"][:10] for a in DS["calls"] + DS["meetings"] if a["status"] == "Planned"}
        self.assertGreaterEqual(len(days), 8)
        for d in days:
            self.assertGreater(d, TODAY.isoformat())

    def test_the_documentation_says_what_is_invented_and_what_was_kept(self):
        text = read("docs", "DEV-DATASET.md")
        for needle in ("invented", "example.test", "retired", "never deleted", "PO-WALKTHROUGH"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
