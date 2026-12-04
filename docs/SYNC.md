# CRM-SYNC-001 — manual Salesforce Sync (v1, development)

Status: built and tested on `crm-dev` against **synthetic** sealed snapshots only. Nothing here has been run against live Salesforce, the 2026-11-10 snapshot, beta or production, and none of it may be until separately authorised. Architect direction: issue #108 (4 Dec 2026, 11:17Z clarifications) and the plan in PR #122 / #120. What is still to be decided for a real run is in [`SYNC-MIGRATION-SCOPE.md`](SYNC-MIGRATION-SCOPE.md).

## What it is

An administrator-only page, **Admin → Salesforce Sync**, and a restricted background worker that carries out what the administrator asks for. The administrator:

1. picks a sealed source and a comparison mode (incremental since *that source's* last import, or full) and **starts a preview**;
2. reviews what the sync *would* do — counts and reasons, and a list of the records held as conflicts with the *names* of the fields that differ — never record values;
3. optionally **decides each conflict record by record** (below), then **confirms** the preview. Confirmation is bound to the preview's digest; if the source, mapping, ownership table, checkpoint, any choice's effect, or any record the preview planned has changed, the apply is refused or the affected items are held and the run reports *partial* (or *failed*), never *completed*;
4. sees the result and the run history. Every request, preview, confirmation, start, result, cancellation and interruption is a `BusinessAudit` record (nine `sync*` kinds) and an event line.

**No one runs a command.** The worker (service `crm-sync-worker`) is always running; when an administrator requests a preview or confirms an apply it is picked up within seconds. The sync itself is **always manually initiated**: the worker starts nothing, extracts nothing, has no schedule and never contacts Salesforce. With nothing requested it asks the CRM again every 3 seconds (that is polling for a request, not a schedule of syncs) and lists the sources it can read every 30 seconds.

It never deletes, never groups, never reparents by name and never writes to Salesforce. A standard user is not shown the page and the server refuses every route to them.

## Parts

| Part | Where | Role |
|------|-------|------|
| Page | `client/custom/src/{controllers,views}/salesforce-sync` | The administrator's screen. Draws everything as text; the server re-checks the caller on every route. Lists conflicts with a Hold / Keep / Use choice per record. |
| Routes | `Classes/Sync/Api/SyncRoute.php` | Admin routes `state`, `preview`, `confirm`, `cancel`; processor routes `claim`, `sources`, `previewresult`, `heartbeat`, `finish`, `item`, `deletedids`. Admin = administrator, not API, not portal. Processor = the API account **`er-sync`** and no other. Neither may use the other's routes. |
| Service | `Classes/Sync/SyncService.php` | The run state machine, source-bound checkpoints, resolution checks, the audit, and the guarded record write. |
| Records | `SyncRun`, `SyncSource` entities | Visible to no role; writable only by the service (hooks require the service's save option; ended runs are immutable; nothing can be deleted). |
| Ownership | `metadata/app/syncOwnership.json` (v2) | Which fields Salesforce owns, which are create-only, which are immutable, which ERm owns. Every attribute the mapping loads is classified exactly once (unit-tested). |
| Engine | `sync/lib/crm_sync/`, `sync/bin/crm-sync.py` | Reads a sealed snapshot with the loader's own gate, plans, and applies through the guarded route. Its one network path is the CRM's own address (`transport.py`). |
| Worker | `scripts/sync.sh worker`, `deploy/dev/systemd/crm-sync-worker.service`, `scripts/prepare_sync_worker.sh` | See below. `scripts/sync.sh process --once` and `sources` remain for the service user only (not for hand-running as root). |

## The worker

| Property | How |
|----------|-----|
| Identity | Service user `crm-sync` (system account, no login shell, no home), group `crm-sync`. Not root, no sudo, no groups. |
| CRM account | API user **`er-sync`**: the existing read-only role *ER Reader* (no create, edit, delete or export), listed in `toolingAccounts.json`, sign-in only from the host. It cannot read or change anything except through the sync routes, which accept only this username and refuse it on every administrator route. It does **not** hold the importer's key. |
| Key | `/srv/CRM/runtime/dev/sync-worker.env` (owner `crm-sync`, `0600`, exactly `CRM_SYNC_APP_HOST`, `CRM_SYNC_APP_PORT`, `CRM_SYNC_API_KEY`), parsed not sourced; written by `prepare_sync_worker.sh` from the key file `provision_access.py` wrote. Never on a command line, never logged. |
| Command | One fixed command line: `python3 -I -B …/sync/bin/crm-sync.py worker`. No argument is taken from anywhere; no arbitrary command, shell, or file is ever run. (`sync.sh sources` / `process --once` also exist for the service user, but the dev runtime directory is root-only, so they run only inside the unit's view of the filesystem; they cannot be hand-run from a shell.) |
| Files | Reads the deployed copy of the code and `sync-snapshots` (read-only), writes only `/srv/CRM/runtime/dev/sync` (its plan files, `0600`). `/srv` is otherwise hidden, `/root`, `/home` and the Docker socket are inaccessible, the rest of the system is read-only. |
| Network | IPv4 only; the unit allows the dev application's own address and the subnet of the dev stack's own Docker network, and nothing else (no other LAN host, no other Docker network such as beta or migration, no loopback, nothing public). Salesforce and Microsoft are unreachable by construction. |
| Privileges | `NoNewPrivileges`, empty capability set, no namespaces, no `@privileged` or `@resources` system calls, no writable-executable memory, 768 MB and 64 tasks. |
| Lifetime | `Restart=always` (30 s pause), `WantedBy=multi-user.target`: **enabled at boot** (a reboot of the host has not been exercised). A single worker only (a lock in its work directory). If the CRM keeps refusing it the program exits and the service restarts it after the pause. |
| Journal | Counts and codes only (`crm-load event=… key=value`); the loader's log helper redacts anything else. The live suite checks the journal holds neither the key nor any record content nor Salesforce identifiers. |

Install (operator, by hand — nothing in the repository installs or starts a unit):

```bash
# 1. once: the API account, and its key file (as for er-reader/er-import, see ACCESS.md)
( export CRM_BASE_URL=http://<CRM_BIND_IP>:8180 CRM_TOOL_USERNAME=er-tooling CRM_TOOL_SECRET_FILE=/root/crm-access/er-tooling.secret
  python3 scripts/provision_access.py dev --key-file /root/crm-access/sync-provision-<UTC>.env )   # writes ...er-sync.env the first time
# 2. from the DEPLOYED copy (/srv/CRM/deploy/stack-<sha>): the user, directories, key file and the unit file
scripts/prepare_sync_worker.sh prepare --unit-out /etc/systemd/system/crm-sync-worker.service \
    --bridge-net "$(docker network inspect crm-dev_crm-net --format '{{(index .IPAM.Config 0).Subnet}}')" \
    --key-file /root/crm-access/sync-provision-<UTC>.er-sync.env
# 3. enable and start it
systemctl daemon-reload && systemctl enable --now crm-sync-worker
# a sealed synthetic <name>-selftest placed under .../dev/sync-snapshots is handed to the worker with
scripts/prepare_sync_worker.sh stage /srv/CRM/runtime/dev/sync-snapshots/<name>-selftest
```

After **each deploy** the worker still runs the previous copy until it is re-pointed: stop it, remove the old unit file, run step 2 from the new copy (omit `--key-file` to keep the key; the subnet is that of the dev stack's network, which Docker may change if the stack is recreated) and `systemctl start crm-sync-worker`. Check with `systemctl is-active crm-sync-worker`; the page also warns when the worker has not checked in for 90 seconds.

Stop or remove it: `systemctl disable --now crm-sync-worker && rm /etc/systemd/system/crm-sync-worker.service && systemctl daemon-reload`. Nothing is lost: a request made while it is stopped simply waits and is carried out when it starts again (live-tested); a run whose worker goes silent for 10 minutes becomes *interrupted* — never completed. The service user, its key file and work directory are left in place; delete them by hand to retire the account (and deactivate `er-sync`).

Why the snapshots belong to `crm-sync`: the loader's seal check requires a snapshot to be owned by the user reading it (directories `0700`, files `0400`). The worker therefore owns the sealed copies it reads; it never writes to them (the engine has no delete/rename/write path, unit-pinned), and the preview digest binds the manifest, so a change between preview and apply is refused. The seal protects against anyone else; it does not defend against the worker user itself.

## Checkpoints are bound to the source

A source identifies itself with **`source_id`** in its sealed manifest (1–64 characters of `A–Z a–z 0–9 . _ -`) and an extract time (`t_start`). The name of a directory is never an identity.

- The checkpoint and the "last import" baseline belong to that identity: a source with another `source_id` has its own checkpoint and starts empty; a source with **no** `source_id` can only be compared in full and has no checkpoint (the page says so and does not offer incremental).
- An **older extract** of a source than the one last applied is refused at the request and again at confirmation (regression). The same extract again is allowed (it is a no-op).
- Every record the sync writes is stamped with the source (`s` in `sfSyncBase`). A record stamped by **another declared source** is held (`source_changed`), never compared. A record stamped before sources had identities carries none and is adopted by the first identified apply (its field hashes still guard it).
- A preview's result must come back naming the source **and the extract time** it was requested for; a mismatch (another source, or an older extract swapped in under the same name) ends the run as *failed* with `source_changed` and is audited. The checkpoint advances only after a *completed*, reconciled apply (applied equals planned, nothing changed/refused/held, no error).

## Conflict review

A record changed on both sides since the last import is **held** (`conflict`). On the preview page it is listed (a link to the record, the *names* of the fields that differ — never a value) with a choice per record:

| Choice | Effect |
|--------|--------|
| **Hold** (default) | Nothing is written. The record stays in conflict at the next preview. |
| **Keep the CRM's values** | The CRM values stay; the record's baseline moves to what Salesforce showed, so only a *further* Salesforce change conflicts again. Nothing is written to the record's data. |
| **Use Salesforce's values** | The differing Salesforce-owned fields (and any other pending Salesforce-only changes) are written, each only if the CRM still holds exactly what the preview saw (compare-and-set). |

Safety rules: only a record the preview listed can be chosen, and only keep/use (anything else refuses the whole confirmation and changes nothing); there is no "all"; the choice is sent with the confirmation, stored on the apply run, **re-derived and matched against the preview's hash of what each choice would do**, and checked again on the server for every record written (an item carrying a resolution that was not confirmed in that run is refused). A record that changed again after the preview is held and the run is *failed*/*partial*. ERm-owned, create-only and immutable fields are never in a resolution. A field with no baseline (nothing to tell which side moved) cannot be resolved by a choice and stays held. The audit holds counts (`keep`, `use`), never values. Resolution is limited to 40 listed records per preview; the rest stay held.

## Rules the code enforces

- **Field-level ownership (D-S2).** For each Salesforce-owned field a three-way comparison against the last successful import: Salesforce changed and ERm did not → update; ERm changed and Salesforce did not → the local edit is kept; both changed → the whole record is **held as a conflict** (resolvable as above); no baseline and the values differ → held (`no_baseline`); baseline from a different mapping version → held (`mapping_changed`); from another source → held (`source_changed`). The baseline is a hash per field (`sfSyncBase` on the record: never shown, never audited, never exported, not editable through the application).
- **Create-only fields** (phone, email, owner, created date, assigned user, parent/account links) are written only when the record is created. **`sfId` is immutable.** ERm-owned fields (`firmGroupId`, `identityStatus`, `successorId`, teams) are never touched.
- **Ambiguity is held, not guessed (D-S2).** Duplicate Salesforce ids, an unresolvable parent, a missing/soft-deleted/looping parent, a contact whose firm is missing or not active, a value too long, a required value missing, a record deleted here — all held with a reason. No name matching, no reparenting. A new record is never created unparented when its parent could not be found.
- **Deletions are flags only (D-S3).** A record Salesforce marks deleted, or that is absent from the extract, is *counted*. Nothing is removed or retired.
- **Incremental window (D-S4).** Incremental runs compare records modified since the source's last **completed** apply's watermark, minus a 15-minute overlap; the watermark advances only when a run is *completed*, and never past the earliest record held back (including unresolved conflicts). A full comparison is always available. A partial, failed, cancelled or interrupted run does not move the checkpoint.
- **Preview binding (D-S5).** The digest covers the snapshot's manifest digest, the source identity, mapping version, ownership version, mode, watermark, the fingerprint of every planned change and of what each conflict choice would do (hashes only) and the resulting watermark. The plan itself is a 0600 file under `/srv/CRM/runtime/dev/sync/<run>/`. At apply the plan is re-derived from current state; an item whose record changed is held (`changed_after_preview`), not applied.
- **Guarded write.** Every item states what it expects to find; the compare-and-set runs under a row lock, validates with the platform's own field validation and the identity guard (a contact for a retired firm is refused), stamps the new baseline and source in the same transaction, and bumps the run's tally in that transaction. A repeated item is recognised (`already`) and not counted twice, so a restart resumes instead of repeating.
- **Audit before write.** Confirmation writes its audit in the same transaction as the apply run; the worker's claim of an apply run writes `syncApplyStarted` atomically with the status change. If the audit cannot be stored, the run does not start. Completion is judged by the **server's tally** — the worker's word is not taken.
- **One active run.** A mutex and a status check; a newer preview supersedes an older unconfirmed one; a stale preview cannot be confirmed.

## Snapshot source and the extractor

Only snapshots named `<name>-selftest.run-N`, listed from `/srv/CRM/runtime/dev/sync-snapshots`, sealed, verified, and recorded as synthetic by the loader's own gate, are eligible. The worker reads nothing under `/srv/CRM/runtime/migrate`. The 2026-11-10 snapshot was not opened. The extractor that would produce a snapshot for a real run was located **read-only** in the CRM-002 worktrees; it has no incremental mode, so v1 assumes a full extract each time and applies the incremental window to it — **this is not a real incremental extractor and is not implied to be one.** What a real source must provide, and the open decisions, are in [`SYNC-MIGRATION-SCOPE.md`](SYNC-MIGRATION-SCOPE.md).

## Scope and known limits (v1)

- Entities: **Account and Contact only**, create-only phone and email, as accepted for the initial scope. The remaining coverage is mapped in `SYNC-MIGRATION-SCOPE.md`.
- The worker publishes up to 200 source rows (100 snapshots of two runs); the page lists the eligible ones and any seen in the last 3 days. A snapshot that has to be offered must be staged (owned by `crm-sync`).
- Conflict resolution is per record, keep or use, for up to 40 listed records per preview; there is no bulk "overwrite", no merging of individual fields and no undo from the page.
- The incremental window is the last completed apply's watermark **for that source**; it relies on the source declaring `source_id`.
- `Salesforce Sync` is not scheduled, not exposed to any role other than administrator, and cannot be run against beta or production from this code.
- Reconciled with the earlier FirmGroup suite: its one skipped test (no legacy-identity firm exists to prove "no legacy firm gets a group") is skipped **by design** — it needs a freshly seeded stack that contains legacy-identity firms; the dev stack has none. It is recorded as a seeded-stack requirement below, not hidden.

## Tests

| Layer | Where | Covers |
|-------|-------|--------|
| Unit (engine) | `tests/unit/test_sync_engine.py` | three-way plan, holds, digest, watermark, apply resume, hash-only output; conflict choices (keep/use never touch other fields, converge, are bound into the digest); source binding |
| Unit (worker) | `tests/unit/test_sync_worker.py` | the worker loop (cadence, backoff, exits when refused, no argument), the one-address transport, source identity parsing, the unit's hardening directives and the prepare script's rules |
| Unit (server) | `tests/unit/test_sync.py` + `tests/unit/php/sync_harness.php` | the real service on a fake persistence layer: failed audit on confirm/claim/finish, inconsistent counts never completed, interruption, retried items, stale previews, checkpoint rules per source, older extracts, resolutions (listed only, keep/use only, confirmed in that run, counts-only audit); 22 mutations prove the checks bite; static pins on kinds, events, ownership table, routes, roles, hooks, page |
| Live | `tests/acceptance/test_sync_live.py` (S1–S13) | the whole cycle on `crm-dev`, who may call what, conflicts, changed-after-preview, interruption and resume, duplicates, protections, hash-only output, source-bound checkpoints, conflict review, and **the real worker service** (no command typed; stop/start; confinement; journal) |
| Browser | journey J12 (`scripts/browser_assurance_journeys.py`) | entry and page; preview and cancel; review, confirm, apply; a repeated preview plans nothing; **a conflict decided on the page**; a standard user turned away. Runs against the real worker service with two synthetic sources (`brsync-selftest`, `brsyncb-selftest`: one identity, a later extract) staged to the service user first. |

## Release assurance still open

Unchanged from the earlier work and **not** done by this work order: log bounds under load, audit/event reconciliation over time, restore, the full live identity matrix rerun, independent privilege review, production assurance, a seeded-stack run (including the FirmGroup no-legacy-firm check above), and any run on a real Salesforce extract. No live Salesforce, beta deployment, main merge or formal Forge dispatch was used. Infrastructure created on the dev host for this work (service user `crm-sync`, API user `er-sync`, the `crm-sync-worker` unit, `/srv/CRM/runtime/dev/sync-worker.env`) is listed here so it can be reviewed and removed.
