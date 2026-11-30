WO: CRM-ACC-001
REPO: infosec-estateresearch/CRM
HOST: DOCKER1
ROOT: /srv/CRM/main
WORKTREES: /srv/CRM/worktrees
BASE: a76e4389acdd29179be46c4d1b5de43059ecc892
KNOWN_COMMIT: a76e4389acdd29179be46c4d1b5de43059ecc892
BROWSER: yes

# CRM-ACC-001: two user types, sign-in security and administrator user management

## 1. Identity, purpose and authority

| Item | Value |
|---|---|
| Version | v1.0 **FOR APPROVAL**, 2026-11-30. Binds the base. **Not in force until approved at this exact path and commit; nothing is dispatched.** Replaces the prepared text v0.4 (pull request 96) for this order |
| Issue | https://github.com/infosec-estateresearch/CRM/issues/108 (this order); https://github.com/infosec-estateresearch/CRM/issues/95 (package) |
| Priority and parent item | P0. CRM-PBI-036 |
| Product outcome | Staff can be given named access safely, and only administrators administer |
| Direction and decisions | Issue https://github.com/infosec-estateresearch/CRM/issues/91; CRM-D044, CRM-D049, CRM-D057; `PROJECT-INITIATION-MANDATE.md`; the Architect delivery mission and the preparation direction of 2026-11-27, relayed by the Product Owner; the CRM-BROWSER-001R approval of 2026-11-30 (Issue #102), which carries two usability items into this order; the Product Owner / Architect assurance decision of 2026-11-30 (Issue #102), which accepts one selector deviation for removal here and carries the remaining advisories |
| Governing FOUNDRY | `maff0000/foundry@39cc45c25aa5305b60f4c4af1557bee8cec0bf20`: `standards/work-order-contract.md`, `standards/secure-engineering.md`, `standards/product-records.md` |
| Engine | ForgeV2 plugin 0.3.0, `63b6b8ab6c6d3c12d1ef3f0aeabe2ca22fbefb82`, at `/srv/forgev2`, unmodified |
| Assignment | The Orchestrator (Rogue) dispatches one Project Lead (`forgev2-pl` on DOCKER1). Roles: Engineer, Auditor, Tester, DevSecOps |
| Delivery autonomy | This order fixes outcomes, acceptance, boundaries and budget. Design, order of work and routine corrections belong to the Project Lead and specialists |

## 2. Repository and workspace

| Item | Value |
|---|---|
| Base | `a76e4389acdd29179be46c4d1b5de43059ecc892` (tree `db7b8e3795e58eee02796013b45bdd0472a2ff57`): `main` at `5360de5` plus the 11 paths of the browser assurance delivery, each as in the predecessor's candidate `4073b54526c4ba03bb359e48357e5680f6bed87e` (draft pull request #109). Predecessor: **CRM-BROWSER-001R** (which carries the result of CRM-BROWSER-001). **This binding holds only if the base commit lands on `main` unchanged, by a regular merge** (no squash, no rebase, no further commit on that branch). Otherwise the base is bound again in a new version, which needs its own approval. After that merge the base may differ from GitHub `main` only by documents and delivery records, proved by a compare |
| Branch and worktree | `forge/CRM-ACC-001`, `/srv/CRM/worktrees/CRM-ACC-001`, created by the engine |
| Execution host and route | `DOCKER1:/srv/CRM/main`; the Orchestrator runs on another host and starts the Project Lead on DOCKER1 over its established administrative route |
| Platform reference | `/srv/CRM/wo/CRM-ACC-001/reference/espocrm/`: `application/`, `vendor/` and `client/`, extracted from the image pinned at the base, `espocrm/espocrm:10.0.12@sha256:b50245d1e291b2636116b0396ce0d06018ffcded6a6c61c7af2420443a20f3ec`. Read-only, outside the repository, never committed. Digest of each directory (SHA-256 over the `sha256sum` lines of its files in byte order of their paths): application `c06e7a4650db42d81f90ae2f02e8b5b75aea5631ef4a1fd51088ca9a21e1d187`, vendor `8be4d761df69aa5e2ff408426906a72c08960301ff625c9c10f35876de3b28bb`, client `63f1a941832f42663448645fb18375b2d1856b01d6899303327e8840f900b2de`. **It is the authority for every platform name, signature, route and setting** |
| Protected | ForgeV2 and Foundry installations; every existing ledger, branch, candidate and pull request; live runtimes; the checkout `ROOT` except as the engine itself writes it |

