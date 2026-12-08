WO: CRM-COMPLETE-001
REPO: infosec-estateresearch/CRM
HOST: DOCKER1
ROOT: /srv/CRM/main
WORKTREES: /srv/CRM/worktrees
BASE: 86ac0216a78e9c8d64ad9fb435f5074926ed9c8a
BROWSER: yes

# CRM-COMPLETE-001: ERm Completion Batch 1

## 1. Identity, purpose and authority

| Item | Value |
|---|---|
| Version | v1.0 **TEXT FOR APPROVAL**, 2026-12-08. Not approved. Cannot be dispatched until the Architect approves this exact path and commit **and** the entry gates of section 9 pass. At the time of writing gates E4 and E5 are failed (section 9) |
| Issue | https://github.com/infosec-estateresearch/CRM/issues/128 (status and escalation). Continuity record: https://github.com/infosec-estateresearch/CRM/issues/129 |
| Parent items | Completion backlog Issue #127: A02, A03 (assessment and outstanding tests), A04 (demonstration), A01 (remaining items only), B01 (the single integration candidate) and the independent assurance that B03 requires. #127 is the tracker; **it is not this order's approval** |
| Product outcome | The accumulated ERm development code, and the reports, field coverage and Salesforce Sync demonstration built on it, are reviewed and tested by independent roles on one candidate, ready for the Architect's integration decision and for the Product Owner's acceptance walk |
| Governing records | `maff0000/foundry@30e6c20e8ddd981698897e1e565b4b28e64a9354`: `standards/work-order-contract.md`, `standards/build-host-governance.md`, `standards/project-continuity.md`, `standards/secure-engineering.md`, `delivery/rogue-handoff.md`. Project: `PROJECT-INITIATION-MANDATE.md`, `PRODUCT-BACKLOG.md`, `docs/REQUIREMENTS-TRACEABILITY.md`, `DECISIONS.md` (CRM-D012, CRM-D013, CRM-D053) at the base |
| Engine | ForgeV2 plugin 0.3.0 at `63b6b8ab6c6d3c12d1ef3f0aeabe2ca22fbefb82`, installed at `/srv/forgev2` (observed unmodified, `root:root`), used read-only. ForgeV2 `main` (`adb89037`) is **not** the installed engine and is not relied on |
| Assignment | The Orchestrator (Rogue) dispatches one fresh Project Lead (`forgev2-pl`). Roles: Engineer, Auditor, Tester, DevSecOps. The Orchestrator does no engineering under this order |
| Delivery autonomy | The order fixes outcomes, acceptance, boundaries and budget. Design, sequence and routine correction belong to the Project Lead and specialists |

**Provenance of the existing code (binding for every reviewer).** Everything in the frozen stack head (section 2), including the Reports page, the Salesforce labels, the development dataset tools, the sync worker, the Outlook filing and the identity work, was written and committed outside this order: by earlier orders and, for the later increments, **directly by the Orchestrator** without a Project Lead or independent review. It is **not Forge-delivered and not independently assured**, whatever tests it carries. Earlier ledgers and verdicts stay as they are; this order neither reuses nor reopens them, and no earlier verdict counts toward section 5. Evidence obtained by the Orchestrator on the development host is labelled as obtained outside the designated role and is **repeated** under this order before it supports acceptance (build-host governance, "Existing use").

## 2. Repository and workspace

