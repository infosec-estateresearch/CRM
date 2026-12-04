# Logging, audit and retention (CRM-AUDIT)

What is recorded, who can read it, how long it is kept and how it is bounded. All examples use synthetic data.

## 1. The three kinds of record

| Kind | Where it lives | Who can read it | What it holds |
|------|----------------|-----------------|---------------|
| **Business audit** | `BusinessAudit` records (database) | Administrators and `ER User` (read only) | Each export, enquiry deletion and enquiry restoration: when, which account, what kind, which record type and record, the row count and filter of an export. Never a record's contents. |
| **Identity audit** | `IdentityAudit` records (database) | Administrators and `ER User` (read only) | Every change to a protected identifier, relationship or group membership (`docs/IDENTITY-INTEGRITY.md`). |
| **Event files** | `data/logs/events/*.jsonl` (section 6) | The host's operators (private files) | One structured event for each audit record above and each sign-in record; no more than the database holds. |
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
| Event files | 90 files (one a day) | `EventFiles::RETAIN_FILES` | the emit job, on every run |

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

## 6. Structured event files

Every stored audit record also becomes one **structured event**, one JSON object a line, in `data/logs/events/` inside
the application (the `data` directory is in every backup).

| Source row | Event | Fields |
|---|---|---|
| `BusinessAudit` | `erm.export.<type>.completed`, `erm.enquiry.opportunity.deleted`, `erm.enquiry.opportunity.restored` | actor, object (type, id, name), `rowCount`, `detail` (the filter the user typed) |
| `IdentityAudit` | `erm.identity.<type>.<relationship>.changed` (`erm.identity.account.firm_group.changed`) | actor, object, relationship, previous, new |
| `SecurityEvent` | `erm.security.user.<kind>` (`password_created`, `password_reset`, `second_factor_enrolled`, ...) | actor, target |
| `AuthLogRecord` | `erm.auth.signin.succeeded` / `erm.auth.signin.denied` | user name, address, denial reason |

