# ERm MVP readiness package — consolidated development integration (CRM-INT-001)

Integration head: **`8b03289`** (branch `dev/crm-outlook-001-plan`, the head of the stacked development PRs). This file was added in the commit after it; the code evidence below is for 8b03289, deployed to `crm-dev` exactly.
Date: 2026-12-04. Environment: `crm-dev` on DOCKER1, synthetic data only. **Nothing in this package has been merged to `main`, deployed to beta
or production, or run against real client, Salesforce or Microsoft 365 data.**

## 1. Verdict in four lines

1. **Development-complete for the MVP business workflow:** firms and groups, contacts, enquiries and activities, email filing, manual Salesforce Sync, two user types with sign-in security, audit and structured events. The Product Owner can exercise all of it ([PO-WALKTHROUGH.md](PO-WALKTHROUGH.md)).
2. **Beta-ready: NO.** Beta needs the stack accepted and merged, a verified release bundle, and the open assurance in section 5 closed or knowingly waived (section 4).
3. **Cutover-ready: NO,** and further away than beta: a real migration rehearsal on a real extract, UAT sign-off, production environment, restore proof, support and training are all outside this build.
4. **The walkthrough is available:** the Product Owner's two accounts exist and the LAN route works (section 7).

## 2. What is in the integration

The development work is one stack of draft pull requests on the same repository; each head contains everything below it. Only #104 and #109 are on `main`.

| Module | PR | What it gives the business | Notes |
|---|---|---|---|
| Two user types, Admin section | #114 (on #112/#113) | A standard user and an administrator; user administration | corrective successor of CRM-ACC-001A; records PRs #111/#113 are open "do not merge" |
| Sign-in security | #115, #116 | Passwords, authenticator second factor, recovery | CRM-ACC-001B/C |
| Business audit, bounded logging | #117 | Audit of exports, enquiry delete/restore; log retention | CRM-AUDIT |
| Firm groups | #118 | One firm in one group or none; guarded moves, audited | CRM-FG-001 |
| Structured event files | #119 | The same audit as machine-readable event lines | CRM-AUDIT-EV |
| Contact and firm usability | #120, #121 | Create firm/contact in context, primary-firm replacement, group columns and filters | CRM-UX-001 |
| Identity corrections | #123 | Two narrow identity fixes | CRM-IDINT-002 |
| Manual Salesforce Sync | #124 | Administrator-started preview/apply from a sealed extract, source-bound checkpoints, conflict review, a bounded local worker (no operator command, no schedule) | [SYNC.md](SYNC.md), [SYNC-MIGRATION-SCOPE.md](SYNC-MIGRATION-SCOPE.md) |
| Email filing | #125 | A person files an email against an enquiry once, read-only, no attachments, audited; Outlook-independent service and `.eml` adapter | [OUTLOOK-FILING.md](OUTLOOK-FILING.md) |
| Walkthrough | #125 | Demo data, three `.eml` files, guide | `scripts/seed_walkthrough.py` |

Already on `main`: #104 (identity cumulative integration), #109 (real-browser assurance).

## 3. Evidence on the exact integration head `8b03289`

| Check | Result |
|---|---|
| Unit suite (whole repository, incl. PHP harnesses with mutation tests) | 1110 tests, OK (1 historic skip) |
| Live: Salesforce Sync (`test_sync_live`) | 23/23 |
| Live: contact/firm usability (`test_ux_live`) | 6/6 |
| Live: firm groups (`test_firmgroup`) | 25, OK (1 skip by design) |
| Live: business audit (`test_audit_live`) | 13/13 |
| Live: structured events (`test_events_live`) | 9/9 |
| Live: identity corrections (`test_identity_fix_live`) | 11/11 |
| Live: email filing (`test_email_filing_live`, E1-E7) | 20/20 |
| Real browser, journeys J1-J13, both user types | 170/170 steps passed |
| Secret scan (gitleaks, staged) | no leaks |
| Sync worker | active as a service on the deployed head |

Raw evidence: `/root/erm-work/evidence/chain-8b03289.log` and `/root/erm-work/evidence/final-j1-j13/` on DOCKER1 (not committed: it holds screenshots of a dev system).

Evidence is on `crm-dev` with synthetic data. "Live" means the real application, real database, both user types where a rule differs by user.

## 4. Beta readiness is not cutover

| | Beta (UAT with real-looking data) | Cutover (Salesforce switched off) |
|---|---|---|
| Source of truth for code | Accepted commits on `main`; a **verified release bundle** (RELEASE.md); beta is never built from a branch | same |
| Data | A **real extract** migrated into crm-beta; UAT records are removed before cutover (`scripts/uat_records.py`) | One or more **rehearsed** migrations with reconciliation and sign-off; a frozen final extract |
| Environment | crm-beta behind the PO's HAProxy/TLS (BETA.md); not yet deployed | Production environment, monitoring, backup and **proven restore**, runbooks |
| Assurance | Section 5 items closed or knowingly waived by the Architect | All of beta's, plus independent privilege review and production assurance |
| Integrations | Outlook add-in optional for beta | Decision on Outlook add-in (needs the Microsoft prerequisites below) before cutover if staff rely on it |
| People | UAT testers | Training, support model, decommission plan |

