#!/usr/bin/env python3
"""CSV export of Accounts and Contacts through the EspoCRM REST API.

Called by scripts/export.sh:

    export_csv.py dev|beta --base-url URL --out <runtime>/backups/export-<name>

CRM-007R: the base URL must be exactly the target's own (check_access.
base_url_problem) and --out a new directory export-[A-Za-z0-9._-]+ directly
under the target's backup directory (check_access.export_out_problem); both
are checked before any request. Credentials come from CRM_TOOL_USERNAME /
CRM_TOOL_SECRET_FILE. Values are written verbatim (no spreadsheet-formula
escaping) so the export is a faithful copy of the data.
"""

import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_access  # noqa: E402
import crm_api  # noqa: E402

EXPORTS = {
    "Account": ("accounts.csv", [
        "id", "name", "parentId", "parentName", "type", "industry",
        "practiceManagementSystem", "learningPlatformAccess",
        "billingAddressStreet", "billingAddressCity", "billingAddressPostalCode",
        "billingAddressCountry", "phoneNumber", "emailAddress", "website",
        "createdAt", "modifiedAt",
    ]),
    "Contact": ("contacts.csv", [
        "id", "firstName", "lastName", "emailAddress", "phoneNumber",
        "accountId", "accountName", "createdAt", "modifiedAt",
    ]),
}


def export(client, out_dir):
    """Write one CSV per entity type; return {entityType: row_count}."""
    os.makedirs(out_dir, mode=0o700, exist_ok=True)
    counts = {}
    for entity_type, (filename, columns) in EXPORTS.items():
        records = client.list_all(entity_type, {"select": ",".join(columns)})
        path = os.path.join(out_dir, filename)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for record in records:
                writer.writerow({c: "" if record.get(c) is None else record.get(c)
                                 for c in columns})
        counts[entity_type] = len(records)
    return counts


def main(argv=None, transport=None, environ=None):
    environ = os.environ if environ is None else environ
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", choices=("dev", "beta"))
    parser.add_argument("--base-url", default=environ.get(crm_api.ENV_BASE_URL, ""))
    parser.add_argument("--out", required=True,
                        help="new directory <target runtime>/backups/export-<name>")
    args = parser.parse_args(argv)
    problem = (check_access.base_url_problem(args.target, args.base_url, environ)
               or check_access.export_out_problem(args.target, args.out, environ))
    if problem:
        print(f"export_csv: refusing to run: {problem}", file=sys.stderr)
        return 2
    try:
        username, password = crm_api.credentials_from_env(environ)
        client = crm_api.EspoClient(args.base_url, username, password, transport)
        os.mkdir(args.out, 0o700)  # fails if it appeared meanwhile
        counts = export(client, args.out)
    except crm_api.ConfigError as err:
        print(f"export_csv: {err}", file=sys.stderr)
        return 2
    except (crm_api.ApiError, OSError) as err:
        print(f"export_csv: {err}", file=sys.stderr)
        return 1
    print(json.dumps({"out": args.out, "counts": counts}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
