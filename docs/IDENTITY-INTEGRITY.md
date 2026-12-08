# Identity integrity (CRM-IDINT-001R)

ERm can be the authoritative source of FirmID and ContactID for Estate Research's applications only if no identity relationship or identifier can be changed, removed or lost without authorisation and a durable audit record, by anyone, including administrators and service accounts. This page describes what the build does, how each route is covered, how to prove it, and what has **not** been verified yet.

CRM-IDINT-001R corrects CRM-IDINT-001. That candidate did not start: its hooks implemented platform interfaces that do not exist, and the platform calls no before-relation hook at all. Every control below uses only extension points the pinned EspoCRM really calls, each cited from its sources (section 8).

This page is written for the build. It is not the identity register or the restore reconciliation (CRM-OPS-001) and it does not replace `docs/IDENTITY.md` or `docs/LOGGING.md`, which the records change adds separately.

## 1. Terms

- **FirmID** is `Account.id`; **ContactID** is `Contact.id`. `sfId` is a legacy cross-reference only.
- **Identity relationships:** a firm's parent firm (`parentFirm`), a contact's primary firm (`primaryFirm`), a contact's other firm links (`contactFirmLink`), an enquiry's firm (`enquiryFirm`) and a successor link (`successor`). A status change is audited as `status`.
- **Account kinds:** an administrator, the one human role (`ER User`) and the import service account (`ER Import`).

## 2. What the release enforces

| Rule | Mechanism (all under `custom/Espo/Custom/`) |
|---|---|
| Audit or fail (3.1, R2) | `Classes/Identity/IdentityAuditor.php` writes one `IdentityAudit` record and reads it back. On any failure it throws `Forbidden` and the change is refused. **Every change is one database transaction** (CRM-IDINT-001R2): a save of a firm, contact or enquiry through `entityDefs.<Entity>.transactionalSave`, and each relate, unrelate and mass relate, with every hook and the audit, through the relation object of the ERm repository (`Classes/Identity/IdentityRepository.php`, `IdentityRelation.php`, declared by `entityDefs.<Entity>.repositoryClassName`). **A save** is audited in the before-save hook, **a relation change** in the after-relation hook, **a create** in the after-save hook; a refusal or a failed audit rolls the whole change back, audit records written in it included. **There are no compensating writes**: no refusal depends on a later write, so nothing is committed unaudited even when audit storage fails and every other write fails too (R2). **No in-request memory of an audit record survives a rolled-back change** (S3): the guard's per-request link ledger is forgotten when the repository's save or the relation object's transaction fails. |
| Audit protection (3.2) | `Hooks/IdentityAudit/ProtectIdentityAudit.php`: a record is created only with a save option that only server code sets, and is never edited or deleted. `recordDefs/IdentityAudit.json` also disables mass delete and mass update. Administrators bypass role ACL, not hooks. Every role reads the audit and nobody creates, edits or deletes it. |
| Primary firm (3.3) | `IdentityGuard`: the primary firm must be among the linked firms in the same save; unlinking the primary firm from either side is refused by the record unlink hook (a clean refusal before anything changes) and, for code that unrelates through the ORM directly, by the after-unrelate hook (which puts the link back). Setting another linked firm as primary, or clearing the primary firm, in the same change is allowed. Existing exceptions are not repaired: `scripts/identity_report.py` lists them. |
| No loss (3.4) | Delete: `recordDefs/{Account,Contact}.json` `beforeDeleteHookClassNameList` (the record delete hook) and `Hooks/{Account,Contact}/IdentityBeforeRemove.php` (the ORM remove, so mass delete and any code that removes a record are covered). Mass delete: `massActions.delete.disabled`. **Merge: `actions.merge.disabled`**, which the platform's merge route (`POST /api/v1/Action`) honours. `ER User`'s contact delete level is `no`. Cleanup never removes them: see the settings row. |
| Retire and supersede (3.5) | `Account` and `Contact` have `identityStatus` (`active`, `retired`, `superseded`), `successor` and `predecessors`. Any role that may edit the record may change them (option (a)); `IdentityGuard` refuses a self, cyclic, wrong-kind or missing successor. Setting a successor by linking is refused (record link and unlink hooks, then the after hooks). The `branchesIds` and `predecessorsIds` of a record save are refused (record create and update hooks): they change through the link routes, which audit the identifier they replace. A mistaken or test record is retired or superseded, never deleted. |
| Settings (3.6) | `config/release-settings.json`: `cleanupDeletedRecords` false, `cleanupAudit` false, `cleanupActionHistoryPeriod` `6 months`, `cleanupAuthLogPeriod` `13 months`; applied and read back by `scripts/deploy_release.sh` (step 6b). The scopes `Account`, `Contact`, `Opportunity` and `IdentityAudit` also carry `preserveAuditLog`. |
| Identifiers only from ERm (3.7) | The platform assigns a new record's identifier **before** the before-save hooks run, and its API discards a client-supplied one (`Core/Record/Service.php`); a request that supplies one is therefore performed with ERm's own identifier (and audited), never with the supplied one. CSV import is refused: `Tools/Import/Import.php` saves each row with the `import` option and hooks active, and `IdentityBeforeSave` refuses it. (`importable: false` in the scopes only hides the client menu; the server never reads it.) No human role holds the Import scope. |
| Clean refusal (3.8) | `IdentityGuard::checkLengths` refuses a string longer than its field's `maxLength` with a validation error before anything is stored. |

