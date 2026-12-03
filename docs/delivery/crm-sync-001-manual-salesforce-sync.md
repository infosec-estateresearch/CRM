# CRM-SYNC-001 — Manual Salesforce Sync (prepared, not yet built)

**Status: prepared for CGPT Architect review.** Nothing here is built and **no Salesforce access of any kind is used or needed to prepare it**: everything below is checked against this repository's documents and the synthetic self-test fixtures. Salesforce is not contacted until the Product Owner records the L1/L2/L3 authorisations required by `docs/MIGRATION-DECISIONS.md` §5. No beta, no new infrastructure, no Trinity engineering.

## 1. What "manual sync" means here (proposed)

An operator, on request, brings the CRM up to date with Salesforce by repeating the existing migration in the same safe way: **read-only extract → sealed snapshot → preview → apply**. Nothing runs by itself (no schedule). Nothing is ever written to Salesforce. It is a one-way refresh (Salesforce to CRM) for the transition period before cutover; it is not two-way synchronisation.

## 2. What already exists (verified in the repository)

| Piece | Where | What it gives the sync |
|---|---|---|
| Read-only extract, sealed snapshot, reconcile status | `crm-migrate` (CRM-002), `docs/MIGRATION-DECISIONS.md`, `docs/SALESFORCE-ADMIN-SETUP.md` | Integration user with no create/edit/delete; levels L1 metadata, L2 counts, L3 records, each needing the PO's recorded authorisation |
| Idempotent loader | `load/` (`docs/IMPORT.md`): every record keyed on its immutable `sfId`; a re-run on the same snapshot makes **zero writes**; it **never deletes**; unmappable values are left empty and listed as exceptions; updates send only the attributes that changed | The apply step already exists |
| Synthetic fixtures | `<name>-selftest` snapshots; every synthetic Account carries the marker `SENTINEL-7f3a`; `dev` loads only synthetic snapshots, `beta` only extracts | A safe place to build and prove the sync |
| Load identity | the `ER Import` user: read and import only; **cannot choose a group or move a firm** (FirmGroup rules) | Salesforce data can never populate groups |
| Identity guard and audit | FirmID, parent/branch, contact links and group moves are guarded and audited; business audit and structured event files | The sync's writes are visible like any other |

## 3. Gaps the sync must close (design findings)

| # | Finding | Why it matters |
|---|---|---|
| G1 | As `docs/IMPORT.md` describes it, an update sends the attributes that differ from the CRM's current values (to be confirmed against the loader code when S1 is built). After go-live (or during the transition, once staff edit firms and contacts here) a re-run would **overwrite a CRM edit** with the older Salesforce value. | The central design decision (D-S2). |
| G2 | No preview: the loader reports after it has written. | A manual sync needs a counts-only "what would change" first (S1). |
| G3 | `Account.parentId` is set in a second pass from Salesforce's `ParentId`; a head office edited in the CRM would be reverted by a re-run. | Parent/branch edits are now made in the CRM (CRM-UX-001); covered by D-S2. |
| G4 | Groups are never set from Salesforce (rule). A firm created by the sync is independent; later membership is the CRM's. | Nothing to build; the preview must say so. |
| G5 | Deletions in Salesforce are only flagged (`exceptions`), never mirrored. | Keep; report counts (D-S3). |
| G6 | A sync run is not itself an audit event. | Add a `syncRun` business-audit record and one structured event per run (counts only, operator, snapshot id). |
| G7 | No extractor (`crm-migrate`, `migrate.sh`) was found in this branch (`dev/crm-ux-001`); only its documents and the loader are here. | Confirm where it is built and run before S2. |

## 4. Proposed delivery (each step proved on synthetic fixtures on crm-dev only)

| Step | What | Evidence |
|---|---|---|
| S1 **Preview** | `sync.sh preview dev <snapshot>`: reads the sealed snapshot and the CRM, writes nothing; reports counts only per entity: would create, would update (by field group), unchanged, conflicts (CRM changed since the last sync *and* Salesforce changed), Salesforce-deleted flagged, exceptions by reason | unit tests on a fixed mini-snapshot; live run on a `-selftest` snapshot; proof that it made no write (record counts, audit counts unchanged) |
| S2 **Field ownership** | A declared table (in `load/contract/`) of which fields Salesforce owns and which the CRM owns after first load; the apply step never overwrites a CRM-owned field that staff changed (it lists it as a conflict) | contract test; live conflict case |
| S3 **Apply** | `sync.sh apply dev <snapshot> --preview <preview id>`: refuses unless that preview is the latest for this snapshot, applies exactly what the preview listed, then re-reads and proves the counts | idempotence: a second apply writes zero; no delete; no group, no `firmGroupId` touched |
| S4 **Record of the run** | one `syncRun` business-audit record and one `erm.sync.run.completed` event (counts, snapshot id, operator, mode); never record content | audit consistency check |
| S5 **Operator procedure** | step list in `docs/SYNC.md`: authorisations, who runs it, how to read the preview, how to stop, how to restore | review |

The operator entry point is a command on DOCKER1 (like `load.sh`), not a screen. A button in the CRM is a separate decision (D-S1).

## 5. Decisions needed from the Architect and Product Owner

| # | Question | Recommendation |
|---|---|---|
| D-S1 | Who triggers a sync, and from where? | An operator on DOCKER1 (command), with the Product Owner's recorded approval per run. No schedule, no screen button for now. |
| D-S2 | After first load, if a field was changed in the CRM and also differs in Salesforce, which wins? | The CRM wins for fields staff edit here (declared table); Salesforce wins only for fields staff cannot edit. A conflict is reported, never overwritten. |
| D-S3 | Records deleted in Salesforce? | Flag in the preview and report only; never delete or retire automatically. |
| D-S4 | Scope of one run: everything, or only records changed since the last sync (`SystemModstamp`)? | Changed-since for routine runs, with a full comparison available; decided when L2 counts are authorised. |
| D-S5 | A `…-extract` snapshot directory dated 2026-11-10 is listed under `/srv/CRM/runtime/migrate/snapshots` on DOCKER1 (only the directory names were listed; nothing was opened). Is it to be used for anything? | No: it is left sealed and unread; the sync is proved on `-selftest` fixtures only until the PO authorises L3. |

## 6. Not in scope

Two-way sync, Salesforce writes, scheduled or event-driven sync, importing Notes, FirmGroup seeding, WIP, any beta or production run, new infrastructure.

## 7. Authorisation gates (unchanged)

Before L1: CRM-002 accepted, integration user and External Client App per `docs/SALESFORCE-ADMIN-SETUP.md`, the synthetic self-test passed, the PO's L1 authorisation recorded. Before L2 and L3: as `docs/MIGRATION-DECISIONS.md` §5. The sync adds none and removes none.
