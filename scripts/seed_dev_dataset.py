#!/usr/bin/env python3
"""CRM-DATA-001: the clean, representative development data set (invented; development only).

Loads, through the product's own API with every hook and audit rule active, a small working picture of the business:
named staff, a service-type list, firm groups and firms with head-office and branch links, contacts, enquiries that have
moved through the stages, tasks, calls, meetings and filed correspondence. The data itself is in
scripts/dev_dataset_data.py (all invented; phones in Ofcom's drama ranges, addresses at example.test).

    python3 scripts/seed_dev_dataset.py --base-url http://<dev bind>:8180 [--dry-run]
    python3 scripts/seed_dev_dataset.py --print-staff-json          # the input scripts/provision_users.py wants

Credentials come from CRM_TOOL_USERNAME / CRM_TOOL_SECRET_FILE (the tooling account), as for every other script here.
The named staff must already exist (provision them with scripts/provision_users.py first); the loader looks them up by
their development-only sfId and stops if one is missing.

It never deletes or edits what a person made: a record that already exists (same exact name or e-mail) is left alone, so
a re-run adds only what is missing. It refuses any base URL that is not the development stack's (check_access).
"""

import argparse
import datetime
import hashlib
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import crm_api  # noqa: E402
import dev_dataset_data as data  # noqa: E402

PROG = "seed_dev_dataset"
STAFF_DOMAIN = data.STAFF_DOMAIN
NAME_SUFFIX_WORDS = {"llp", "ltd", "solicitors", "chartered", "accountants", "services", "trustees", "co"}
SERVICE_ACCOUNT_NAMES = {
    "er-tooling": ("ERm", "Data Service"),
    "er-import": ("ERm", "Importer"),
    "er-sync": ("ERm", "Sync Service"),
    "er-reader": ("ERm", "Reader"),
}


# --------------------------------------------------------------------------------------------------------------
# Pure construction of the data set (no network)
# --------------------------------------------------------------------------------------------------------------
def staff_sf_id(index):
    return f"005DEV{index + 1:09d}AAA"


def staff_rows():
    rows = []
    for i, (key, first, last, title, teams) in enumerate(data.STAFF):
        rows.append({"key": key, "sfId": staff_sf_id(i), "userName": f"{first}.{last}".lower(), "firstName": first,
                     "lastName": last, "title": title, "emailAddress": f"{first}.{last}@{STAFF_DOMAIN}".lower(),
                     "isActive": True, "teams": list(teams), "roles": [data.ROLE]})
    return rows


def staff_json():
    keys = ("sfId", "userName", "firstName", "lastName", "emailAddress", "isActive", "teams", "roles")
    return [{k: row[k] for k in keys} for row in staff_rows()]


def display_phone(e164):
    """+441134960011 -> +44 113 496 0011 (the way a UK number is written); the digits are unchanged."""
    rest = e164[3:]
    if rest.startswith(("20", "29", "28")):
        return f"+44 {rest[:2]} {rest[2:6]} {rest[6:]}"
    if rest.startswith("1632"):
        return f"+44 1632 {rest[4:]}"
    if rest.startswith("7700"):
        return f"+44 7700 {rest[4:]}"
    return f"+44 {rest[:3]} {rest[3:6]} {rest[6:]}"


def domain_for(firm_name, by_name):
    """The e-mail and web domain of a firm; a branch uses its head office's."""
    row = by_name[firm_name]
    base = row["parent"] or firm_name
    head = base.split(" - ")[0]
    words = [w for w in re.split(r"[^a-z0-9]+", head.lower().replace("&", " ")) if w and w not in NAME_SUFFIX_WORDS]
    return "-".join(words) + ".example.test"


def firm_rows():
    by_name = {}
    for (name, group, parent, industry, tier, area, street, city, postcode, pms, learning, manager) in data.FIRMS:
        by_name[name] = {"name": name, "group": group, "parent": parent, "industry": industry, "tier": tier, "area": area,
                         "street": street, "city": city, "postcode": postcode, "pms": pms, "learning": learning,
                         "manager": manager}
    counters = {}
    for row in by_name.values():
        row["domain"] = domain_for(row["name"], by_name)
        n = counters.get(row["area"], 0)
        counters[row["area"]] = n + 1
        row["phone"] = display_phone(f"{data.PHONE_PREFIX[row['area']]}{(n * 7 + 11) % 400:03d}")
        row["website"] = f"https://www.{row['domain']}"
    return list(by_name.values())