| Item | Value |
|---|---|
| Starting commit | GitHub `main` `86ac0216a78e9c8d64ad9fb435f5074926ed9c8a` |
| Content source (frozen) | Branch `dev/crm-outlook-001-plan` at `77820e4e1eb79291d03f8262f1dbada5966f50fb` (draft PR #125, the head of the stacked drafts #118 to #125). **The Orchestrator and everyone else make no further commit to that branch while this order is open.** The stack is built on an older base and conflicts with `main` in many places; the held consolidation draft #126 is stale and is not used |
| Branch and worktree | `forge/CRM-COMPLETE-001`, `/srv/CRM/worktrees/CRM-COMPLETE-001`, created by the engine. No other branch, worktree, ledger or candidate is touched |
| Execution host and route | `DOCKER1:/srv/CRM/main`, the Project Lead's canonical checkout, owned by `forgev2-pl`. The Orchestrator runs on a different host and does not clone, build or test on its own host; it starts the Project Lead on DOCKER1 over the established administrative route, which is demonstrated at entry (E6) |
| Platform reference | `/srv/CRM/wo/CRM-COMPLETE-001/reference/espocrm/` (`application/`, `vendor/`, `client/`), extracted from the image pinned at the base by the operator, read-only for specialists, outside the repository, never committed; digests recorded at binding. It is the authority for every platform name, signature, route and setting |
| Protected | The ForgeV2 and Foundry installations; every other order's branch, worktree, ledger and candidate; the runtime and data of `crm-dev` (the Product Owner's evaluation environment) and `crm-beta`; every other application on the host; `main` |

## 3. Outcome and required behaviour

Five parts, one candidate. **Reuse the existing implementation. Rebuild nothing that works.** A change is made only where an acceptance criterion fails or a genuine omission is found.

**Part 0 - One integration candidate.** The Project Lead builds one branch from `main` whose tree reproduces the frozen stack head, so that reviewers and the Product Owner assess exactly the code that was exercised. Method as for #126 (one clean commit set on `main`, not a merge of the conflicting stack), with a recorded tree comparison. Documents are reconciled with #127 only where they contradict it: R14 / PBI-007 (ERic API) are superseded; held WIP and post-MVP Graylog are not completion items.

**Part 1 - Independent assessment of Reports, and the outstanding report tests (A03).** Assess the eight reports (Reports page, `Classes/Reports`, the `/Reports/:action` routes, the client views) against the original requirement and the meanings recorded in `docs/PO-WALKTHROUGH.md`; prove the tests that are still open: the audited CSV export and its boundary and refusal records, on a disposable stack (section 8), not on `crm-dev`.

**Part 2 - Field and flow reconciliation (A02), including raw-identifier display (A01 remainder).** Reconcile every original business field of R1 to R5, R7, R9, R12 and R13 against the actual screens (detail, list, filters, search, export where it applies), classify each PASS, PARTIAL or FAIL with evidence, and correct genuine omissions by native EspoCRM metadata wherever it suffices. Sweep every list and detail view for a login identifier or raw ID shown where a person's name belongs.

**Part 3 - Salesforce Sync demonstration (A04), synthetic only.** Using the existing sync (Account and Contact) and the existing disposable-stack route, produce a clean synthetic sealed source and run the full demonstration (criterion C11). Extending the sync to other objects is **not** part of this order.

**Part 4 - Independent assurance of the whole candidate.** Auditor, Tester and DevSecOps assess the candidate (section 6), each against the areas listed there, each returning PASS or FAIL for the same unchanged candidate with an explicit statement of what it did **not** assess.

## 4. Delivery boundary

