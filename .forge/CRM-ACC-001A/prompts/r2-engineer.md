# Engineer, execution 2 - Work Order CRM-ACC-001A (continuation before the first commit)

You are the Engineer. Change ONLY the worktree /srv/CRM/worktrees/CRM-ACC-001A (never touch any other path). Expected HEAD: 4073b54526c4ba03bb359e48357e5680f6bed87e (the base; nothing is committed). The worktree holds your uncommitted work of execution 1: **keep, correct and extend it**. Do not commit.

## Time limit (binding)
Dispatched at 2026-11-30T13:36Z. **Deadline 13:56 UTC** (20 minutes later); your final report must be returned by 14:01 UTC. The engine kills a run at 30 minutes and keeps no report. Write files as you go, simplest complete path first. Check `date -u` between items. At the deadline stop and report with an `UNFINISHED:` list (empty if none). If stopped, leave usable work in the worktree.

## Governing approval (binding, verbatim; it governs the Work Order text)
Wording in the Work Order that says it is for approval or not yet in force predates this approval and is superseded. Items 4 to 10 and 17, the firm branches related panel and the other exclusions of Work Order section 4 are not work for this order. Lines of the approval addressed to the Orchestrator are not specialist work.

> [PRODUCT OWNER / CGPT ARCHITECT → ROGUE]
>
> CRM-ACC-001A v1.0 APPROVED.
>
> PR #111.
>
> Path:
> work-orders/CRM-ACC-001A.md
>
> Commit:
> 3e7cc553ee0d34778e4aaa6551f3ce6cd62c623c
>
> File SHA-256:
> 38715de116be646ce4048ff33d2d8f7b960dd8f6cca6de9af995c7b6fc38227f
>
> Base:
> 4073b54526c4ba03bb359e48357e5680f6bed87e
>
> Budget: three executions per role, cumulative maximum four including a separately approved successor.
>
> All nine decisions in section 11 accepted for Part A.
>
> Withdraw the original CRM-ACC-001 v1.0 undispatched and close PR #110 as superseded.
>
> The proposed delivery split is accepted. Part B and Part C retain their own exact-version approval gates and execution budgets.
>
> The documented reviewer-independence limitations are accepted for Part A only. Independent evidence and complete reviewer verdicts remain mandatory.
>
> REQUIRED OUTCOME:
>
> - Two human user types: Administrator and User.
> - Equivalent ordinary business functionality.
> - Administrator-only user management.
> - Admin → Users navigation.
> - Hide unavailable actions and the WIP action.
> - Default enquiry ownership works correctly.
> - Preserve all identity integrity controls.
> - Demonstrate the complete outcome through real browser and API testing.
>
> Assign the missing firm branches panel to CRM-UX-001 so that it is not forgotten.
>
> Continue preparing AUDIT, FirmGroup and the remaining ACC parts.
>
> Do not spend further delivery time on non-blocking housekeeping or general infrastructure improvements.
>
> No beta deployment. No live account changes.
>
> Complete entry gates and dispatch.
>
> Rogue owns implementation, engineering decomposition and routine decisions.
>
> Return completed outcomes or genuine blockers.
>
> Proceed.


## Operator gate report on your execution 1 (verbatim)
Write no part of this report into any file in the worktree or the scratch directory, including comments and notes. Every unfinished item below is yours to resolve (items 1 to 4 and the two to-resolve points are unfinished). Where a step failed for a reason in the diagnosis, correct the journey/expectation; where the product itself must change (e.g. an Admin section that is only in the overflow part of the navigation, or enquiry deletion offered/accepted for an administrator), change the product within the delivery boundary at supported extension points, citing the platform reference.

GATE: FAIL

Orchestrator runtime gate 1 for CRM-ACC-001A on the uncommitted work after Engineer execution 1.
Operator runtime evidence for the Engineer only. Not acceptance; it replaces no review or criterion.

All stages ran. Changed files: 73, all inside the delivery boundary. The gate runs the unit suite and the browser assurance command only: a runtime criterion that command does not exercise has no gate evidence.

| Stage | Verdict | Detail |
|---|---|---|
| unit | PASS | non-root, PHP and platform reference, no network: Ran 830 tests in 76.540s OK |
| full-run-1 | FAIL | exit 1, 300 s, 155 evidence files; exit 1, expected 0 |
| full-run-2 | FAIL | exit 1, 306 s, 155 evidence files; exit 1, expected 0 |
| identical-verdicts | FAIL | 76 and 76 steps, 0 differ |
| every-step-passed | FAIL | 72 of 76 steps passed in the first run |
| verify-genuine | FAIL | exit 1, expected 0 |
| nothing-left | PASS | 0 run resources remain at the end |
| host-safety | PASS | 0 actions outside the run's own resources; 102 unrelated host events or differences, not the run's |

