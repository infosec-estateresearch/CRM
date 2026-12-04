# Access: users, teams, roles and audit (CRM-003)

Named EspoCRM logins with Estate Research roles and teams. The roles and teams are defined in Git and provisioned idempotently through the API (CRM-D008: named users only, so the shared login ends). All examples use synthetic data.

| What | Where |
|---|---|
| Teams | `config/access/teams.json` |
| Roles (EspoCRM role `data` format) | `config/access/roles.json` |
| The importer's API user | `config/access/api_users.json` |
| Provisioning | `scripts/provision_access.py`, `scripts/provision_users.py` |
| Salesforce keys and field history | `custom/Espo/Custom/Resources/metadata/entityDefs/{User,Account,Contact}.json` |
| Firm deletion guard | `custom/Espo/Custom/Hooks/Account/RestrictDeleteWithEnquiries.php` (kept; the general refusal of CRM-IDINT-001 is in [IDENTITY-INTEGRITY.md](IDENTITY-INTEGRITY.md)) |
| Non-human tooling accounts (§9) | `custom/Espo/Custom/Resources/metadata/app/toolingAccounts.json`, `scripts/tooling_account.sh`, `scripts/crm_api.py`, `custom/Espo/Custom/Classes/Authentication/ToolingAccountSources.php` |
| Policy tests | `tests/unit/access_policy.py`, `tests/unit/test_access_policy.py`, `tests/unit/test_provision.py`, `tests/unit/test_tooling_accounts.py` |
| Live acceptance tests (AC3–AC8) | `tests/acceptance/test_access.py` |

## 1. Teams

`Enquiries`, `Ancillary intake` and `Firm management`. Teams group users. Access comes from roles: every role reads "all", so team membership does not limit what anyone can see.

## 2. Roles

CRM-ACC-001A: staff are **Administrator** (native) or **User** (`ER User`). `ER User` replaces `ER Staff`, `ER Intake` and `ER Manager`; every holder of one of them becomes `ER User` at a separately approved deployment (this change alters no running account). Administrators and Users have the same ordinary business rights; only administrators manage users, roles and configuration. Section "Admin" in the left navigation (setting `tabList`, `config/settings.json`) holds one entry, Users (`#Admin/users`), shown only to administrators. Extension upload, impersonation and the administration page's vendor frame are off (`config/release-settings.json`, applied and read back at deploy). Actions the server refuses are not offered (`clientDefs` `removeDisabled`, `massRemoveDisabled`, `mergeDisabled`, `editDisabled`, panel `removeDisabled`/`unlinkDisabled`); the refusals stay. The enquiry create screen fills Assigned User with the signed-in user (`entityDefs/Preferences.json`: `doNotFillAssignedUserIfNotRequired` default false; a user whose stored preference is already true keeps it until changed).

Levels follow EspoCRM's role table. `create` is yes or no; `read`, `edit`, `delete` and `stream` are all, team, own or no. In every scope, `stream` is the same as `read`.

| Role | Account (firm) | Contact | Opportunity (enquiry) | Call, Meeting, Task | Email | Other scopes |
|---|---|---|---|---|---|---|
| `ER User` | create; read all; edit all; **delete no** | create; read all; edit all; delete no | create; read all; edit all; **delete all** (audited soft delete; restore from the audit record, CRM-AUDIT) | create; read all; edit all; delete all (soft delete with history) | create; read all; **edit no**; delete no | see §2.1 |
| `ER Import` (API only) | create; read all; edit all; delete no | the same | the same | the same | the same | see §2.1 |
| `ER Reader` (API only, CRM-ACC-001B) | read all; create, edit and delete no | the same | the same | the same | the same | read only; every permission `no`, no export, no mass update |

### 2.1 Every ACL scope is explicit

EspoCRM 10.0.12 has no `aclStrictMode` setting here, so it runs in non-strict mode: **a scope a role leaves unset is allowed**. Every role therefore lists every ACL-enabled scope of the image (verified by the PL in the running espocrm 10.0.12 image; the list is the `ACL_ENTITY_SCOPES` / `ACL_BOOLEAN_SCOPES` constants in `tests/unit/access_policy.py`):

