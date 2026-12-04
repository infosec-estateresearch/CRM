# CRM-OUTLOOK-001 — filing an Outlook email against an enquiry (plan only)

**Status: prepared for CGPT Architect review. Nothing here is built, and no mailbox, Microsoft Graph, Microsoft 365 tenant or Outlook add-in has been contacted or configured.** This plan is written from the repository and its requirements; every Microsoft-side statement below is an assumption to be confirmed, not a finding.

## 1. Goal (R10, PBI-014; required for cutover, not for the beta)

A staff member files a chosen Outlook email against a chosen enquiry in the CRM:

- the email appears on the enquiry (and its contacts and firm) as read-only history;
- filing the same message twice does not create a second copy (de-duplicated on the RFC `Message-ID`);
- an unknown sender is allowed (the email is filed; no contact has to exist);
- **body only**: no attachments are stored (G3-1 to G3-5, D5);
- the person sees plainly whether it was filed, was already filed, or was refused.

## 2. What the CRM already provides (verified in the repository)

| Piece | Where | Use |
|-------|-------|-----|
| Email entity with status `Archived`, core `messageId`, addresses, parent link, plain-text body | `docs/ACTIVITIES.md` §1 | the filed email *is* an archived Email linked to the enquiry |
| Archived email is read-only history (hook refuses any change to subject, body, addresses, dates, message ids, status; relinking parent, assignment and teams stay allowed) | `Hooks/Email/ProtectArchivedEmail.php` | filed mail cannot be edited afterwards |
| Emails logged by hand are told apart from imported Salesforce history by `createdBy` and an empty `sfId` | `docs/ACTIVITIES.md` §2 | filed mail carries who filed it |
| Import API user exempt from the archive guard; every other API user guarded | `config/access/api_users.json` | a filing account must be a *separate* API user with its own narrow role, never `er-import` |
| `BusinessAudit` and event lines for business actions | CRM-AUDIT / CRM-EVENTS | filing is audited like the sync is (one new kind) |

## 3. Decisions the Architect must make before any build

| # | Decision | Options | Recommendation |
|---|----------|---------|----------------|
| D-O1 | **Mechanism** | (a) an Outlook add-in that sends the selected message to a CRM filing route; (b) forward to a CRM-owned filing address that a processor reads; (c) a Graph-based picker run by the CRM server | Choose after the PBI-006 spike result is read. (a) gives "chosen email against chosen enquiry" directly; (b) and (c) need a mailbox credential held on the server. Prefer whichever holds **no standing mailbox credential** in the CRM. |
| D-O2 | **Where the message is read** | in the user's own Outlook session, or by a service account | the user's own session (least standing access) |
| D-O3 | **Which enquiry** | chosen in the CRM page / add-in task pane by search; never inferred from the subject or sender | chosen explicitly (G3-1) |
| D-O4 | **Unknown sender** | file with the address as given; do not create a contact | file only; offer "create contact" as a separate, later step |
| D-O5 | **Body handling** | plain text only; HTML reduced to text; no attachments or inline images; size limit | body only, stated limit, truncation recorded |
| D-O6 | **Duplicate** | same `Message-ID` already filed (to the same or another enquiry) | refuse a second copy; say where it is already filed; re-linking is a separate, audited action |
| D-O7 | **Identity of the filer** | named CRM user for every filing | the CRM user is recorded as `createdBy`; an add-in must authenticate as the person, not as a shared account |
| D-O8 | **Environment** | tenant, test mailbox, permissions, who consents | none is touched until separately authorised; build and test first with **synthetic** `.eml` fixtures posted to the filing route |

## 4. Proposed work packages (once D-O1..D-O8 are decided)

| WP | What | Notes |
|----|------|-------|
| WP1 | **Filing route and service** (server): accepts a parsed message (headers, plain body) and an enquiry id; validates; de-duplicates on `Message-ID` under a lock; creates an `Archived` Email linked to the enquiry; writes the audit before the write; returns *filed* / *already filed* / *refused* with a reason code. No content in audit details (ids and counts only). | reuses the sync's guarded-write and audit-before-write pattern |
| WP2 | **Protection**: filing role and API user with only the route they need; no delete; no edit after filing (existing hook); no attachment field written. | unit pins like `test_sync.py` |
| WP3 | **Parsing and limits**: a pure function from a raw message to the stored form (text-only, address parsing, `Message-ID` normalisation, size limit, character handling). | fully testable offline with synthetic `.eml` |
| WP4 | **Screen**: on an enquiry, "File an email" is *not* the first build; the first screen is the result and history of filings (who, when, outcome). The chosen-email surface depends on D-O1. | |
| WP5 | **Tests**: PHP harness for the service (failed audit writes nothing, duplicate race, unknown sender, oversize body, retried request); live tests on crm-dev with synthetic messages; a browser journey for the history screen. | same layers as CRM-SYNC-001 |
| WP6 | **Spike evidence** (PBI-006) read and recorded: what Outlook (desktop, web, mobile) can expose to an add-in, and what a tenant admin must consent to. | read-only; no tenant contact until authorised |

## 5. Constraints carried from the programme

Development on `crm-dev` with synthetic data only; no Microsoft 365 tenant, mailbox or Graph call; no beta deployment, no new infrastructure, no Trinity engineering, no formal Forge dispatch; Salesforce stays read-only; recoverable backups before any deploy; no secrets in the repository, logs or audit details.

## 6. Open risks

- A filing credential that can read mail is a standing privilege; D-O1/D-O2 should avoid creating one.
- Message-ID is not guaranteed unique or present on every message; the plan needs a stated fallback (refuse, or a documented derived key).
- Historic logged emails (R11) are imported separately (migration); filed emails and imported ones must never collide on `messageId` handling.
- The beta does not need this; the cutover does. The release-assurance items still open for the sync work (restore, log bounds, privilege review, production assurance) apply here too.
