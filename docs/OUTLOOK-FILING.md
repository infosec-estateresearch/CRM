# CRM-OUTLOOK-001 — filing an email against an enquiry

Status: **built and tested on `crm-dev` with synthetic messages only.** No Microsoft 365, Graph, mailbox, tenant, consent or
installation was used or is needed for anything below. The Outlook add-in itself is **not built** (see "What is not done").

## What a person can do

A signed-in member of staff chooses a message, chooses an enquiry they may edit, and files it. The answer is always one of:

| Result | Meaning |
|---|---|
| **Filed** | The email is now stored once, as read-only archived history, on that enquiry. It shows in the history of the enquiry, its firm (through the enquiry) and any contact whose address is on the message. What was left out (attachments, text beyond the limit, HTML formatting, bad addresses) is stated. |
| **Already filed** | That Message-ID is already in the CRM. Nothing was changed and no copy made. Where it is filed is shown only if the person may read that enquiry. |
| **Refused** | Not filed, with a plain reason: too large, unreadable, no valid Message-ID, no valid sender or date, enquiry not available to you, account not permitted, store/audit failed (nothing stored). |

The development page **File email** (tab after Email) does this with synthetic samples or a `.eml` the person chooses. It has no
Outlook connection.

## Rules (each enforced on the server, each tested)

| Rule | How |
|---|---|
| Named user, no standing credential | The request runs in the person's own CRM session. API accounts and portal users are refused (route and service); there is no filing API user. The audit and the email's creator are that person. |
| Only enquiries the person may **edit** | Filing adds to an enquiry's history, so edit (not read) is required. A missing enquiry and one the person may not edit give the identical answer, so ids cannot be probed. The enquiry search lists only editable enquiries. |
| No duplicates | `Email.filedKey` = SHA-256 of the lower-cased canonical Message-ID, with a **database unique index**. Two simultaneous or retried filings cannot both be stored; the loser is told "already filed". A soft-deleted email keeps its key and still blocks. An earlier record carrying the same Message-ID (an import or any other route) is reported as already filed and is never copied or re-linked. |
| One copy, three places | The email is stored once with the enquiry as its parent. The firm follows the enquiry; contacts see it by address match (core behaviour). A contact on the enquiry whose address is not on the message does **not** see it (tested). |
| No attachments, no HTML | Attachments and inline images are counted, never read into the result or stored. Only `text/plain` is used; if there is none, HTML is reduced to text (scripts, styles, frames, tags and comments removed) and stored as text. `isHtml` is always false. |
| Bounded | Message 1 MB, 200 MIME parts, text 100,000 bytes (cut on a character boundary, with a visible note and a "truncated" flag), subject 255, 50 recipients per list. All checked before or during parsing, in one place (`MessageDocument`) whichever adapter supplied the data. |
| Canonical Message-ID required | Missing, empty, malformed or repeated Message-ID headers are refused in v1 (an email without one cannot be protected from duplicates). |
| No automatic contact creation | Unknown senders are filed; no Contact, Lead or Account is created (tested live by counting). |
| Atomic audit | The email and its audit record are one transaction. If the audit cannot be stored, or read back differently, nothing is filed. A failed filing never leaves a success audit. |
| Content-free audit and events | `emailFiled` / `emailFilingRefused` rows hold identifiers and counts only: enquiry id, the first 16 characters of the key, recipient counts, byte count and flags. Never a subject, address, name or text. They flow into the structured event files as `erm.email.email.filed` / `.refused`. |
| No parsing side effects | The `.eml` is parsed in memory with the MIME library the platform already ships; nothing is fetched, executed or written. Library error text is never passed on. |

## Architecture

```
 .eml (synthetic)  ──EmlParser──┐
 add-in message (later) ────────┤→ MessageDocument (validated, bounded) → EmailFilingService → Email + BusinessAudit (one transaction)
```

* `MessageDocument` — the one validated shape. Every field is **asserted by whoever sent the request**: the service cannot tell a genuine
  message from a made-up one. Authenticity therefore rests on the named person who filed it, who is recorded and audited.