| Scopes | `ER User` | `ER Import` |
|---|---|---|
| Account, Contact, Opportunity, Call, Meeting, Task, Email | as the table above | as the table above |
| Document, DocumentFolder, User, Team | read all only (no create, edit or delete) | the same |
| FirmGroup (CRM-FG-001, [FIRMGROUP.md](FIRMGROUP.md)) | create yes; read all; edit all; delete no | read all only (no create, edit or delete): the importer cannot choose a group |
| Currency (level-based ACL in EspoCRM 10.0.12: actions `read` and `edit` only, levels `yes`/`no`; `read: all` is refused with HTTP 400) | `read: yes`, `edit: no` (read-only) | the same |
| Lead, Campaign, TargetList, TargetListCategory, KnowledgeBaseArticle, KnowledgeBaseCategory, Template, EmailTemplate, EmailTemplateCategory, Case (generic CRM features Estate Research does not use) | `false` (no access, hidden) | `false` |
| Activities, Calendar, GlobalStream, WorkingTimeCalendar (boolean) | `true` | `false` |
| Import, Webhook, OpenApi, ExternalAccount, EmailAccountScope (boolean) | `false` | `false` (the importer uses REST, not EspoCRM's Import tool) |

`ER Import` has no `delete` in any scope. A scope missing from a role, a scope not in the verified list, or a boolean scope given as anything but `true`/`false` fails the policy test. To add a scope (CRM-004 adds `ServiceType`), add it to one of the two constants and give it a row in `EXPECTED_DATA`; every rule then requires it of every role.

Other role permissions:
- **Assignment and user permissions:** "all" for every role, so enquiries can be assigned to anyone.
- **Portal, group email accounts, data privacy and lock:** "no" for every role. **Export** is "yes" for `ER User` and administrators (CRM-AUDIT), for business records only, and every export is audited before its file is delivered (`docs/LOGGING.md`). The read-only and import roles keep export "no"; operator exports use `scripts/export.sh`.
- **Bulk export, administrators included (CRM-ACC-001A item 2).** The platform's setting `exportDisabled` (`application/Espo/Resources/defaults/config.php`) is bypassed by an administrator (`application/Espo/Tools/Export/Service.php`: `exportDisabled && !isAdmin`). The control that binds every account is the metadata key `recordDefs.<Entity>.exportDisabled`, checked in the same file with no administrator exception. It is now set (CRM-AUDIT) for the entities that are not business records (users, teams, documents, document folders, emails and the audit records) and not for firms, contacts, enquiries, tasks, calls and meetings, whose exports are audited. The setting `exportDisabled` is also in `config/release-settings.json` (release deploy applies and reads it back). Entities this order does not list (for example users and roles) are not covered by that key: an administrator keeps the platform's export for them. That is a residual, not a claim that all export is off.
- **Mass update, follower management and the audit log:** mass update (protected identity fields refused by the server with 403, CRM-ACC-001B) and follower management belong to `ER User`; bulk export is audited (see above) and the change history of business records is readable by `ER User` and administrators (`auditPermission` yes, CRM-AUDIT). Enquiries can be deleted and restored by `ER User` and administrators, each with one audit record; firms and contacts cannot be deleted.
- **`ER Import`:** has no message, mention or calendar permission.

Field-level access:
- `sfId` on User, Account and Contact is hidden (read no, edit no) from `ER User`.
- `sfId` is also hidden on Opportunity, Call, Meeting, Task and Email (CRM-004, CRM-005).
- `sfOwnerId` and `sfCreatedAt` on Account and Contact are read yes, edit no for those three roles.
- `Task.sfCompletedAt` (CRM-008-G) is read yes, edit no for those three roles.
- `ER Import` has read yes, edit yes on every one of these fields, so the importer can write them.
- Admins see sfId on the firm detail view. It cannot be changed after the record is created (see section 5).

Administration stays with EspoCRM **admin** users, the user type `admin`. No role grants it. Every login is named; there is no shared login.

`tests/unit/test_access_policy.py` enforces these rules:
- roles.json equals the tables above;
- every role sets every verified ACL scope explicitly, unused CRM scopes are `false`, reference scopes are read-only and boolean scopes are as in §2.1;
- no role deletes an Account or a Contact (CRM-IDINT-001: `ER Manager` (replaced by `ER User`) could delete contacts before; it cannot now);
- every role reads `IdentityAudit` and none creates, edits or deletes it (the server writes it);
- Staff edits only its own Opportunities, and Intake edits all of them;
- Import never deletes, and only API users hold it;
- stream equals read, and every level is valid; a level-based scope (Currency) uses only its own actions (`read`, `edit`) and levels (`yes`, `no`);
- sfId is hidden from the human roles;
- no human role can edit any `sf*` field, and `ER Import` can edit all of them.

Each rule has a broken fixture (`tests/unit/fixtures/access_bad_*.json`) that the suite shows failing.

## 3. Provisioning

Tooling signs in as a named non-human account, never as a person (§9): `CRM_TOOL_USERNAME` names it and `CRM_TOOL_SECRET_FILE` the private file of its secret. Export them only inside a `( ... )` subshell. Both scripts take the target environment first, and it must be exactly `dev` (exit 2 otherwise). Output files go to a root-only directory, and each one must be a **new** file. The scripts create it with mode `0600` and refuse an existing path or symlink before making any API call.

```sh
install -d -m 0700 /root/crm-access      # once

( export CRM_BASE_URL=http://<CRM_BIND_IP>:8180 CRM_TOOL_USERNAME=... CRM_TOOL_SECRET_FILE=...
  # 1. Teams, roles and the ER Import API user (create or update by name)
  python3 scripts/provision_access.py dev --key-file /root/crm-access/import-key-$(date -u +%Y%m%dT%H%M%SZ).env
  # 2. Users from the importer's JSON list (idempotent by sfId)
  python3 scripts/provision_users.py dev --input /root/crm-access/users.json \
      --password-file /root/crm-access/passwords-$(date -u +%Y%m%dT%H%M%SZ).csv \
      --legacy-shared <sfId of the legacy shared intake identity>
  # One user's new temporary password
  python3 scripts/provision_users.py dev --reset <sfId> --password-file /root/crm-access/reset-<UTC>.csv
  # Users who have never signed in
  python3 scripts/provision_users.py dev --report-never-logged-in
  # After the import: deactivate the API user (it keeps its key)
  python3 scripts/provision_access.py dev --key-file /root/crm-access/unused-<UTC>.env --import-user-active no )
```

### `provision_access.py`

- **Settings (CRM-008).** `config/settings.json` holds the Settings the CRM must have: `currencyList ["GBP"]`, `defaultCurrency "GBP"`, `baseCurrency "GBP"` (the importer sends `amountCurrency "GBP"`; with the EspoCRM default `USD`, every enquiry with an amount is refused `400 amount validCurrency`) and `phoneNumberInternational false` (UK national numbers are stored verbatim). The script reads `GET Settings` and sends only the keys that differ with `PUT Settings`, which needs admin; a second run reports `settings` unchanged. The access policy tests enforce these values. An unknown key in the file is refused before any HTTP.
- **Teams and roles** are looked up by name. Missing ones are created. For existing ones, only the attributes that differ from Git are sent. A second run makes no changes. Several records with the same name are an error, never a guess.
- **A role's `info`** in `roles.json` is documentation only. EspoCRM has no such attribute (it drops it), so it is never sent or compared (CRM-008).
- **The `ER Reader` API user** (`er-reader`) holds the read-only role `ER Reader` and is the account the exports and reports sign in as. Its key goes to its own new file beside `--key-file`, named for that file and the user (`import-key-<UTC>.er-reader.env`); an existing user keeps its key and no file is written.
- **The `ER Import` API user** (`er-import`) has type `api` and the auth method `ApiKey`. EspoCRM generates the key, and it is written only to `--key-file`, as `CRM_IMPORT_USERNAME=` and `CRM_IMPORT_API_KEY=` lines.
  - An existing API user keeps its key. Nothing is written, and the key file is not created.
  - A key can only be regenerated by an admin, in Administration > API Users.
  - Its active state changes only with `--import-user-active yes|no`. Deactivate it after each load.
  - A regular user that already has that userName is refused, never converted.

### `provision_users.py`

The input is a JSON list of `{sfId, userName, firstName, lastName, emailAddress, isActive, teams[], roles[]}`. The importer produces it later from the Salesforce snapshot.
- **Validation, before any API call.** Exactly those keys are allowed. The sfId is 15 or 18 letters and digits. Team and role names must exist in `config/access`. Neither sfId nor userName may repeat. The API-only role `ER Import` is refused.
- **Matching is by sfId only.** A new sfId whose userName already exists is refused, never adopted. An sfId held by an admin or API user is refused.
- **Re-runs** update first and last name, email address, active state, teams and roles. They never send a password, and they leave the userName unchanged.
- **Inactive Salesforce users** become inactive EspoCRM users with no usable password: a random one is sent once and never recorded. Every `--legacy-shared` sfId is always provisioned inactive, whatever the input says. This covers the legacy shared intake identity (D4).
- **Active users** get a new temporary password: 24 characters from `secrets`, always including lower case, upper case, digits and symbols. `sendAccessInfo` is always false, so EspoCRM sends no email.
- **Where passwords go.** They are written only to `--password-file`, a CSV with the columns `sfId,userName,temporaryPassword`. It is created at the first password, so a run that issues none creates no file. Passwords are never printed or logged. If a run fails part-way, the file still holds the passwords already issued, and stderr says how many.
- **A user re-activated by a later input** has no known password. The script says so; issue one with `--reset <sfId>`.
- **`--reset <sfId>`** sets a new temporary password for one active regular user.
- **`--service-identity <sfId>`** (CRM-009, repeatable, the sfId must be in the input) is for non-person Salesforce logins, such as integration users and shared mailboxes, so that the records they own keep an owner. The user is always provisioned **inactive** with a random password that is sent once and never recorded. Its names are kept as in the input. `--reset` is refused for it.
  - **Sticky, outside Git** (CRM-009 r2). sfIds must never be in the repository, so service identities are kept in `<target runtime>/service_identities.json` (`/srv/CRM/runtime/beta/service_identities.json` for beta; the runtime is found as for the pinned base URL). Every `--service-identity` sfId, on `--input` and `--reset` runs, is added to it, and every `--input` and `--reset` run uses the union of the file and the flags. So a later run without the flag still provisions the user inactive with no usable password, and `--reset` is refused for it whatever the flags say. A user that is active when it becomes a service identity is deactivated and sent a new random password that is never recorded.
  - The file must be a regular file (opened with `O_NOFOLLOW`, so a symlink is refused), owned by root, mode `0600`, holding `{"serviceIdentities": ["<sfId>", ...]}`; anything else stops the run before any API call. It is created on first use (atomically, `0600`), and only in a deployed runtime (one holding the `db` directory `deploy_release.sh` creates), so it never makes a runtime unclean before the first deploy; after it exists, `deploy_release.sh` needs `--upgrade` like any other runtime entry ([BETA.md](BETA.md)).
  - **Written only after success** (CRM-009 r3). New sfIds are added to the file only once the `--input` or `--reset` run has succeeded; a run that fails stores nothing. The file is read, and checked, before any API call.
  - **Not in backups.** `backup.sh` does not include `service_identities.json`. Root must keep a copy of it and, on a rebuilt runtime, put it back at `<target runtime>/service_identities.json` (owned by root, mode `0600`) **before any `provision_users.py` run**; otherwise the next run provisions those users from the input like anyone else ([BETA.md](BETA.md), Backup and restore).
  - **Dev runs need the dev runtime.** Every dev `--input` and `--reset` run now reads the dev runtime's store (`$CRM_RUNTIME_DIR/service_identities.json`, the runtime found as for the pinned base URL) and fails closed, before any API call, when the runtime cannot be determined or is not a real directory, or the file is a symlink, not root-owned, not `0600` or not valid. A missing file is fine (no service identities yet). `--report-never-logged-in` does not read it.
  - **There is no flag to remove one.** Removing a service identity is a manual edit of that file by root (keep it root-owned, `0600`, valid JSON); the user then follows the input file again on the next run, and needs `--reset` for a password if it becomes active.
- **No common password** (CRM-ACC-001C). The CRM-009 `--common-password-file` option is removed, with its code and tests: every new active user gets **its own** generated temporary password (24 characters, so far above the 14-character policy), written only to `--password-file`, which is now required with `--input` and `--reset`. A user created this way is restricted until it has enrolled an authenticator and chosen its own password (section 4).

Delete each password CSV once its passwords have been handed over.

## 4. Passwords, second factor and recovery (CRM-ACC-001C)

**What is enforced, and where.** Every human account (an administrator or a regular user) must hold a password of at
least 14 characters and an authenticator application as its second factor. This is native EspoCRM wherever the platform
has the control (the password strength and generation settings, the two-step sign-in with a time-based code, forced
second factor, the switched-off recovery settings) and a small custom layer where it does not (a temporary-password
flag, a gate that restricts an account until it has set itself up, an audit entity, a console recovery). The settings
are in `config/release-settings.json` and are applied and read back as the platform stores them (`scripts/apply_settings.sh
dev|beta`, and step 6b of `deploy_release.sh`). They fail the check if any one is changed.

| Setting | Value | Effect |
|---|---|---|
| `passwordStrengthLength` | 14 | no password under 14 characters, on any route |
| `passwordStrengthLetterCount`, `passwordStrengthNumberCount`, `passwordStrengthBothCases` | 1, 1, true | a letter, a number, both cases |
| `passwordGenerateLength` | 16 | the **Generate** button on the user form makes 16 characters |
| `passwordRecoveryDisabled`, `passwordRecoveryForAdminDisabled`, `passwordRecoveryForInternalUsersDisabled` | true | no emailed or link-based recovery for anyone |
| `auth2FA`, `auth2FAForced`, `auth2FAMethodList` | true, true, `["Totp"]` | authenticator-based second factor, required, no other method |
| `auth2FAInPortal` | false | portal accounts do not sign in to this application at all |
| `authenticationMethod` | `Espo` | the platform's own password sign-in; no alternative method that could skip the second factor |

**Creating a user, and the temporary password.** An administrator creates a user in **Administration > Users** (use
**Generate** for the password; it is shown once, on screen) or with `provision_users.py`. The password is a *temporary*
one: the platform records that the account has a temporary password (`passwordChangeRequired`, set by the application on
every create and every password write by anyone other than the account itself, and not settable by an administrator).
Hand the password over individually, never by email or in a shared channel, then delete the file or close the screen.

**What a temporary password allows.** Until the account has **both** enrolled an authenticator **and** chosen its own
password, a server-side gate (`Classes/Authentication/AccountGate.php`, on the platform's own login hook, so on every route:
web, API with a password, API with a token and every entry point) refuses everything except the few requests the set-up
screens need: read the sign-in data, interface definitions and labels; sign out; change the own password; set up the own
second factor; read the own record. An administrator is restricted in the same way: it cannot reach users, roles, settings
or any other account's security until it has set itself up. The refusals are answered 403 and are not counted as failed
sign-ins (counting them would lock the address out after a handful of screen requests).

**First sign-in, in the browser.** Sign in with the temporary password. A dialog says the account must set up its second
factor and change its password. **Proceed** opens the security dialog: enter the temporary password, enable the
authenticator, scan the QR code (or type the secret) into an authenticator application, enter the 6-digit code. Then open
the own profile (user menu, then the name) and choose **Change Password**: the current password, then a new one of at least
14 characters. The restriction ends with the second of the two steps. From then on every sign-in asks for the password and
the code.

**Reset.** An administrator resets a password in the user's form. That makes the new password temporary again, ends every
session of the account at once (earlier sessions are refused, 401) and records the event. The user then signs in with the
temporary password and sets a new one (the authenticator stays enrolled). An administrator can also remove a user's
authenticator; that ends its sessions as well and leaves the account restricted until it enrols again.

**No bypass.** The routes the platform offers for emailed or link-based password recovery (`/User/passwordChangeRequest`,
`/User/changePasswordByRequest`, `/UserSecurity/password/recovery`, `/UserSecurity/password/generate`) answer 403 for
everyone. An API key signs in only an API account; a person cannot sign in with a key. Portal accounts are refused.
The tooling accounts: `er-reader` and `er-import` are API accounts (key, no password, no second factor to bypass);
`er-tooling` is an administrator and has its own authenticator, whose secret sits beside its password in its private file
(section 9). If an administrator switches the second-factor settings off in the settings screen, **no** human account is
clear: everyone is restricted until the settings hold again, so switching them off opens nothing.

**Audit.** Each password creation, administrator reset, own change, console recovery, and each authenticator enrolment and
removal is recorded as a *security event* (kind, time, who did it, whose account), with no password, code or secret. Read
them in the browser at `#SecurityEvent` or with `GET /api/v1/SecurityEvent` as an administrator. Nobody can change or
delete them: not an administrator, not the ER User role (which cannot read them either), not through mass actions.
The platform's own sign-in log (`AuthLogRecord`, kept 13 months, release settings) also shows each sign-in, with its denial
reason. Neither holds a password: the application stores only the platform's hash, never the text.

### Second factor deferred on the development stack (Product Owner's instruction, 2026-12-04)

For the Product Owner's walkthrough on `crm-dev` only, the authenticator is left for later. `scripts/second_factor_deferral.sh dev on`
sets the configuration key `crmSecondFactorDeferred` to the boolean `true` (and `off` sets it back; `status` reads it). While it
is true an account is clear as soon as its temporary password has been changed; an authenticator can still be enrolled
and is then asked for. Everything else in this section holds: passwords of at least 14 characters, a temporary password
still restricts the account to the set-up screens, no emailed recovery. The "set up two-factor" dialog, which cannot be
dismissed and does not offer the password change, is not shown while the key is on; each refused request says how to
change the password instead.

It cannot be set from the settings screen or any API (it is not a field of any entity), it is **not** in
`config/release-settings.json`, whose second-factor pins are unchanged, and the beta release script sets it to
`false` and reads it back (`apply_release_settings`). Switching it off, or deploying beta, restores the rule above
without any other step. Recorded in `RELEASE-ASSURANCE-CHECKLIST.md` (R-16) as something to turn off before beta.

### Recovery (a lost password or authenticator, including the last administrator)

Recovery needs control of the host; there is no network route to it. It uses the platform's own console inside the
application container.

```sh
scripts/admin_recovery.sh dev|beta <account name> --password-file /root/crm-access/<new file name>
```

It makes a new strong temporary password into the new private file (mode 0600, never overwritten, outside the repository),
passes it to the console command on standard input and never prints it. The command sets the password, **removes the
account's authenticator**, ends its earlier sessions and records the event (kinds `passwordConsole` and
`secondFactorRemoved`, actor `system`). It refuses API and system accounts. The account owner then signs in with the
temporary password, enrols a new authenticator and chooses a new password, exactly as for a new account. Hand the file
over privately and delete it. A recovery that fails removes its file and changes nothing.

