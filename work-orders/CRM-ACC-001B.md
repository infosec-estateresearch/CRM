WO: CRM-ACC-001B
REPO: infosec-estateresearch/CRM
HOST: DOCKER1
ROOT: /srv/CRM/main
WORKTREES: /srv/CRM/worktrees
BASE: BOUND-AT-ENTRY
BROWSER: yes

# CRM-ACC-001B: operator tooling: non-human access and browser assurance corrections

**PREPARED TEXT, 2026-11-30. Not approved and not for approval: the base is unbound.** Part of the split of CRM-ACC-001 v1.0 (https://github.com/infosec-estateresearch/CRM/issues/108). The version offered for approval binds the base, gets its own gates, delivery boundary and verification assignment, and applies the size gate again; sections not restated here follow CRM-ACC-001A.

## Base

The accepted result of CRM-ACC-001A.

## Required behaviour (copied from CRM-ACC-001 v1.0, same numbers)

- **Item 9.** Tooling (provisioning, release and acceptance scripts) stops signing in as a human administrator. It uses native command-line operations inside the application, or a separate named non-human account with the least privilege that works, restricted to the host, with its secret outside Git. Any task that needs an administrator-type account is listed, with the account and its controls, for the approval.
- **Item 17.** **Browser assurance carry-over: narrow corrections only, no new capability.**
    a. Remove the `.login-container` alternative from the selector `#login, .login-container` in `scripts/browser_assurance_journeys.py` (the deviation accepted for the predecessor).
    b. Every failure output of the command is redacted of every secret of the run: the general failure text (the Docker command error and the command's own failure handler) as well as the start-failure logs, which at the base cover only the database, database root and administrator secrets. Secrets that CRM-ACC-001C introduces are covered there (advisories `failure-output-unredacted`, `redact-scope`).
    c. A test drives a start that fails because `compose up` returns non-zero and shows both log ends printed with the secrets replaced (`s2-log-test-weak`).
    d. The command's Docker policy refuses a short `compose` command with its own refusal, and admits for `compose exec` only the flags the command itself issues (`policy-short-compose-indexerror`, `compose-exec-unrestricted`).

    Two advisories need no change at the base. The repeated page listeners of `ctx-tracker-handlers` do not occur: the journey context is built once for each new page, at one place in the runner; if this order builds it more than once on a page, the listeners are still registered once. The advisory on requests aborted when the page is left (`f4-abort-events`) has not occurred in the operator's full runs and needs no change unless a run shows it.

## Carried from CRM-ACC-001AR (decision 2, approved 2026-11-30): mandatory, blocks deployment

- **Predecessor item 2, mass-update exclusion.** Mass update by either user type leaves unchanged: a firm's parent firm, identity status and successor; a contact's firms (primary and linked), identity status and successor; an enquiry's firm. Enforced by the server and offered by no screen. Mass update of ordinary fields and audited single-record changes keep working. Identity integrity and auditing are not weakened.
- **Known design point (Orchestrator observation, Issue #108).** The platform's field exclusion answers success and ignores the field, while the identity suite accepts a refusal only from a control's own refusal. The bound version states which it requires: a server refusal, or an explicitly approved change to that suite's expectation for these cells that proves unchanged data and loses no other check.

## Superseded expectations (copied)

- Acceptance suites and scripts that sign in with a human administrator password use the non-human route of section 3.

## Acceptance criteria

| AC | Criterion | Evidence |
|---|---|---|
| B1 | **0** scripts or acceptance suites sign in as a human administrator (**new wording**: v1.0 had no criterion of its own for item 9) | unit tests, search |
| B2 | The non-human route is a native command-line operation or a separate named account with the least privilege that works, restricted to the host, its secret outside Git; every task needing an administrator-type account is listed with the account and its controls; each administrator-equivalent privilege is justified, bounded and independently reviewed (**new wording** of item 9 and decision 6) | suite, DevSecOps |
| B3 | Provisioning, release and acceptance scripts complete on a disposable runtime through that route | operator report |
| B4 | The browser assurance command passes for both user types, twice consecutively (**new wording**) | operator report |
| B5 | For both user types **0** protected identity relationship or identity status values change through mass update; the ordinary-field and single-record controls pass; the identity suite passes with no cell removed | unit tests, identity suite, operator report |
| A20 | The corrections of section 3 item 17: `.login-container` occurs **0** times in `scripts/` and `tests/`; b and d each have a unit test that fails without the correction; the test of c fails when the log printing is removed from that failure path; **0** run secrets appear in the command's output on each forced failure | unit tests, operator report |
| A11 | Every test suite present at the base, run as a non-root user as documented in the repository: **0 failures**. The only new skips allowed are tests needing PHP, gated like existing ones, each listed; the operator proof runs them with PHP present, none skipped for lack of PHP | delivery record, operator report |
| A12 | On the same unchanged candidate commit: Auditor **PASS**, DevSecOps **PASS**, and Tester **PASS**, or **INCONCLUSIVE solely for browser and live-runtime behaviour** with every sandbox-executable criterion passing | ledger |
| A13 | Operator proof (section 8) passes on that unchanged candidate | Orchestrator report |
| A14 | Secret scan: 0 findings; no credential, host address, personal, customer or firm data in the change | scan |

## Decisions already approved for CRM-ACC-001 (2026-11-30)

- Restricted non-human tooling access. No general human authentication exemption. Any administrator-equivalent tooling privileges must be justified, bounded and independently reviewed.
- All item 17 corrections and A20.

## Order of delivery

Before CRM-ACC-001C: once a second factor is enforced, tooling that signs in as a human administrator stops working.

## Budget (to be approved with the bound version)

At most 3 executions per role, and at most 4 per role across the order and any successor.
