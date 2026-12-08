# The development data set (CRM-DATA-001)

Status: **loaded on `crm-dev` on 2026-12-08.** Development only. Nothing here is, or is derived from, real client,
Salesforce or Microsoft 365 data.

## Why it was replaced

The first development stack grew by accident: every automated suite, browser journey and acceptance run created its own
firms, contacts, enquiries, users and audit rows, and none of them cleaned up (the rules say firms and contacts are never
deleted). By 2026-12-08 the stack held about 3,500 firms, 1,600 firm groups, 1,300 contacts, 500 enquiries and 600 users,
nearly all named by a test run (`acc-ef-firm-…`, `SENTINEL-…`, `BR UxSimilar …`). Enquiries were assigned to accounts such as
`acc-ef-user-…` and `br-admin` that carry no human name, so the screens showed login identifiers where a person's name
belongs. None of it was usable for a Product Owner's evaluation.

## What the data set is

Invented, small and complete enough to walk through every screen as an employee would. All of it is **invented**: the firms,
people, the deceased persons in the enquiries and the case numbers. Any likeness to a real firm or person is chance.
Telephone numbers are in the ranges Ofcom reserves for drama use, e-mail and web addresses are at the reserved
`example.test` domain, streets are invented, and the deceased's postcode is only the area and sector. The towns and the
shape of the postcodes are real so the screens look as they will in use; the firms' postcodes are plausible, not checked
against any real premises.

