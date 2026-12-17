WO: CRM-UX-001
REPO: infosec-estateresearch/CRM
HOST: TO BE DESIGNATED BY THE PRODUCT OWNER (section 9, E5)
ROOT: TO BE FIXED BY THE HOST RECORD
BASE: 77820e4e1eb79291d03f8262f1dbada5966f50fb
BROWSER: yes

# CRM-UX-001: Estate Research theme and contact-context meetings (P0-01, P0-05)

## 1. Identity, purpose and authority

| Item | Value |
|---|---|
| Version | v0.1 **DRAFT FOR THE ARCHITECT**, 2026-12-17. Not approved, not dispatchable. It is the smallest binding for the two visible increments; it does not touch CRM-COMPLETE-001 (Issue #128, held) |
| Parent items | Completion backlog Issue #127: P0-01 and P0-05 (refining A01, A02, A03.3, A03.4). #127 is the tracker; it is not this order's approval |
| Product outcome | The Product Owner can open the running application and review: Estate Research branding with one central, version-controlled stylesheet and frosted output tables; and a meeting form that opens from a Contact with the contact and firm already filled and a short, sensible meeting-type choice |
| Governing records | `maff0000/foundry@30e6c20e`: work-order contract, build-host governance, project continuity, secure engineering. Project: `PROJECT-INITIATION-MANDATE.md`, `DECISIONS.md` (CRM-D012, CRM-D013, CRM-D053) |
| Engine | ForgeV2 plugin 0.3.0 at `63b6b8ab`, installed, unmodified, read-only. ForgeV2 `main` is `adb89037`; no release exists and the engine Orchestrator's R2 to R4 and the execution-profile acceptance are outstanding (forgev2 Issue #5, comment 7804929543). Nothing here claims the engine or any profile is accepted |
| Assignment | The Orchestrator dispatches one fresh Project Lead. Roles: Engineer, Auditor, Tester, DevSecOps. The Orchestrator does no engineering under this order |

**Provenance (binding for every reviewer).** The content source is not Forge-delivered and not independently assured (it includes direct Orchestrator work). This order's own change is the first part that is assured. The deployed development runtime was verified equal, for `custom/` and `client/custom/`, to the tree of the base on 2026-12-17.

## 2. Repository and workspace

| Item | Value |
|---|---|
| Base | `dev/crm-outlook-001-plan` at `77820e4e1eb79291d03f8262f1dbada5966f50fb`. It is the only tree that contains the Meeting, Reports and label work this order changes. `main` (`86ac0216`) does not. The order is therefore a stacked increment; folding it into the single integration candidate is backlog item B01, after this order and after Architect approval |
| Branch | `forge/CRM-UX-001`, created by the engine. The base branch receives no commit while this order is open |
| Platform reference | The pinned EspoCRM 10.0.12 tree (`application/`, `vendor/`, `client/`), extracted by the operator, read-only, outside the repository. Every platform name, key and signature is cited from it |
| Protected | The ForgeV2 and Foundry installations; every other order; the runtime and data of the evaluation and beta stacks; `main` |

## 3. Outcome and required behaviour

**Reuse native EspoCRM mechanisms and the existing implementation. No core edit, no per-record decorative colour, no scattered inline style, no new service.**

**Part 1: theme (P0-01).**
1. One stylesheet, `client/custom/css/er-theme.css`, registered through `custom/Espo/Custom/Resources/metadata/app/client.json` `cssList` (verified present in the pinned 10.0.12 code: `Metadata/Builder.php` and `ClientManager.php`). Shared CSS variables at the top (brand colours, spacing, radius, blur, focus ring), then navigation, forms, buttons, panels, list and report tables.
2. Frosted table containers on the main list, related-list and report outputs: soft translucent fill and `backdrop-filter` inside `@supports`, an opaque fallback when it is not supported, clear row boundaries, text contrast not below WCAG AA, visible keyboard focus, no animation beyond the platform's own. Performance: no filter on rows, only on the container.
3. Branding: application name, the official logo on the login page and in the header, the favicon, and the browser title, through the platform's supported settings, applied by the existing provisioning script (not by hand). **The platform's required attribution stays visible.** Branded e-mail templates belong to P0-04 and are out of scope.
4. Assets are copied once into the repository with provenance (section 4) and served locally. No hot-linked image, font or stylesheet, no CDN.
5. Typography: the platform's bundled Inter, unless the Product Owner supplies font files with a licence that allows self-hosting. The site's own font (`adelle-sans`) is a licensed web-font service kit and is not copied.
6. Survival: the stylesheet and assets are inside the paths the existing deploy, backup and restore already carry; this is shown by the operator on the disposable stack (C5).

**Part 2: meetings from a Contact (P0-05).**
1. When a user schedules a meeting from a Contact's Activities area, the Contact and the Contact's **primary** firm (the branch the Contact is primarily linked to) are filled. A Contact with no primary firm, or with several affiliations and none primary, leaves the firm empty for the user to choose with the normal selector; the form never invents or guesses a firm, and no typed identifiers appear.
2. **Requestor is not a field in the base or in the platform's Meeting entity** (searched in the base and the platform reference). It is therefore not built from a guess. It is built only after the Product Owner states its meaning and source (decision D1, section 11); until then Part 2 delivers the Contact and firm defaults and records Requestor as open.
3. The meeting-type choice offers, for a **new** meeting, exactly **Teams/Zoom Meeting** and **In Person Meeting**. Bag Drop and Email are not offered for new meetings. A stored meeting keeps its stored value and its meaning; it still displays, and can be saved unchanged. Nothing is deleted or silently reclassified, and no stored value is rewritten.
4. Reports keep working: the Reports service reads `meetingType` for the meeting and presentation reports (A03.3, A03.4); the loader contract `load/contract/mapping.json` maps Salesforce values including Bag Drop; the seed data and the documents name the old values. Every consumer found in the base is listed in section 4 and must keep its meaning. How a **Presentation** is recorded for new activity is decision D2 (section 11); the order does not choose it.

## 4. Fixed inputs

**Brand assets** (public site, read 2026-12-17; local copies to be committed with this table; the site is the only source):

| Asset | Source (public URL) | SHA-256 | Size |
|---|---|---|---|
| Stacked logo, light backgrounds (purple key emblem, black text, tagline "Genealogy Matters") | `https://www.estateresearch.co.uk/wp-content/uploads/2025/04/ER-logo21-tagline-pb.png` | `1912053368527c63c3d67e2bedf443a3129c28bfd64e5e2df830d38f4c1d7c56` | 630 x 320 |
| Horizontal logo, white, for dark headers | `https://www.estateresearch.co.uk/wp-content/uploads/2021/08/Logo-ER-Horizontal-White.png` | `adc316b8128c2b50ddeef9181563acc386a8b04d4a5c5a5560dbe9ed2925e1bd` | 440 x 93 |
| Horizontal logo, white, retina | `https://www.estateresearch.co.uk/wp-content/uploads/2021/08/retina-logo@2x-1.png` | `616643dee516c13eeb8775931d8ba01bee491ba2e94b56dc49c4689d026afbce` | 880 x 186 |
| Favicon | `https://www.estateresearch.co.uk/wp-content/uploads/2021/09/ER-favicon-32x32-1.png` | `d86c8a0c9ba10f7bea5a6b083615a6b24bcd8773dbf8ada24235ff8b4f0475b4` | 32 x 32 |

No vector master was found. If the Product Owner has one, it replaces the raster copies.

**Colours read from the site's own stylesheet** (starting tokens, confirmed in review): primary purple `#96529a`; header navy `#0c203a`; footer slate `#212934`; accent green `#65bc7b`; accent yellow `#f6d949`; text `#0f0b0f`; text on dark `#f0eef0`; light surface `#ffffff`.

**Consumers of `meetingType` in the base** (each must keep its meaning): `custom/Espo/Custom/Classes/Reports/ReportService.php`, `custom/Espo/Custom/Resources/metadata/entityDefs/Meeting.json`, `.../i18n/en_US/Meeting.json`, `.../layouts/Meeting/detail.json` and `list.json`, `load/contract/mapping.json`, `load/lib/crm_load/mapping.py`, `scripts/seed_dev_dataset.py`, `scripts/dev_dataset_data.py`, `scripts/verify_dev_reports.py`, `docs/ACTIVITIES.md`, `docs/IMPORT.md`, and tests under `tests/unit` and `tests/load`.

## 5. Delivery boundary

In: Part 1 and Part 2 as above, tests, the runbook for the operator proof, and a candidate branch with a draft pull request. Out: first-login password setup (P0-04), real data and real staff (P0-02, P0-03), any Salesforce, mail or Outlook change, the sync, the reports' logic, any change to stored data, deploy to any running stack, merge, new infrastructure, host, network or firewall change, engine change. The evaluation and beta stacks are not touched by this order; deploying the candidate to the evaluation stack for the Product Owner's review is a separate step needing its own approval (decision D5).

## 6. Acceptance criteria

| ID | Criterion | Evidence |
|---|---|---|
| U1 | One stylesheet is registered through `cssList`; no core file, inline style or per-record colour is added; no external URL appears in any shipped asset or stylesheet | Static test, Auditor reading |
| U2 | Tokens are defined once; navigation, forms, buttons, panels and tables use them | Test and reading |
| U3 | Frosted containers have a fallback inside `@supports`; contrast of text on the container meets WCAG AA for the defined tokens | Test (computed contrast), operator screenshots |
| U4 | Logo, name, favicon and title are the Estate Research ones through supported settings applied by the provisioning script; the platform attribution remains; asset provenance matches section 4 | Test, operator screenshots |
| U5 | On the disposable stack the stylesheet and assets survive install, upgrade, backup and restore, and rollback | Operator record (C5 route, section 8) |
| U6 | For a Contact with one primary firm, a meeting opened from its Activities has the Contact and that firm filled; for an independent firm, a branch, a Contact with several affiliations and a primary, a Contact with several and none primary, and a Contact with none, the result matches section 3 Part 2, 1 | Unit tests of the default logic; operator browser journey for both roles |
| U7 | A new meeting offers exactly the two labels; a stored meeting with a legacy value displays and saves unchanged; no stored value is rewritten | Unit tests; operator journey |
| U8 | The meeting and presentation reports, their export, and the loader mapping return the same results as at the base for the same data (known-answer tests run before and after) | Unit tests, Auditor comparison |
| U9 | Existing unit suite passes; no existing assertion is weakened; every changed test line is listed | Tester |
| U10 | Representative screens (login, Home, firms, contacts, enquiries, groups, activities, calendar, reports, Admin) are captured before and after on the disposable stack, for the Product Owner's review | Operator screenshots |

## 7. Verification by role, budget and stop conditions

Engineer: construction, tests for every criterion executable without a runtime, the runbook for the operator proof. Auditor: conformance to this order and section 5, no weakened assertion, requirements reading. Tester: runs what the sandbox can; browser and live behaviour is reported `inconclusive`, never passed (CRM-D013). DevSecOps: no new route; output encoding in any client code; no secret or external URL in assets; dependency and licence check of every asset. Each reviewer reports each area as assessed, partly assessed or not assessed; **not assessed is not PASS**. Each verdict names the candidate commit; any Engineer change after a PASS restarts the reviewers on the changed commit.

Budget: at most **3** executions each for Engineer, Auditor, Tester and DevSecOps (CRM-D053); counters held by the Project Lead, never reset; this order starts at zero. A corrective successor needs a separate approved order, at most 4 per role across both. BLOCKED and escalated on: an exhausted budget, a failed gate, a change outside section 5, an unsafe or unavailable test route. Nothing is bypassed or relocated.

## 8. Operator proof (no specialist executions)

The specialists have no Docker, network or browser. U5, U6, U7 and U10 are proven on the **existing** disposable stack (`scripts/browser_assurance.py`, its own Compose project and network, synthetic data only), run by a **named operator** on the **designated host** against the unchanged candidate, with the existing isolation and inventory checks and a free-disk floor of 50 GB. No new infrastructure, host service, network, firewall or account. The mutating runners that refuse without `ERM_ALLOW_DEV_POLLUTION=PO-APPROVED` are not run against the evaluation stack, and this order does not set that variable.

## 9. Entry gates

| Gate | Requirement | State when written |
|---|---|---|
| E1 | Exact-version Architect approval of this path at a named commit, with SHA-256, and the decisions of section 11 | pending |
| **E4** | ForgeV2 execution-profile acceptance for the profile used, or an explicit, bounded, Product Owner-signed exception for this order alone with the compensating controls of section 11 D3 | **FAILED: acceptance outstanding** (forgev2 Issue #5). No exception exists yet |
| **E5** | An approved host record designates the host for `develop`, `build` and `test` for this project; the Project Lead verifies identity on the executing machine | **FAILED: the draft record is unapproved** |
| E6 | Route, ownership, no overlap with the engine or Foundry installations; Project Lead not in the `docker` group | partly observed |
| E7 | No other open ledger or Project Lead session for this project; no overlap with the engine Orchestrator's active run | to verify at dispatch |
| E8 | Operator named; platform reference built, digests recorded; capacity recorded | **pending: no person is named in any record** |
| E9 | The order given to the Project Lead is read-only and byte-identical to the approved file | at dispatch |
| E10 | Observability and codebase intelligence | operations manifest `missing`, codebase intelligence `unassessed`; this order adds no operable behaviour needing a signal; the Architect's existing limit (end of batch or before release) applies, no extension assumed |

## 10. Communications and completion

Progress and escalation on a new Issue for this order, linked from #127 and the continuity Issue #129. Completion report: outcome, changed paths, base and candidate commits, U1 to U10 results, the three verdicts and the candidate each assessed, per-area coverage, execution counts, evidence, deviations, limitations, open questions. Output: a candidate branch and a draft pull request. The Orchestrator records state in #129 and updates #127 from evidence; it ticks nothing that awaits the Product Owner.

## 11. Decisions the approval must state

- **D1 (Product Owner): what is "Requestor"** and where its value comes from (for example the Contact who asked for the meeting, a person at the firm, or a new field). Until stated, it is not built.
- **D2 (Product Owner): how a Presentation is recorded for new activity** once the selector offers only two labels, given that the reports separate presentations from meetings. Options for the Product Owner: keep Presentation as a third choice; or record it as a separate marker on a meeting; or retire it for new activity and report only history. The Orchestrator recommends nothing here: it changes what the reports mean.
- **D3 (Product Owner, with the Architect): the engine route.** There is no existing approved compatible route (E4 failed, no release, acceptance outstanding). The one alternative offered: a Project Lead-led, independently reviewed run of this order **only**, under a bounded, signed exception to the stop rule, with these compensating controls: the installed engine unmodified; the Project Lead non-root and outside the `docker` group; synthetic-only repository, no secret in the worktree (verified read-only before dispatch); no network, deploy or runtime access for any specialist; pre- and post-run integrity check of the protected paths; this order's budget; independent Auditor, Tester and DevSecOps verdicts on the same unchanged candidate; no claim that the profile is accepted. **The residual risk accepted by the exception is that sandbox containment is not proven**, so a specialist session could in principle read whatever the Project Lead's account can read on the executing machine. If that risk is not accepted, the order waits for engine acceptance, and no date is known.
- **D4 (Product Owner): the host.** Approve the draft host record for the development host as the interim designation for `develop`, `build` and `test` of this order, or designate another. The Architect's 7524043708 prefers a dedicated environment once it exists; none is provisioned, so waiting for it is the alternative to D4, with no date.
- **D5 (Architect, Product Owner): the operator** by name, and approval of section 8 as the bounded disposable test route; and whether the candidate is deployed to the evaluation stack for review (a separate approval and a recorded backup first).
- **D6 (Architect): the base.** Approval of the stacked base in section 2 and of the later fold-in through B01.
- **D7 (Product Owner): typography.** Bundled Inter, or supply licensed font files.

**Not decided here and not needed to dispatch Part 1:** D1 and D2 gate only the meeting-type and Requestor parts. If they are open at dispatch, Part 1 and the Contact and firm defaults proceed, and the rest is reported open, not guessed.