## 3. Outcome and required behaviour

Two human user types, **Administrator** and **User**, with equivalent ordinary business functionality; only administrators manage users, privileges and platform configuration; sign-in meets the security baseline; administrators manage users and temporary passwords with native screens; no screen offers an action that the server refuses.

1. Human accounts are native **Administrator** or one standard role, `ER User`, which replaces `ER Staff`, `ER Intake` and `ER Manager`. Service accounts stay separate, named and restricted; the import role is unchanged.
2. `ER User`: create, read and edit **all** firms, contacts, enquiries and activities; no deletion of identity records; activities soft-deleted with history; enquiry deletion as decided under section 11 item 7; mass update excludes protected identity fields and relationships; **bulk export off** until CRM-AUDIT-001 proves export auditing; no user, role, configuration or reference-data administration. The ordinary business rights of an administrator and of a User are the same, proved by one permission matrix run for both.
3. An **Admin** section in the left navigation, visible only to native administrators, with exactly one entry, **Users**, with a user-management icon, navigating to `#Admin/users` as a relative route. Native extension mechanisms and styling; the existing navigation is unaffected. A standard user sees neither and is refused the route and the API.
4. Administrators create users and reset passwords in the native screens, using the native **Generate** control (platform reference: `client`, the user generate-password field and password preview) to obtain a strong temporary password they can view and copy once, for secure distribution. No stored password can be retrieved, by any screen or API.
5. **Change required at next sign-in** after creation or reset. EspoCRM 10.0.12 has no native setting for this, so custom server code at a supported EspoCRM extension point enforces it **on the server**: until the user sets a new password, every request other than changing it, enrolling the second factor and signing out is refused. Only the user's own successful change clears it.
6. A reset ends the user's earlier sessions (verify the native password-version behaviour and close any gap). Each administrator creation and reset, and each user's own password change, is audited with actor, target, time and kind, **never the password**.
7. Minimum password length 14, with the native strength settings applied.
8. A second factor is **enforced** for every human account including administrators, on every sign-in route: web sign-in, password and token use of the API, password recovery and access links. Enrolment alone does not count. Account recovery is documented and tested.
9. Tooling (provisioning, release and acceptance scripts) stops signing in as a human administrator. It uses native command-line operations inside the application, or a separate named non-human account with the least privilege that works, restricted to the host, with its secret outside Git. Any task that needs an administrator-type account is listed, with the account and its controls, for the approval.
10. Clients behind the proxy are seen with their own addresses, so one client cannot lock out another; only the trusted front end may state a client address.
11. Extension upload and impersonation are off. A configuration check fails when any setting of this order is changed.
12. The WIP menu item, "Open WIP / Revenue" on the firm page (at the base the only WIP entry in `custom/` metadata: `clientDefs/Account.json`, `menu.detail.buttons`), is **hidden** for every user, including administrators. Its handler, code, identifiers and documentation are preserved so that it can be offered again by a small change. WIP is on hold; nothing else about it changes.
13. **Unavailable actions are not offered.** Where the server refuses an action for an account kind, no screen offers it: delete (record view, list mass action, related panel) and merge of firms and contacts, merge of enquiries, unlinking a contact's primary firm, edit and delete of identity audit records, and any other refusal declared in the browser expectations at the base. Native settings are used where they exist (platform reference: `clientDefs` `removeDisabled`, `massRemoveDisabled`, `mergeDisabled`, and relationship panel settings), checked for each screen. **Hiding is never the control:** every server refusal stays and stays tested by direct request.
14. **No product screen calls another site.** The administration page's vendor frame is switched off (platform reference: `adminPanelIframeDisabled`, `client/res/templates/admin/index.tpl`), and the configuration check of item 11 covers it.
15. **A user keeps hold of the enquiry they create.** On the enquiry create screen, Assigned User is already filled with the signed-in user (a native setting or supported extension point, cited from the platform reference) and can be changed before saving. A User who saves without touching that field can open and edit the enquiry afterwards. The browser journeys stop assigning the user by hand and prove the default on the screen; creation by API, import and service accounts keeps its present behaviour.
16. **Identity audit records, administrator included.** At the base the administrator is offered edit and delete on identity audit records and the server refuses both. Item 13 removes both offers for every account, on every screen that can open such a record; the server refusal stays and stays tested.

