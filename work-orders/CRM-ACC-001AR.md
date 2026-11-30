WO: CRM-ACC-001AR
REPO: infosec-estateresearch/CRM
HOST: DOCKER1
ROOT: /srv/CRM/main
WORKTREES: /srv/CRM/worktrees
BASE: 73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c
KNOWN_COMMIT: 73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c
BROWSER: yes

# CRM-ACC-001AR: complete the two user types (two corrections, one Engineer execution)

## 1. Identity, purpose and authority

| Item | Value |
|---|---|
| Version | v1.0 **FOR APPROVAL**, 2026-11-30. Corrective successor of CRM-ACC-001A v1.0. **Not in force until approved at this exact path and commit** |
| Predecessor | CRM-ACC-001A v1.0, `work-orders/CRM-ACC-001A.md` at commit `3e7cc553ee0d34778e4aaa6551f3ce6cd62c623c`, SHA-256 `38715de116be646ce4048ff33d2d8f7b960dd8f6cca6de9af995c7b6fc38227f`. Closed ESCALATED on candidate `73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c`, which is **not accepted**: its operator proof failed |
| Issue | https://github.com/infosec-estateresearch/CRM/issues/108 |
| Priority and parent item | P0. CRM-PBI-036 |
| Engine | ForgeV2 plugin 0.3.0, `63b6b8ab6c6d3c12d1ef3f0aeabe2ca22fbefb82`, unmodified |
| Assignment | The Orchestrator (Rogue) dispatches one Project Lead on DOCKER1. Roles: Engineer, Auditor, Tester, DevSecOps |

**What governs.** Every requirement, boundary, criterion, verification assignment, platform-fidelity rule and reviewer-independence rule of the predecessor applies unchanged unless this order states otherwise. Its text is read from the predecessor file named above, supplied read-only with this order.

## 2. Base and reference

The base is the predecessor's candidate, held by the Project Lead repository on branch `forge/CRM-ACC-001A` (its record commit above it is not part of the base). Branch `forge/CRM-ACC-001AR`, worktree `/srv/CRM/worktrees/CRM-ACC-001AR`, created by the engine. The platform reference and current records are staged under `/srv/CRM/wo/CRM-ACC-001AR/reference/` with the digests of the predecessor's section 2.

**Review range.** The predecessor's candidate is not accepted, so each reviewer assesses the **whole change** `4073b54526c4ba03bb359e48357e5680f6bed87e..candidate` against the predecessor and this order, not only this order's own commit. For delivery boundaries, the predecessor's section 4 governs `4073b54526c4ba03bb359e48357e5680f6bed87e..73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c`, and section 4 of this order governs `73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c..candidate`: changes of the first range under `custom/`, `client/` or `config/` are not boundary findings.

## 3. Failing facts and required corrections

Observed by the Orchestrator on 2026-11-30 on disposable runtimes with synthetic data. Design stays with the Project Lead and specialists.

| # | Failing fact on the base | Required |
|---|---|---|
| C1 | The release upgrade of the current beta release stops: `scripts/deploy_release.sh` reports setting `adminExtensionUpload` read back as `NULL`. The value is stored correctly: the platform lists the name in `systemItems` of `application/Espo/Resources/defaults/systemConfig.php` and writes it to `data/config-internal.php`; the read-back reads `data/config.php` only. The application is by then restarted on the new code, the three later release settings are not applied and access provisioning does not run | The read-back reads each release setting as the platform stores it and still fails the deployment on a missing or wrong value. A unit test whose stand-in holds a value in the internal file only passes, and fails when that value is wrong or absent |
| C2 | Browser journey J7, steps `nav-entry` and `other-host-name`, wait for `#main .admin-content`. The route `#Admin/users` renders the user list, so both steps fail for the administrator (82 of 84 steps passed, twice) | Both steps wait for and assert the user list screen that the route renders. Observed on `#Admin/users`: `#main .list-container` is present (journey step `users-route` passed on the base); `#main .search-container` was present for both steps in two runs of local copies; `#main .admin-content` does not appear there. No other expectation is weakened |

## 4. Delivery boundary

|  |  |
|---|---|
| In scope | `scripts/deploy_release.sh`; `scripts/browser_assurance_journeys.py` and, only if a correction needs it, other `scripts/browser_assurance*` files; `tests/`; `docs/` |
| Must not change | everything else, including `custom/`, `client/`, `config/`, `work-orders/`, root product records, `.forge/` of other orders and EspoCRM core |
| Excluded | every exclusion of the predecessor; any change to existing accounts, their roles or their stored preferences (section 9); any change to a running environment |
| Data and systems | synthetic data only; no beta, production, real data, off-host store or Salesforce access; no deployment or merge |