def contact_rows(firms):
    by_name = {f["name"]: f for f in firms}
    rows = []
    mobile = 0
    direct = {}
    for firm_name, people in data.CONTACTS.items():
        firm = by_name[firm_name]
        for first, last, title in people:
            if len(rows) % 2 == 0:
                mobile += 1
                phone = display_phone(f"+447700900{(mobile * 13 + 7) % 1000:03d}")
            else:
                n = direct.get(firm["area"], 400) + 1
                direct[firm["area"]] = n
                phone = display_phone(f"{data.PHONE_PREFIX[firm['area']]}{n % 1000:03d}")
            email = f"{first}.{last}@{firm['domain']}".lower().replace("'", "")
            rows.append({"first": first, "last": last, "title": title, "firm": firm_name, "email": email, "phone": phone,
                         "second": data.SECOND_FIRM.get((first, last))})
    return rows


def _round_fee(value):
    return int(round(value / 50.0)) * 50


def _stamp(day, hour, minute=0):
    return f"{day.isoformat()} {hour:02d}:{minute:02d}:00"


def booked(kind, name, anchor, today, lo, hi):
    """When a record was originally made (what Salesforce calls its creation date): a stable number of days before `anchor`,
    never later than yesterday. Drawn from the record's own name, so adding records never moves an existing one."""
    r = random.Random(f"{data.SEED}|{kind}|{name}")
    day = min(anchor, today) - datetime.timedelta(days=r.randint(lo, hi))
    day = min(day, today - datetime.timedelta(days=1))
    return _stamp(day, r.randint(8, 17), r.choice((0, 15, 30, 45)))


