# Product Owner walkthrough — the development application (CRM-INT-001)

This is a guided tour of the whole business workflow on the **development** application, with a small, invented working data set only (see [DEV-DATASET.md](DEV-DATASET.md)). Nothing here is
real client data, nothing reaches Salesforce, Microsoft 365 or any mailbox, and nothing you do here can affect the beta or production
environments. Please report anything that differs from "you should see".

## Before you start

| | |
|---|---|
| Where | **http://192.168.55.10:8180** (plain HTTP on the LAN; reachable from the two authorised networks, 192.168.55.0/24 and 192.168.11.0/24, and nowhere else) |
| Your accounts | `po-admin` (Administrator) and `po-user` (Standard User). Each has its own temporary password, handed over privately. |
| First sign-in | Sign in with the temporary password. **The authenticator (second factor) is switched off for this walkthrough, at the Product Owner's request.** The **Change Password** dialog opens by itself: enter the temporary password and a new one of at least 14 characters (a letter, a number, both cases). You are signed out; sign in again with the new password. Until then the account can do nothing else. Lost password: tell Rogue (recovery needs the host, CRM-ACC-001C). The authenticator can be turned back on later with one command; it is required again before any beta. |
| Data | One small, invented working data set: 38 firms in 6 firm groups, 60 contacts, 56 enquiries in every stage, 94 tasks, 52 calls, 34 meetings (including presentations and bag drops) and filed correspondence, owned by 7 named staff. Telephone numbers are in Ofcom's drama ranges and addresses are at `example.test`. The automated-test records that used to be here were moved out of the application, intact (DEV-DATASET.md). Please do not run test suites against this system. |
| Reset | the data is loaded by `scripts/seed_dev_dataset.py` (idempotent; it only adds what is missing and never edits or removes what a person made). Records you create are yours and stay. |

## 1. Firms and firm groups  (CRM-FG-001, CRM-UX-001)

1. **Accounts** (firms) → search "Pemberton": you should see *Pemberton Legal LLP* and its three branches (Leeds, Manchester, Bristol). Searches match anywhere in a name.
2. Open *Pemberton Legal LLP*: it belongs to **Pemberton Legal Group**; its **Group Members** panel (on the Overview tab) lists the firms in the group; its **Branches** panel (under the **Account** tab, with Contacts and Enquiries) lists the three branches.
3. Open *Ashdown Rowe Solicitors* (independent: no group). Add it to *Pemberton Legal Group* from the group's members panel; then remove it again. A move is audited and cannot be done by editing the firm directly. (*Westbourne Probate Alliance* is a group of independent firms with no head office: groups and branches are separate ideas.)
4. Try to delete a firm: you should be refused (firms are never deleted).
5. Try to create a firm whose name already exists: you should be warned about the duplicate.

## 2. Contacts  (CRM-UX-001)

1. **Contacts** → search "Ketteridge": *Rosalind Ketteridge* has *Pemberton Legal LLP* as primary firm and is also linked to the Leeds branch; the contact shows the firm's group.
2. Link *Callum Ashworth* to a second firm (for example *Greywell Chambers*); make the new one primary: you are asked to confirm the replacement, and the old primary stays linked.
3. From the firm page create a new contact: the firm is already filled in.

## 3. Enquiries and activities  (CRM-ENQ, CRM-ACT)

1. **Enquiries** → the default list shows **open** enquiries (Enquiry and Quoted). Search "Yeomans" and open *Estate of Percy William Yeomans - Beneficiary verification and identity checks* (Quoted): its firm, contact, service type, quoted fee, owner and close date; its **Stream** shows it moving from Enquiry to Quoted; **Tasks**, **Activities** (a planned call or meeting) and **History** (a message in and a reply) are populated. Instructed and Lost enquiries are under the other filters (try *Instructed*, or search "Carrick" with the filter set to *All*).
2. Create a new enquiry from the firm page. Add a task to it.
3. Delete the new enquiry (you are asked to confirm; the deletion is audited), then restore it (an administrator restores from **Admin → Audit**).

