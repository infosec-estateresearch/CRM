#!/usr/bin/env python3
"""CRM-INT-001: the small, named synthetic data set the Product Owner walks through (docs/PO-WALKTHROUGH.md). Dev only.

Everything is invented and carries the word "Demo" in its name, so it can be found by searching "Demo" and removed by name
later: two firms in one firm group (a parent and a branch), one independent firm, three contacts, two enquiries, and one
task, call and meeting on the first enquiry. Contact addresses use the reserved example.test domain; one contact has the
address the File email samples use as their sender, so the filed sample shows on that contact's history.

Idempotent: a record that already exists (same exact name) is left alone. Nothing is ever changed or deleted.

    python3 scripts/seed_walkthrough.py --base-url http://<dev bind>:8180 [--dry-run]

Credentials come from CRM_TOOL_USERNAME / CRM_TOOL_SECRET_FILE (the tooling account), as for every other script here.
"""

import argparse
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import crm_api  # noqa: E402

GROUP = "Demo Group Alder"
FIRMS = [
    {"name": "Demo Alder & Co LLP", "group": True, "tier": "Tier 1", "industry": "Solicitor"},
    {"name": "Demo Alder Leeds Branch", "group": True, "parent": "Demo Alder & Co LLP", "tier": "Tier 1", "industry": "Solicitor"},
    {"name": "Demo Birch Legal", "group": False, "tier": "Tier 3", "industry": "Other Legal Service"},
]
CONTACTS = [
    {"first": "Alex", "last": "Sample", "email": "alex.sample@client-one.example.test", "firm": "Demo Alder & Co LLP"},
    {"first": "Robin", "last": "Example", "email": "robin.example@alder.example.test", "firm": "Demo Alder & Co LLP"},
    {"first": "Jo", "last": "Birch", "email": "jo.birch@birch.example.test", "firm": "Demo Birch Legal"},
]
ENQUIRIES = [
    {"name": "Demo - Alder engagement 2027", "firm": "Demo Alder & Co LLP", "amount": 12000},
    {"name": "Demo - Birch review", "firm": "Demo Birch Legal", "amount": 4500},
]


def find(client, entity, name, field="name"):
    rows = client.list_all(entity, crm_api.where_params([("equals", field, name)]))
    return rows[0] if rows else None


def ensure(client, entity, name, data, dry, made, field="name"):
    row = find(client, entity, name, field)
    if row:
        made[entity + " (kept)"] = made.get(entity + " (kept)", 0) + 1
        return row["id"] if row else None
    made[entity] = made.get(entity, 0) + 1
    return None if dry else client.create(entity, data)["id"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base-url", default=os.environ.get(crm_api.ENV_BASE_URL))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if not args.base_url:
        parser.error("--base-url or CRM_BASE_URL is required")
    username, password = crm_api.credentials_from_env()
    client = crm_api.EspoClient(args.base_url, username, password)
    me = client.call("GET", "App/user")["user"]["id"]
    made, ids = {}, {}
    group = ensure(client, "FirmGroup", GROUP, {"name": GROUP}, args.dry_run, made)
    for firm in FIRMS:
        data = {"name": firm["name"], "billingAddressPostalCode": "ZZ99 9ZY", "industry": firm["industry"], "tier": firm["tier"]}
        if firm["group"] and group:
            data["firmGroupId"] = group
        if firm.get("parent") and ids.get(firm["parent"]):
            data["parentId"] = ids[firm["parent"]]
        ids[firm["name"]] = ensure(client, "Account", firm["name"], data, args.dry_run, made)
    for c in CONTACTS:
        firm = ids.get(c["firm"])
        data = {"firstName": c["first"], "lastName": c["last"], "emailAddress": c["email"]}
        if firm:
            data.update(accountId=firm, accountsIds=[firm])
        ids[c["last"]] = ensure(client, "Contact", c["last"], data, args.dry_run, made, field="lastName") if not find(client, "Contact", c["email"], "emailAddress") else None
    close = (datetime.date.today() + datetime.timedelta(days=45)).isoformat()
    for e in ENQUIRIES:
        firm = ids.get(e["firm"])
        data = {"name": e["name"], "closeDate": close, "amount": e["amount"], "assignedUserId": me}
        if firm:
            data["accountId"] = firm
        ids[e["name"]] = ensure(client, "Opportunity", e["name"], data, args.dry_run, made)
    parent = ids.get(ENQUIRIES[0]["name"])
    link = {"assignedUserId": me}
    if parent:
        link.update(parentType="Opportunity", parentId=parent)
    soon = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=3)).strftime("%Y-%m-%d 10:00:00")
    later = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=3)).strftime("%Y-%m-%d 11:00:00")
    ensure(client, "Task", "Demo - send the timetable", dict(link, name="Demo - send the timetable", status="Not Started", dateEnd=soon), args.dry_run, made)
    ensure(client, "Call", "Demo - introductory call", dict(link, name="Demo - introductory call", status="Planned", dateStart=soon, dateEnd=later), args.dry_run, made)
    ensure(client, "Meeting", "Demo - kick-off meeting", dict(link, name="Demo - kick-off meeting", status="Planned", dateStart=soon, dateEnd=later), args.dry_run, made)
    for key in sorted(made):
        print(f"{key}: {made[key]}")
    print("dry run: nothing was written" if args.dry_run else "walkthrough data ready: search for 'Demo'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
