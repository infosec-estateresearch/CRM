# CRM-UX-001 — Contact and firm usability workflow (prepared, not yet built)

**Status: prepared for CGPT Architect review.** Nothing here is built. Findings were verified on the development application (crm-dev, build `b9024f2`, synthetic data) and in the platform's own client code; no new infrastructure, no beta deployment, no Trinity engineering.

## 1. Goal

A staff member can find a firm, understand it at a glance (head office, branches, group, contacts, enquiries) and do the common jobs without meeting an action that is offered and then refused:

1. create a firm, a branch of it, and a contact at it;
2. link a contact to more than one firm and choose which is primary;
3. see and use a firm's branches, group members, contacts and enquiries from one screen;
4. add a firm to a group, from the firm or from the group.

## 2. Verified findings

| # | Finding | Evidence | Consequence |
|---|---|---|---|
| F1 | **There is no branches panel on the firm screen.** The platform builds a firm's relationship panels only from the entity's `bottomPanelsDetail` layout (client `detail-bottom`: `addRelationshipPanel` loops over that layout's entries). The platform's layout lists contacts, enquiries, documents and cases; the repository supplies only `relationships.json`, which the firm screen does not read for this. The `branches` panel settings in `clientDefs/Account.json` therefore never apply. | panel dump of a firm screen (`contacts`, `opportunities`, `groupMembers`, `documents`, `cases`; no `branches`); J4 `branches-panel` is declared "not offered" | add a custom `layouts/Account/bottomPanelsDetail.json` that lists `branches` (and sets the tab order) |
| F2 | The firm screen's panels are arranged in three tabs by the platform layout: Stream (overview, Group Members), Account (contacts, enquiries, documents), Support (cases; the Case feature is unused). Whether Support shows as an empty tab to users has **not been checked yet**. | same dump (panel tab numbers) | decide the tab set (D3); check the Support tab first |
| F3 | **Correction (found while building, 2026-12-03):** this row first said the server always refuses a Select or Unlink of a branch. That was wrong. The link and unlink routes for `branches` work and are audited (`parentFirm` audit record), so a Select would have attached an existing firm as a branch. The Create-only panel is therefore a product choice (D1), not a server refusal. The identity layer checks successor cycles only: a head-office cycle can be made by either route (as before). | live probe on crm-dev; `docs/CONTACT-FIRM-WORKFLOW.md` | Create-only now (approved); "add existing as branch" later |
| F4 | A group's page lists its members read-only. The prepared UX contract also asks for adding existing firms from the group page. Changes are made from the firm (Add, Change, Remove) and nowhere else. | `docs/FIRMGROUP.md` | add "Add firms" on the group page, each through the same guarded move (WP4) |
| F5 | On the contact edit form, removing the primary firm is accepted and the platform makes another linked firm primary in the same save. The identity rule permits it; the user is not told. | `docs/BUILD.md` (CRM-ACC-001A notes) | confirm or block (D2) |
| F6 | The firm list has no Group column or filter; the contact list shows no firm group. A contact's Group and GroupID are only on its detail page. | `layouts/Account/list.json`, `filters.json` | add (WP5) |
| F7 | A duplicate check exists for firms (same name and postcode) through the platform's duplicate dialog; contacts use the platform default. | `DuplicateWhereBuilders/Account.php` | keep; test it in a journey (WP6) |

## 3. Work packages

| WP | What | Notes |
|---|---|---|
| WP1 | **Branches panel.** `layouts/Account/bottomPanelsDetail.json` adds `branches` to the Account tab; columns name, postcode, tier, phone; **Create branch** presets the head office (create only, no Select); a branch row opens that firm; a branch's own screen shows its head office (already built). | resolves F1, F3 |
| WP2 | **Firm screen order.** Head-office link and group shown together in the overview; the Account tab holds Branches, Contacts, Enquiries; Group Members stays on the first tab. | F2, D3 |
| WP3 | **Contact at a firm.** "Create contact" from the firm's contacts panel presets the firm as primary; the contact screen shows its firms with the primary marked, and **Make primary** where there is more than one (the existing guarded switch, no new server rule). | F5, D2 |
| WP4 | **Add firms from the group page.** Opens the firm picker; each chosen firm moves through `Account/action/moveToGroup` with its current group as `expectedGroupId`; a firm already in another group is shown with that group and needs an explicit confirmation. | F4 |
| WP5 | **Lists.** Firm list: Group column and filter, head office kept; contact list: firm and group columns. | F6 |
| WP6 | **Journeys J11** (both user types, real browser): create firm, create a branch from the branches panel and see it listed, open it and reach the head office; create a contact from a firm, add a second firm, make it primary; add a firm to a group from the group page, with and without a previous group; create a firm that duplicates another and see the duplicate dialog; nothing offered is refused (each step either performs or is not offered; the stale cases keep their declared 409). | extends `tests/browser/expectations.json`; no weakened expectation |

## 4. Acceptance

- Every WP step has a declared expectation per account kind; unit suite, live suites (`test_firmgroup.py`, `test_audit_live.py`, `test_events_live.py`) and browser journeys J1 to J11 run on the build and are reported with their counts; anything not run is listed as not run.
- The firm parent graph, every FirmID and GroupID, and the audit records are unchanged by all of it (the same fingerprint check as J10 and `test_firmgroup.py`).
- No hard delete, merge or automatic grouping is introduced; no role gains a write it did not have.

## 5. Decisions needed

| # | Question | Recommendation |
|---|---|---|
| D1 | Should a branch be added to a head office from the head office's screen ("Add existing firm as branch")? It needs a new guarded action (`Account/action/setParent`: expected head office, cycle check, audited, row-locked, like the group move). | **Yes, later.** Ship Create-only now (WP1); the existing way to attach a firm (edit its Head Office field) stays and is audited. |
| D2 | When a contact's primary firm is removed on the edit form and another firm exists, silently promote (today) or confirm? | **Confirm in the form** (a message naming the new primary); no server change. |
| D3 | Keep the platform's three tabs (Stream, Account, Support) or show two (Overview, Account) and hide the unused Support tab? | **Two tabs**, hiding Support (Case is unused). |
| D4 | Group page "Add firms": one at a time or many at once? | **Many**, each its own guarded move, per-firm result shown. |

## 6. Out of scope

Salesforce import and any seeding of groups or branches; WIP; enquiry screens; new roles; beta; Graylog forwarding.

## 7. Implementation status (2026-12-03)

D1 to D4 approved by the Architect: Create-only branches now, confirmation of any primary-firm replacement, two tabs, many firms added to a group at once. Built on `dev/crm-ux-001` and running on crm-dev; the workflow is described in `docs/CONTACT-FIRM-WORKFLOW.md` and proved by journey J11. The contact creation workflow the Product Owner called critical (search with postcode, branch and group; create a missing firm in a window without losing the contact; choose, create or leave out a group; return with the firm selected; no identifier typed; contact from a firm's page kept) is steps 1 to 6 of J11.