|  |  |
|---|---|
| In scope | The branch content of Part 0; for Parts 1 to 3: `custom/Espo/Custom/` (metadata, i18n, layouts, Reports classes), `client/custom/src/`, `scripts/` (dataset, verifier, browser assurance, sync demonstration helpers), `sync/`, `tests/`, `docs/` (checklist, walkthrough, dataset, one reconciliation record), `security/EXTERNAL_CODE_REGISTER.yaml` where a dependency changes |
| Must not change | EspoCRM core; `deploy/` release content and pinned images except by a listed deviation; `work-orders/`; root product records; the sync's ownership table and engine rules (reviewed, not redesigned); the identity guards (reviewed; changed only to fix a failing criterion, and then listed) |
| Excluded | Merge to `main`, any release or beta deployment; any beta, production or customer data; any Salesforce, Microsoft 365 or other external access; native Outlook delivery (A05); sync of Opportunity, Task, Call, Meeting, Email or ServiceType; the service-type catalogue (**not invented**: the demo list stays, the gap is recorded for the Product Owner); WIP (on hold); Graylog (post-MVP); ERic integration (superseded); any change to `crm-dev` data, `crm-beta`, the firewall, HAProxy, routing, or other applications; new infrastructure of any kind |
| Dependencies and constraints | No new dependency by default. A needed one is proposed to the Architect and is not used before approval. Existing pins by digest. No secret in the repository. Platform interfaces cited from the platform reference. Firms, contacts and groups are never deleted or merged (CRM-IDINT-001R) |
| Data and systems | Synthetic data only. Code runs only on the designated host, in the worktree or on a disposable stack of section 8. `crm-dev` is read-only to this order (row counts only, see C12) |

### Existing behaviour this order may change

Only where a criterion in section 5 fails, and then each changed existing test line is listed in the delivery record and checked by the Auditor; no assertion is removed or weakened. Nothing else is listed in advance.

## 5. Acceptance criteria