## full-run-1: output (end)
```
[runner] J4/user/set-branch-parent: passed
[runner] J4/user/change-branch-parent: passed
[runner] J4/user/link-second-firm: passed
[runner] J4/user/switch-primary-firm: passed
[runner] J4/user/change-enquiry-firm: passed
[runner] J4/user/related-panels: passed
[runner] J4/user/branch-parent-screen: passed
[runner] J4/user/branches-panel: passed
[runner] J5/user/delete-firm-record: passed
[runner] J5/user/delete-contact-record: passed
[runner] J5/user/delete-firm-list: passed
[runner] J5/user/delete-contact-list: passed
[runner] J5/user/delete-contact-related: passed
[runner] J5/user/merge-firm: passed
[runner] J5/user/merge-contact: passed
[runner] J5/user/merge-enquiry: passed
[runner] J5/user/unlink-primary-firm: passed
[runner] J5/user/audit-edit: failed
[runner] J5/user/audit-remove: passed
[runner] J6/user/administration-area: passed
[runner] J6/user/import-area: passed
[runner] J6/user/user-create-screen: passed
[runner] J6/user/request-create-user: passed
[runner] J6/user/request-edit-user: passed
[runner] J7/user/nav-entry: failed
[runner] J7/user/users-route: passed
[runner] J7/user/administer-users-request: passed
[runner] J7/user/admin-page-no-frame: passed
[runner] failed steps: ['J5/administrator/audit-edit', 'J5/user/audit-edit', 'J7/administrator/nav-entry', 'J7/user/nav-entry']
[browser-assurance] FAILED: runner reported a failed step or error (exit 1)
```

## full-run-2: output (end)
```
[runner] J4/user/set-branch-parent: passed
[runner] J4/user/change-branch-parent: passed
[runner] J4/user/link-second-firm: passed
[runner] J4/user/switch-primary-firm: passed
[runner] J4/user/change-enquiry-firm: passed
[runner] J4/user/related-panels: passed
[runner] J4/user/branch-parent-screen: passed
[runner] J4/user/branches-panel: passed
[runner] J5/user/delete-firm-record: passed
[runner] J5/user/delete-contact-record: passed
[runner] J5/user/delete-firm-list: passed
[runner] J5/user/delete-contact-list: passed
[runner] J5/user/delete-contact-related: passed
[runner] J5/user/merge-firm: passed
[runner] J5/user/merge-contact: passed
[runner] J5/user/merge-enquiry: passed
[runner] J5/user/unlink-primary-firm: passed
[runner] J5/user/audit-edit: failed
[runner] J5/user/audit-remove: passed
[runner] J6/user/administration-area: passed
[runner] J6/user/import-area: passed
[runner] J6/user/user-create-screen: passed
[runner] J6/user/request-create-user: passed
[runner] J6/user/request-edit-user: passed
[runner] J7/user/nav-entry: failed
[runner] J7/user/users-route: passed
[runner] J7/user/administer-users-request: passed
[runner] J7/user/admin-page-no-frame: passed
[runner] failed steps: ['J5/administrator/audit-edit', 'J5/user/audit-edit', 'J7/administrator/nav-entry', 'J7/user/nav-entry']
[browser-assurance] FAILED: runner reported a failed step or error (exit 1)
```

## every-step-passed: output (end)
```
J5/administrator/audit-edit
J5/user/audit-edit
J7/administrator/nav-entry
J7/user/nav-entry
```

## verify-genuine: output (end)
```
[browser-assurance] REJECTED: step not passed: J5/administrator/audit-edit
[browser-assurance] REJECTED: step J5/administrator/audit-edit does not match the declared expectation
[browser-assurance] REJECTED: step record not passed: J5/administrator/audit-edit.json
[browser-assurance] REJECTED: step not passed: J5/user/audit-edit
[browser-assurance] REJECTED: step J5/user/audit-edit does not match the declared expectation
[browser-assurance] REJECTED: step record not passed: J5/user/audit-edit.json
[browser-assurance] REJECTED: step not passed: J7/administrator/nav-entry
[browser-assurance] REJECTED: step J7/administrator/nav-entry does not match the declared expectation
[browser-assurance] REJECTED: step record not passed: J7/administrator/nav-entry.json
[browser-assurance] REJECTED: step not passed: J7/user/nav-entry
[browser-assurance] REJECTED: step J7/user/nav-entry does not match the declared expectation
[browser-assurance] REJECTED: step record not passed: J7/user/nav-entry.json
```