**What is needed to *reach* beta, in order:** (1) the Architect accepts the stack; (2) the PRs are merged to `main` in order, #114's base question resolved (it is based on `forge/CRM-ACC-001A`, not `main`); (3) a release bundle is built and verified; (4) beta deployment authority and the PO's TLS/hostname/source addresses (BETA.md); (5) the real-extractor handoff (SYNC-MIGRATION-SCOPE.md) and a first real extract under the migration-data rules; (6) section 5 decisions.

## 5. Open release assurance (carried forward, none closed by this package)

* log bounds under load; audit/event reconciliation over time;
* restore proof (backups are taken at every deploy and exist, but a restore into a clean environment has not been rehearsed for this head);
* full live identity-matrix rerun on the final head; seeded-stack run, including the FirmGroup no-legacy check;
* independent privilege review, now including the sync worker (`crm-sync`, `er-sync`, the systemd unit) and the email-filing route;
* production assurance; any run against a real Salesforce extract (none has been made);
* a host reboot of DOCKER1 with the sync worker enabled (enabled at boot, never exercised);
* contact group filter (deferred); orphan-group behaviour;
* Outlook: the **Microsoft-side prerequisites are all outstanding** (section 6);
* DOCKER1 NAT exemption for crm-dev (section 7) is not reboot-durable and the overlapping Docker network remains.

## 6. Known limits and decisions that belong to the Architect / Product Owner

1. **Outlook transport undecided.** The spike evidence the plan required reading was not located; only an unexecuted `CRM-MAIL-001` v0.1 was found. An add-in in the person's own session is a preference, not a validated design. Needed before any add-in work: tenant app registration/manifest, admin consent, deployment route, supported Outlook clients, a publicly trusted HTTPS endpoint, and how the add-in obtains the person's CRM session without a stored credential (SSO).
2. **Filing boundary.** Filing is duplicate-proof, attachment-free and audited; the platform's ordinary Email route is separate (administrator any email; standard user only from their own address). Whether to close it is a policy call.
3. **Imported historic emails have `dummy:` message ids**, so a new filing can never be matched to an imported copy of the same message.
4. **Edit right on the enquiry is the gate for filing;** there is no separate "may file email" permission.
5. **Sync is dev/synthetic.** No real incremental extractor exists; remaining entity/field coverage is mapped, not built (SYNC-MIGRATION-SCOPE.md).
6. **The dev system carries thousands of automated-test records** among the demo data (the PO is told to search "Demo"); a clean rebuild before any rehearsal is a separate decision.
7. **The dev application is reached over HTTP on a LAN address;** no public HTTPS address exists for it.

## 7. Access for the Product Owner (resolved 2026-12-04)

Authorised by the Product Owner/Architect on 2026-12-04: two named accounts on `crm-dev`, `po-admin` (administrator) and `po-user` (standard user, role ER User), each with its own generated temporary password (held in a root-only 0600 file on DOCKER1, handed over privately, to be deleted afterwards). Neither is enrolled: first sign-in forces an authenticator and a new password (docs/ACCESS.md, section 4). Both are synthetic-data, development-only accounts and are removed or deactivated by the same route as any dev user.

**Network.** `CRM_ALLOWED_SOURCES` is unchanged (`192.168.55.0/24 192.168.11.0/24`). The Product Owner's workstation (192.168.11.77) was getting 403 because DOCKER1 masqueraded every 192.168.11.x client as the Docker bridge gateway `172.16.10.1`: another Docker network on DOCKER1 (`br-7137b9c82764`, `192.168.0.0/20`) overlaps the management LAN, and its masquerade rule fired on the way into `crm-net`. Apache therefore never saw the real address. The deploy checks deliberately refuse to allow `172.16.10.1` (it is inside `crm-net`), and doing so would also have admitted every 192.168.0.0/20 source, so the allow-list was **not** widened. Instead one additive NAT exemption was inserted ahead of that masquerade rule, scoped to this flow only:

`iptables -t nat -I POSTROUTING 1 -s 192.168.11.0/24 -d 172.16.10.3/32 -p tcp --dport 80 -j ACCEPT` (comment "CRM-dev: keep real source for authorised mgmt LAN ...")

Effect: sources in 192.168.11.0/24 now reach Apache with their real address and pass the unchanged allow-list; every other source is still refused (checked: a masqueraded source gets 403). **Not persistent:** after a DOCKER1 reboot the rule is gone and 192.168.11.x clients get 403 again (fails closed). The `crm-dev` container address `172.16.10.3` is fixed by the compose network, and the rule must be re-applied (or made durable by the Architect/Helm) if the container address changes. Durable fix options, not taken: renumber the overlapping Docker network, or persist this rule with the host's firewall tooling. HAProxy, HTTPS and routing were not touched.

## 8. What was created or touched (dev only)

* DOCKER1: user `crm-sync`; API user `er-sync`; `crm-sync-worker.service` (enabled), `/srv/CRM/runtime/dev/sync-worker.env`, `/srv/CRM/runtime/dev/sync`, `sync-snapshots`; deploy trees `/srv/CRM/deploy/stack-*` and a backup per deploy under `/srv/CRM/runtime/dev/backups/`; git worktree `/root/erm-work/CRM-outlook`.
* `crm-dev` database: `Email.filed_key` column and unique index `UNIQ_FILED_KEY`; two audit kinds; synthetic records (`acc-ef-*`, `acc-fg-*`, `fg-test-*`, `syt-*`, "Browser …", "Demo …") and temporary users/roles for tests, ended deactivated or deleted.
* No change to beta, production, Salesforce, Microsoft 365, or any mailbox; no Trinity engineering use beyond inference-side reads, GitHub and Fabric calls.
