# Logging, audit and retention (CRM-AUDIT)

What is recorded, who can read it, how long it is kept and how it is bounded. All examples use synthetic data.

## 1. The three kinds of record

| Kind | Where it lives | Who can read it | What it holds |
|------|----------------|-----------------|---------------|
| **Business audit** | `BusinessAudit` records (database) | Administrators and `ER User` (read only) | Each export, enquiry deletion and enquiry restoration: when, which account, what kind, which record type and record, the row count and filter of an export. Never a record's contents. |
| **Identity audit** | `IdentityAudit` records (database) | Administrators and `ER User` (read only) | Every change to a protected identifier, relationship or group membership (`docs/IDENTITY-INTEGRITY.md`). |
| **Security and operational** | `SecurityEvent`, `AuthLogRecord`, `AuthToken`, `Job`, the platform's own action history of other people, the application log files and the container logs | Administrators only (a user reads only their own action history, which is the platform's default) | Account set-up and password events, sign-ins and refusals, scheduled jobs, errors. |

No one can change or delete a business or identity audit record through the application, whatever the account type: the
entity has `create`, `edit` and `delete` set to `no` in every role, the server refuses a save that does not carry the
server-only write option, and refuses every delete (`Hooks/BusinessAudit/ProtectBusinessAudit.php`).

## 2. Audit before action

An export, an enquiry deletion or an enquiry restoration is **refused** unless its audit record is stored and read back
first. With audit storage unwritable, 0 succeed (live suite `tests/acceptance/test_audit_live.py`).

* **Export** (`POST /Export`, csv and xlsx, direct and scheduled): the platform's export processor is wrapped by
  `Classes/Audit/Export/AuditedProcessor`. It builds the file, counts the rows it holds, writes the audit record and
  only then returns the file, so a refused audit delivers no file. A scheduled export runs as the system user; the
  record names the account that asked for it (`Hooks/Export/BindRequester.php` writes the requester into the request).
* **Enquiry deletion** (`Hooks/Opportunity/AuditDelete.php`): the record is written in the same transaction as the
  deletion. Mass deletion stays off. Firms, contacts and every audit entity cannot be deleted.
* **Enquiry restoration** (`Classes/Audit/EnquiryRestorer.php`, route `POST /Opportunity/action/restoreDeleted`): the
  restoration and its record are one transaction. The platform's own restore route is administrator-only; this one is
  for any account that may delete enquiries.
* Entities that are not business records (`User`, `Team`, `Document`, `DocumentFolder`, `Email`, the audit entities)
  are not exportable by anyone.

## 3. What is never logged

No password, token, authenticator code or secret appears in a log, the audit, the sign-in log or the action history.
The audit code takes identifiers, names, counts and the filter the user typed; it has no parameter for a value of a
field. Two settings keep the platform from adding more: `logger.printTrace` false (no stack trace with arguments) and
`logger.sql` / `logger.sqlFailed` false (no SQL text). The live suite signs in with wrong credentials, creates an
account with a known password, and then searches the application logs, the container logs and the database text for
every secret it held: 0 in the logs.

*Known platform property:* the authenticator (second-factor) secret is stored by the platform in its `user_data` table
because it is needed to check codes. It is in no other table and in no log. Protecting it is protecting the database
and its backups; that is listed as a release assurance item.

## 4. Retention and bounds

| Record | Kept | Setting | Enforced by |
|--------|------|---------|-------------|
| Business and identity audit | the life of the record: never aged out | `cleanupAudit` false, `cleanupDeletedRecords` false (`config/release-settings.json`) | release deploy (apply and read back) |
| Sign-in log (`AuthLogRecord`) | 13 months | `cleanupAuthLogPeriod` | release deploy |
| User action history | 6 months | `cleanupActionHistoryPeriod` | release deploy |
| Application log files | 90 days (one file a day, 90 files) | `logger.rotation` true, `logger.maxFileNumber` 90 | `scripts/log_retention.py apply` |
| Container logs | at most 5 files of 10 MB for each service (50 MB) | `logging` in `deploy/compose.json` | compose |

`python3 scripts/log_retention.py check dev` reads the running stack and fails when any setting is wrong (for example
`logger.maxFileNumber` is 30, the platform default, until `apply` runs). `tests/unit/test_log_retention.py` breaks
each setting in turn and requires the check to fail. `log_retention.py static` checks the repository files alone.

The bounds hold by configuration, not by an observed load test: a platform log file is one file a day and 90 files at
most, a container log can never exceed its two compose settings. The sizes are reported by `docker inspect` and
`ls -l /var/www/html/data/logs`.

## 5. Reading the history

Administrators and `ER User` accounts have the platform's change history for business records (role
`auditPermission` yes): the **Audit Log** item of a record's menu. The business audit list is under **Business Audit**
in the navigation, and a deleted enquiry is found there, opened, and restored from its page.

## 6. Forwarding (post-MVP)

Forwarding to Graylog is **not built**. The interface it would use is documented here only: each business audit record
maps to one event named `erm.<area>.<object>.<action>` (`erm.export.account.completed`, `erm.enquiry.opportunity.deleted`,
`erm.enquiry.opportunity.restored`) with the fields of the record, as one JSON object per line. Nothing is sent and no
event file is written today; the database records above are the single source of truth.