Each line carries `ts` (UTC, ISO 8601), `event`, `source`, `id` (the row's own id), `actor`, `object` and `detail`. Example:

```
{"ts":"2026-12-03T16:51:39Z","event":"erm.identity.account.firm_group.changed","source":"IdentityAudit","id":"...","actor":{"id":"...","name":"alice"},"object":{"type":"Account","id":"...","name":null},"detail":{"relationship":"firmGroup","previous":null,"new":"..."}}
```

How it works (`Classes/Audit/Events/`):

* A system scheduled job (`ErmEmitAuditEvents`, every minute, run by the stack's daemon) reads the audit rows **after
  they are stored** and appends their events. A file therefore never describes an action that was rolled back, and
  writing a file cannot make an audited action fail: the database record stays the single source of truth and is written
  (and refused) exactly as before. Events appear within about a minute.
* The event is built from an allow-list of columns per source (`EventLine::COLUMNS`). No password, token, code, secret or
  record content is in any source, and the mapping has no parameter that could carry one. The files contain no more than
  the database records, which administrators and `ER User` already read (sign-in records: administrators only), so the
  directory is private (0750, files 0640, owned by the user the daemon runs as).
* **One file a day** by the event's UTC day (`erm-events-YYYY-MM-DD.jsonl`); **at most 90 files** are kept, the oldest
  removed on every run (the same 90 days as the application log). A day's size follows the day's traffic, one line
  of a few hundred bytes for each record.
* **At least once.** A small cursor (`.cursor.json`) records how far each source has been read, with the ids of the
  rows in the last few minutes, so a row committed a moment late is still met and not written twice. If a run is cut
  off between a file write and the cursor save, the next run writes that page again: a reader drops a repeat by `id`.
  A run reads in pages, saves progress after each, and stops after 45 seconds, so a bulk load is caught up over a few
  runs. **No history is back-filled**: the first run starts from now; earlier records are in the database.
* A run that cannot write (full disk, directory missing) is logged in the application log as one line with the error's
  class name only (`Audit event files: a run failed (RuntimeException). It is retried next minute.`), changes nothing, and
  is retried; the live suite makes the directory unwritable and requires exactly one event per record afterwards.
* Nothing leaves the host: the code uses no network or syslog function (a unit test requires that).

**Graylog forwarding is post-MVP and not built.** The files are its interface: a forwarder would tail
`data/logs/events/*.jsonl` and use the event names above unchanged. Nothing is sent today.

Checks: `tests/unit/test_events.py` (mapping, allow-list, files, retention, permissions, each control removed in turn);
live `tests/acceptance/test_events_live.py` (one event per record for all four sources, no secret the run held in any
file, private permissions, unwritable-directory recovery, 90-file bound, no event for an action refused for want of its
audit record).

## 7. Release assurance checks still open (recorded, not claimed)

* **Log bounds under load (A5):** the application-log, container-log and event-file bounds hold by configuration and by
  the checks above; none has been observed under a sustained load test.
* **Audit consistency:** a reconciliation of every audit row against its event over a long period (count of rows by day
  against distinct event ids by day), and of the database audit tables after a restore, has not been run beyond the
  short live checks. The event `id` makes it a counting query.
* **Live identity suite** (`tests/acceptance/test_identity.py`, which needs operator fault commands) has not been run on
  this build; `test_acceptance.py` count assertions fail on dev by design (dev is not seed-clean).
* **Beta:** the beta stack and release script are untouched; the beta compose carries the container log bound as a
  template only, and `log_retention.py apply beta` is the release owner's step.
* **Authenticator secret** is stored by the platform in `user_data` (section 3): protect the database and its backups.
* **Event files under restore, upgrade and rollback:** they are in the `data` backup; a restore returns them with the
  cursor, so a restore to an earlier point can repeat events (drop by `id`). Not exercised.
* Independent privilege review, production assurance and a fresh seeded-stack run remain open.

## 8. Accepted direction (the records of 2026-11-26, kept as written)

The direction this document implements was accepted before the build and sits on `main` as the file this section replaces. It is kept here unchanged apart from heading levels, so the direction and its implementation are read together. Sections 1 to 7 above say what the build actually does.

**Status:** direction accepted (Architect ruling relayed 2026-11-26, [Issue #91](https://github.com/infosec-estateresearch/CRM/issues/91)). Delivered only by approved Work Orders; nothing here is evidence of implementation.

### Principles

1. Use EspoCRM's native audit, history, sign-in log and application log first.
2. Add structured ERm events only where native records do not cover a required event.
3. Complete coverage, integrity and sensible retention; no unnecessary duplication into the database.
4. UTC timestamps; synchronised time; named individual identities.
5. No passwords, tokens or unnecessary personal data in logs. Debug and SQL logging are off in production.
6. Storage is bounded; security records are protected from ordinary alteration and deletion.
7. **Identity audit is mandatory:** an identity relationship change does not succeed unless its audit record is durably stored.
8. Ordinary diagnostic logging failures may be non-blocking but must be visible.
9. People with host or database access can alter records outside the application. That risk is recorded, and access is restricted.

### Coverage

Firm, contact, group and enquiry lifecycle; every identity relationship change; sign-in success and failure; refused access; user, role and privilege changes; password, key and second-factor changes; external integration access; application errors; imports and exports; backup and restore outcomes; deployments; scheduled job failures; configuration changes.

### Retention (accepted initial values)

| Data | Retention |
|---|---|
| Identity and business audit | life of the record; records are not purged |
| Sign-in records and ERm events | 13 months |
| User action history | 6 months |
| Application log files | 90 days |
| Container logs | size-bounded rotation per service |

A deployment check fails if cleanup settings would remove identity audit records or retention is shorter than stated.

### Structured events

One JSON object per line, written to files by the application. Fields: `ts` (UTC, ISO 8601), `event` (`erm.<area>.<object>.<action>`), `severity`, `outcome`, `app`, `env`, `release`, `actorId`, `actorType`, `firmId`, `groupId`, `contactId`, previous and new identifiers for relationship changes, `requestId`, `method`, `route`. A failure to write a diagnostic event does not break the user's action and is itself reported; principle 7 applies to identity audit records, which are not diagnostic events.

### Graylog (post-MVP architectural requirement)

Estate Research's existing Graylog is the destination for ERm events after MVP.

- MVP: native logging and audit, structured events, secure bounded local storage and this interface. **No forwarding is implemented.**
- ERm does not install or reconfigure Graylog.
- Interface: a host-side forwarder reads the event and application log files and sends them over TLS syslog or GELF, adding application and environment identification. The application never sends to Graylog directly, so Graylog being unavailable cannot affect ERm.
- Post-MVP acceptance: encrypted transport; application, security and operational events; search by FirmID, GroupID, ContactID and actor; dashboards and security alerts; catch-up after an outage; readiness to correlate with other Estate Research applications.
