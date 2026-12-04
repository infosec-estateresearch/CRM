# CRM-SYNC-001 — remaining migration coverage and the real-extractor handoff

For the release decision. Nothing here has been run against Salesforce, the sealed 2026-11-10 snapshot or any real extract; this is a map built from the repository (the loader's mapping, `docs/IMPORT.md`, `docs/SYNC.md`).

## What the sync covers today, and what it does not

| Salesforce object | ERm entity | Loader (one-off import) | Sync v1 (manual, repeatable) | Gap to close before the sync could replace the import for this object |
|---|---|---|---|---|
| Account | Firm (`Account`) | yes | **create + three-way update**; phone create-only; parent/branch link create-only; group never touched | Parent changes after creation (a deliberate hold), phone changes (create-only by rule), owner changes (create-only) — decide if any should become reviewable changes |
| Contact | Contact | yes | **create + three-way update**; email and phone create-only; account link create-only | Email/phone change policy (multi-value data), moving a contact between firms, the "primary firm" rule |
| Opportunity | Enquiry | yes | **not synced** | A guarded create/update path with the same ownership table, stage/lost-reason mapping, service-type resolution (`ServiceType` must exist first), contact links, and a rule for the enquiry's identity fields |
| ServiceType (derived from Opportunity/Product values) | `ServiceType` | yes | **not synced** | Reference data; changes are rare and administrator-managed — probably "stays a loader/administrator task" |
| Task | Task | yes | **not synced** | Parent resolution (Account/Contact/Opportunity), owner required, subtype mapping, email-as-task cases |
| Call, Meeting (Event) | Call, Meeting | yes | **not synced** | As Task, plus attendee links |
| EmailMessage (+ relations) | Archived Email | yes | **not synced** | Archived emails are read-only history in ERm; a repeatable sync would need an "insert missing only" path and must never touch an email that has been re-filed from Outlook (CRM-OUTLOOK-001's duplicate rule by Message-ID) |
| User / Profile / Role | Users, teams | provisioning only | **never synced** | Staff accounts are provisioned by `provision_users.py`, not by the sync; owner resolution reads them |
| Notes, attachments, files | — | out of scope | **never** | Not part of the MVP (decision pending); attachments are excluded from the Outlook filing too |
| Deletions in Salesforce | flags | counted | **counted, never acted on** | Retirement policy (identity retire/merge) belongs to the identity corrections, not to the sync |

To extend the sync to an object: (1) add its attributes to the ownership table exactly once (the unit test refuses a mapped attribute that is unclassified), (2) add an entity to the engine's `ENTITIES` with its parent rules, (3) add its parents-first ordering and the guarded write rules in `SyncService`, (4) add it to the live, unit and mutation suites. None of this is started; Account and Contact only was the accepted initial scope.

## What a real source must provide (extractor handoff)

The sync reads a **sealed snapshot** in the loader's format and trusts only what the loader's own gate verifies. For a real (non-synthetic) run a *separate decision and work order* is needed, because the worker today refuses anything that is not recorded as synthetic (`snapshot.synthetic is not True` → refused) and has no access to the real snapshot location. When that decision is made the extract must additionally:

1. **Declare its identity** in the sealed run manifest: `"source_id": "<1–64 chars of A–Z a–z 0–9 . _ ->"` — stable for the same Salesforce org and the same extraction scope across every extract (for example one fixed token per org and object scope), and different for anything that must not share a checkpoint. Without it a source is full-comparison only and has no checkpoint.
2. **Carry a monotonic extract time** (`t_start` in the manifest, taken before the first read): an older extract of the same source is refused as a regression.
3. **Provide `SystemModstamp` for every Account and Contact row**, and soft-delete flags (`IsDeleted`), as the loader's contract version 4 requires — the incremental window and the held-record watermark depend on them.
4. **Be a full extract of the in-scope objects.** The existing extractor has no incremental mode (it was read, not run); the sync compares the full extract and uses the window only to limit work. If a real incremental extractor is wanted it is a separate piece of work, and the absent-record counts (`absent_from_snapshot`) would then mean "not in this window", which the sync would have to know. *This work does not imply that capability.*
5. **Be sealed and reach `sync-snapshots` by an operator step** (`prepare_sync_worker.sh stage`), not by the worker pulling it from anywhere. How a real sealed extract reaches that directory is an open decision.

Decisions still needed from the Architect/PO for a real run: the identity token to use per org; whether Opportunity, Task, Call, Meeting and EmailMessage join the sync (and in what order); the policy for contact email/phone changes; the retention of the 40-record resolution list limit; who may stage a snapshot; and the seeded-stack run that proves the FirmGroup "no legacy-identity firm receives a group" check.

## Open assurance (carried forward unchanged)

Log bounds under load; audit/event reconciliation over time; restore of a stack that includes sync state; a full live identity matrix rerun; independent privilege review (now including the `crm-sync` user, the `er-sync` account and the unit); production assurance; a seeded-stack run; a run on a real extract.