* `EmlParser` — one adapter. The Outlook add-in will be another adapter that sends the same `message` object (`POST /EmailFiling/file`
  accepts `{enquiryId, eml}` or `{enquiryId, message}`).
* `EmailFilingService` — the rules above. No Microsoft code anywhere in it (a unit test scans for it).
* Routes: `POST /EmailFiling/file`, `GET /EmailFiling/enquiries?q=`. Page: `#EmailFiling`.

## Boundaries that remain (stated, not hidden)

1. The **ordinary Email API is not changed.** The platform lets an administrator create any Email, and lets a standard user create one only **from one of
   their own addresses** (core `CheckFromAddress`; observed 403 otherwise), possibly with attachments and with no filing audit. So "no duplicates / no
   attachments / audited" is a property of **filing**, not of every possible way to create an Email. `filedKey` is read-only through that API (a payload
   carrying it is refused or ignored, and a stored key never changes; tested), so a directly created email can never impersonate a filed one. Whether to
   close that route is a policy decision for the release.
2. Imported (Salesforce) emails have `dummy:` message ids, not RFC Message-IDs, so they can never be matched to a newly filed message. An email already
   imported and later filed from Outlook would be stored as a new record. Matching them needs the source `EmailMessage` message id, which the sealed historic
   snapshot cannot provide to this build.
3. Edit rights are the gate. An administrator or any user with edit on the enquiry can file against it. There is no separate "may file email" right.
4. A refusal audit (`emailFilingRefused`) is written when it can be; a refusal that cannot be recorded is still a refusal. Repeated refusals add rows
   (bounded only by the request rate). Log-volume bounds under load remain an open assurance item.
5. Time and sender are asserted by the message; a forged message from a genuine person's session is filed as that person did it.

## Microsoft-side prerequisites (not done, kept separate)

* **Spike evidence:** the plan required reading existing PBI-006 spike evidence before choosing the Outlook transport. It was **not located**. Only a
  prepared, unexecuted `CRM-MAIL-001` v0.1 document was found; it records no executed Microsoft test. D-O1 (add-in in the user's own session) therefore
  remains a **preference, not a validated design**.
* Microsoft 365 tenant app registration or add-in manifest, admin consent, deployment (centralised or sideload), supported Outlook clients (new Outlook,
  classic, web, mobile), a **publicly trusted HTTPS** endpoint for the add-in, and SSO from the add-in to the CRM session. None of these exists; none was
  touched. The CRM's own sign-in (password + authenticator) is what a person uses today; an add-in needs a design for how it obtains the person's CRM
  session without a stored credential.
* Reading the full RFC 5322 message from Outlook (the Message-ID and plain text) requires an Outlook API level that must be confirmed per client.

## What is not done

No add-in code, manifest, Graph call, tenant action, or mailbox read. No attachment handling. No migration of historic emails. No filing without a
Message-ID. Production assurance, restore proof, independent privilege review, log-bounds under load and the full live identity matrix rerun stay
open (see the release-readiness package).

## Tests

| Layer | File | Proves |
|---|---|---|
| Unit | `tests/unit/test_email_filing.py` + `tests/unit/php/filing_harness.php` | 60+ properties on the real service/parser/auditor under php on the fake persistence layer (unique key incl. soft-deleted rows, rollback, race by hiding a row from the first lookup), 15 mutations each detected, static pins (key unique and read-only, routes, kinds, no Microsoft/mailbox/Salesforce code, text-only page) |
| Live | `tests/acceptance/test_email_filing_live.py` (E1–E7) | both user types on `crm-dev`: filing, histories, audit, no contact created, attachments/HTML, no duplicates (same/other enquiry, case, deleted, 8 simultaneous), refusals, edit-right gate, API accounts and anonymous refused, search, the key cannot be set via the ordinary API |
| Browser | journey J13 | the page: choose a sample, search, file, "already filed", refusal wording — both user types |