Nothing has an administrator, service-account or option bypass. The hooks do not read the user type; a unit test fails if `isAdmin`, `isApi`, `er-import`, or a skip-hooks option appears in them.

### Hook order

`Core/HookManager` sorts hooks by their static `$order` (default 9). The save hooks run at 99, **after** the platform's own Contact hook (`Modules/Crm/Hooks/Contact/Accounts`), so a primary firm that hook assigns is the value audited. The relation hooks run at 1, **before** the platform's own relation hooks: the platform's Account hook (`Modules/Crm/Hooks/Account/Contacts`) clears the primary firm on the very entity it is handed and saves it, so a hook that ran after it would no longer see that the unlinked firm was the primary firm and would let the unlink through. Unit tests fail if either order is changed.

### A repeated relation change

The platform can report one change twice (when a contact's primary firm is cleared it unrelates a firm the link-multiple save has just unrelated). `IdentityGuard` keeps, for the request, the last audited state of each link and does not audit an identical second change. A refused change clears that entry.

## 3. The route matrix

`tests/acceptance/identity_matrix.py` defines every cell: 5 relationships × 16 routes × 5 account kinds. `tests/unit/test_identity.py` fails if a cell is missing; `tests/acceptance/test_identity.py` drives every cell against a live stack and requires either **refused with nothing changed** or **performed with its audit record**. A refused cell must also show that a control refused it on a route that exists (A18): every call answers 400 or 403, never 404, 405 or a server error; an import answers 200 with an error count and nothing created.

| Route | How it is covered |
|---|---|
| Record create, record edit | `BeforeSave` / `AfterSave` hooks on Account, Contact and Opportunity |
| Mass update (CRM-ACC-001B) | **Refused, for every account including administrators, when the request carries an identity relationship or the identity status** (a firm's parent firm, successor, status and link lists; a contact's primary and linked firms, successor and status; an enquiry's firm), whichever way it is written (`values`, `actions`, or the older flat body; ids, names and columns). The route `POST /MassAction` is replaced by `Classes/Identity/Api/PostMassAction.php` (`Resources/routes.json`), which refuses with 403 **before** the platform schedules an idle mass action; the `update` action of the three entities (`recordDefs`) refuses again (`Classes/Identity/MassAction/MassUpdate.php`) and then runs the platform's action. The rules are `IdentityPolicy::massUpdateProtected`, applied by `MassUpdateGuard`. The platform's own field exclusion would ignore the field and answer success, which the identity suite does not accept as a refusal. The fields are also hidden from the mass update screen (`layoutMassUpdateDisabled`). Ordinary fields and audited single-record changes are unchanged |
| Link and unlink from either side, panel selection | record link and unlink hooks (refusals), then `AfterRelate` / `AfterUnrelate` hooks (audit; a refusal rolls the relation transaction back) |
| Link-multiple saved with a record (a contact's firms) | `AfterRelate` / `AfterUnrelate`, because the platform saves it by relating |
| Bulk linking | `relationships.<link>.massLink` is `false` for every identity link, so `Core/Record/Service::massLink` refuses it; `AfterMassRelate` hooks refuse code that mass-relates through the ORM, and the relation transaction leaves nothing linked |
| Delete, mass delete | record delete hook, `massActions.delete.disabled`, `BeforeRemove` hooks |
| Merge | `actions.merge.disabled` on Account, Contact and, from CRM-IDINT-001R2 (R1), Opportunity (enquiry); the platform refuses the disabled action before it looks the record up |
| CSV import | the `import` save option refused in `BeforeSave`; the Import scope |
| Administrator scripts (R5, S4) | `entityAcl/{Account,Contact,Opportunity,AccountContact}.json` declare `systemWriteForbidden`: the platform's script record and entity functions cannot create, edit, delete or link them, and the platform's CSV import refuses them. A record save that carries a link list only the link routes may change (a firm's branches, any record's predecessors) is refused in `IdentityGuard::beforeSave` too, so a script cannot change them on the record it runs against |
| Creation with a supplied identifier | the platform discards it; the record gets its own identifier, audited |
| Retire and supersede | record edit, validated in `BeforeSave` and audited |
| Scheduled cleanup job | the settings of 3.6 and `preserveAuditLog` |

## 4. Retention settings

`config/release-settings.json` lists four EspoCRM settings. `scripts/release_settings.py` validates the file (it may add settings but never relax these), and `deploy_release.sh` sets each with `bin/command config:set` (with its type), checks the platform knows it, and reads it back from `data/config.php`. Any difference fails the deploy.

"Knows" means the name is in `application/Espo/Resources/defaults/config.php`, **or** the platform's cleanup code reads it with a default of its own: `cleanupAuthLogPeriod` is read in `Classes/Jobs/Cleanup.php` and is absent from the defaults. `cleanupAuditLog` (the name CRM-IDINT-001 used) is neither, so a release that names it fails. The audit-history switch is `cleanupAudit` (default on). `tests/unit/test_platform_reference.py` runs the real check against the pinned sources.

## 5. The primary-firm report

```
export CRM_BASE_URL=...  CRM_TOOL_USERNAME=...  CRM_TOOL_SECRET_FILE=...
python3 scripts/identity_report.py
```

It sends only GET requests (the transport refuses anything else) and prints `{"count": N, "contactIds": [...]}`. It repairs nothing and invents no primary firm.

## 6. Running the proof

The build sandbox has no EspoCRM, Docker or browser. What runs here:

```
CRM_PLATFORM_REFERENCE=/path/to/espocrm python3 -m unittest discover -s tests/unit
```

`CRM_PLATFORM_REFERENCE` names the pinned EspoCRM sources (the directory that holds `application/` and `vendor/`; read-only, never copied into the repository, its digest is checked). With it set and php present the suite (a) loads every custom PHP class through the platform's own autoloader and fails on any missing class or interface or incompatible signature, (b) checks that every class named in custom metadata exists and implements the interface its list needs, (c) checks the test stand-ins declare only platform symbols with the platform's signatures, and (d) runs the identity PHP, in the order the platform runs it, with the platform's real hook interfaces. The tests are skipped only when the variable is unset; set to a wrong path they fail.

The operator stage runs the rest: deploy with the real release scripts, the live suite (see the header of `tests/acceptance/test_identity.py` for the environment; it needs operator commands to make audit storage unwritable, to age data and run the cleanup job, and to count rows, including audit-history entries), the 3.6 read-back, and a real-browser check of the firm, contact and enquiry screens for each human role.

## 7. Not verified, and known limits

- **EspoCRM was not run here.** The hook interfaces, record hook lists, metadata switches, routes and settings are verified against the reference sources, not against a running instance. The fake persistence layer reproduces the order in which the sources call the hooks; the operator proof settles the rest.
- **Script restriction (C1).** Administrator scripts, run directly or configured on a record type, can no longer create, edit, delete or link firms, contacts, enquiries or the contact-to-firm link record through the record functions, or set their fields, identity fields or not. They still read them, compute, and write other records; the syntax check is unchanged. An in-memory addition to a contact's firm list on the record a script runs against stays possible and is audited. The release contains no configured script; the deployed custom metadata is read-only, so configuring one fails in this deployment, and the restriction of configured scripts rests on the reference (the same functions).
- **CSV import (C2).** Import of firms, contacts and enquiries is refused by the platform's own import check before ERm's save check.
- **Installed code (C3).** Code or an extension that an administrator installs changes the application itself and is outside these controls.
- **Enquiry deletion** is unchanged here: controlled soft-deletion and its audit coverage belong to CRM-AUDIT-001.
- **Over-recording.** Audit records are written before an update is saved; a rejected update can leave a record for a change that did not happen. Readers must treat a record as "attempted or made".
- **Mass delete answers 403** because it is disabled; code that mass-removes through the ORM is refused record by record by `BeforeRemove` (the platform's mass delete catches each refusal and continues, which is why the switch is the refusal that answers).
- **Mass relate by code** (not reachable from any application route, since `massLink` is off) is refused by the `AfterMassRelate` hooks and rolled back with its transaction.
- A contact's status and successor are on the API and the firm's detail layout, not on a custom Contact layout (the core Contact layouts are not overridden, see [ACCESS.md](ACCESS.md)).
- Host-level and database-level tampering remains possible (3.2): someone with database access can change or delete an audit record and any identifier. The independent identity register and restore reconciliation (CRM-OPS-001) are the answer to that, not this work order.
- WIP is on hold: the "Open WIP / Revenue" item is hidden for every user (CRM-ACC-001A, `docs/WIP-LINK.md`); its handler is unchanged.

## 8. Platform facts relied on (rule 3C.1)

Paths are under `application/Espo/` of the pinned reference; `tests/unit/test_platform_reference.py` asserts each of them.

| Fact | File |
|---|---|
| Before hooks for custom code: `BeforeSave`, `BeforeRemove`; after hooks: `AfterSave`, `AfterRelate`, `AfterUnrelate`, `AfterMassRelate`. There is no `BeforeRelate`, `BeforeUnrelate` or `BeforeMassRelate` | `Core/Hook/Hook/*.php` |
| The hook mediator overrides only `afterRelate`, `afterUnrelate`, `afterMassRelate` | `Core/ORM/Repository/HookMediator.php` |
| Hooks sort by static `$order` (default 9); every public method of a hook class is a hook type; a repeated short class name is skipped | `Core/HookManager.php` |
| The identifier of a new record is generated before the before-save hooks run | `Core/Repositories/Database.php` (`save`, `prepareSaveInternal`) |
| An API client's `id` is discarded on create; single link and unlink run the record link and unlink hooks, then relate; mass link needs `recordDefs.<Entity>.relationships.<link>.massLink`; a `belongsTo` link has no link route | `Core/Record/Service.php` |
| Record hook interfaces `LinkHook`, `UnlinkHook`, `DeleteHook`, `CreateHook`, `UpdateHook` and their `recordDefs` lists | `Core/Record/Hook/*.php`, `Core/Utils/Metadata/Builder.php` |
| `recordDefs.<Entity>.actions.<action>.disabled` disables an action (merge); `POST /Action` | `Core/Action/ActionFactory.php`, `Core/Action/Service.php`, `Core/Action/Api/PostProcess.php`, `Resources/routes.json` |
| `recordDefs.<Entity>.massActions.<action>.disabled` disables a mass action; mass delete swallows a per-record refusal | `Core/MassAction/MassActionFactory.php`, `Core/MassAction/Actions/MassDelete.php` |
| The mapper changes the relation first, then the after hook runs | `ORM/Repository/RDBRelation.php` |
| Link-multiple values are saved by relating, with hooks | `Core/FieldProcessing/Relation/LinkMultipleSaver.php` |
| The platform's own Contact and Account hooks change the primary firm and the links | `Modules/Crm/Hooks/Contact/Accounts.php`, `Modules/Crm/Hooks/Account/Contacts.php` |
| CSV import saves each row with the `import` option, hooks active; `importable` is not read by the server | `Tools/Import/Import.php`, `Core/ORM/Repository/Option/SaveOption.php`, `Resources/routes.json` |
| `cleanupDeletedRecords`, `cleanupAudit` (default on), `cleanupActionHistoryPeriod`, `cleanupAuthLogPeriod` (read, not in the defaults); `preserveAuditLog` | `Classes/Jobs/Cleanup.php`, `Classes/Cleanup/Audit.php`, `Resources/defaults/config.php` |
| `bin/command config:set` with `--type=bool` and `--type=string` | `Resources/metadata/app/consoleCommands.json`, `Classes/ConsoleCommands/SetConfigParam.php` |
| A hook receives `Espo\Entities\User` and `Espo\ORM\EntityManager` by type | `Binding.php` |
| The contact and firm junction entity is `AccountContact` | `Modules/Crm/Hooks/Contact/Accounts.php` |
| `entityDefs.<Entity>.transactionalSave` makes a save one transaction; nested transactions are savepoints | `Core/Repositories/Database.php`, `ORM/Repository/RDBRepository.php`, `ORM/TransactionManager.php` |
| `entityDefs.<Entity>.repositoryClassName` selects the repository; the relation object returned by `getRelation` (`RDBRelation`, not final) carries every relate, unrelate and mass relate | `Core/ORM/ClassNameProvider.php`, `ORM/Repository/RDBRepository.php`, `ORM/Repository/RDBRelation.php` |
| `entityAcl.<Entity>.systemWriteForbidden` is read by the system restriction used by the script record and entity functions and by CSV import; it does not restrict the record API | `Core/Acl/SystemRestriction.php`, `Core/Formula/Utils/EntityUtil.php`, `Tools/Import/Import.php` |
| A script addition to the link list of the record in hand is persisted by that record's save | `Core/FieldProcessing/Relation/LinkMultipleSaver.php` |

## 9. CRM-IDINT-002: two narrow corrections (development)

Found while building CRM-UX-001, and corrected before any Salesforce sync write. This does not reopen the identity project: every control above is unchanged and none gains an exemption.

**A. No new link from a contact to a retired or superseded firm.**

- **Refused:** a *new* firm link, or a new primary firm, to a firm whose status is retired or superseded. The refusal is a 400 and nothing changes (and no audit record is written for it).
- **Routes:** a contact create or edit (`accountId`, `accountsIds`); the link routes from either side (`Contact/{id}/accounts`, `Account/{id}/contacts`, `Account/{id}/contactsPrimary`, including a list of ids); and, as a backstop that runs inside the change's own transaction, any other relate (`IdentityGuard::linkChanged`). Mass relate is already refused. A contact import is already refused (`import` option); the importer's own create request (`POST Contact` with the Salesforce id) is refused the same way and the loader records it as `write_rejected`.
- **How:** the firm is read with a row lock (`FOR UPDATE`) inside the transaction, so a retirement made at the same moment waits and is seen.
- **History is kept:** links the contact already has stay whatever the firm's status becomes. Other edits, the same list saved again, unlinking, moving the primary away from a retired firm, and retiring or superseding a firm that has contacts are all still allowed. Nothing is substituted: a refused link never becomes a link to the successor.
- **Controlled resolution:** unlink the retired firm; set another linked, active firm as primary; or reactivate the firm (an audited status change).
- **Not changed:** enquiries (the Architect's direction named contacts only).

**B. No self-parenting and no head-office loop.**

- **Refused:** `parentId` equal to the firm itself, or any head office whose chain above leads back to the firm (or into a loop already there), by a firm edit and by the branches link route. Clearing a head office is always allowed. The firm that is a new record cannot loop.
- **Concurrency:** the firm's own row is locked first and every firm on the chain is read with a locking read, inside the change's transaction. Two changes made at the same moment that would together make a loop are taken one after the other (the second sees the first) or one is stopped by a deadlock. A deadlock (or lock timeout, or the platform's "no active transaction" that follows the database ending a deadlock victim) is answered 409 "Another change to the same firms was in progress ... Try again", never a server error. Proved by live rounds of two and of three simultaneous changes (`TestConcurrentChanges`).
- **Audited single-record changes are unchanged:** one `parentFirm` audit record for each real change.

**Existing anomalies are reported, not repaired.** `php command.php identity-anomalies [--ids]` (run in the application container) prints the number of self-parent firms, firms whose head-office chain loops or leads into a loop, and contacts linked to retired or superseded firms, with record identifiers only on request. It writes nothing. A firm that only leads into an existing loop cannot be given a new head office until the loop is resolved by hand; that is deliberate.

**Evidence and limits.** PHP harness: 65 new cases (`identity_expected.txt`); live: `tests/acceptance/test_identity_fix_live.py`. Not proved: behaviour under sustained load, or on a database other than the development one; the deadlock rate under heavy concurrent editing (a deadlock is a retryable refusal, not a failure of the rule).

## For a reader of the database (ERic reads directly; Issue #127, 2026-12-08)

ERic reads the ERm database itself, outside ERm delivery: there is no adapter, no mapping service and no extra publication. What a
reader can rely on, because the identity rules above keep it true:

| Meaning | Table and column | Rule |
|---|---|---|
| FirmID | `account.id` | Permanent. Never reused, never changed. A firm is retired or superseded, never deleted. |
| ContactID | `contact.id` | Permanent, same rule. |
| GroupID | `firm_group.id` | Permanent, same rule. A firm has at most one group: `account.firm_group_id` (null when independent). |
| Legacy Salesforce id | `account.sf_id`, `contact.sf_id` | The 18-character Salesforce id, kept as a legacy key. Null for records made in ERm. |
| Branch to head office | `account.parent_id` | The head office's `account.id`; null for a head office or an independent firm. No cycles. |
| Contact to firm | `account_contact` (`account_id`, `contact_id`, `role`, `is_inactive`, `deleted`) | A contact may belong to several firms; the firm on `contact.account_id` is the primary one. Ignore rows with `deleted = 1`. |
| Retired or superseded | `account.identity_status`, `account.successor_id` (and the same on `contact` and `firm_group`) | A superseded record points at its successor; history stays. |
| Soft deletion | `deleted` on every table | `1` means removed from view. Firms, contacts and groups are never deleted this way. |
| Group history | `identity_audit` | One row per change of group, head office or primary firm (who, when, previous and new value). |

Read-only access for ERic is a database credential, provisioned separately and not by ERm. ERm gives ERic no write path.
