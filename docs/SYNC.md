# CRM-SYNC-001 — manual Salesforce Sync (v1, development)

Status: built and tested on `crm-dev` against **synthetic** sealed snapshots only. Nothing here has been run against live Salesforce, the 2026-11-10 snapshot, beta or production, and none of it may be until separately authorised. Architect direction: issue #108 (4 Dec 2026) and the plan in PR #122 / #120.

## What it is

An administrator-only page, **Admin → Salesforce Sync**, with a command-line mechanism underneath. The administrator:

1. picks a sealed source and a comparison mode (incremental since the last successful import, or full) and **starts a preview**;
2. reviews what the sync *would* do — counts and reasons only (created / updated / rebased, and what is held back and why), never record content;
3. **confirms** the preview. Confirmation is bound to the preview's digest; if the source, mapping, ownership table, checkpoint, or any record the preview planned has changed, the apply is refused or the affected items are held and the run reports *partial*, never *completed*;
4. sees the result and the run history. Every request, preview, confirmation, start, result, cancellation and interruption is a `BusinessAudit` record (nine `sync*` kinds) and an event line.

It never deletes, never groups, never reparents by name, never schedules itself and never writes to Salesforce. A standard user is not shown the page and the server refuses every route to them.

## Parts

| Part | Where | Role |
|------|-------|------|
| Page | `client/custom/src/{controllers,views}/salesforce-sync` | The administrator's screen. Draws everything as text; the server re-checks the caller on every route. |
| Routes | `Classes/Sync/Api/SyncRoute.php` | Admin routes `state`, `preview`, `confirm`, `cancel`; processor routes `claim`, `sources`, `previewresult`, `heartbeat`, `finish`, `item`, `deletedids`. Admin = administrator, not API, not portal. Processor = an API account with the Import role. Neither may use the other's routes. |
| Service | `Classes/Sync/SyncService.php` | The run state machine, the audit, and the guarded record write. |
| Records | `SyncRun`, `SyncSource` entities | Visible to no role; writable only by the service (hooks require the service's save option; ended runs are immutable; nothing can be deleted). |
| Ownership | `metadata/app/syncOwnership.json` (v2) | Which fields Salesforce owns, which are create-only, which are immutable, which ERm owns. Every attribute the mapping loads is classified exactly once (unit-tested). |
| Engine | `sync/lib/crm_sync/`, `sync/bin/crm-sync.py` | Reads a sealed snapshot with the loader's own gate, plans, and applies through the guarded route. No network except the loopback CRM API. |
| Processor | `scripts/sync.sh process --once` | Root-only, dev-only, no beta mode. Publishes the sources it can offer, then carries out one requested preview or one confirmed apply. |

### Trigger-bridge decision (needs the Architect)

Only the host can read the sealed snapshots, so a run requested in the browser must be picked up by a host program. In v1 that program is `scripts/sync.sh process --once`, **run by hand** (or by a test). It is not installed as a service or timer. The page says plainly when the processor has not checked in recently (`processorAlive`), and a run whose processor goes silent for 10 minutes becomes *interrupted* — never completed. Whether the processor becomes a managed unit, and how it is supervised, is a separate decision; this work did not create it.

## Rules the code enforces

- **Field-level ownership (D-S2).** For each Salesforce-owned field a three-way comparison against the last successful import: Salesforce changed and ERm did not → update; ERm changed and Salesforce did not → the local edit is kept; both changed → the whole record is **held as a conflict**; no baseline and the values differ → held (`no_baseline`); baseline from a different mapping version → held (`mapping_changed`). The baseline is a hash per field (`sfSyncBase` on the record: never shown, never audited, never exported, not editable through the application).
- **Create-only fields** (phone, email, owner, created date, assigned user, parent/account links) are written only when the record is created. **`sfId` is immutable.** ERm-owned fields (`firmGroupId`, `identityStatus`, `successorId`, teams) are never touched.
- **Ambiguity is held, not guessed (D-S2).** Duplicate Salesforce ids, an unresolvable parent, a missing/soft-deleted/looping parent, a contact whose firm is missing or not active, a value too long, a required value missing, a record deleted here — all held with a reason. No name matching, no reparenting. A new record is never created unparented when its parent could not be found.
- **Deletions are flags only (D-S3).** A record Salesforce marks deleted, or that is absent from the extract, is *counted*. Nothing is removed or retired.
- **Checkpoint (D-S4).** Incremental runs compare records modified since the last **completed** apply's watermark, minus a 15-minute overlap; the watermark advances only when a run is *completed*, and never past the earliest record held back. A full comparison is always available. A partial, failed, cancelled or interrupted run does not move the checkpoint.
- **Preview binding (D-S5).** The digest covers the snapshot's manifest digest, mapping version, ownership version, mode, watermark, the fingerprint of every planned change (hashes only) and the resulting watermark. The plan itself is a 0600 file under `/srv/CRM/runtime/dev/sync/<run>/`. At apply the plan is re-derived from current state; an item whose record changed is held (`changed_after_preview`), not applied.
- **Guarded write.** Every item states what it expects to find; the compare-and-set runs under a row lock, validates with the platform's own field validation and the identity guard (a contact for a retired firm is refused), stamps the new baseline in the same transaction, and bumps the run's tally in that transaction. A repeated item is recognised (`already`) and not counted twice, so a restart resumes instead of repeating.
- **Audit before write.** Confirmation writes its audit in the same transaction as the apply run; the processor's claim of an apply run writes `syncApplyStarted` atomically with the status change. If the audit cannot be stored, the run does not start. Completion is judged by the **server's tally** (applied == planned, nothing changed/refused/failed/held, no engine error) — the processor's word is not taken.
- **One active run.** A mutex and a status check; a newer preview supersedes an older unconfirmed one; a stale preview cannot be confirmed.

## Snapshot source and the extractor

Only snapshots named `<name>-selftest.run-N`, listed from `/srv/CRM/runtime/dev/sync-snapshots`, sealed, verified, and recorded as synthetic by the loader's own gate, are eligible. The processor reads nothing under `/srv/CRM/runtime/migrate`. The 2026-11-10 snapshot was not opened. The extractor that would produce a snapshot for a real run was located **read-only** in the CRM-002 worktrees; it has no checkpoint (incremental) mode, so v1 assumes a full extract each time and applies the incremental window to it. A real-source run needs the Architect to decide how a fresh sealed extract reaches `sync-snapshots`.

## Scope and known limits (v1)

- Entities: **Account and Contact only.** Phone and email are create-only.
- A held conflict has **no resolution action** yet; it is counted and stays held until the data is reconciled by hand or a later work order adds a resolution step.
- The incremental checkpoint is the last completed apply's watermark regardless of source; running against a different source after another can regress it. The page shows the checkpoint.
- `Salesforce Sync` is not scheduled, not exposed to any role other than administrator, and cannot be run against beta or production from this code.

## Tests

| Layer | Where | Covers |
|-------|-------|--------|
| Unit (engine) | `tests/unit/test_sync_engine.py` | three-way plan, holds, digest, watermark, apply resume, hash-only output |
| Unit (server) | `tests/unit/test_sync.py` + `tests/unit/php/sync_harness.php` | the real service on a fake persistence layer: failed audit on confirm/claim/finish, inconsistent counts never completed, interruption, retried items, stale previews, checkpoint rules, retired-firm refusal; 11 mutations prove the checks bite; static pins on kinds, events, ownership table, routes, roles, hooks, page |
| Live | `tests/acceptance/test_sync_live.py` (S1–S10) | the whole cycle on `crm-dev`, who may call what, conflicts, changed-after-preview, interruption and resume, duplicates, protections, hash-only output |
| Browser | journey J12 (`scripts/browser_assurance_journeys.py`) | entry and page; preview and cancel; review, confirm, apply; a repeated preview plans nothing; a standard user turned away. The processor must be run by hand for the duration (`scripts/sync.sh process --once` in a loop) with a synthetic source named `brsync-selftest` prepared first. |

## Release assurance still open

Unchanged from the earlier work and **not** done by this work order: log bounds under load, audit/event reconciliation over time, restore, the full live identity matrix rerun, independent privilege review, production assurance, a seeded-stack run, and a full J1–J12 run on the final stacked build (recorded in the PR for this change). No live Salesforce, beta deployment, main merge, formal Forge dispatch or new infrastructure was used.