## Orchestrator notes
- Diagnosis of the failed steps (from the step evidence; verify each):
- J7 nav-entry, both user types: the journey waits for `#navbar` to be visible, and the browser reports that element as hidden while the page is loaded, so the step stops before it looks for the Admin section. Wait on something the browser can see. **Whether the section works is therefore unproven.** The step screenshot (administrator) shows the left navigation with no Admin entry visible without expanding it; the new group is listed after `_delimiter_`, which the platform treats as the start of the overflow part (`isTabMoreDelimiter`, `client/lib/original/espo-main.js`). The order asks for an Admin section in the left navigation: check where the platform renders it and prove that on the screen.
- J5 audit-edit, both user types: the direct request sends `recordType: "Changed"`, which is not one of the field's options, and is answered 400 by validation. A refusal counts only when it is the identity control's own: send a change that passes validation and require the control's 403 with the record unchanged. **Whether the server refuses a valid edit by an administrator is not shown by this run.**
- `verify-genuine` and `every-step-passed` follow from those four failed steps.
- The unit suite ran here with 0 skipped; the one skip reported from the Engineer sandbox did not occur.
- A runtime stage passing does not make a criterion met: the points below are not exercised by the declared journeys, or were read from the change. Items 1 to 4 are unfinished.
- 1. Item 2 and A1, enquiry deletion: **no step exercises it**, neither whether it is offered nor a direct request. Read from the change, not exercised at runtime: for `Opportunity` no screen definition disables remove or mass remove, and there is no server-side delete refusal (delete and remove hooks exist for `Account`, `Contact` and `IdentityAudit` only). `ER User` is denied delete by its role; a native administrator is not bound by roles. Item 2 says no enquiry is deleted through the product by either user type, so for the administrator it appears unmet. It needs the server refusal, no screen offering the action (item 13), and proof by browser step and direct request for both user types.
- 2. A10: **no step or declaration checks that the WIP menu item is absent** from the firm page, for either user type. The browser proof is required.
- 3. A2: the Admin entry is shown to work after a refresh; **"under a different host name" is exercised by no step** (the run uses one application name).
- 4. A19: the create screen default is checked, and that Edit is offered to the creator on the saved record; **no step saves an edit by the creator on that record** (A19: the enquiry "can then be edited by its creator").
- To resolve against the order, not exercised by any step: item 2 turns bulk export off for `ER User`; nothing in the change alters export for administrators, while the order requires the ordinary business rights of both user types to be the same. State the result and cite it.
- Declared and exercised: A15 for the actions in journey J5 (not offered to both types, each with a direct request); A16 (new journey J7, two consecutive runs above); A18 (the frame check, and any request to another host fails a step); the rest of A2 (section and route absent or refused for a User, user creation and edit refused by direct request).


## Where things are (unchanged)
- Work Order (read in full): /srv/CRM/wo/CRM-ACC-001A/work-orders/CRM-ACC-001A.md . Its full text is also appended at the end of this prompt.
- Platform reference (read-only, authority for every platform name/signature/route/setting; never copy into the worktree): /srv/CRM/wo/CRM-ACC-001A/reference/espocrm/
- Current records (read-only): /srv/CRM/wo/CRM-ACC-001A/reference/records/
- Scratch directory: /srv/CRM/worktrees/.forge-scratch/CRM-ACC-001A
- Unit suite, from the worktree: CRM_PLATFORM_REFERENCE=/srv/CRM/wo/CRM-ACC-001A/reference/espocrm PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests/unit
- Leave no bytecode, cache or scratch file in the worktree. No network/Docker/browser/EspoCRM for you; install nothing. State plainly what you did not execute. Public repository: no secret, host address, personal or firm data.
- Boundary: Work Order section 4 only (custom/Espo/Custom/, client/custom/, config/, scripts/, tests/, docs/, load/examples/role-map.example.json, README.md). Hiding is never the control: every server refusal stays and is tested by direct request. The WIP handler file stays byte-identical.
- The browser command deploys custom/Espo/Custom and client/custom/src only; a client file elsewhere is not deployed by it.
- The gate will run again on a new lab run: the unit suite (0 skipped), the browser command twice with identical per-step verdicts and all steps passing, `verify`. Keep host-side code small and direct; list changed files that execute on the host. For the browser parts of A1, A2, A10, A15, A16, A18, A19 say whether your expectations and journeys exercise them (including a step proving the WIP item is absent for both types, a "different host name" step for the Admin entry if the runner can do it safely, a step where the creator saves an edit on the enquiry, and enquiry deletion not offered and refused by direct request for both types, with the server refusal for the administrator too).