| Area | What is there |
|---|---|
| Staff | 7 named people (first and last name, job title, email, team, role `ER User`). They own firms, enquiries and activities. Their generated passwords were discarded unused, except that one account, Priya Raman, was signed into once to review every screen as an employee sees it (it has its own password in a root-only file). A password can be issued with `scripts/provision_users.py --reset` if a walkthrough needs one |
| Service types | 10 estate-research services (heir tracing, missing beneficiary tracing, family tree reports, …) |
| Firm groups | 6, one of them an alliance of independent firms (members that are not branches of one head office) |
| Firms | 38 across the UK (three in the Peterborough and Stamford area, so postcode reports have a second region beside Nottingham): head offices with branches, group members, independents, a barrister's chambers, an accountant, will writers, a prospect and one firm that has ceased trading. Tiers, industries, practice systems and learning-platform access vary |
| Contacts | 60 named people with job titles, e-mail and telephone; three are linked to a second firm |
| Enquiries | 56 across all four stages (10 Enquiry, 15 Quoted, 22 Instructed, 9 Lost), each with firm, contact, service type, quoted fee, owner, close date, category, client reference, deceased's name, case number and key information. Quoted, Instructed and Lost ones were moved through the stages by an API update, so each has stage history |
| Activities | 94 tasks (most completed, some open and due), 52 calls, 25 meetings about enquiries and 9 held with firms (presentations, bag drops, one introduction) (past ones held, planned ones spread across the next fortnight's working days), and 30 e-mail conversations on the enquiries (a message in and a reply, 60 archived e-mails) |
| Search | list searches match anywhere in a name (the platform's own setting `textFilterUseContainsForVarchar`, off by default, switched on by the loader). Enquiry names begin "Estate of …", so searching by surname would otherwise find nothing |
| Home page | the system default is now the enquiry pipeline, enquiries by stage, open enquiries, activities and stream, so a user with nothing assigned still sees the business. It is applied only while the default is still the platform's own; a layout anyone has changed is never touched |

Dates are computed from the day of loading: open enquiries close in the future, closed ones in the past, held calls and
completed tasks in the past, planned ones in the future. The platform records the day of loading as the creation date of every record and that cannot be changed. The original
(Salesforce-style) creation date, `sfCreatedAt`, is filled in with an earlier, stable date on every enquiry and activity so that
"booked" and "created" date ranges in the reports have something to separate. It is filled only where blank and never replaced.

The loader names the four service accounts (`er-tooling`, `er-import`, `er-sync`, `er-reader`) "ERm Data Service",
"ERm Importer", "ERm Sync Service" and "ERm Reader" so that "Created by" shows a role, not a login. Nothing else about them
changes.

## How it was loaded

1. A deploy-time backup of `crm-dev` was taken (`scripts/backup.sh dev`).
2. A clean baseline was built beside the live database: the same table structures, with only these rows carried over,
   byte for byte: the seven kept accounts (`admin`, the four service accounts, `po-admin`, `po-user`) and the platform's own `system` user (first omitted by mistake, see below) with their password
   hashes, keys, flags, authenticator data and active sessions; roles, teams, dashboard templates, currency and scheduled-job
   settings; and the Product Owner's own sign-in and action history. Every other table started empty.
3. With the application stopped, the baseline tables were swapped in by `RENAME TABLE` and the old tables were moved intact
   to a sibling database, `espocrm_pre_reset_20261208`. **Nothing was deleted.** Reverting is the same swap in reverse.
4. The seven staff were provisioned (`scripts/provision_users.py`), then `scripts/seed_dev_dataset.py` created everything above through
   the product's API as the tooling account, so every hook (identity guard, audit, events) ran. Firms and contacts were not
   created by SQL, and the identity rules (a firm or contact is retired or superseded, never deleted) were not touched.

## What went wrong on the way, and was put right

Recorded so the next person does not repeat it.

- The baseline first omitted the platform's own `system` user. Between about 11:17 and 11:22 on 2026-12-08 the daemon logged "System user is not found" every ten seconds and the login page did not render. The row was copied back from the preserved tables at about 11:22 and the errors stopped. Anyone who tried to sign in in those minutes saw a failure.
- A second run of the loader created every e-mail again: the platform replaces a message id supplied through the API with its own `dummy:` id, so the "already there" test never matched. The 60 later copies were removed through the API (soft delete, each later twin of an earlier e-mail with the same enquiry, subject and send time); the loader now matches on enquiry and subject, and a test pins it.
- Telephone numbers were first stored as bare digits and a few reply subjects read "Re: Re:". Both were corrected on the loaded records and in the generator.
- Searching an enquiry by surname found nothing at first (the platform matches only the start of a name by default, and every enquiry begins "Estate of"); found when walking the guide as a staff user, fixed by the setting above.
- 'Sync' on the Admin menu now has no source: see "Parked" below.

## What was kept, and what the Product Owner had made

The Product Owner's accounts `po-admin` and `po-user` were carried over unchanged (same password hash, same flags). Before the
switch the Product Owner had created no firm, contact, enquiry, task, call, meeting, email, note or preference, and had
saved no filter; a sweep of every table with a user-reference column found only sign-in rows, action history, sessions and
security events, all carried over. The sweep was repeated after the switch against the preserved tables, covering the
minutes the Product Owner was signed in before it: still no record, task, call, meeting, email, note or preference. If the Product Owner creates records, they are in the new database and the loader never
touches them: it only adds what is missing.

## Preserved and parked, nothing deleted

- **`espocrm_pre_reset_20261208`** (same database server, same credentials as crm-dev's database): every table of the old crm-dev, exactly as it stood, 148 tables. Reverting is the same `RENAME TABLE` swap in reverse with the stack stopped. It holds the old test data, including the roughly 3,500 firms and 600 users, which cannot be removed from a live system under the identity rules.
- **Backup `crm-dev-20261208T111626Z`** under the dev runtime's `backups/`, taken immediately before the swap, with its checksums; the earlier backups are untouched.
- **`sync-snapshots.parked-20261208`** beside `sync-snapshots` in the dev runtime: the three synthetic selftest snapshot directories the sync worker used to publish as sources. They were moved because applying them would have created test-named firms; move them back to restore the sources.
- Neither the old database nor the parked directory is deleted until the Architect decides (checklist W-6).

## Keeping it clean

- **Do not run the live suites, the acceptance suites or the browser journeys against `crm-dev`.** They create records that
  cannot be removed. Run them on a stack made for the purpose (an Architect decision; none exists for this yet), and
  keep `crm-dev` for the Product Owner's evaluation.
- `scripts/seed_dev_dataset.py` is idempotent: run it again and it creates only what is missing. It never edits or removes
  anything a person made.
- The earlier small "Demo" set of `scripts/seed_walkthrough.py` is superseded. The sample messages on the File email page
  still file correctly (an unknown sender is filed without creating a contact); see [PO-WALKTHROUGH.md](PO-WALKTHROUGH.md).

## The beta data set as a foundation

Assessed from the documents only. Nothing in crm-beta was opened, queried or counted, and nothing was copied or moved.

- **It cannot be copied into `crm-dev`.** The migration-data rules say the synthetic crm-dev never receives customer data
  ([MIGRATION-DATA-HANDLING.md](MIGRATION-DATA-HANDLING.md)); crm-dev is also reachable by the Product Owner's workstation
  over plain HTTP. That would need a recorded Architect decision at least, and masking.
- **What beta holds is not stated in the documents.** [BETA.md](BETA.md) describes it as the environment that holds customer
  data, installed only from a release bundle and never seeded with synthetic data, in a temporary single-tester UAT mode the
  Product Owner has already accepted. The checklist (R-8) records that no real extract has yet been loaded under the migration
  rules. Whether beta currently holds anything worth testing against is therefore unknown to me.
- **So the better foundation for user acceptance testing is beta itself, not a copy of it.** It is built for that: its own
  edge, source allow-list, named accounts and release procedure. What it needs is a real extract loaded under
  [IMPORT.md](IMPORT.md) and the Architect's authority (R-8, R-14). This dataset stays the foundation for the Product
  Owner's evaluation until then.
- **What I need to answer properly:** permission to run `scripts/uat_records.py beta` (read-only counts of records without a
  Salesforce key) and to read per-object counts and owner-resolution rates from the beta database, which show shape and
  quality without opening any content; and a decision whether UAT proceeds in beta.