No existing assertion is removed or weakened.

## 5. Acceptance criteria

All criteria of the predecessor (A1, A2, A9 to A16, A18, A19), on this order's candidate, and:

| AC | Criterion | Evidence |
|---|---|---|
| R1 | The release scripts upgrade the current beta release to the candidate to completion: every release setting stored with its exact value, `ER User` provisioned, the read-only beta suite passing | unit tests, operator proof |
| R2 | Journey J7 passes for both user types in two consecutive runs of the whole browser command | operator proof |

Criterion A1 and item 2 are read as section 12 decision 2 states.

The order is complete only when every criterion holds. A closed ledger alone is not acceptance.

## 6. Verification by role

As the predecessor's section 6. The Engineer runs the unit suite before returning and reports `blocked` if a correction cannot be made inside section 4. Reviewer prompts hold no earlier verdict, finding or gate report. The facts of section 3 are the Orchestrator's observations, not reviewer verdicts.

## 7. Budget and stop conditions

- **Engineer: 1 execution.** It is the fourth and last under the predecessor's cap of four per role across both orders. **Auditor, Tester, DevSecOps: at most 2 each** (one further execution only where the first returns no complete verdict).
- **There is no correction round.** A blocking finding, a failed or blocked Engineer execution or a failed operator proof ends the order BLOCKED. Nothing further is authorised by this approval.
- **No early runtime gate**, because its findings could not be corrected. Before offering this order the Orchestrator tried both corrections on local copies that are not pushed and are not given to any specialist; the results are reported on the Issue. They prove nothing about this order's candidate.

## 8. Operator proof (no specialist executions)

On the unchanged candidate, disposable runtimes of the pinned images, synthetic data only: the real release scripts upgrade the current beta release; the unit, load, acceptance, access, identity and read-only beta suites pass as a non-root user where the repository runs them so; the browser command passes twice consecutively and `verify` accepts both evidence sets; direct API checks of the permission matrix for both user types. Departures of the lab from a real host are listed.

**Proof host.** The lab host used for the predecessor's operator proof is not permitted for this work (build host rule recorded 2026-11-30). The approval names the host (section 12 decision 6), and the Orchestrator verifies its identity against that decision before any build or test.

## 9. Not changed by this order: for the deployment decision

1. After the upgrade the roles `ER Staff`, `ER Intake` and `ER Manager` remain and existing holders keep them until a separately approved deployment moves them to `ER User`.
2. An existing account that has saved any preference before the upgrade keeps the stored old value and gets **no** default Assigned User (predecessor item 15). An account that never saved a preference gets the new default. The deployment must set the stored value for existing accounts, or item 15 does not hold for them.
3. Bulk export of business records is off for administrators as well as Users; other record types (for example User and Team) can still be exported by an administrator.

## 10. Entry gates

E1 to E7 of the predecessor, repeated for this order's exact approved version, base `73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c`, identifiers and staging paths. E0: the predecessor's ledger is closed and unchanged. E8: before the Engineer is dispatched, the operator proof tooling runs on the named proof host against this order's base and shows both failing facts of section 3.

## 11. Communications and completion

As the predecessor's section 10, with this order's identifiers; reports on Issue #108.

## 12. Decisions the approval must state

1. Dispatch of this exact version (path, commit, file SHA-256) on base `73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c`, with the budget of section 7.
2. **Mass update (predecessor item 2).** The item says mass update excludes protected identity fields and relationships. The candidate excludes the Salesforce identifiers; for both user types it still changes a firm's parent firm, a contact's primary firm, an enquiry's firm and identity status, each audited, as the accepted identity design allows. At the predecessor's base, of the three business roles only `ER Manager` could mass update; the candidate lets every `ER User`. Decision for this order: the audited change **stands**, including for every `ER User`, and the exclusion of identity relationships and status is carried to CRM-ACC-001B, with the identity-suite change it needs, under that order's own approval. If this is not accepted, this version is not approved.
3. **Reviewer independence.** The limits were accepted for Part A only. This order needs that acceptance to cover it, knowing in addition that: the predecessor's verdicts on the same change are published on its branch and are readable through the shared repository's history, which the runner isolation does not prevent (its ledger and record directories are covered, shown again at E4); and section 3 of this order gives reviewers the Orchestrator's failing facts.
4. The acceptance that no correction round exists.
5. Section 9 is carried to the deployment decision and is not fixed here.
6. **Operator proof host.** The approval names the host on which the operator proof and the browser command run. Without that name the order is not dispatched.
