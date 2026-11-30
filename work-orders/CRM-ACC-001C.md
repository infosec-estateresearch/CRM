WO: CRM-ACC-001C
REPO: infosec-estateresearch/CRM
HOST: DOCKER1
ROOT: /srv/CRM/main
WORKTREES: /srv/CRM/worktrees
BASE: BOUND-AT-ENTRY
BROWSER: yes

# CRM-ACC-001C: passwords, forced change and second factor

**PREPARED TEXT, 2026-11-30. Not approved and not for approval: the base is unbound.** Part of the split of CRM-ACC-001 v1.0 (https://github.com/infosec-estateresearch/CRM/issues/108). The version offered for approval binds the base, gets its own gates, delivery boundary and verification assignment, and applies the size gate again; sections not restated here follow CRM-ACC-001A.

## Base

The accepted candidate of CRM-ACC-001B.

## Required behaviour (copied from CRM-ACC-001 v1.0, same numbers)

- **Item 4.** Administrators create users and reset passwords in the native screens, using the native **Generate** control (platform reference: `client`, the user generate-password field and password preview) to obtain a strong temporary password they can view and copy once, for secure distribution. No stored password can be retrieved, by any screen or API.
- **Item 5.** **Change required at next sign-in** after creation or reset. EspoCRM 10.0.12 has no native setting for this, so custom server code at a supported EspoCRM extension point enforces it **on the server**: until the user sets a new password, every request other than changing it, enrolling the second factor and signing out is refused. Only the user's own successful change clears it.
- **Item 6.** A reset ends the user's earlier sessions (verify the native password-version behaviour and close any gap). Each administrator creation and reset, and each user's own password change, is audited with actor, target, time and kind, **never the password**.
- **Item 7.** Minimum password length 14, with the native strength settings applied.
- **Item 8.** A second factor is **enforced** for every human account including administrators, on every sign-in route: web sign-in, password and token use of the API, password recovery and access links. Enrolment alone does not count. Account recovery is documented and tested.

## Superseded expectations (copied)

- The shared temporary password option (`provision_users.py --common-password-file`) and its documentation are removed.
- Staff journeys include the second factor and the forced change.

## Acceptance criteria

| AC | Criterion | Evidence |
|---|---|---|
| A3 | After creation or reset the user can do nothing but change the password, enrol the second factor or sign out, through every route; once the password is changed and the factor enrolled the restriction is gone | suite |
| A4 | Earlier sessions are refused after a reset | suite |
| A5 | A generated password appears **0** times in logs, audit records and database text | suite check on the disposable runtime |
| A6 | Each sign-in route without the second factor is refused for each human account kind; an account not yet enrolled can only enrol, change its password or sign out | route suite |
| A7 | Passwords under 14 characters refused on every setting route | suite |
| A9 | The configuration check fails on each deliberate change | unit tests, operator report |
| A17 | Each password creation, reset and own change appears in the audit with actor, target, time and kind; the audit cannot be edited or deleted by either user type | suite |
| A16 | The browser assurance command passes for both user types, **twice consecutively**, including new journeys for user creation with a generated password, forced change, reset and second factor; its evidence holds **0** passwords or second-factor secrets | operator report |
| A11 | Every test suite present at the base, run as a non-root user as documented in the repository: **0 failures**. The only new skips allowed are tests needing PHP, gated like existing ones, each listed; the operator proof runs them with PHP present, none skipped for lack of PHP | delivery record, operator report |
| A12 | On the same unchanged candidate commit: Auditor **PASS**, DevSecOps **PASS**, and Tester **PASS**, or **INCONCLUSIVE solely for browser and live-runtime behaviour** with every sandbox-executable criterion passing | ledger |
| A13 | Operator proof (section 8) passes on that unchanged candidate | Orchestrator report |
| A14 | Secret scan: 0 findings; no credential, host address, personal, customer or firm data in the change | scan |

## Decisions already approved for CRM-ACC-001 (2026-11-30)

- Custom server code for the forced password change.
- Native authenticator application as the second factor.
- Temporary password functionality is built and tested on disposable environments; shared-environment deployment requires separate authority.

## Platform finding (operator search of the pinned reference)

The setting `auth2FAForced` is read by server code only in `application/Espo/Tools/App/AppService.php`, to tell the web client that a regular user must set up a second factor. No server-side refusal of an unenrolled account was found by searching for that setting, and administrators are not covered by it. Item 8 should therefore be planned as server code, like item 5.

## Verification carried from v1.0

DevSecOps reviews authentication and authorisation bypass on every route, including the forced-change code.

## Carried from CRM-ACC-001B

Redaction by the browser assurance command covers the temporary passwords and second-factor secrets this order introduces. If this part does not pass the size gate, it is divided between passwords (items 4 to 7) and the second factor (item 8).

## Budget (to be approved with the bound version)

At most 3 executions per role, and at most 4 per role across the order and any successor.