| AC | Criterion | Evidence |
|---|---|---|
| C1 | The candidate branch is based on `86ac0216`; for every path under `custom/`, `client/`, `sync/`, `load/`, `scripts/`, `deploy/`, `security/` and `tests/`, the candidate equals the frozen stack head or the difference is listed with its reason. Paths that only `main` holds (records) are listed. A draft pull request is opened; nothing is merged | recorded tree comparison; delivery record |
| C2 | Every test suite at the candidate, run as a non-root user as documented: **0 failures**; skips listed, none for lack of PHP in the operator proof | delivery record; operator report |
| C3 | The eight reports pass the repository's known-answer verifier (40 checks at the start of this order, more if added) on a disposable stack loaded with the development dataset: **all pass**, as a staff account | operator report |
| C4 | CSV export, each of the eight reports: exactly **one** audit record per export with the user, report, filter parameters (no secret) and row count; the audit record is written **before** the file is released; an unwritable audit store (forced) yields **no** file and a plain refusal; a cell starting with `=`, `+`, `-`, `@`, tab or carriage return is neutralised | unit and operator evidence, including the forced failure |
| C5 | Report authorisation: a staff user with read level `all` on the five entities is served; a user with a lower read level on any is refused in plain words with no data in the refusal; API, portal and system users are refused; no sign-in gives 401; only GET is accepted; no route writes except the export audit. Each refusal is proven on the real route | operator report; unit tests |
| C6 | Report boundaries, each with a mutation showing the test fails if the control is removed: both end days inclusive in the viewer's time zone; a late-UTC event on the right local day; week starts Monday; `N` does not match `NG`; `PE1` does not match `PE12`; a person in two teams counted under each team and once in the total; a drill-down count equals its row count; `MAX_ROWS` and `MAX_DAYS` refuse in plain words; no injection through filter text, `LIKE` wildcards escaped | unit and operator evidence |
| C7 | Real browser (pinned image), disposable stack, as a staff user: all eight reports run, drill-down and back work, export downloads a file whose audit record exists, **0** refused requests and **0** page errors, screenshots kept. The result is **twice consecutive and identical** | operator report |
| C8 | A02 reconciliation record: every original field of R1 to R5, R7, R9, R12 and R13 with entity, screen(s), list/filter/search/export presence, PASS/PARTIAL/FAIL and the evidence; every FAIL or PARTIAL that is a genuine omission is corrected natively and re-evidenced, or is returned to the Product Owner or Architect with the reason. The service-type catalogue is reported as a gap, not filled | record in `docs/`; browser evidence |
| C9 | Raw-identifier sweep: across the list and detail views of Account, Contact, Opportunity, FirmGroup, Task, Call, Meeting and Email, **no** login identifier or raw ID appears where a person's name belongs, and no raw field name appears as a label, for the staff and Product Owner roles; a test fails when a shown custom field lacks a label | operator report; unit test |
| C10 | The Salesforce panel on firms and contacts reads with labels and the layout shows the same fields as the metadata | browser evidence |
| C11 | Sync demonstration on a disposable stack from a clean synthetic sealed source (synthetic by the loader's own gate, invented names, reserved domains): preview then apply **creates**; an immediate second preview is **no change**; a source change **updates** only fields the ownership table allows; an edit made in ERm and a different source change on the same field is **held as a conflict** and not overwritten; a preview made stale by a later change is **refused**; an apply interrupted part-way and then retried completes **without duplicates**; an unauthorised user is refused on every step; each step leaves its audit record; firms and contacts are neither deleted nor merged | operator report with row counts before and after each step |
| C12 | `crm-dev` is untouched by this order: read-only row counts of its firms, contacts, enquiries, activities and users taken before the first operator step and after the last are **identical**. The disposable stack leaves **0** containers, volumes and networks after success, failure and interruption, and the inventory of every container, network and volume **not** belonging to the run is identical before and after | operator report |
| C13 | On the same unchanged candidate commit: Auditor **PASS**, DevSecOps **PASS**, Tester **PASS**, or **INCONCLUSIVE solely for browser and live-runtime behaviour** with every sandbox-executable criterion passing. Each verdict names the candidate commit and, per assurance area of section 6, whether it was assessed. **An area not assessed is not PASS** and is reported to the Architect as a residual risk | ledger; verdicts |
| C14 | Secret, host-address and personal-data scan of the change and of all evidence: **0** findings | scan |
| C15 | Operator proof (section 8) passes on that unchanged candidate | Orchestrator report from the operator's record |

The order is complete only when C1 to C15 hold. A closed ledger alone is not acceptance. **Not part of acceptance here:** the Product Owner's functional acceptance (B04) and the product meanings listed in section 11, which are Matt's.

## 6. Verification by role

| Role | Assigned verification and evidence |
|---|---|
| Engineer | Part 0 construction; corrections for failing criteria; tests for every criterion executable without a runtime; scripts and a runbook for the criteria the operator proof runs; suite counts before and after; every changed existing test line listed |
| Auditor | Conformance to this order and section 4; Part 0 tree comparison reproduced independently; superseded expectations limited to the list; no weakened assertion; requirements-to-implementation reading of the eight reports and of the A02 record against `docs/REQUIREMENTS-TRACEABILITY.md`. PASS or FINDINGS with the candidate commit |
| Tester | Every criterion executable in the sandbox, with mutations showing new and existing tests fail when a control is removed; states what was **not** executed. PASS, FINDINGS, or INCONCLUSIVE solely for browser and live-runtime behaviour |
| DevSecOps | Authorisation and bypass review of every server route and service; secrets, dependencies and the scan; the areas below |

**Assurance areas** (each reviewer reports each area as assessed, partly assessed or not assessed): (a) identity guards, permanent IDs, audit writing and failure behaviour; (b) authorisation on every custom route (Reports, Sync, Email filing, identity corrections, user and access administration); (c) the sync worker, its service unit and its secret and file handling; (d) deploy, backup, restore and dev-guard scripts; (e) client code, including that server text reaches the page only as text; (f) the loader and dataset tools, including their refusal to touch real data and the guards on mutating runners; (g) external-code register and pinned images.

**Browser gate.** The sandbox has no network, Docker, browser or EspoCRM. The Tester reports browser behaviour `inconclusive`, never as passed; with everything else passing the Project Lead closes the ledger ESCALATED with that reason, and acceptance of those criteria comes from section 8. Under CRM-D013 this is an acceptable intermediate result and never final acceptance.

**Platform fidelity (binding).** Every platform interface, class, signature, metadata key, route and setting relied on is cited by file from the platform reference and checked there. Where server code is added or changed, a test loads every custom class against the reference with PHP; a skip is a blocking finding.

**Candidate identity.** The candidate is a commit on `forge/CRM-COMPLETE-001`. Each verdict states that commit. Any Engineer change after a PASS invalidates earlier PASS results and restarts Auditor, Tester and DevSecOps on the changed commit. If unchanged state cannot be verified, acceptance is blocked.

## 7. Budget and stop conditions

- At most **3** executions each for Engineer, Auditor, Tester and DevSecOps, including the first (CRM-D053). Counters are held by the Project Lead, persist across restarts and are never reset. Where the Tester reports inconclusive, the effective ceiling is two review rounds, because the engine closes the ledger when a reviewer is inconclusive twice running.
- A corrective successor, if needed, is a separate Work Order approved before dispatch, **at most 4 executions per role across both**. No replacement order resets a counter. Historical exhausted orders are not reopened.
- The Orchestrator records the counters it can observe (the Project Lead's returned result and the ledger copy committed with the delivery record) in Issue #129 when the run returns. Counters it cannot observe are UNKNOWN, and it dispatches no further execution until they are settled. It does not read the Project Lead's private state.
- **BLOCKED and escalated:** an exhausted budget, a failed gate, a needed change outside section 4, an unsafe or unavailable test route, or a criterion that cannot be met safely. Nothing is bypassed or relocated.

## 8. Operator proof and the bounded disposable test route (no specialist executions)

The specialists have no Docker, network or browser. Runtime criteria (C3, C4, C5, C7 to C12) are proven by an **operator stage** on the designated host, run on the unchanged candidate:

- **Operator.** A person named in the approval, running the committed scripts. The Orchestrator does not run engineering workloads on the host; it receives the operator's record. The Project Lead's account does not gain Docker access.
- **Route.** The existing `scripts/browser_assurance.py` disposable stack (its own Compose project `crm-browser-<run>`, its own internal network, synthetic data only, no published database port), extended by the Engineer with the Reports, labels, sweep and sync-demonstration journeys. No new infrastructure, no host service, firewall, routing or HAProxy change, no new account.
- **Isolation checks** (recorded): the run's resources all carry the run's prefix; the pre- and post-run inventory of everything else is identical (C12); the run has no route to `crm-dev`, `crm-beta` or Salesforce; the run is torn down after success, failure and interruption; the host's free disk and memory before the run are recorded and the run stops if free disk is under 50 GB.
- **Mutating runs never touch `crm-dev`.** The four runners that refuse without `ERM_ALLOW_DEV_POLLUTION=PO-APPROVED` stay unchanged; this order does not set that variable.
- **Early runtime check.** Before the first candidate commit, the first Engineer round is run once by the operator on a disposable stack of the pinned images; a failure goes to the second Engineer execution. The final candidate passes without a diagnostic bypass or patch.

## 9. Entry gates

| Gate | Requirement | State when written |
|---|---|---|
| E1 | Exact-version approval of this path at a named commit, with SHA-256, and the decisions of section 11 | pending |
| E2 | `main` `86ac0216` and `dev/crm-outlook-001-plan` `77820e4e` resolve in the Project Lead repository after the Project Lead's own read of GitHub (the local `main` there is `6e17669`, older); the tree comparison method of C1 is shown on a scratch copy | not yet verified |
| E3 | Engine and plugin as pinned (`63b6b8ab`, 0.3.0, unmodified, protected); no `CRM-COMPLETE-001` branch, worktree, ledger or record exists | engine observed as pinned; no such branch seen in a read-only listing |
| **E4** | **ForgeV2 sandbox acceptance has passed for the execution profile used (forgev2 Issue #5).** The ERm initiation record's stop rule: no ForgeV2 application order runs while it is BLOCKED. Runner isolation established immediately before dispatch: launcher, clean environment, denial of sensitive paths, positive control, execution identity and CLI version recorded; specialists can read the platform reference and cannot write it | **FAILED: sandbox acceptance is BLOCKED** (outside this order's authority) |
| **E5** | An approved authorised host record version designates `DOCKER1` for `develop`, `build` and `test` for this project with the classes those need, and the Project Lead verifies on the executing machine that its observed identity matches. DOCKER1 is a shared host that also runs other applications and `crm-beta`; no relocation to another host | **FAILED: no approved host record located; engine 0.3.0 may not enforce one.** Dependent work is BLOCKED, not waived |
| E6 | Remote route proven; `forgev2-pl` owns the checkout and worktree parent; no overlap with the engine or Foundry installations; the Project Lead is not in the `docker` group (observed) | partly observed |
| E7 | No other open ledger or Project Lead session for this project; coordinated with other users of the engine | not verified |
| E8 | Operator named; platform reference built and digests recorded; capacity recorded | pending |
| E9 | The order given to the Project Lead is read-only and byte-identical to the approved file | at dispatch |
| E10 | Observability and codebase-intelligence readiness recorded (below) | recorded here |

**Observability and operations manifest.** This order changes operable behaviour only where it corrects a failing criterion; the signals that prove the existing change are: the export audit record (C4) and the sync step audit records (C11). The failing state demonstrated is an unwritable audit store producing no file (C4). **No operations manifest was found in the repository at the base**; status `missing`, with no exception approved. **Codebase intelligence and Graphify:** not installed or assessed for this project; status `unassessed`. The Architect decides in section 11 whether to approve an explicit, bounded exception; nothing is installed by this order, and acceptance of anything that depends on them is held.

## 10. Communications and completion

- **Issue:** #128. Progress is event driven (gates, dispatch, candidate, verdicts, close, blockers). Escalation: Project Lead to Orchestrator; Orchestrator to the Architect (architecture, scope, exceptions) and to the Product Owner (product, permission, material risk). Specialist findings return to the Project Lead; only Engineer escalates an execution failure to it.
- **Logs (writer: Project Lead; readers: Orchestrator, Architect):** `/home/forgev2-pl/.local/state/forgev2/records/3b6369e4f8e78d83/CRM-COMPLETE-001/` with `prompts/` and per-role `dispatch/` output (the project's existing record key was observed); published to `.forge/CRM-COMPLETE-001/` on the branch. The Orchestrator does not read the private state directory.
- **Completion report:** outcome, changed paths, base and candidate commits, results for C1 to C15, the three verdicts and the candidate each assessed, per-area coverage, execution counts, evidence locations, deviations, limitations, residual risks and open questions. The output is a candidate branch and a draft pull request. The Orchestrator then records the state in #129 and updates #127 from the evidence; it ticks nothing that awaits the Product Owner.

## 11. Decisions the approval must state

1. Approval of this exact text and assignment. **Dispatch stays held** until E4 and E5 pass and are re-verified by the Project Lead; approval does not waive either.
2. The named operator for section 8, and approval of the section 8 route as the bounded disposable test route.
3. That the frozen stack head is accepted as the content source, labelled not Forge-delivered, and that no earlier ledger or verdict counts toward section 5.
4. The assurance areas and the "not assessed is not PASS" rule of section 6.
5. Whether an explicit, expiring exception is approved for the missing operations manifest and unassessed codebase intelligence (section 9), or whether they block acceptance.
6. After the candidate exists, the Architect's decision on the held draft #126 (superseded, closed or kept); and no merge before exact-head Architect approval.

**Held for Matt, not needed to dispatch** (they decide what A03 and A04 finally mean; the order tests against the meanings recorded in the walkthrough and does not settle them): whether "booked" means the date created or the event date; whether "postcode" means the firm's address or the enquiry's; whether "team" means the assignee's team; whether Deferred tasks count as outstanding; the output wanted for the geographic report (A03.7); the source of the full service-type list; whether the sync is extended beyond firms and contacts. A change of meaning after approval is a separate order.
