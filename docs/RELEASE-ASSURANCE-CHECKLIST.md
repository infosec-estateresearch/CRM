# ERm release-assurance checklist (one list, kept current)

This is the single place that lists what must be true before ERm moves from development to beta and then to cutover.
Other documents point here instead of keeping their own lists. An item is **closed** only when the evidence named in
its row exists and was produced on the head being released; an item is **waived** only by a recorded Architect
decision. Nothing here is closed by being written down.

Last updated: 2026-12-08 (Issue #127 is now the operational tracker; this list holds the evidence). Environment of all evidence so far: `crm-dev` on DOCKER1, synthetic data only. The development data was replaced on 2026-12-08 ([DEV-DATASET.md](DEV-DATASET.md)); the evidence in section A was produced on the old data and is not repeated on the new, because the live suites would re-create what the replacement removed (R-17).
Nothing has been merged to `main`, deployed to beta or production, or run against real client, Salesforce or
Microsoft 365 data.

**Gate column.** "Beta" and "Cutover" show where Rogue proposes the item is needed. The Architect decides the gates;
a proposal here is not a decision.

## A. Closed, with evidence (development head `8b03289`)

| Ref | What | Evidence |
|---|---|---|
| C-1 | Unit suite, including PHP harnesses with mutation tests | 1110 tests OK, 1 historic skip; repeated on the integration proposal tree, same result |
| C-2 | Live suites on the deployed head: sync 23/23, usability 6/6, firm groups 25 OK (1 skip by design), business audit 13/13, structured events 9/9, identity corrections 11/11, email filing 20/20 | `MVP-READINESS.md` section 3; raw log on DOCKER1 (`chain-8b03289.log`, not committed) |
| C-3 | Real-browser journeys J1 to J13, both user types | 170/170 steps passed |
| C-4 | Secret scan on the staged changes | no leaks |
| C-5 | Product Owner reach: two named accounts exist; the login page is served to the management LAN with the allow-list unchanged | `MVP-READINESS.md` section 7; Apache log shows the workstation's real address |

## B. Open assurance (none closed)

| Ref | Item | What closes it | Decider | Beta | Cutover |
|---|---|---|---|---|---|
| R-1 | Log bounds under load | A load run on the final head showing application logs, event files and container logs stay inside their stated bounds | Architect | yes | yes |
| R-2 | Audit and event reconciliation over time | A period of use after which every audit record has its event line and the counts agree | Architect | yes | yes |
| R-3 | Restore proof for this head | Restore of a deploy-time backup into a clean environment: application healthy, identity digests equal, an administrator signs in | Architect | yes | yes |
| R-4 | Full live identity-matrix rerun on the final merged head | The matrix run on the head that is actually released, not on the stack | Architect | yes | yes |
| R-5 | Seeded-stack run, including the FirmGroup no-legacy check | A run on a stack seeded as the release procedure seeds it | Architect | yes | yes |
| R-6 | Independent privilege review | A reviewer outside the build reads the privilege design: the sync account and worker, its API user, the email-filing route, the Product Owner accounts, tooling access | Architect | proposed | yes |
| R-7 | Production assurance | Production environment, monitoring, runbooks and their checks | Architect | no | yes |
| R-8 | Run against a real Salesforce extract | A first real extract under the migration-data rules and a reconciliation; none has been made. Needs the real extractor handoff and a read-only identity | Architect, Product Owner | yes | yes (rehearsed) |
| R-9 | DOCKER1 reboot with the sync worker enabled | A host reboot after which the worker is active and the dev stack reachable. Also decides how the network exemption in `MVP-READINESS.md` section 7 is made durable | Architect, Helm | proposed | yes |
| R-10 | Deferred product items | Contact group filter and orphan-group behaviour either built and tested or recorded as accepted limits | Product Owner | no | proposed |
| R-11 | Outlook add-in | The Microsoft-side prerequisites (tenant registration, consent, deployment route, supported clients, a publicly trusted HTTPS endpoint, sign-in without a stored credential) are decided; only then can an add-in be designed. Filing itself is built and works from an `.eml` file | Architect, Product Owner | no | decision needed |
| R-12 | Filing policy calls | Whether the platform's ordinary Email route is closed to staff; what to do about `dummy:` message ids on imported emails; whether "may file email" needs its own permission (today the edit right on the enquiry is the gate) | Product Owner | no | proposed |
| R-13 | Integration to `main` | Architect accepts the single integration proposal, it is merged in one step, a release bundle is built and verified (`RELEASE.md`) | Architect | yes | yes |
| R-14 | Beta environment and authority | Deployment authority, the Product Owner's TLS, host name and source addresses (`BETA.md`) | Architect, Product Owner | yes | yes |
| R-16 | Second factor deferred on `crm-dev` (Product Owner's instruction, 2026-12-04) | Turn it off (`scripts/second_factor_deferral.sh dev off`), rerun the live second-factor suite (`tests/acceptance/test_passwords_2fa.py`) on the final head, and have each walkthrough account enrol; the Product Owner decides when. Beta cannot carry it: the release script sets it false and reads it back | Product Owner | yes | yes |
| R-17 | Live and acceptance suites need a stack of their own | `crm-dev` is the Product Owner's evaluation system and must not run any suite that creates records. R-1, R-2, R-4, R-5 and the R-16 reruns need a disposable stack; whether and how to provide one is the Architect's decision | Architect | yes | yes |
| R-18 | A clean synthetic source for the Salesforce Sync screen | The test sources were parked, so Admin → Salesforce Sync has none. A synthetic snapshot built from the clean data set, or the Architect's decision that the Product Owner does not need to see a sync before a real extract | Architect | no | proposed |
| R-19 | The eight business reports (Issue #127 A03) | **Implemented on `crm-dev`, awaiting Product Owner acceptance.** Reports page, read-only, audited CSV (`d2b1297`..`c2d4bae`). Evidence: `scripts/verify_dev_reports.py` 40/40 known-answer checks against the development data (expected answers worked out separately in Python); all eight driven in a real browser as a staff user, no refused requests or page errors; 21 unit tests in `tests/unit/test_reports.py` (postcode and time-zone rules executed under php). **Not yet run:** export audit and boundary records on a disposable stack (B03). Open meanings for the Product Owner: "booked" (created vs event date), postcode (firm address vs enquiry), team (assignee's team), Deferred tasks, A03.7 output | Rogue; Product Owner | no | yes |
| R-20 | ERic API integration (R14, PBI-007) | **Superseded** by Product Owner direction, Issue #127. No adapter or mapping built. Stable identifiers documented in [IDENTITY-INTEGRITY.md](IDENTITY-INTEGRITY.md) | none | no | no |
| R-15 | Cutover work not in this build | Rehearsed migration with reconciliation and sign-off, UAT sign-off, training, support model, decommission plan | Product Owner | no | yes |

## C. Walkthrough items (controlled development walkthrough, from 2026-12-04)

| Ref | Item | State |
|---|---|---|
| W-1 | Defects reported by the Product Owner while using the application | (1) 2026-12-04: the first-sign-in dialog could not be dismissed and led only to the authenticator, so Change Password could not be found; and the authenticator was required when the Product Owner did not want it yet. Fixed by the deferral in R-16: no dialog, password change only, each refusal says where to change it. Tests: `tests/unit/test_second_factor_deferral.py`. (2) 2026-12-04, Architect: "login, Change Password and Preferences do not work". Cause: while the password is temporary the account gate refuses almost every request, so the platform's Home page was a wall of refused screens and access-denied messages with no way forward (the dialog that was meant to guide led to the authenticator, then was hidden by the deferral). Fixed: the Home page opens the platform's own Change Password dialog; the two navigation polls are allowed. Browser-tested for an administrator and a standard user (sign-in, change, sign-in, navigation, profile, Preferences saved and read back). Tests: `tests/unit/test_account_setup_funnel.py`. Open: the Product Owner's confirmation. (3) 2026-12-08, Product Owner and Architect: the system was unusable for evaluation because automated test data filled every area, and user identifiers were shown where names belong. Cause: every live suite, acceptance run and browser journey had created its own firms, contacts, enquiries, users and audit rows on `crm-dev` (firms and contacts cannot be deleted), and the people those records were assigned to were test and service accounts with no first or last name, which the platform then shows as the login. Not a rendering defect in the platform's name display. Fixed by replacing the data (W-4). **Finding, item 4 (fixed `c2d4bae`, with a test that no shown Salesforce field lacks a label):** the Salesforce panel on firm and contact pages shows the raw field names `sfOwnerId` and `sfCreatedAt` because `i18n/en_US/Account.json` and `Contact.json` carry no labels for them (Enquiry and Task have them). In the old data 55 firms, 59 contacts and 50 enquiries had a Salesforce owner id populated (test-seeded values such as `005S70000000001IAA`), so the Product Owner will have seen raw Salesforce identifiers there as well. Labels added and deployed to the development application; confirmed on the firm screen. Tests: `tests/unit/test_dev_dataset.py`. Open: the Product Owner's confirmation. Each further defect is recorded here with its fix commit and the test that covers it |
| W-2 | The temporary-password file on DOCKER1 is deleted after handover | open until the Product Owner confirms receipt |
| W-3 | `po-admin` and `po-user` are deactivated or removed at the end of the walkthrough | open |
| W-4 | The dev system carried many automated-test records; a clean rebuild was needed | **done 2026-12-08**: clean baseline swapped in with the old tables preserved intact, 7 named staff, 38 firms in 6 groups, 60 contacts, 56 enquiries and their activities, presentations and mail loaded through the API ([DEV-DATASET.md](DEV-DATASET.md)). Open: the Product Owner's confirmation that it is usable |
| W-5 | Whether the beta data set is a better foundation for acceptance testing | desk assessment in [DEV-DATASET.md](DEV-DATASET.md): not by copying (crm-dev never receives customer data); beta itself is the intended home. Needs the Architect's authority for read-only counts and a decision whether UAT proceeds in beta (R-8, R-14). Nothing in beta was accessed |
| W-6 | The preserved old crm-dev tables (`espocrm_pre_reset_20261208`) and the parked sync snapshots (`sync-snapshots.parked-20261208`) | kept intact; the Architect decides when they may be removed |
| W-7 | Staff account `priya.raman` was signed into once for the employee-view review and has a password in a root-only file; the other six staff passwords were discarded unused | delete the file with W-2 when the walkthrough ends |

Discretionary feature work is paused while the walkthrough runs; only ordinary usability defects are corrected.

## D. Waivers

None recorded. A waiver names the item, the Architect's decision, its date and what limit it leaves.

## E. How this list is kept

1. One list, this file. `MVP-READINESS.md` and the pull request text point here.
2. A row moves from B to A only with a link to the run that closed it, on the released head.
3. New defects, limits and decisions are added to a row, never kept in chat alone.
4. The verdict stays "not beta-ready, not cutover-ready" until the rows marked for that gate are closed or waived.