For the administrator tooling account `er-tooling`: after the recovery, put the new password in its secret file (one line)
and run `scripts/tooling_account.sh <target> enrol --secret-file <that file>` (section 9). Keep a second named human
administrator enrolled as well, so that recovering one is never the only way in; the recovery above is the way back in when
none can sign in.

### What this does not do, and the cautions

- **A stolen temporary password can enrol first.** Whoever signs in with it first enrols *their* authenticator. The
  temporary password is therefore handed over individually and used promptly; an unused one is reset, and
  `provision_users.py --report-never-logged-in` lists accounts that were never used.
- **An administrator can reset another user's authenticator** (and so can take the account over by resetting its password
  and enrolling). That is audited, but it is not prevented. Administrators are few and named.
- **The authenticator secret is held by the platform** (`auth2FATotpSecret` in the database, as the platform does); a database
  backup contains it. Protect backups as you protect the database.
- **Everything custom here is open to review** in `custom/Espo/Custom` (the gate, the allow-list, the hooks, the audit
  entity, the console command), and has a PHP test harness (`tests/unit/php/account_gate_harness.php`) and live acceptance
  tests (`tests/acceptance/test_passwords_2fa.py`).

## 5. Salesforce keys

| Field | On | Type | Notes |
|---|---|---|---|
| `sfId` | User, Account, Contact | varchar 18 | `readOnlyAfterCreate`: set on create, immutable afterwards. Not audited, unique index `sfId`. Hidden from the human roles. |
| `sfOwnerId` | Account, Contact | varchar 18 | Read-only for people through role field-level access. The original Salesforce owner, kept even when it is mapped to a legacy user (D4). |
| `sfCreatedAt` | Account, Contact | datetime | Read-only for people through role field-level access. The Salesforce creation time. |