def build(today=None):
    """The whole data set as plain data. Deterministic for a given day: same SEED, dates relative to `today`."""
    today = today or datetime.date.today()
    rng = random.Random(data.SEED)
    staff = staff_rows()
    firms = firm_rows()
    contacts = contact_rows(firms)
    contacts_by_firm = {}
    for c in contacts:
        contacts_by_firm.setdefault(c["firm"], []).append(c)

    # --- enquiries: every active firm that has a contact gets one first, then the rest by weight
    eligible = [f for f in firms if f["tier"] != "Closed/Ceased Trading" and contacts_by_firm.get(f["name"])
                and f["name"] not in data.EXTRA_FIRM_NAMES]
    weights = {"Tier 1": 5, "Tier 2": 3, "Tier 3": 2, "Tier 4": 1, "Prospect": 1}
    total = sum(n for _, n in data.STAGE_COUNTS)
    firm_pick = list(eligible)
    while len(firm_pick) < total:
        firm_pick.append(rng.choices(eligible, weights=[weights[f["tier"]] for f in eligible])[0])
    rng.shuffle(firm_pick)
    stages = [s for s, n in data.STAGE_COUNTS for _ in range(n)]
    rng.shuffle(stages)
    first_names = list(data.DECEASED_FIRST)
    last_names = list(data.DECEASED_LAST)
    rng.shuffle(first_names)
    rng.shuffle(last_names)
    owners = [s["key"] for s in staff if s["key"] != "tom"]
    enquiries = []
    seen_names = set()
    for i in range(total):
        firm = firm_pick[i]
        stage = stages[i]
        contact = rng.choice(contacts_by_firm[firm["name"]])
        service, (lo, hi) = rng.choice(data.SERVICE_TYPES)
        first = first_names[i % len(first_names)]
        middle = rng.choice(data.MIDDLE_MALE if first in data.MALE_FIRST else data.MIDDLE_FEMALE)
        deceased = " ".join(p for p in (first, middle, last_names[i % len(last_names)]) if p)
        name = f"Estate of {deceased} - {service}"
        if name in seen_names:
            name += f" ({i + 1})"
        seen_names.add(name)
        amount = _round_fee(rng.uniform(lo, hi))
        if stage == "Instructed":
            close = today - datetime.timedelta(days=rng.randint(5, 150))
        elif stage == "Lost":
            close = today - datetime.timedelta(days=rng.randint(10, 120))
        elif stage == "Quoted":
            close = today + datetime.timedelta(days=rng.randint(5, 45))
        else:
            close = today + datetime.timedelta(days=rng.randint(14, 60))
        owner = firm["manager"] if firm["manager"] in owners and rng.random() < 0.55 else rng.choice(owners)
        if service == "Legal rights check":
            category = "Legal rights check"
        elif service == "Overseas assets research":
            category = "Overseas Assets"
        elif service == "Share sale research":
            category = "Share Sale"
        else:
            category = rng.choice(data.CATEGORIES[:5])
        enquiries.append({
            "name": name, "firm": firm["name"], "contact": (contact["first"], contact["last"]), "stage": stage,
            "service": service, "amount": None if stage == "Enquiry" else amount,
            "close": close.isoformat(), "owner": owner, "deceased": deceased,
            "category": category, "business": "Existing Business" if firm["tier"] in ("Tier 1", "Tier 2") or rng.random() < 0.4 else "New Business",
            "reference": f"{rng.choice(['PRB', 'EST', 'WTP', 'PC'])}/{rng.randint(24, 26)}/{rng.randint(100, 989):04d}",
            "case": f"ER-26-{1000 + i * 7 + rng.randint(0, 6)}",
            "postcode": rng.choice(data.DECEASED_POSTCODES),
            "key_info": rng.choice(data.KEY_INFORMATION), "description": rng.choice(data.DESCRIPTIONS),
            "loss_reason": rng.choice(data.LOSS_REASONS) if stage == "Lost" else None,
            "via_quoted": stage in ("Quoted", "Instructed") or (stage == "Lost" and rng.random() < 0.6),
        })
    # a Lost or Quoted enquiry always carries a fee at the point it was quoted
    for e in enquiries:
        if e["via_quoted"] and e["amount"] is None:
            e["amount"] = _round_fee(rng.uniform(900, 6000))

    # --- activities
    tasks, calls, meetings, emails = [], [], [], []
    used = set()

    def pick(kind, enquiry, options):
        """A name not yet used for this kind of activity on this enquiry (a re-run finds activities by name)."""
        free = [o for o in options if (kind, enquiry, o) not in used] or options
        choice = rng.choice(free)
        used.add((kind, enquiry, choice))
        return choice

    for e in enquiries:
        past = e["stage"] in ("Instructed", "Lost")
        base = datetime.date.fromisoformat(e["close"])
        n_tasks = {"Enquiry": 1, "Quoted": rng.randint(1, 2), "Instructed": rng.randint(2, 3), "Lost": 1}[e["stage"]]
        for k in range(n_tasks):
            name = pick("task", e["name"], data.TASK_NAMES)
            keep_open = e["stage"] == "Instructed" and k == n_tasks - 1 and rng.random() < 0.35
            if keep_open:
                due = today + datetime.timedelta(days=rng.randint(-3, 14))
                status = "Started" if due < today + datetime.timedelta(days=3) else "Not Started"
            elif past or k < n_tasks - 1 and e["stage"] != "Enquiry":
                due = base - datetime.timedelta(days=rng.randint(3, 40))
                status = "Completed" if due < today else "Not Started"
            else:
                due = today + datetime.timedelta(days=rng.randint(-4, 21))
                status = "Started" if rng.random() < 0.3 and due >= today else "Not Started"
            tasks.append({"name": f"{name}", "enquiry": e["name"], "status": status, "due": _stamp(due, rng.randint(9, 16)),
                          "priority": rng.choice(["Normal", "Normal", "High", "Low"]), "owner": e["owner"]})
        if rng.random() < 0.55:
            day = (base - datetime.timedelta(days=rng.randint(4, 35))) if past else today - datetime.timedelta(days=rng.randint(1, 12))
            hour = rng.randint(9, 15)
            calls.append({"name": pick("call", e["name"], data.CALL_NAMES), "enquiry": e["name"], "status": "Held",
                          "direction": rng.choice(["Inbound", "Outbound"]), "start": _stamp(day, hour), "end": _stamp(day, hour, 20),
                          "owner": e["owner"]})
        if e["stage"] in ("Enquiry", "Quoted") and rng.random() < 0.4:
            day = today + datetime.timedelta(days=rng.randint(1, 14))
            hour = rng.randint(9, 15)
            calls.append({"name": pick("call", e["name"], data.CALL_NAMES), "enquiry": e["name"], "status": "Planned",
                          "direction": "Outbound", "start": _stamp(day, hour), "end": _stamp(day, hour, 30), "owner": e["owner"]})
        if e["stage"] == "Instructed" and rng.random() < 0.4:
            day = base - datetime.timedelta(days=rng.randint(10, 60))
            hour = rng.randint(9, 15)
            meetings.append({"name": pick("meeting", e["name"], data.MEETING_NAMES), "enquiry": e["name"], "status": "Held",
                             "start": _stamp(day, hour), "end": _stamp(day, hour + 1), "location": "Video call", "owner": e["owner"]})
        if e["stage"] in ("Enquiry", "Quoted") and rng.random() < 0.3:
            day = today + datetime.timedelta(days=rng.randint(2, 20))
            hour = rng.randint(9, 15)
            meetings.append({"name": pick("meeting", e["name"], data.MEETING_NAMES), "enquiry": e["name"], "status": "Planned",
                             "start": _stamp(day, hour), "end": _stamp(day, hour + 1), "location": rng.choice(["Video call", "Client's office"]),
                             "owner": e["owner"]})
        if e["stage"] != "Enquiry" and rng.random() < 0.7:
            day = (base - datetime.timedelta(days=rng.randint(12, 50))) if past else today - datetime.timedelta(days=rng.randint(2, 20))
            subject = rng.choice(data.EMAIL_SUBJECTS).format(deceased=e["deceased"], service=e["service"].lower())
            emails.append({"enquiry": e["name"], "subject": subject, "day": day.isoformat(), "owner": e["owner"],
                           "contact": e["contact"], "firm": e["firm"], "key": hashlib.sha1(f"{e['name']}|{subject}".encode()).hexdigest()[:20]})
    # --- a busy next fortnight: planned calls and meetings on open enquiries, a few each working day
    rng2 = random.Random(data.SEED + 1)
    open_enquiries = [e for e in enquiries if e["stage"] in ("Enquiry", "Quoted")]
    day = today
    slots = []
    while len(slots) < 26:
        day += datetime.timedelta(days=1)
        if day.weekday() < 5:
            slots += [day] * rng2.randint(1, 3)
    for k, day in enumerate(slots[:26]):
        e = open_enquiries[k % len(open_enquiries)]
        hour = rng2.randint(9, 15)
        if k % 3 == 2:
            meetings.append({"name": pick("meeting", e["name"], data.MEETING_NAMES), "enquiry": e["name"], "status": "Planned",
                             "start": _stamp(day, hour), "end": _stamp(day, hour + 1),
                             "location": rng2.choice(["Video call", "Client's office"]), "owner": e["owner"]})
        else:
            calls.append({"name": pick("call", e["name"], data.CALL_NAMES), "enquiry": e["name"], "status": "Planned",
                          "direction": rng2.choice(["Inbound", "Outbound"]), "start": _stamp(day, hour),
                          "end": _stamp(day, hour, 30), "owner": e["owner"]})
    # --- extras for the reports: a PE region, firm-level presentations / bag drops (their own generator, so nothing above moves)
    rng3 = random.Random(data.SEED + 2)
    firm_by_name = {f["name"]: f for f in firms}
    for k, (firm_name, stage, service, fee, close_off, owner, postcode, deceased) in enumerate(data.EXTRA_ENQUIRIES):
        contact = contacts_by_firm[firm_name][0]
        name = f"Estate of {deceased} - {service}"
        close = today + datetime.timedelta(days=close_off)
        enquiries.append({
            "name": name, "firm": firm_name, "contact": (contact["first"], contact["last"]), "stage": stage, "service": service,
            "amount": fee, "close": close.isoformat(), "owner": owner, "deceased": deceased,
            "category": {"Legal rights check": "Legal rights check", "Overseas assets research": "Overseas Assets",
                         "Share sale research": "Share Sale"}.get(service, "Yes"),
            "business": "New Business", "reference": f"EST/26/{200 + k * 13:04d}", "case": f"ER-26-{2001 + k * 5}",
            "postcode": postcode, "key_info": data.KEY_INFORMATION[k % len(data.KEY_INFORMATION)],
            "description": data.DESCRIPTIONS[k % len(data.DESCRIPTIONS)],
            "loss_reason": "Price" if stage == "Lost" else None,
            "via_quoted": stage in ("Quoted", "Instructed", "Lost")})
        due = close - datetime.timedelta(days=10) if stage in ("Instructed", "Lost") else today + datetime.timedelta(days=5 + k)
        tasks.append({"name": data.TASK_NAMES[(k * 3) % len(data.TASK_NAMES)], "enquiry": name,
                      "status": "Completed" if due < today else ("Started" if k % 2 else "Not Started"),
                      "due": _stamp(due, 9 + k % 7), "priority": "Normal", "owner": owner})
        if stage == "Instructed":
            day = close - datetime.timedelta(days=20)
            calls.append({"name": data.CALL_NAMES[k % len(data.CALL_NAMES)], "enquiry": name, "status": "Held", "direction": "Outbound",
                          "start": _stamp(day, 10 + k % 5), "end": _stamp(day, 10 + k % 5, 20), "owner": owner})
    events = []
    for (ev_name, firm_name, kind, status, off, hour, owner, where) in data.MEETING_EVENTS:
        day = today + datetime.timedelta(days=off)
        events.append({"name": ev_name, "firm": firm_name, "type": kind, "status": status, "start": _stamp(day, hour),
                       "end": _stamp(day, hour + 1), "location": where, "owner": owner})
    # --- the original (Salesforce-style) creation date of every record: reports "booked" and "created" ranges need it to differ from the load day
    for e in enquiries:
        past = e["stage"] in ("Instructed", "Lost")
        e["booked"] = booked("enquiry", e["name"], datetime.date.fromisoformat(e["close"]) if past else today, today, 20, 120 if past else 45)
    for t in tasks:
        t["booked"] = booked("task", t["name"] + "|" + t["enquiry"], datetime.datetime.fromisoformat(t["due"]).date(), today, 3, 30)
    for c in calls:
        c["booked"] = booked("call", c["name"] + "|" + c["enquiry"], datetime.datetime.fromisoformat(c["start"]).date(), today, 1, 14)
    for m in meetings:
        m["booked"] = booked("meeting", m["name"] + "|" + m["enquiry"], datetime.datetime.fromisoformat(m["start"]).date(), today, 2, 21)
    for m in events:
        m["booked"] = booked("event", m["name"] + "|" + m["firm"], datetime.datetime.fromisoformat(m["start"]).date(), today, 10, 28)
    del rng3, firm_by_name
    return {"today": today.isoformat(), "events": events, "staff": staff, "service_types": [n for n, _ in data.SERVICE_TYPES],
            "groups": [g for g, _ in data.GROUPS], "group_descriptions": dict(data.GROUPS), "firms": firms,
            "contacts": contacts, "enquiries": enquiries, "tasks": tasks, "calls": calls, "meetings": meetings,
            "emails": emails}