## Final report requirements
- The report MUST END with exactly one line: `GATE-READY: yes` or `GATE-READY: no` (yes = everything the running application and the browser assurance command need is in place and the unit suite passes).
- Include suite counts, every changed existing test line (cumulative since the base), changed files that execute on the host, platform citations, the `UNFINISHED:` list, and what you did not execute.

## Work Order text (verbatim)

WO: CRM-ACC-001A
REPO: infosec-estateresearch/CRM
HOST: DOCKER1
ROOT: /srv/CRM/main
WORKTREES: /srv/CRM/worktrees
BASE: 4073b54526c4ba03bb359e48357e5680f6bed87e
KNOWN_COMMIT: 4073b54526c4ba03bb359e48357e5680f6bed87e
BROWSER: yes

# CRM-ACC-001A: two user types, access and screens

## 1. Identity, purpose and authority

| Item | Value |
|---|---|
| Version | v1.0 **FOR APPROVAL**, 2026-11-30. First part of CRM-ACC-001 v1.0 (approved, **not dispatched**), cut at its size gate E7. **Not in force until approved at this exact path and commit** |
| Issue | https://github.com/infosec-estateresearch/CRM/issues/108 (this order and the split); https://github.com/infosec-estateresearch/CRM/issues/95 (package) |
| Priority and parent item | P0. CRM-PBI-036 |
| Product outcome | Staff have two named user types with the same ordinary business rights, only administrators administer, and actions the server refuses, with the WIP action, are not offered |
| Direction and decisions | Issue https://github.com/infosec-estateresearch/CRM/issues/91; CRM-D044, CRM-D049, CRM-D057; `PROJECT-INITIATION-MANDATE.md`; the Architect delivery mission and the preparation direction of 2026-11-27, relayed by the Product Owner; the CRM-BROWSER-001R approval of 2026-11-30 (Issue #102), which carries two usability items into this order; the Product Owner / Architect assurance decision of 2026-11-30 (Issue #102), which accepts one selector deviation for removal during CRM-ACC-001 and carries the remaining advisories (both now item 17, in CRM-ACC-001B); the Product Owner / Architect approval of CRM-ACC-001 v1.0 with its section 11 decisions (Issue #108) |
| Governing FOUNDRY | `maff0000/foundry@39cc45c25aa5305b60f4c4af1557bee8cec0bf20`: `standards/work-order-contract.md`, `standards/secure-engineering.md`, `standards/product-records.md` |
| Engine | ForgeV2 plugin 0.3.0, `63b6b8ab6c6d3c12d1ef3f0aeabe2ca22fbefb82`, at `/srv/forgev2`, unmodified |
| Assignment | The Orchestrator (Rogue) dispatches one Project Lead (`forgev2-pl` on DOCKER1). Roles: Engineer, Auditor, Tester, DevSecOps |
| Delivery autonomy | This order fixes outcomes, acceptance, boundaries and budget. Design, order of work and routine corrections belong to the Project Lead and specialists |

## 2. Repository and workspace

