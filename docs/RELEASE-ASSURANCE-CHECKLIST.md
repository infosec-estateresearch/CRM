# ERm release-assurance checklist (one list, kept current)

This is the single place that lists what must be true before ERm moves from development to beta and then to cutover.
Other documents point here instead of keeping their own lists. An item is **closed** only when the evidence named in
its row exists and was produced on the head being released; an item is **waived** only by a recorded Architect
decision. Nothing here is closed by being written down.

Last updated: 2026-12-04. Environment of all evidence so far: `crm-dev` on DOCKER1, synthetic data only.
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
| R-15 | Cutover work not in this build | Rehearsed migration with reconciliation and sign-off, UAT sign-off, training, support model, decommission plan | Product Owner | no | yes |

## C. Walkthrough items (controlled development walkthrough, from 2026-12-04)

| Ref | Item | State |
|---|---|---|
| W-1 | Defects reported by the Product Owner while using the application | (1) 2026-12-04: the first-sign-in dialog could not be dismissed and led only to the authenticator, so Change Password could not be found; and the authenticator was required when the Product Owner did not want it yet. Fixed by the deferral in R-16: no dialog, password change only, each refusal says where to change it. Tests: `tests/unit/test_second_factor_deferral.py`. (2) 2026-12-04, Architect: "login, Change Password and Preferences do not work". Cause: while the password is temporary the account gate refuses almost every request, so the platform's Home page was a wall of refused screens and access-denied messages with no way forward (the dialog that was meant to guide led to the authenticator, then was hidden by the deferral). Fixed: the Home page opens the platform's own Change Password dialog; the two navigation polls are allowed. Browser-tested for an administrator and a standard user (sign-in, change, sign-in, navigation, profile, Preferences saved and read back). Tests: `tests/unit/test_account_setup_funnel.py`. Open: the Product Owner's confirmation. Each further defect is recorded here with its fix commit and the test that covers it |
| W-2 | The temporary-password file on DOCKER1 is deleted after handover | open until the Product Owner confirms receipt |
| W-3 | `po-admin` and `po-user` are deactivated or removed at the end of the walkthrough | open |
| W-4 | The dev system carries many automated-test records beside the "Demo" data; a clean rebuild is needed before any rehearsal | open, separate decision |

Discretionary feature work is paused while the walkthrough runs; only ordinary usability defects are corrected.

## D. Waivers

None recorded. A waiver names the item, the Architect's decision, its date and what limit it leaves.

## E. How this list is kept

1. One list, this file. `MVP-READINESS.md` and the pull request text point here.
2. A row moves from B to A only with a link to the run that closed it, on the released head.
3. New defects, limits and decisions are added to a row, never kept in chat alone.
4. The verdict stays "not beta-ready, not cutover-ready" until the rows marked for that gate are closed or waived.