- They are not in list layouts or mass update.
- On the firm detail view, they are in a separate **Salesforce** panel.
- On Contact and User, the core detail layouts are not overridden. The fields can be read through the API or added in the Layout Manager, but deploys overwrite Layout Manager changes.

Why not `readOnly`: in EspoCRM 10.0.12 a field's `readOnly` becomes a global ACL restriction that applies to every user, the `ER Import` API user included, so the importer could never write the key. Instead:
- `sfId` uses `readOnlyAfterCreate`. The record service accepts it on create and strips it from every update, for admins too.
- `sfOwnerId` and `sfCreatedAt` carry no metadata restriction. `ER User` has edit "no" on them in `config/access/roles.json`; `ER Import` has edit "yes".
- `tests/unit/test_access_policy.py` enforces this: no `sf*` field may be `readOnly`, `sfId` must be `readOnlyAfterCreate`, every human role has edit "no" on every `sf*` field, and `ER Import` has edit "yes".

Points for the operator stage and the importer:
- **Admins are not limited by role field access.** An admin can still change `sfOwnerId` and `sfCreatedAt`, through the API or in the firm edit form, which uses the detail layout. Only admins can do it, and only deliberately.
- **AC8** also checks that an update cannot change `sfId` and that a Staff user cannot change `sfOwnerId`.
- **Soft-deleted records.** EspoCRM soft-deletes records, so a deleted record keeps its sfId in the unique index. Re-importing that sfId then fails until the deleted record is purged. Since CRM-IDINT-001 firms and contacts are never deleted and deleted-record cleanup is off, so this cannot arise from the product; a record that is wrong or a test is retired, or superseded by its successor ([IDENTITY-INTEGRITY.md](IDENTITY-INTEGRITY.md)).
- **Labels.** The fields have no i18n labels, which are outside the CRM-003 allowlist. EspoCRM shows its generated labels.

