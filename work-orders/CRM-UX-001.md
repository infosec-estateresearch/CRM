WO: CRM-UX-001
REPO: infosec-estateresearch/CRM
HOST: NONE ELIGIBLE YET: the isolated synthetic-only development environment is to be designated at approval (section 9, E5)
ROOT: FIXED BY THE HOST RECORD
BASE: 77820e4e1eb79291d03f8262f1dbada5966f50fb
BROWSER: yes

# CRM-UX-001: Estate Research theme and contact-context meetings (P0-01, P0-05)

## 1. Identity, purpose and authority

| Item | Value |
|---|---|
| Version | v1.0 **TEXT FOR EXACT-VERSION APPROVAL**, 2026-12-17. Not approved. **Dispatch is held: no eligible environment exists** (section 9). Scope approval is not dispatch approval |
| Parent items | Completion backlog Issue #127: H1 (beta handover checklist), P0-01 and P0-05, refining A01, A02, A03.3, A03.4. #127 is the tracker; it is not this order's approval. This order leaves CRM-COMPLETE-001 (Issue #128, held) untouched |
| Product outcome | The Product Owner and later the client's testers see: Estate Research branding from one central version-controlled stylesheet with frosted output tables; and a meeting form that opens from a Contact with Contact, firm and Requestor filled, two meeting modalities, and a separate Presentation marker, with the reports still correct |
| Product decisions (confirmed by the Product Owner, 17 December 2026, recorded on #127) | **Requestor** is the signed-in employee arranging the meeting, distinct from the Contact and from the Assigned User. **Modalities** are Teams/Zoom Meeting and In Person Meeting, with a **separate Presentation marker** that keeps presentation reporting and history correct. **Typography** is the platform's bundled Inter. **Base** is the frozen stack head, as content only, folded into the single integration candidate later (B01); it carries no inherited assurance |
| Governing records | `maff0000/foundry@30e6c20e`: work-order contract, build-host governance, project continuity, secure engineering. Project: `PROJECT-INITIATION-MANDATE.md`, `DECISIONS.md` (CRM-D012, CRM-D013, CRM-D053) |
| Engine | The engine installed in the designated environment, its exact revision and execution profile recorded at binding (section 9). ForgeV2 `main` is `adb89037` with no release; the engine programme's R2 to R4 and any profile acceptance are outstanding (forgev2 Issue #5, comment 7804929543). **This order does not claim an accepted engine or profile.** Work done under it is **not labelled Forge-delivered**; it is a manually bounded, independently reviewed alternative under the Product Owner's one-order exception |
| Assignment | The Orchestrator dispatches one fresh Project Lead. Roles: Engineer, Auditor, Tester, DevSecOps. The Orchestrator does no engineering under this order |

**Provenance (binding for every reviewer).** The base is not Forge-delivered and not independently assured (it includes direct Orchestrator work). This order's own change is the first part that is independently reviewed. The deployed development runtime was verified equal, for `custom/` and `client/custom/`, to the tree of the base on 2026-12-17.

## 2. Repository and workspace

| Item | Value |
|---|---|
| Base | `dev/crm-outlook-001-plan` at `77820e4e1eb79291d03f8262f1dbada5966f50fb`, the only tree that contains the Meeting, Reports and label work this order changes (`main` `86ac0216` does not). It receives no commit while this order is open |
| Branch | `forge/CRM-UX-001`, in the designated environment only |
| Platform reference | The pinned EspoCRM 10.0.12 tree (`application/`, `vendor/`, `client/`), extracted by the operator, read-only, outside the repository. Every platform name, key and signature is cited from it |
| Protected | The ForgeV2 and Foundry installations; the framework verification environment (**not used, not disturbed**); every other order; the evaluation and beta stacks and their data; `main`; every credential not needed by the order |

## 3. Outcome and required behaviour

**Reuse native EspoCRM mechanisms and the existing implementation. No core edit, no per-record decorative colour, no scattered inline style, no new service, no new infrastructure.**

**Part 1: theme (P0-01).**
1. One stylesheet, `client/custom/css/er-theme.css`, registered through `custom/Espo/Custom/Resources/metadata/app/client.json` `cssList` (present in the pinned 10.0.12 code: `Metadata/Builder.php`, `ClientManager.php`). Shared CSS variables at the top (brand colours, spacing, radius, blur, focus ring), then navigation, forms, buttons, panels, list and report tables.
2. Frosted table containers on the main list, related-list and report outputs: a **solid, readable fill by default**; the translucent fill and `backdrop-filter` blur are an enhancement applied only inside `@supports`; clear row boundaries; text contrast not below WCAG AA in both states; visible keyboard focus; no animation beyond the platform's own; the blur on the container only, never on rows.
3. Branding: application name, the official logo on the login page and in the header, the favicon and the browser title, through the platform's supported settings applied by the existing provisioning script, not by hand. **The platform's required attribution stays visible.** Branded e-mail templates belong to the first-login order and are out of scope.
4. Assets are copied once into the repository with provenance (section 4) and served locally. No hot-linked image, font or stylesheet, no CDN. Typography is the bundled Inter; no font is copied from the Estate Research site.
5. Supported deployment: a clean deploy of the candidate through the existing deploy and provisioning scripts produces the branded state with **no manual step and no drift** (the stylesheet, assets and settings all arrive by the scripts); a second run changes nothing; the assets sit in paths the existing backup and restore already carry (U5).

**Part 2: meetings (P0-05).**
1. **Contact and firm defaults.** When a user schedules a meeting from a Contact's Activities area, the Contact and the Contact's **primary** firm (the branch the Contact is primarily linked to) are filled. A Contact with no primary firm, or several affiliations and none primary, leaves the firm empty for the normal selector; no firm is invented or guessed; no typed identifiers; permitted corrections by the normal selectors.
2. **Requestor.** A new field on Meeting, a link to User, labelled Requestor, **defaulting on a new meeting to the signed-in user**, editable by the normal selector, audited like the other business fields, distinct from the Contact and from Assigned User (neither is changed by it). Historic meetings and imported ones keep it **empty**: no backfill, no inference from the creator.
3. **Modalities.** For a **new** meeting the type choice offers exactly **Teams/Zoom Meeting** and **In Person Meeting**, with no invented default. Bag Drop and Email are not offered for new meetings. Legacy stored values stay valid on the server (the loader and the sync write them) and a stored meeting displays and saves unchanged; nothing is deleted or rewritten.
4. **Presentation marker.** A separate field on Meeting, shown on the form, saying the meeting is a presentation. It is independent of the modality.
5. **Reports and loader: the narrow scope this order adds.** Today `kindOf` in `Classes/Reports/ReportService.php` returns Meeting for `Meeting` or empty, Presentation for `Presentation`, Bag drop for `Bag Drop`, and **Other meeting for anything else**. Left alone, the two new values would fall into Other meeting. The order requires, and only this: a meeting **is a Presentation** if its stored type is `Presentation` **or** its Presentation marker is set; otherwise a meeting with type `Meeting`, empty, `Teams/Zoom Meeting` or `In Person Meeting` **is a Meeting**; every other classification is unchanged. The same rule applies to the filters and exports of A03.3 and A03.4. The loader contract (`load/contract/mapping.json`, `load/lib/crm_load/mapping.py`) and the field options must agree on the new values, with the loader's existing mapping of Salesforce values unchanged. Nothing else in the reports changes.

## 4. Fixed inputs

**Brand assets** (public site, read 2026-12-17; local copies committed with this table; the site is the only source; checksums are operator evidence, and rights to use the marks are the Product Owner's, the owner's own brand, recorded at approval):

| Asset | Source (public URL) | SHA-256 | Size |
|---|---|---|---|
| Stacked logo, light backgrounds (purple key emblem, black text, tagline "Genealogy Matters") | `https://www.estateresearch.co.uk/wp-content/uploads/2025/04/ER-logo21-tagline-pb.png` | `1912053368527c63c3d67e2bedf443a3129c28bfd64e5e2df830d38f4c1d7c56` | 630 x 320 |
| Horizontal logo, white, for dark headers | `https://www.estateresearch.co.uk/wp-content/uploads/2021/08/Logo-ER-Horizontal-White.png` | `adc316b8128c2b50ddeef9181563acc386a8b04d4a5c5a5560dbe9ed2925e1bd` | 440 x 93 |
| Horizontal logo, white, retina | `https://www.estateresearch.co.uk/wp-content/uploads/2021/08/retina-logo@2x-1.png` | `616643dee516c13eeb8775931d8ba01bee491ba2e94b56dc49c4689d026afbce` | 880 x 186 |
| Favicon | `https://www.estateresearch.co.uk/wp-content/uploads/2021/09/ER-favicon-32x32-1.png` | `d86c8a0c9ba10f7bea5a6b083615a6b24bcd8773dbf8ada24235ff8b4f0475b4` | 32 x 32 |

No vector master was found; if the Product Owner has one, it replaces the raster copies. **Starting colours** read from the site's stylesheet, confirmed in review: primary purple `#96529a`; header navy `#0c203a`; footer slate `#212934`; accent green `#65bc7b`; accent yellow `#f6d949`; text `#0f0b0f`; text on dark `#f0eef0`; light surface `#ffffff`.

**Consumers of `meetingType` in the base** (each keeps its meaning): `custom/Espo/Custom/Classes/Reports/ReportService.php`, `custom/Espo/Custom/Resources/metadata/entityDefs/Meeting.json`, `.../i18n/en_US/Meeting.json`, `.../layouts/Meeting/detail.json` and `list.json`, `load/contract/mapping.json`, `load/lib/crm_load/mapping.py`, `scripts/seed_dev_dataset.py`, `scripts/dev_dataset_data.py`, `scripts/verify_dev_reports.py`, `docs/ACTIVITIES.md`, `docs/IMPORT.md`, and tests under `tests/unit` and `tests/load`.

## 5. Delivery boundary

In: Parts 1 and 2, including the new fields, the narrow report-classification and loader-contract change of Part 2, item 5, the tests, the documentation of the changed behaviour, and the runbook for the runtime proof. Out: first-login password setup (**it needs its own binding**), real data and real staff, any Salesforce, mail or Outlook change, any other report logic, any change to stored data, deployment to any running stack, merge, new infrastructure, any host, network or firewall change, any engine change. **Publication boundary:** the Project Lead pushes nothing. The output is a candidate commit on `forge/CRM-UX-001` in the environment and an evidence export; the Orchestrator transfers them read-only and publishes the candidate branch and a draft pull request only after the Architect's exact review. No merge.

## 6. Acceptance criteria

| ID | Criterion | Evidence |
|---|---|---|
| U1 | One stylesheet is registered through `cssList`; no core file, inline style or per-record colour is added; no external URL appears in any shipped asset or stylesheet | Static test, Auditor reading |
| U2 | Tokens are defined once; navigation, forms, buttons, panels and tables use them | Test and reading |
| U3 | Frosted containers are solid by default; blur and translucency apply only inside `@supports`; text contrast meets WCAG AA for the defined tokens in both states | Test (computed contrast), runtime screenshots |
| U4 | Logo, name, favicon and title are the Estate Research ones through supported settings applied by the provisioning script; the platform attribution remains; asset provenance matches section 4 | Test, runtime screenshots |
| U5 | A clean deploy through the existing scripts yields the branded state with no manual step; a rerun changes nothing; the stylesheet and assets survive backup and restore and a rollback to the previous version | Runtime record (section 8) |
| U6 | For one primary firm, an independent firm, a branch, several affiliations with a primary, several with none primary, and no firm, the Contact and firm defaults match Part 2, item 1, for the Administrator and the User role | Unit tests of the default logic; runtime journey |
| U7 | A new meeting has Requestor set to the signed-in user, changeable, and neither the Contact nor Assigned User changes with it; imported and historic meetings keep it empty and are not backfilled | Unit tests; runtime journey |
| U8 | A new meeting offers exactly the two modalities and a separate Presentation marker; a stored meeting with any legacy value displays and saves unchanged; no stored value is rewritten | Unit tests; runtime journey |
| U9 | **Legacy parity:** for the same stored data, the meeting and presentation reports, their filters and their export return exactly the results the base returns. **New records:** known-answer tests show a meeting with either new modality counted as a Meeting, a meeting with the marker counted as a Presentation under both booked and event date bases, and neither falling into Other meeting | Known-answer tests before and after; Auditor comparison |
| U10 | The loader contract and field options agree; existing loader mappings are unchanged | Existing and new load tests |
| U11 | The existing unit suite passes; no assertion is weakened; every changed test line is listed | Tester |
| U12 | Representative screens (login, Home, firms, contacts, enquiries, groups, activities, calendar, reports, Admin) are captured before and after for the Product Owner's review | Runtime screenshots |

## 7. Verification by role, sequence, budget and stop conditions

**Independent role sequence, on one candidate commit:** Engineer builds and tests what the sandbox can; the **runtime reviewer** (section 8) runs the early runtime check once on the first Engineer commit; the Engineer corrects; the Auditor, the Tester and DevSecOps then each review the same unchanged commit. Any Engineer change after a PASS restarts the reviewers on the changed commit. Each verdict names the candidate commit.

Auditor: conformance to this order and section 5, no weakened assertion, requirements reading, the U9 comparison reproduced independently. Tester: runs what the sandbox can, with mutations showing the new tests fail when a control is removed; browser and live behaviour is reported `inconclusive`, never passed (CRM-D013), which is an intermediate result and never final acceptance. DevSecOps: no new route; output encoding in client code; the new User link under the existing access rules; no secret or external URL in assets; dependency and licence check of every asset. Each reviewer reports each area as assessed, partly assessed or not assessed; **not assessed is not PASS**.

Budget: at most **3** executions each for Engineer, Auditor, Tester and DevSecOps (CRM-D053); counters held by the Project Lead, never reset; this order starts at zero. A corrective successor needs a separate approved order, at most 4 per role across both. BLOCKED and escalated on: an exhausted budget, a failed gate, a change outside section 5, an unsafe or unavailable test route. Nothing is bypassed or relocated.

## 8. Runtime proof (no specialist executions)

The specialists have no Docker, network or browser. U5 to U8 and U12 are proven on the existing disposable stack (`scripts/browser_assurance.py`: its own Compose project and network, synthetic data only, no published database port), run by a **runtime reviewer named in the approval** in the **designated environment**, on the unchanged candidate, with the existing isolation and inventory checks. The environment must itself provide Docker Compose, a browser the journeys can drive, the pinned images already present or obtainable by an already authorised route, and at least 50 GB free; if it cannot, section 9 E5 fails. The mutating runners that refuse without `ERM_ALLOW_DEV_POLLUTION=PO-APPROVED` are never run against the evaluation stack, and this order does not set that variable. The runtime reviewer is not the Engineer, and the Orchestrator does not run it.

## 9. Entry gates and the environment record

| Gate | Requirement | State when written |
|---|---|---|
| E1 | Exact-version Architect approval of this path at a named commit, with SHA-256 | pending |
| **E4** | **Environment verified** as an already authorised, separately isolated, synthetic-only development environment: no customer or live data, no unrelated secrets or workloads, no host mounts, no privileged access to the underlying host; actual execution profile and engine revision recorded; enforceable boundaries observed, not assumed; the Product Owner has recorded the exact residual risk of the one-order exception for that profile | **FAILED: no eligible environment is established** (below) |
| **E5** | An approved host record designates that environment for `develop`, `build` and `test` for this project; the Project Lead verifies identity on the executing machine; capacity for section 8 recorded | **FAILED: nothing to designate.** The draft record for the shared development host is unapproved and is **not** a candidate (below) |
| E6 | Route, ownership, no overlap with the engine or Foundry installations | not verifiable until E4 |
| E7 | No other open ledger or Project Lead session for this project; no overlap with the engine programme's active run | to verify at dispatch |
| E8 | Runtime reviewer named; platform reference built, digests recorded | **pending: no person is named in any record** |
| E9 | The order given to the Project Lead is read-only and byte-identical to the approved file | at dispatch |
| E10 | Operations manifest `missing`; codebase intelligence `unassessed`. The earlier deferral covered CRM-COMPLETE-001 only and is not carried here; this order adds no operable behaviour that needs a new signal, and nothing is installed. The Architect decides applicability | recorded |

**Environment and profile record (to be completed at approval; no value is assumed).**

| Item | Value |
|---|---|
| Actual profile | **Not established.** The one verified root-profile environment belongs to the engine programme and is excluded (not used, not disturbed). Known residuals of any root profile there, carried into this order if it is ever designated: the shared Claude configuration written by specialist runs (release-blocking for root-profile assurance, forgev2 Issue #5, comment 7549315579), a live session token held in the environment, and no engine release |
| Authorised host | **None.** The shared development host is excluded: it runs the beta stack and other applications, and no root agent runs there |
| Runtime reviewer | **Not named** |
| Role sequence | As section 7 |
| Publication boundary | As section 5 |
| Remaining residual risk | To be stated by the Product Owner at approval for the designated environment; at minimum the residuals above and that sandbox containment is not engine-accepted |

## 10. Communications and completion

Progress and escalation on a new Issue for this order, linked from #127 and the continuity Issue #129, opened at approval. Completion report: outcome, changed paths, base and candidate commits, U1 to U12 results, the three verdicts and the candidate each assessed, per-area coverage, execution counts, evidence, deviations, limitations, open questions. The Orchestrator records state in #129 and updates #127 from evidence; it ticks nothing that awaits the Product Owner. Deployment of the accepted candidate to the evaluation stack is a separate step: exact candidate acceptance, verified backup and rollback, a named authorised operator and deployment authority.

## 11. Decisions the approval must state

1. Approval of this exact text.
2. **The environment.** Designate an already authorised, separately isolated synthetic-only environment that passes E4 and E5 (host record version approved by the Product Owner), or keep execution held pending the existing engine programme. The Orchestrator proposes no new infrastructure.
3. The Product Owner's recorded residual risk for that environment and profile (the one-order exception), with the engine's status stated as it is.
4. The runtime reviewer, by name.
5. The applicability of E10.

**Held, not needed to approve this text:** the first-login password setup, which needs its own binding and a safe mail route; real data and staff; deployment for review.