| Item | Value |
|---|---|
| Base | `4073b54526c4ba03bb359e48357e5680f6bed87e` (tree `5dd2dbf84f64eb0f1e6a3032c9021a920bbb454d`): the accepted candidate of **CRM-BROWSER-001R** (Issue #102), already held by the Project Lead repository on branch `forge/CRM-BROWSER-001R`. Its application files reached `main` through pull request #109 (merge `86ac0216a78e9c8d64ad9fb435f5074926ed9c8a`). The base differs from that `main` only by documents, product records and Work Orders (32 files); no file under code, configuration, deployment, test, load or security directories differs (proved by a compare). The accepted result of this order is integrated onto `main` by a reviewed merge of its changes |
| Branch and worktree | `forge/CRM-ACC-001A`, `/srv/CRM/worktrees/CRM-ACC-001A`, created by the engine |
| Current records | `/srv/CRM/wo/CRM-ACC-001A/reference/records/`: `DECISIONS.md`, `PRODUCT-BACKLOG.md`, `PRODUCT-VISION.md`, `PROJECT-INITIATION-MANDATE.md`, `docs/IDENTITY.md` and `docs/LOGGING.md` as at `main` `86ac0216`, read-only. They govern where the copies in the base are older or absent; this order changes none of them |
| Execution host and route | `DOCKER1:/srv/CRM/main`; the Orchestrator runs on another host and starts the Project Lead on DOCKER1 over its established administrative route |
| Platform reference | `/srv/CRM/wo/CRM-ACC-001A/reference/espocrm/`: `application/`, `vendor/` and `client/`, extracted from the image pinned at the base, `espocrm/espocrm:10.0.12@sha256:b50245d1e291b2636116b0396ce0d06018ffcded6a6c61c7af2420443a20f3ec`. Read-only, outside the repository, never committed. Digest of each directory (SHA-256 over the `sha256sum` lines of its files in byte order of their paths, each path written from `espocrm/`): application `c06e7a4650db42d81f90ae2f02e8b5b75aea5631ef4a1fd51088ca9a21e1d187`, vendor `8be4d761df69aa5e2ff408426906a72c08960301ff625c9c10f35876de3b28bb`, client `63f1a941832f42663448645fb18375b2d1856b01d6899303327e8840f900b2de`. **It is the authority for every platform name, signature, route and setting** |
| Protected | ForgeV2 and Foundry installations; every existing ledger, branch, candidate and pull request; live runtimes; the checkout `ROOT` except as the engine itself writes it |

## 3. Outcome and required behaviour

Two human user types, **Administrator** and **User**, with equivalent ordinary business functionality; only administrators manage users, privileges and platform configuration; no screen offers an action that the server refuses.

This order delivers the items below, numbered as in CRM-ACC-001 v1.0. Item 9 (tooling account) and item 17 (browser assurance carry-over) belong to CRM-ACC-001B, and items 4 to 8 (temporary passwords, forced change, session end, password audit and length, second factor) to CRM-ACC-001C, each under its own approval; item 10, with criterion A8, is deferred to production readiness (approved 2026-11-30). Until those are delivered, sign-in, password and tooling behaviour stay as at the base. Nothing here authorises a deployment.

- **Item 1.** Human accounts are native **Administrator** or one standard role, `ER User`, which replaces `ER Staff`, `ER Intake` and `ER Manager`. Service accounts stay separate, named and restricted; the import role is unchanged.
- **Item 2.** `ER User`: create, read and edit **all** firms, contacts, enquiries and activities; no deletion of identity records; activities soft-deleted with history; no deletion of enquiries by either user type through the product; mass update excludes protected identity fields and relationships; **bulk export off** until CRM-AUDIT-001 proves export auditing; no user, role, configuration or reference-data administration. The ordinary business rights of an administrator and of a User are the same, proved by one permission matrix run for both.
- **Item 3.** An **Admin** section in the left navigation, visible only to native administrators, with exactly one entry, **Users**, with a user-management icon, navigating to `#Admin/users` as a relative route. Native extension mechanisms and styling; the existing navigation is unaffected. A standard user sees neither and is refused the route and the API.
- **Item 11.** Extension upload and impersonation are off. A configuration check fails when any setting of this order is changed.
- **Item 12.** The WIP menu item, "Open WIP / Revenue" on the firm page (at the base the only WIP entry in `custom/` metadata: `clientDefs/Account.json`, `menu.detail.buttons`), is **hidden** for every user, including administrators. Its handler, code, identifiers and documentation are preserved so that it can be offered again by a small change. WIP is on hold; nothing else about it changes.
- **Item 13.** **Unavailable actions are not offered.** Where the server refuses an action for an account kind, no screen offers it: delete (record view, list mass action, related panel) and merge of firms and contacts, merge of enquiries, unlinking a contact's primary firm, edit and delete of identity audit records, and any other refusal declared in the browser expectations at the base. Native settings are used where they exist (platform reference: `clientDefs` `removeDisabled`, `massRemoveDisabled`, `mergeDisabled`, and relationship panel settings), checked for each screen. **Hiding is never the control:** every server refusal stays and stays tested by direct request.
- **Item 14.** **No product screen calls another site.** The administration page's vendor frame is switched off (platform reference: setting `adminPanelIframeDisabled`, listed in `application/Espo/Resources/defaults/systemConfig.php`, read by view `views/admin/index` in `client/lib/original/espo-admin.js` and applied in `client/res/templates/admin/index.tpl` as `iframeDisabled`), and the configuration check of item 11 covers it.
- **Item 15.** **A user keeps hold of the enquiry they create.** On the enquiry create screen, Assigned User is already filled with the signed-in user (a native setting or supported extension point, cited from the platform reference) and can be changed before saving. A User who saves without touching that field can open and edit the enquiry afterwards. The browser journeys stop assigning the user by hand and prove the default on the screen; creation by API, import and service accounts keeps its present behaviour.
- **Item 16.** **Identity audit records, administrator included.** At the base the administrator is offered edit and delete on identity audit records and the server refuses both. Item 13 removes both offers for every account, on every screen that can open such a record; the server refusal stays and stays tested.

## 4. Delivery boundary

|  |  |
|---|---|
| In scope | `custom/Espo/Custom/`, `client/custom/`, `config/`, `scripts/`, `tests/` (including the browser expectations, account kinds and journeys of the browser assurance command), `docs/`; **added to v1.0**: `load/examples/role-map.example.json` and the sentence of `README.md` that names a replaced role |
| Must not change | `.forge/` of other orders unless the scope row names them, `work-orders/`, root product records, EspoCRM core |
| Excluded | items 4 to 10 and 17 of CRM-ACC-001 (passwords, forced change, second factor, tooling account, client addresses behind the proxy, browser assurance carry-over); the branches related panel on the firm screen (carried to the firm usability work; the journeys keep declaring it `not offered`); FirmGroup permissions beyond reserving them for both user types; logging beyond the audit named here; e-mail delivery of passwords (the native generate-and-send route needs a mail server and is not used); any change to a running environment |
| Dependencies and constraints | no new package, image, third-party or installable extension, or vendored file; custom code at supported EspoCRM extension points only; no secret in the repository |
| Data and systems | synthetic data only. No beta, production, real data, off-host store or Salesforce access. No deployment or merge. No WIP change beyond hiding the action of section 3 (WIP is on hold) |

### Existing behaviour this order supersedes
Only the following existing expectations change. Another existing assertion may change only where it contradicts a criterion in section 5, and then it is extended or replaced with an equally strict one. Every changed existing test line is listed; the Auditor checks each. Nothing else is removed or weakened: The numbers are those of CRM-ACC-001 v1.0.

- **Expectation 1.** The three business roles and their expected levels (`config/access/roles.json`, `tests/unit/access_policy.py`, fixtures, `docs/ACCESS.md`) are replaced by `ER User`.
- **Expectation 4.** Tests and documentation asserting that the firm page offers the "Open WIP / Revenue" action are changed to assert that it is not offered. Tests of its handler and identifiers are kept.
- **Expectation 5.** The browser expectations at the base: account kinds become Administrator and User; results declared `refused` for actions now hidden (including the administrator's identity audit edit and delete) become `not offered`, with the server refusal still proved by a direct request.
- **Expectation 6.** The browser journey that sets Assigned User by hand when a non-administrator creates an enquiry is changed to leave the field as offered and to assert the default.

## 5. Acceptance criteria

Numbered as in CRM-ACC-001 v1.0.

| AC | Criterion | Evidence |
|---|---|---|
| A1 | Permission matrix for both types, by API and browser: **100 %** as specified; every escalation attempt refused | suite, operator browser run |
| A2 | Standard user: Admin section absent; `#Admin/users` and the user administration API refused; administrator: entry works after refresh and under a different host name | operator browser run |
| A9 | The configuration check fails on each deliberate change | unit tests, operator report |
| A10 | The WIP menu item is absent from the firm page for both user types, by browser; its handler file is unchanged against the base | unit tests, operator browser run |
| A15 | **0** screens offer an action of item 13 to either user type; each of those actions sent directly to the API is still refused with data unchanged | browser assurance run, route suite |
| A16 | The browser assurance command passes for both user types, **twice consecutively**, including a new journey for the Admin section; its evidence holds **0** passwords or secrets | operator report |
| A19 | For each user type the enquiry create screen offers the signed-in user as Assigned User, and an enquiry saved without touching it can then be edited by its creator; **0** journey steps set the field by hand | browser assurance run, unit tests |
| A18 | The administration page renders no frame to another site, and the browser run records **0** requests to any host other than the application | unit tests, browser assurance run |
| A11 | Every test suite present at the base, run as a non-root user as documented in the repository: **0 failures**. The only new skips allowed are tests needing PHP, gated like existing ones, each listed; the operator proof runs them with PHP present, none skipped for lack of PHP | delivery record, operator report |
| A12 | On the same unchanged candidate commit: Auditor **PASS**, DevSecOps **PASS**, and Tester **PASS**, or **INCONCLUSIVE solely for browser and live-runtime behaviour** with every sandbox-executable criterion passing | ledger |
| A13 | Operator proof (section 8) passes on that unchanged candidate | Orchestrator report |
| A14 | Secret scan: 0 findings; no credential, host address, personal, customer or firm data in the change | scan |

The order is complete only when every criterion in this table holds. A closed ledger alone is not acceptance.

## 6. Verification by role

| Role | Assigned verification and evidence |
|---|---|
| Engineer | implementation; automated tests for every criterion executable without a runtime; scripts for the runtime criteria that the operator proof runs; suite counts before and after; every changed existing test line listed |
| Auditor | conformance to this order and section 4; superseded expectations limited to the list; no weakened assertion. PASS or FINDINGS with the candidate commit |
| Tester | every criterion executable in the sandbox, including mutations showing new tests fail when a control is removed; states what was **not** executed. PASS, FINDINGS, or INCONCLUSIVE solely for browser and live-runtime behaviour |
| DevSecOps | authorisation bypass review of every route this order changes or relies on; secrets, dependencies and secret scan. PASS or FINDINGS |

**Browser gate.** The sandbox has no network, Docker, browser or EspoCRM, and PHP is not assumed. Under the engine's browser gate the Tester reports browser behaviour `inconclusive`, never as passed, and, when everything else passes, the Project Lead closes the ledger **ESCALATED** with that reason without a further Tester execution. Under CRM-D013 this is an acceptable intermediate result and **never final acceptance**: that needs section 8. Approval of this order approves this assignment.

**Platform fidelity (binding).** Every platform interface, class, signature, metadata key, route, setting, selector and screen element relied on is cited by file from the platform reference, and each reviewer checks it there. Unit-test stand-ins declare no platform symbol that is absent from the reference, and match its signatures. Where the order adds or changes server code, a test loads every custom class against the reference with PHP and `CRM_PLATFORM_REFERENCE` set; the Engineer and Tester run it, and a skip is a blocking finding. A refusal is proven only by the control's own refusal on a route that exists.

**Reviewer independence.** No reviewer prompt holds an earlier verdict, finding or gate report, and the Orchestrator stages none for reviewers: gate reports go to the Engineer only and are removed from the staging directory before reviewers are dispatched. The delivery records and scratch directories of other Work Orders are covered by empty mounts (launcher SHA-256 `a6b6420bfcfa33dd8eb9a95cd60d9557b2988829dbf4816d44e95f60d053e912`, shown with a control on 2026-11-30). This order's ledger and specialist outputs are private to the Project Lead account and enter the worktree only after close. **Not prevented by this order:** (a) the shared repository's Git objects, through which a reviewer role can read the predecessors' reviews (shown in the preflight); (b) this order's scratch directory, which the reviewers of one round share and which persists into later rounds; (c) text about earlier orders carried in the base tree and the staged records: delivery records under `.forge/` (20 directories) and verdicts, statuses or findings in older Work Order files, documents, product records and code comments. The base tree holds no delivery record of CRM-BROWSER-001 or CRM-BROWSER-001R. Reviewer prompts tell reviewers not to read or rely on any of these, which is an instruction, not a control.

## 7. Budget and stop conditions

- At most **3** executions each for Engineer, Auditor, Tester and DevSecOps. Any Engineer change restarts the three reviews. **Where the Tester reports inconclusive, the effective ceiling is two review rounds**, because the engine closes a ledger when one reviewer is inconclusive twice in a row, so a second round can end ESCALATED with findings open.
- A corrective successor, if later needed, is a separate Work Order whose exact text is approved before dispatch; **at most 4 executions per role across both**.
- **BLOCKED and escalated:** an exhausted budget, a failed gate, a needed change outside section 4, or a criterion that cannot be met safely.

## 8. Operator proof (no specialist executions)

On a disposable runtime of the pinned images (own project name, internal network, synthetic data only), with the unchanged candidate: deploy with the real release scripts; run the suites; run the browser journeys for both user types, including the Admin section. Evidence holds no credential or personal data.

**Early runtime check.** Before the first commit, one operator runtime gate on the Engineer's work using the browser assurance command on a disposable runtime. The final candidate passes with no diagnostic bypass or patch. Time windows, report handling and execution reservation follow the browser assurance orders. A full run of the runner at the base's application files took 429 to 435 seconds in four operator runs (136 steps, four account kinds). The run network must give the lab host no address on it, as the accepted runner requires.

## 9. Entry gates

| Gate | Requirement |
|---|---|
| E0 | Predecessor accepted (Issue #102) and merged through pull request #109; the compare of section 2 holds |
| E1 | Exact-version approval: path, commit, file SHA-256, bound base, budget, and the decisions of section 11 |
| E2 | Base resolves in the Project Lead repository, which already holds it (nothing is fetched), and satisfies section 2; `forge-start` accepts it, proved on a scratch copy. Shown on 2026-11-30 (Issue #108) and repeated at entry |
| E3 | Engine and plugin as pinned; no `CRM-ACC-001A` branch, worktree, ledger or record exists |
| E4 | Runner isolation established for this engine immediately before dispatch: hardened mount and PID namespace launcher, clean environment, in-context denial of sensitive paths, positive control and process sentinel; execution identity and CLI version recorded. Any adverse result blocks dispatch; a specialist can read the platform reference and cannot write it, and its digests match. The launcher covers other Work Orders' records and scratch directories, proved by a probe with a control. Each reviewer role's own command line is shown, on a copy of the base, to run its checks (the PHP class-load test unskipped, the unit suite, a scratch mutation copy and the secret scan). Shown for the three reviewer roles on 2026-11-30 (Issue #108); repeated if the engine, CLI, launcher, base or reference changes. A check that cannot run is reported before a reviewer execution is spent |
| E5 | No other open ledger or Project Lead session for this project; coordinated with other users of the engine |
| E6 | The order given to the Project Lead is read-only and byte-identical to the approved file |
| E7 | Size check: if the Project Lead judges the outcome cannot fit the budget, it stops before Engineer dispatch and proposes a split |

## 10. Communications and completion

- **Issue:** https://github.com/infosec-estateresearch/CRM/issues/108. Progress is event driven (gates, dispatch, candidate, verdicts, close, blockers). Escalation: Project Lead to Orchestrator; Orchestrator to the Architect (architecture, scope) and the Product Owner (product, permission, material risk).
- **Logs (writer: Project Lead; readers: Orchestrator, Architect):** `/home/forgev2-pl/.local/state/forgev2/records/3b6369e4f8e78d83/CRM-ACC-001A/` with `prompts/` and per-role `dispatch/` output; published to `.forge/CRM-ACC-001A/` on the branch.
- **Completion report:** outcome, changed paths, base and candidate commits, acceptance results, the three verdicts and the candidate each assessed, execution counts, evidence locations, deviations, limitations and residual risks. The output is a candidate branch and draft pull request.

## 11. Decisions the approval must state

1. Dispatch of this exact version (path, commit and file SHA-256) in place of CRM-ACC-001 v1.0, which is withdrawn undispatched. This order delivers items 1 to 3 and 11 to 16; CRM-ACC-001B (items 9 and 17) and CRM-ACC-001C (items 4 to 8) follow, each under its own exact-version approval.
2. **Changed from the approval of v1.0, the base:** `4073b54526c4ba03bb359e48357e5680f6bed87e` instead of `a76e4389acdd29179be46c4d1b5de43059ecc892`. The Project Lead repository does not hold the approved base, `forge-start` does not fetch, and this order's protected checkout is written only by the engine. Consequence: the accepted result needs its own integration onto `main` with evidence at the integrated commit. Each later part is based on the previous part's accepted candidate in the Project Lead repository, not on `main`, and needs its own integration. `main` has since changed documents including `README.md`, now in scope, so integration is a reviewed merge, not a copy of paths. The alternative is one named fetch under the Project Lead account, which needs the Product Owner's authority and a version bound to `main`.
3. **Changed from the approval of v1.0, the budget:** section 7 applies to each part, 3 executions per role and 4 with a successor. Across A, B and C that is up to **9, and 12 with successors, per role**, against 3 and 4 approved for CRM-ACC-001 (12 and 16 if CRM-ACC-001C is divided at its size gate). This approval grants only this order's share; B and C are budgeted by their own approvals.
4. **Added to the scope of v1.0:** `load/examples/role-map.example.json` and one sentence of `README.md`, which name the replaced roles.
5. The superseded expectations of section 4 and the verification assignment of section 6.
6. The three business roles become one, and **the mapping**: today `ER Staff` edits only its own enquiries and activities, `ER Intake` edits all enquiries, and `ER Manager` additionally edits and deletes all enquiries and activities, mass-updates, manages followers and reads the field audit. Proposed: every holder of any of the three becomes `ER User`, which gets edit-all, mass update (protected fields excluded) and follower management; field-audit reading becomes administrator-only until CRM-AUDIT-001. This changes what existing beta accounts may do **only** at a separately approved deployment, which lists the accounts affected; this order changes no running account. (Approved for CRM-ACC-001 on 2026-11-30.)
7. No deletion of enquiries by either user type through the product until CRM-AUDIT-001. (Approved for CRM-ACC-001 on 2026-11-30.)
8. The interim state of section 3: until CRM-ACC-001B and CRM-ACC-001C are delivered, sign-in has no forced change or second factor and tooling still signs in as a human administrator; no deployment is proposed or authorised.
9. Reviewer independence as stated in section 6, including what is not prevented. **An option this order does not take**, which only a new version could add: the runner's namespace holds a separate repository with the base commit's history only, and empty worktrees, at the paths of `ROOT` and `WORKTREES`. The predecessors' review records would then be absent, as in the reviewer preflight, and a base on `main` would resolve; text carried in the base tree and the scratch shared within this order would remain. It departs from the real checkout, is unproven for a full order (start, dispatch, commit, push, records) and leaves the candidate and ledger evidence to be brought out of that repository.