## 6. Firm deletion guard

**CRM-IDINT-001R extends this.** No firm and no contact is deleted, mass deleted or merged, by any account including an administrator; the refusal is general and does not depend on enquiries (the record delete hook and the ORM remove hook, `massActions.delete.disabled` and `actions.merge.disabled`). See [IDENTITY-INTEGRITY.md](IDENTITY-INTEGRITY.md). The guard below stays in place.

Before an Account is removed, `RestrictDeleteWithEnquiries` (a `beforeRemove` hook) counts its related Opportunities. If there are any, it throws `Forbidden`, which the API returns as HTTP 403.
- There is no exception for admins, or for any option.
- Removing the enquiries first no longer lets the firm go: the general refusal of CRM-IDINT-001R applies. Retire the firm, or supersede it with a successor.
- The roles already deny Account delete to every non-admin, so the hooks are what stop admins.

## 7. Audit: where an admin finds it

- **Field history.** These fields are audited: on Account, `name`, `type` (Tier), `industry`, `assignedUser`, `parent` (Head Office) and `learningPlatformAccess`; on Contact, `account` and `emailAddress`. Each change appears as an "Update" entry in the record's **Stream** panel, with the user, time, old value and new value. Administrators (audit permission is administrator-only since CRM-ACC-001A) can also open the record's **Audit Log** from the detail view's menu. Opportunity audit belongs to CRM-004.
- **Action history.** This shows who viewed, created, edited or deleted which record. Find it in Administration > **Action History**, or in a user's detail view.
- **Sign-ins.** Successful and failed sign-ins, with IP and time, are in Administration > **Auth Log**.