17. **Browser assurance carry-over: narrow corrections only, no new capability.**
    a. Remove the `.login-container` alternative from the selector `#login, .login-container` in `scripts/browser_assurance_journeys.py` (the deviation accepted for the predecessor).
    b. Every failure output of the command is redacted of every secret of the run: the general failure text (the Docker command error and the command's own failure handler) as well as the start-failure logs, which at the base cover only the database, database root and administrator secrets. This includes the temporary passwords and second-factor secrets this order introduces (advisories `failure-output-unredacted`, `redact-scope`).
    c. A test drives a start that fails because `compose up` returns non-zero and shows both log ends printed with the secrets replaced (`s2-log-test-weak`).
    d. The command's Docker policy refuses a short `compose` command with its own refusal, and admits for `compose exec` only the flags the command itself issues (`policy-short-compose-indexerror`, `compose-exec-unrestricted`).

    Two advisories need no change at the base. The repeated page listeners of `ctx-tracker-handlers` do not occur: the journey context is built once for each new page, at one place in the runner; if this order builds it more than once on a page, the listeners are still registered once. The advisory on requests aborted when the page is left (`f4-abort-events`) has not occurred in the operator's full runs and needs no change unless a run shows it.

## 4. Delivery boundary

|  |  |
|---|---|
| In scope | `custom/Espo/Custom/`, `client/custom/`, `config/`, `scripts/`, `tests/` (including the browser expectations, account kinds and journeys of the browser assurance command), `docs/`; `deploy/beta/apache/` and `deploy/beta/edge/` only if section 11 item 9 keeps item 10 in this order |
| Must not change | `.forge/` of other orders unless the scope row names them, `work-orders/`, root product records, EspoCRM core |
| Excluded | the branches related panel on the firm screen (carried to the firm usability work; the journeys keep declaring it `not offered`); FirmGroup permissions beyond reserving them for both user types; logging beyond the audit named here; e-mail delivery of passwords (the native generate-and-send route needs a mail server and is not used); any change to a running environment |
| Dependencies and constraints | no new package, image, third-party or installable extension, or vendored file; custom code at supported EspoCRM extension points only; no secret in the repository |
| Data and systems | synthetic data only. No beta, production, real data, off-host store or Salesforce access. No deployment or merge. No WIP change beyond hiding the action of section 3 (WIP is on hold) |

### Existing behaviour this order supersedes
Only the following existing expectations change. Another existing assertion may change only where it contradicts a criterion in section 5, and then it is extended or replaced with an equally strict one. Every changed existing test line is listed; the Auditor checks each. Nothing else is removed or weakened:

1. The three business roles and their expected levels (`config/access/roles.json`, `tests/unit/access_policy.py`, fixtures, `docs/ACCESS.md`) are replaced by `ER User`.
2. The shared temporary password option (`provision_users.py --common-password-file`) and its documentation are removed.
3. Acceptance suites and scripts that sign in with a human administrator password use the non-human route of section 3; staff journeys include the second factor and the forced change.
4. Tests and documentation asserting that the firm page offers the "Open WIP / Revenue" action are changed to assert that it is not offered. Tests of its handler and identifiers are kept.
5. The browser expectations at the base: account kinds become Administrator and User; results declared `refused` for actions now hidden (including the administrator's identity audit edit and delete) become `not offered`, with the server refusal still proved by a direct request.
6. The browser journey that sets Assigned User by hand when a non-administrator creates an enquiry is changed to leave the field as offered and to assert the default.

## 5. Acceptance criteria

| AC | Criterion | Evidence |
|---|---|---|
| A1 | Permission matrix for both types, by API and browser: **100 %** as specified; every escalation attempt refused | suite, operator browser run |
| A2 | Standard user: Admin section absent; `#Admin/users` and the user administration API refused; administrator: entry works after refresh and under a different host name | operator browser run |
| A3 | After creation or reset the user can do nothing but change the password, enrol the second factor or sign out, through every route; once the password is changed and the factor enrolled the restriction is gone | suite |
| A4 | Earlier sessions are refused after a reset | suite |
| A5 | A generated password appears **0** times in logs, audit records and database text | suite check on the disposable runtime |
| A6 | Each sign-in route without the second factor is refused for each human account kind; an account not yet enrolled can only enrol, change its password or sign out | route suite |
| A7 | Passwords under 14 characters refused on every setting route | suite |
| A8 | Two client addresses behind the proxy are recorded as different, a forged address header from another source is ignored, and lock-out of one leaves the other working | operator report |
| A9 | The configuration check fails on each deliberate change | unit tests, operator report |
| A10 | The WIP menu item is absent from the firm page for both user types, by browser; its handler file is unchanged against the base | unit tests, operator browser run |
| A15 | **0** screens offer an action of item 13 to either user type; each of those actions sent directly to the API is still refused with data unchanged | browser assurance run, route suite |
| A16 | The browser assurance command passes for both user types, **twice consecutively**, including new journeys for the Admin section, user creation with a generated password, forced change, reset and second factor; its evidence holds **0** passwords or second-factor secrets | operator report |
| A19 | For each user type the enquiry create screen offers the signed-in user as Assigned User, and an enquiry saved without touching it can then be edited by its creator; **0** journey steps set the field by hand | browser assurance run, unit tests |
| A17 | Each password creation, reset and own change appears in the audit with actor, target, time and kind; the audit cannot be edited or deleted by either user type | suite |
| A18 | The administration page renders no frame to another site, and the browser run records **0** requests to any host other than the application | unit tests, browser assurance run |
| A11 | Every test suite present at the base, run as a non-root user as documented in the repository: **0 failures**. The only new skips allowed are tests needing PHP, gated like existing ones, each listed; the operator proof runs them with PHP present, none skipped for lack of PHP | delivery record, operator report |
| A12 | On the same unchanged candidate commit: Auditor **PASS**, DevSecOps **PASS**, and Tester **PASS**, or **INCONCLUSIVE solely for browser and live-runtime behaviour** with every sandbox-executable criterion passing | ledger |
| A13 | Operator proof (section 8) passes on that unchanged candidate | Orchestrator report |
| A14 | Secret scan: 0 findings; no credential, host address, personal, customer or firm data in the change | scan |
| A20 | The corrections of section 3 item 17: `.login-container` occurs **0** times in `scripts/` and `tests/`; b and d each have a unit test that fails without the correction; the test of c fails when the log printing is removed from that failure path; **0** run secrets appear in the command's output on each forced failure | unit tests, operator report |

The order is complete only when A1 to A20 hold. A closed ledger alone is not acceptance.

## 6. Verification by role

| Role | Assigned verification and evidence |
|---|---|
| Engineer | implementation; automated tests for every criterion executable without a runtime; scripts for the runtime criteria that the operator proof runs; suite counts before and after; every changed existing test line listed |
| Auditor | conformance to this order and section 4; superseded expectations limited to the list; no weakened assertion. PASS or FINDINGS with the candidate commit |
| Tester | every criterion executable in the sandbox, including mutations showing new tests fail when a control is removed; states what was **not** executed. PASS, FINDINGS, or INCONCLUSIVE solely for browser and live-runtime behaviour |
| DevSecOps | authentication and authorisation bypass review of every route, including the forced-change code and the tooling access; secrets, dependencies and secret scan. PASS or FINDINGS |

**Browser gate.** The sandbox has no network, Docker, browser or EspoCRM, and PHP is not assumed. Under the engine's browser gate the Tester reports browser behaviour `inconclusive`, never as passed, and, when everything else passes, the Project Lead closes the ledger **ESCALATED** with that reason without a further Tester execution. Under CRM-D013 this is an acceptable intermediate result and **never final acceptance**: that needs section 8. Approval of this order approves this assignment.

**Platform fidelity (binding).** Every platform interface, class, signature, metadata key, route, setting, selector and screen element relied on is cited by file from the platform reference, and each reviewer checks it there. Unit-test stand-ins declare no platform symbol that is absent from the reference, and match its signatures. Where the order adds or changes server code, a test loads every custom class against the reference with PHP and `CRM_PLATFORM_REFERENCE` set; the Engineer and Tester run it, and a skip is a blocking finding. A refusal is proven only by the control's own refusal on a route that exists.

## 7. Budget and stop conditions

- At most **3** executions each for Engineer, Auditor, Tester and DevSecOps. Any Engineer change restarts the three reviews. **Where the Tester reports inconclusive, the effective ceiling is two review rounds**, because the engine closes a ledger when one reviewer is inconclusive twice in a row, so a second round can end ESCALATED with findings open.
- A corrective successor, if later needed, is a separate Work Order whose exact text is approved before dispatch; **at most 4 executions per role across both**.
- **BLOCKED and escalated:** an exhausted budget, a failed gate, a needed change outside section 4, or a criterion that cannot be met safely.

## 8. Operator proof (no specialist executions)

On a disposable runtime of the pinned images (own project name, internal network, synthetic data only), with the unchanged candidate: deploy with the real release scripts; run the suites; run the browser journeys for both user types, including creation, copy of a generated password, forced change, reset and second factor. Evidence holds no credential or personal data.

**Early runtime check.** The delivery is in two increments, each followed before any commit by an operator runtime gate using the browser assurance command on a disposable runtime: increment 1 (roles, Admin section, hidden actions and WIP item, enquiry default owner, their expectations), increment 2 (passwords, forced change, session end, second factor, tooling account). The final candidate passes with no diagnostic bypass or patch. Time windows, report handling and execution reservation follow the browser assurance orders. A full run of the runner at the predecessor's candidate and at the base took 429 to 435 seconds in four operator runs (three at the candidate, one at the base; 136 steps, four account kinds). The run network must give the lab host no address on it, as the accepted runner requires.

## 9. Entry gates

| Gate | Requirement |
|---|---|
| E0 | Predecessor accepted, and the base commit on GitHub `main` unchanged by a regular merge of pull request #109, together with the decision, identity and logging records of pull request 94 (merged) |
| E1 | Exact-version approval: path, commit, file SHA-256, bound base, budget, and the decisions of section 11 |
| E2 | Base resolves in the Project Lead repository and satisfies section 2; `forge-start` accepts it, proved on a scratch copy |
| E3 | Engine and plugin as pinned; no `CRM-ACC-001` branch, worktree, ledger or record exists |
| E4 | Runner isolation established for this engine immediately before dispatch: hardened mount and PID namespace launcher, clean environment, in-context denial of sensitive paths, positive control and process sentinel; execution identity and CLI version recorded. Any adverse result blocks dispatch; a specialist can read the platform reference and cannot write it, and its digests match |
| E5 | No other open ledger or Project Lead session for this project; coordinated with other users of the engine |
| E6 | The order given to the Project Lead is read-only and byte-identical to the approved file |
| E7 | Size check: if the Project Lead judges the outcome cannot fit the budget, it stops before Engineer dispatch and proposes a split |

## 10. Communications and completion

- **Issue:** https://github.com/infosec-estateresearch/CRM/issues/108. Progress is event driven (gates, dispatch, candidate, verdicts, close, blockers). Escalation: Project Lead to Orchestrator; Orchestrator to the Architect (architecture, scope) and the Product Owner (product, permission, material risk).
- **Logs (writer: Project Lead; readers: Orchestrator, Architect):** `/home/forgev2-pl/.local/state/forgev2/records/3b6369e4f8e78d83/CRM-ACC-001/` with `prompts/` and per-role `dispatch/` output; published to `.forge/CRM-ACC-001/` on the branch.
- **Completion report:** outcome, changed paths, base and candidate commits, acceptance results, the three verdicts and the candidate each assessed, execution counts, evidence locations, deviations, limitations and residual risks. The output is a candidate branch and draft pull request.

## 11. Decisions the approval must state

1. Dispatch of this exact version (path, commit and file SHA-256), on the base named in section 2, with the budget of section 7.
2. The superseded expectations of section 4 and the verification assignment of section 6.
3. The three business roles become one, and **the mapping**: today `ER Staff` edits only its own enquiries and activities, `ER Intake` edits all enquiries, and `ER Manager` additionally edits and deletes all enquiries and activities, mass-updates, manages followers and reads the field audit. Proposed: every holder of any of the three becomes `ER User`, which gets edit-all, mass update (protected fields excluded) and follower management; field-audit reading becomes administrator-only until CRM-AUDIT-001. This changes what existing beta accounts may do **only** at a separately approved deployment, which lists the accounts affected; this order changes no running account.
4. Custom server code for the forced password change.
5. Which second factor method staff use (native authenticator app proposed).
6. The non-human tooling access, including any administrator-type account it needs, which is host-restricted and carries no second factor.
7. Enquiry deletion until CRM-AUDIT-001: proposed, no deletion of enquiries by either user type through the product (today `ER Manager` may), because its restoration is not yet audited.
8. **Temporary passwords while the service uses plain HTTP.** The standing rule is that administrator credentials are not transmitted over unencrypted HTTP, and HTTPS is deferred to production readiness. Proposed: the function is built and proven on disposable runtimes only; its use on any shared environment before HTTPS needs the Product Owner's explicit decision at that deployment.
9. Item 10 (client addresses behind the proxy): keep it in this order, or defer it with HTTPS and hardening to production readiness (proposed: defer, and A8 with it).