def counts(ds):
    return {k: len(ds[k]) for k in ("staff", "service_types", "groups", "firms", "contacts", "enquiries", "tasks", "calls", "events",
                                    "meetings", "emails")}


def email_body(ds_email, staff_by_key, direction):
    staff = staff_by_key[ds_email["owner"]]
    contact_first = ds_email["contact"][0]
    if direction == "in":
        return (f"Dear {staff['firstName']},\n\nThank you for your note. I attach what we hold on the file and the executors' "
                f"details. Please let me know if you need anything further to move this forward.\n\nKind regards,\n{contact_first}\n")
    return (f"Dear {contact_first},\n\nThank you for your instructions. We have started the research and will report as soon "
            f"as the first stage is complete. If anything changes at your end, please tell us.\n\nKind regards,\n{staff['firstName']} "
            f"{staff['lastName']}\n{staff['title']}\nEstate Research\n")


# --------------------------------------------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------------------------------------------
class Loader:
    def __init__(self, client):
        self.client = client
        self.made, self.kept = {}, {}
        self.ids = {"staff": {}, "service": {}, "group": {}, "firm": {}, "contact": {}, "enquiry": {}}
        self.currency = None

    def find(self, entity, attribute, value):
        rows = self.client.list_all(entity, dict(crm_api.where_params([("equals", attribute, value)]), select="id"))
        return rows[0]["id"] if rows else None

    def ensure(self, bucket, entity, key_attr, key_value, payload):
        found = self.find(entity, key_attr, key_value)
        if found:
            self.kept[entity] = self.kept.get(entity, 0) + 1
            return found
        record = self.client.create(entity, payload)
        self.made[entity] = self.made.get(entity, 0) + 1
        return record["id"]

    def prepare(self, ds):
        settings = self.client.call("GET", "Settings")
        self.currency = settings.get("defaultCurrency") or "GBP"
        for row in ds["staff"]:
            uid = self.find("User", "sfId", row["sfId"])
            if not uid:
                raise RuntimeError(f"staff user {row['userName']} (sfId {row['sfId']}) is not provisioned; run "
                                   "scripts/provision_users.py with --print-staff-json output first")
            self.ids["staff"][row["key"]] = uid

    def service_account_names(self):
        done = 0
        for user_name, (first, last) in SERVICE_ACCOUNT_NAMES.items():
            uid = self.find("User", "userName", user_name)
            if uid:
                self.client.call("PUT", f"User/{uid}", data={"firstName": first, "lastName": last})
                done += 1
        return done

    DEFAULT_DASHBOARD_IDS = {"default-activities", "default-stream"}

    def dashboard(self):
        """Give the system-wide default Home page the enquiry pipeline, but only while it is still the platform's own
        default (two dashlets with the platform's ids); a layout anyone has changed is never touched."""
        settings = self.client.call("GET", "Settings")
        current = {d["id"] for tab in settings.get("dashboardLayout") or [] for d in tab.get("layout", [])}
        if current != self.DEFAULT_DASHBOARD_IDS:
            return False
        layout = [{"name": "Overview", "layout": [
            {"id": "er-pipeline", "name": "SalesPipeline", "x": 0, "y": 0, "width": 2, "height": 4},
            {"id": "er-by-stage", "name": "OpportunitiesByStage", "x": 2, "y": 0, "width": 2, "height": 4},
            {"id": "er-open", "name": "Opportunities", "x": 0, "y": 4, "width": 2, "height": 4},
            {"id": "default-activities", "name": "Activities", "x": 2, "y": 4, "width": 2, "height": 4},
            {"id": "default-stream", "name": "Stream", "x": 0, "y": 8, "width": 4, "height": 4}]}]
        options = {"er-pipeline": {"title": "Enquiry pipeline", "dateFilter": "ever"},
                   "er-by-stage": {"title": "Enquiries by stage", "dateFilter": "ever"},
                   "er-open": {"title": "Open enquiries", "primaryFilter": "openEnquiries", "displayRecords": 8,
                               "autorefreshInterval": 0.5}}
        self.client.call("PUT", "Settings", data={"dashboardLayout": layout, "dashletsOptions": options})
        return True

    def search_contains(self):
        """List searches match anywhere in a name, not only at its start: the platform's own setting, off by default.
        Enquiry names begin "Estate of ...", so a person typing a surname would otherwise find nothing."""
        if self.client.call("GET", "Settings").get("textFilterUseContainsForVarchar") is True:
            return False
        self.client.call("PUT", "Settings", data={"textFilterUseContainsForVarchar": True})
        return True

    def staff_titles(self, ds):
        for row in ds["staff"]:
            self.client.call("PUT", f"User/{self.ids['staff'][row['key']]}", data={"title": row["title"]})

    def load(self, ds):
        staff = self.ids["staff"]
        staff_by_key = {s["key"]: s for s in ds["staff"]}
        for name in ds["service_types"]:
            self.ids["service"][name] = self.ensure("service", "ServiceType", "name", name,
                                                     {"name": name, "sfValue": name, "isActive": True})
        for name in ds["groups"]:
            self.ids["group"][name] = self.ensure("group", "FirmGroup", "name", name,
                                                   {"name": name, "description": ds["group_descriptions"][name]})
        pending = list(ds["firms"])
        for row in sorted(pending, key=lambda r: 1 if r["parent"] else 0):  # head offices before branches
            payload = {"name": row["name"], "type": row["tier"], "industry": row["industry"],
                       "billingAddressStreet": row["street"], "billingAddressCity": row["city"],
                       "billingAddressPostalCode": row["postcode"], "billingAddressCountry": "United Kingdom",
                       "phoneNumber": row["phone"], "website": row["website"], "learningPlatformAccess": row["learning"],
                       "practiceManagementSystem": row["pms"], "assignedUserId": staff[row["manager"]]}
            if row["group"]:
                payload["firmGroupId"] = self.ids["group"][row["group"]]
            if row["parent"]:
                payload["parentId"] = self.ids["firm"][row["parent"]]
            self.ids["firm"][row["name"]] = self.ensure("firm", "Account", "name", row["name"], payload)
        for row in ds["contacts"]:
            key = (row["first"], row["last"])
            existing = self.find("Contact", "emailAddress", row["email"])
            if existing:
                self.kept["Contact"] = self.kept.get("Contact", 0) + 1
                self.ids["contact"][key] = existing
                continue
            firm = self.ids["firm"][row["firm"]]
            firms = [firm] + ([self.ids["firm"][row["second"]]] if row["second"] else [])
            record = self.client.create("Contact", {"firstName": row["first"], "lastName": row["last"], "title": row["title"],
                                                    "emailAddress": row["email"], "phoneNumber": row["phone"],
                                                    "accountId": firm, "accountsIds": firms})
            self.made["Contact"] = self.made.get("Contact", 0) + 1
            self.ids["contact"][key] = record["id"]
        ccy = self.currency
        for e in ds["enquiries"]:
            found = self.find("Opportunity", "name", e["name"])
            if found:
                self.kept["Opportunity"] = self.kept.get("Opportunity", 0) + 1
                self.ids["enquiry"][e["name"]] = found
                self.original_date("Opportunity", found, e["booked"])
                continue
            payload = {"name": e["name"], "accountId": self.ids["firm"][e["firm"]], "contactsIds": [self.ids["contact"][e["contact"]]],
                       "serviceTypeId": self.ids["service"][e["service"]], "assignedUserId": staff[e["owner"]],
                       "closeDate": e["close"], "description": e["description"], "enquiryCategory": e["category"],
                       "businessType": e["business"], "clientReference": e["reference"], "deceasedName": e["deceased"],
                       "caseNumber": e["case"], "postcode": e["postcode"], "keyInformation": e["key_info"], "sfCreatedAt": e["booked"]}
            if e["stage"] == "Enquiry" and e["amount"] is not None:
                payload.update(amount=e["amount"], amountCurrency=ccy)
            oid = self.client.create("Opportunity", payload)["id"]
            self.made["Opportunity"] = self.made.get("Opportunity", 0) + 1
            self.ids["enquiry"][e["name"]] = oid
            path = []
            if e["via_quoted"]:
                path.append({"stage": "Quoted", "amount": e["amount"], "amountCurrency": ccy})
            if e["stage"] == "Instructed":
                path.append({"stage": "Instructed"})
            if e["stage"] == "Lost":
                path.append({"stage": "Lost", "lossReason": e["loss_reason"]})
            for step in path:
                self.client.call("PUT", f"Opportunity/{oid}", data=step)
        for t in ds["tasks"]:
            self.activity("Task", t["name"], t["enquiry"], {"status": t["status"], "dateEnd": t["due"], "priority": t["priority"]}, t["owner"], t["booked"])
        for c in ds["calls"]:
            self.activity("Call", c["name"], c["enquiry"], {"status": c["status"], "direction": c["direction"],
                                                            "dateStart": c["start"], "dateEnd": c["end"]}, c["owner"], c["booked"])
        for m in ds["meetings"]:
            self.activity("Meeting", m["name"], m["enquiry"], {"status": m["status"], "dateStart": m["start"], "dateEnd": m["end"],
                                                               "description": f"Location: {m['location']}"}, m["owner"], m["booked"])
        for m in ds.get("events", []):
            self.firm_meeting(m)
        for em in ds["emails"]:
            self.email(ds, staff_by_key, em)

    def original_date(self, entity, record_id, when):
        """Fill in the original (Salesforce-style) creation date where it is blank. Never replaces a date already there."""
        if not when:
            return
        row = self.client.call("GET", f"{entity}/{record_id}", params={"select": "sfCreatedAt"})
        if not row.get("sfCreatedAt"):
            self.client.call("PUT", f"{entity}/{record_id}", data={"sfCreatedAt": when})
            self.made[f"{entity} original date"] = self.made.get(f"{entity} original date", 0) + 1

    def activity(self, entity, name, enquiry, fields, owner, when=None):
        parent = self.ids["enquiry"][enquiry]
        row = self.client.list_all(entity, dict(crm_api.where_params([("equals", "name", name), ("equals", "parentId", parent)]), select="id"))
        if row:
            self.kept[entity] = self.kept.get(entity, 0) + 1
            self.original_date(entity, row[0]["id"], when)
            return
        payload = dict(fields, name=name, parentType="Opportunity", parentId=parent, assignedUserId=self.ids["staff"][owner])
        if when:
            payload["sfCreatedAt"] = when
        self.client.create(entity, payload)
        self.made[entity] = self.made.get(entity, 0) + 1

    def firm_meeting(self, m):
        """A presentation, bag drop or meeting held with a firm rather than about one enquiry."""
        parent = self.ids["firm"][m["firm"]]
        row = self.client.list_all("Meeting", dict(crm_api.where_params([("equals", "name", m["name"]), ("equals", "parentId", parent)]), select="id"))
        if row:
            self.kept["Meeting"] = self.kept.get("Meeting", 0) + 1
            self.original_date("Meeting", row[0]["id"], m["booked"])
            return
        self.client.create("Meeting", {"name": m["name"], "meetingType": m["type"], "status": m["status"], "dateStart": m["start"],
                                       "dateEnd": m["end"], "description": f"Location: {m['location']}", "parentType": "Account",
                                       "parentId": parent, "assignedUserId": self.ids["staff"][m["owner"]], "sfCreatedAt": m["booked"]})
        self.made["Meeting"] = self.made.get("Meeting", 0) + 1

    def email(self, ds, staff_by_key, em):
        parent = self.ids["enquiry"][em["enquiry"]]
        message_id = f"<{em['key']}@{STAFF_DOMAIN}>"
        # The platform replaces a message id given through the API with its own "dummy:" one, so an e-mail is found by
        # its enquiry and subject instead (the reply's subject differs from the message's).
        found = self.client.list_all("Email", dict(crm_api.where_params([("equals", "parentId", parent), ("equals", "name", em["subject"])]), select="id"))
        if found:
            self.kept["Email"] = self.kept.get("Email", 0) + 1
            return
        staff = staff_by_key[em["owner"]]
        contact = next(c for c in ds["contacts"] if (c["first"], c["last"]) == tuple(em["contact"]))
        staff_addr, client_addr = staff["emailAddress"], contact["email"]
        for direction, hour, sender, to in (("in", 10, client_addr, staff_addr), ("out", 14, staff_addr, client_addr)):
            body = email_body(em, staff_by_key, direction)
            subject = em["subject"] if direction == "in" or em["subject"].startswith("Re:") else "Re: " + em["subject"]
            payload = {"name": subject, "subject": subject, "body": body, "bodyPlain": body, "isHtml": False, "status": "Archived",
                       "from": sender, "to": to, "dateSent": f"{em['day']} {hour:02d}:{15 if direction == 'in' else 40}:00",
                       "messageId": message_id if direction == "in" else f"<{em['key']}.reply@{STAFF_DOMAIN}>",
                       "parentType": "Opportunity", "parentId": parent, "isRead": True,
                       "assignedUserId": self.ids["staff"][em["owner"]]}
            self.client.create("Email", payload)
            self.made["Email"] = self.made.get("Email", 0) + 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base-url", default=os.environ.get(crm_api.ENV_BASE_URL))
    parser.add_argument("--dry-run", action="store_true", help="build and validate the data set; send nothing")
    parser.add_argument("--print-staff-json", action="store_true", help="print the scripts/provision_users.py input and exit")
    parser.add_argument("--today", help="the date relative dates are computed from (YYYY-MM-DD; default today)")
    args = parser.parse_args(argv)
    if args.print_staff_json:
        print(json.dumps(staff_json(), indent=2))
        return 0
    today = datetime.date.fromisoformat(args.today) if args.today else None
    ds = build(today)
    if args.dry_run:
        for key, n in counts(ds).items():
            print(f"{key}: {n}")
        print("dry run: nothing was sent")
        return 0
    if not args.base_url:
        parser.error("--base-url or CRM_BASE_URL is required")
    import check_access  # noqa: E402
    problem = check_access.base_url_problem("dev", args.base_url, os.environ)
    if problem:
        print(f"{PROG}: refusing to run: {problem}", file=sys.stderr)
        return 2
    username, password = crm_api.credentials_from_env()
    client = crm_api.EspoClient(args.base_url, username, password)
    loader = Loader(client)
    try:
        loader.prepare(ds)
        renamed = loader.service_account_names()
        loader.staff_titles(ds)
        loader.load(ds)
        dashboard = loader.dashboard()
        contains = loader.search_contains()
    except crm_api.ApiError as err:
        print(f"{PROG}: {err.method} {err.path} -> HTTP {err.status}: {err.body[:300]!r}", file=sys.stderr)
        return 1
    print(f"service accounts named: {renamed}")
    print(f"home page dashboard set: {dashboard}")
    print(f"search matches anywhere in a name: set {contains}")
    for key in sorted(loader.made):
        print(f"{key}: {loader.made[key]} created")
    for key in sorted(loader.kept):
        print(f"{key}: {loader.kept[key]} already there")
    return 0


if __name__ == "__main__":
    sys.exit(main())