Action history and the auth log stay at EspoCRM's defaults (enabled). CRM-003 changes neither.

## 8. Checks

- **In the loop:** `python3 -m unittest discover -s tests/unit -v`. To show a rule failing, point it at a fixture:

  ```sh
  CRM_ACCESS_UNDER_TEST=tests/unit/fixtures/access_bad_staff_deletes_account.json \
      python3 -m unittest discover -s tests/unit -p test_access_policy.py
  CRM_KEYS_UNDER_TEST=tests/unit/fixtures/keys_bad_sfid_not_unique.json \
      python3 -m unittest discover -s tests/unit -p test_access_policy.py
  CRM_HOOK_UNDER_TEST=tests/unit/fixtures/hook_bad_admin_bypass.php \
      python3 -m unittest discover -s tests/unit -p test_access_policy.py
  ```

- **Operator stage (AC3–AC8):** run these on `crm-dev`, after `scripts/deploy_custom.sh dev`, on the seeded synthetic data.

  ```sh
  install -d -m 0700 /root/crm-003-acceptance
  ( export CRM_BASE_URL=http://<CRM_BIND_IP>:8180 CRM_TOOL_USERNAME=... CRM_TOOL_SECRET_FILE=... \
           CRM_ACCESS_OUTPUT_DIR=/root/crm-003-acceptance
    python3 -m unittest discover -s tests/acceptance -p test_access.py -v )
  ```

  The tests provision four synthetic users: `acc.staff`, `acc.intake`, `acc.former` and `acc.leaver`, at `@example.test`. They no longer delete firms: the firms they create are retired when each test ends (CRM-IDINT-001), so run them on a disposable stack. If this run creates the `ER Import` API user, its key file also lands in `CRM_ACCESS_OUTPUT_DIR`. Delete that directory afterwards. Without the four variables, the module is skipped.