## 4. File an email against an enquiry  (CRM-OUTLOOK-001)

This is the part of the Outlook workflow that exists today: the CRM side, tried with synthetic messages. The Outlook add-in itself is not built.

1. Open the **File email** tab.
2. **1. Choose the email**: pick *Client asks about an engagement (from a known contact)* → *Use this sample*.
3. **2. Choose the enquiry**: type `Yeomans` → *Find enquiries* → choose *Estate of Percy William Yeomans - Beneficiary verification and identity checks*.
4. **3. File it** → *File this email*. You should see **Filed.**
5. Open the enquiry → **History**: the email is there, read-only. Open *Pemberton Legal LLP* → **History**: it is there too (one copy, shown through the enquiry). The sample's sender is not a contact in this data set, so no contact shows it and **none is created**.
6. Tick *Use the same Message-ID as last time*, *Use this sample*, file again: **Already filed.** No second copy; it tells you where it is.
7. Try the other samples: *someone not in the CRM* (filed; **no contact is created**), *HTML-only* (filed as text; formatting dropped, stated), *with an attachment* (filed; the attachment is **not** stored, stated), *no Message-ID* (**Not filed**, with the reason).
8. Try a file: choose `docs/walkthrough/eml/01-timetable-question.eml` (and 02, 03). Each can be filed once.
9. Try to change the filed email (open it, edit the subject): it is read-only history.

## 5. Administrator parts  (only with an administrator account)

* **Admin → Salesforce Sync** (CRM-SYNC-001): there is **no source to preview** at present. The synthetic test sources that used to be here carried test-named firms, and applying them would have put test records back; they were moved aside, intact (DEV-DATASET.md). A clean synthetic source is an open item (checklist R-18). There is no schedule and no real Salesforce connection.
* **Admin → Audit / Security logs**: every filing, export, enquiry deletion and sync step has a content-free audit record.
* **Users**: create a user (generated temporary password), the first sign-in changes it; reset ends sessions.

## 6. Reports  (CRM-RPT-001)

Open **Reports** in the left menu. Eight reports, each with a small form (dates, person, team, postcode and so on), a **Run report** button, a totals table, and **Download CSV** (recorded in **Admin → Audit** like every export). Click any count to see the activities or enquiries behind it.

| Report | Try |
|---|---|
| Weekly sales team activity | Leave the dates as they are and run it. Click a count: the list behind it has the same number of rows. A person in two teams (for example Eleanor) appears under each team and once in the total. |
| Individual activity in a date range | Choose a person and a short range; both end days are included. Tasks count on their due date. |
| Presentations booked in a date range | *Date is* "the day it was booked" against "the day it takes place": the counts differ. |
| Meetings booked in a date range | Meetings only; presentations and bag drops are their own kinds. |
| Enquiries by firm, group and postcode | Group by *Firm group*, *Head office* or *Firm*. Independent firms are under "No group". Type `NG` in *Postcode*: only Nottingham firms. Type `N`: nothing (it does not match NG). |
| Enquiries by service type, firm and date | Type `PE, NG` with *Postcode is taken from* "the enquiry's own postcode". `PE1` does not pick up PE12. |
| Where meetings are held | A meeting has no address of its own; this groups meetings by the postcode area of their firm. No map, no tracking. |
| Outstanding tasks by individual | Not Started and Started tasks per person, with how many are overdue today. |

Open questions for you are listed on Issue 127 (what "booked" means, which postcode, what "team" means, whether Deferred tasks count).

## 7. What you will not find (by design or not yet built)

The **Salesforce** panel on firm and contact pages is empty here and shows the field names `sfOwnerId` and `sfCreatedAt` instead of labels (a known cosmetic defect, checklist W-1 item 4); the data set deliberately carries no Salesforce identifiers.


No Outlook add-in or Microsoft connection; no real Salesforce import; no attachments filed; no historic Salesforce email matching; no production or beta data; no scheduled sync; no public HTTPS address for this environment.
