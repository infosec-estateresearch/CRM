# Product Owner walkthrough — the development application (CRM-INT-001)

This is a guided tour of the whole business workflow on the **development** application, with invented ("Demo") data only. Nothing here is
real client data, nothing reaches Salesforce, Microsoft 365 or any mailbox, and nothing you do here can affect the beta or production
environments. Please report anything that differs from "you should see".

## Before you start

| | |
|---|---|
| Where | **http://192.168.55.10:8180** (plain HTTP on the LAN; reachable from the two authorised networks, 192.168.55.0/24 and 192.168.11.0/24, and nowhere else) |
| Your accounts | `po-admin` (Administrator) and `po-user` (Standard User). Each has its own temporary password, handed over privately. |
| First sign-in | Sign in with the temporary password. **The authenticator (second factor) is switched off for this walkthrough, at the Product Owner's request:** you are asked only to change the temporary password. Click your name at the top right, choose **Change Password**, enter the temporary password and a new one of at least 14 characters (a letter, a number, both cases). You are signed out; sign in again with the new password. Until then the account can do nothing else and every other screen answers that the password must be changed first. Lost password: tell Rogue (recovery needs the host, CRM-ACC-001C). The authenticator can be turned back on later with one command; it is required again before any beta. |
| Data | search **Demo** in any list. The dev system also holds thousands of automated-test records (named `acc-…`, `fg-test-…`, `syt-…`, "Browser …"); ignore them. They exist because the dev system is where the tests run. |
| Reset | the demo records are created by `scripts/seed_walkthrough.py` (idempotent). A clean dev rebuild before any cutover rehearsal is a separate decision. |

## 1. Firms and firm groups  (CRM-FG-001, CRM-UX-001)

1. **Firms** → search "Demo". You should see *Demo Alder & Co LLP*, *Demo Alder Leeds Branch*, *Demo Birch Legal*.
2. Open *Demo Alder & Co LLP*: it belongs to **Demo Group Alder**; its **Branches** panel lists the Leeds branch; its **Group members** panel lists the firms in the group.
3. Open *Demo Birch Legal* (independent: no group). Add it to *Demo Group Alder* from the group's members panel; then remove it again. A move is audited and cannot be done by editing the firm directly.
4. Try to delete a firm: you should be refused (firms are never deleted).
5. Try to create a firm whose name already exists: you should be warned about the duplicate.

## 2. Contacts  (CRM-UX-001)

1. **Contacts** → search "Sample": *Alex Sample* has *Demo Alder & Co LLP* as primary firm; the contact shows that firm's group.
2. Link *Alex Sample* to a second firm; make the new one primary: you are asked to confirm the replacement, and the old primary stays linked.
3. From the firm page create a new contact: the firm is already filled in.

## 3. Enquiries and activities  (CRM-ENQ, CRM-ACT)

1. **Enquiries** → *Demo - Alder engagement 2027*: its firm, service type field, amount, close date. A task, a call and a meeting are already on it (**Activities** panel).
2. Create a new enquiry from the firm page. Add a task to it.
3. Delete the new enquiry (you are asked to confirm; the deletion is audited), then restore it (an administrator restores from **Admin → Audit**).

## 4. File an email against an enquiry  (CRM-OUTLOOK-001)

This is the part of the Outlook workflow that exists today: the CRM side, tried with synthetic messages. The Outlook add-in itself is not built.

1. Open the **File email** tab.
2. **1. Choose the email**: pick *Client asks about an engagement (from a known contact)* → *Use this sample*.
3. **2. Choose the enquiry**: type `Alder` → *Find enquiries* → choose *Demo - Alder engagement 2027*.
4. **3. File it** → *File this email*. You should see **Filed.**
5. Open the enquiry → **History**: the email is there, read-only. Open *Demo Alder & Co LLP* → **History**: it is there too (one copy, shown through the enquiry). Open *Alex Sample* → **History**: it is there because Alex's address is on the message. Open *Robin Example* → **History**: it is **not** (Robin's address is not on it).
6. Tick *Use the same Message-ID as last time*, *Use this sample*, file again: **Already filed.** No second copy; it tells you where it is.
7. Try the other samples: *someone not in the CRM* (filed; **no contact is created**), *HTML-only* (filed as text; formatting dropped, stated), *with an attachment* (filed; the attachment is **not** stored, stated), *no Message-ID* (**Not filed**, with the reason).
8. Try a file: choose `docs/walkthrough/eml/01-timetable-question.eml` (and 02, 03). Each can be filed once.
9. Try to change the filed email (open it, edit the subject): it is read-only history.

## 5. Administrator parts  (only with an administrator account)

* **Admin → Salesforce Sync** (CRM-SYNC-001): *Start a preview* from the synthetic source → review the counts (no record content is shown) → *Confirm and apply* → see it complete in **History**. Start another preview: it plans nothing. A record changed in both places is **held**; you can choose per record to keep the CRM's values or use Salesforce's. There is no schedule and no real Salesforce connection.
* **Admin → Audit / Security logs**: every filing, export, enquiry deletion and sync step has a content-free audit record.
* **Users**: create a user (generated temporary password), the first sign-in changes it; reset ends sessions.

## 6. What you will not find (by design or not yet built)

No Outlook add-in or Microsoft connection; no real Salesforce import; no attachments filed; no historic Salesforce email matching; no production or beta data; no scheduled sync; no public HTTPS address for this environment.