## 9. Tooling accounts (CRM-ACC-001B item 9)

No script, suite or operator procedure asks for a person's administrator password. Tooling signs in as one of four **named non-human accounts**, listed in `custom/Espo/Custom/Resources/metadata/app/toolingAccounts.json` (the one list the tooling and the application both read). `crm_api.credentials_from_env` takes `CRM_TOOL_USERNAME` (a name on that list; anything else is refused, so a person's name cannot be used) and `CRM_TOOL_SECRET_FILE` (the private file of the secret). The secret never travels in the environment, arguments or output.

| Account | Kind | Role | Used for |
|---|---|---|---|
| `er-tooling` | administrator (the platform's native type; the only kind that can manage roles, teams, users and settings), **with an authenticator** (CRM-ACC-001C) | none beyond administrator | Setup that only an administrator can do: `provision_access.py` (teams, roles, API users, settings, dashboards), `provision_users.py`, the role check of the beta-safe suite, the identity and access suites that create their own test users, and `deploy_release.sh`'s provisioning step. |
| `er-reader` | API | `ER Reader`: reads, nothing else | Exports and reports: `export_csv.py`, `identity_report.py`, the read-only acceptance suite. |
| `er-import` | API | `ER Import`: create and edit, never delete | Loading records: the importer, the synthetic seeder, the UAT records. |
| `er-sync` | API | `ER Reader`: reads, nothing else (it writes only through the guarded Salesforce Sync route, for a run an administrator confirmed) | The Salesforce Sync worker service `crm-sync-worker` (CRM-SYNC-001, `docs/SYNC.md`). Its key file belongs to the service user `crm-sync`; it is not used for exports, reports or suites. |

**Controls on every named account**
- **The secret file** is a regular file (not a link), owner-only (`0600`), owned by the invoking user and outside the repository checkout; a file that is not is refused before any request. The secret is generated by the platform's own tooling (`scripts/tooling_account.sh bootstrap`) and by the platform for the API keys, and is never in Git.
- **Host sources only.** The platform's own login hook list carries `ToolingAccountSources`: a named account may sign in only from the loopback address and the addresses the operator sets with `scripts/tooling_account.sh <target> sources <address>...` (the host's own address as the application sees it; none by default). It applies to every request, every route (web, API key, password), has no exemption, and uses the stored account name, never the typed text.
- **Least privilege.** The reading account cannot change anything, and the loading account cannot delete anything. The administrator account is used only for the setup tasks above.

**Setting up (once per environment, from the host)**
```sh
install -d -m 0700 /root/crm-access
scripts/tooling_account.sh dev bootstrap --secret-file /root/crm-access/er-tooling.secret   # creates er-tooling, sets its password from a generated secret
scripts/tooling_account.sh dev sources <the host's address as the application sees it>
CRM_BASE_URL=http://<CRM_BIND_IP>:8180 scripts/tooling_account.sh dev enrol --secret-file /root/crm-access/er-tooling.secret   # enrols its authenticator; the file then holds password and secret (two lines)
( export CRM_BASE_URL=http://<CRM_BIND_IP>:8180 CRM_TOOL_USERNAME=er-tooling CRM_TOOL_SECRET_FILE=/root/crm-access/er-tooling.secret
  python3 scripts/provision_access.py dev --key-file /root/crm-access/import-key-<UTC>.env )   # also creates er-reader and er-import
```
The API keys are then in the files written beside `--key-file`; use them as `CRM_TOOL_SECRET_FILE` with `CRM_TOOL_USERNAME=er-reader` or `er-import`. To rotate the administrator secret, run `bootstrap` again with a new file name, then `enrol`. Retire the previous file. Until `enrol` has run, the administrator tooling account is restricted like any new human account and every tooling step that needs it (provisioning, settings, the identity and access suites) is refused (HTTP 403 or 401). `crm_api.EspoClient` sends the current 6-digit code with every request when the file holds the authenticator secret; the secret and the codes are never printed or logged.
