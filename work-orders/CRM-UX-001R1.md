WO: CRM-UX-001R1
REPO: infosec-estateresearch/CRM
HOST: erm-dev
ROOT: /srv/CRM/main
WORKTREES: /srv/CRM/worktrees
BASE: forge/CRM-UX-001
KNOWN_COMMIT: 7b13bae505e6c7bba5d00024dde28a3ff15ee842
PUSH: no
BROWSER: yes

# CRM-UX-001R1: corrective successor of CRM-UX-001 v1.1 (TEXT FOR EXACT-VERSION APPROVAL, NOT DISPATCH)

## 1. Identity and authority

| Item | Value |
|---|---|
| Version | R1 v0.1, 2026-12-18. **Not approved.** Prepared on the Architect's disposition of 2026-12-18 (#130 comment 7836047706). No Project Lead, specialist or runtime execution follows from this text |
| Inherits | The **whole** of `work-orders/CRM-UX-001.md` v1.1 (commit `fc979e472f51fb093fe88fa459c9681bb8e04a50`, SHA-256 `8416295cfab533821c7eecdf1cb678fc53a86e69e06c5c3e0fb799413172fd4f`): product scope Parts 1 to 3, criteria **U1 to U15 unchanged and all preserved**, boundaries, publication limits, role sequence. Where this text is silent, v1.1 governs. Where this text adds, it adds; it removes nothing |
| Why it exists | The original order is terminal **ESCALATED**, not accepted (ledger read back from the committed copy: Engineer 2 (the first void at the dispatcher's fixed 1800 s limit), Auditor 1, Tester 1, DevSecOps 1; no reviewer passed). It is a corrective successor under CRM-D053, not a reset |
| Counters (carried, never reset) | Used: Engineer 2, Auditor 1, Tester 1, DevSecOps 1. Cap across both orders 4 per role. **Remaining here: Engineer 2, Auditor 3, Tester 3, DevSecOps 3.** The void execution and the timeout count. The engine's own ledger for this order starts empty; the cap is enforced by this text and by the Orchestrator's reconciliation against the carried figures, not by a reset |
| Authority | Exact-version Architect approval of this text; **renewed explicit Product Owner authority for the exceptional execution profile** (the earlier exception covered CRM-UX-001 only; ForgeV2 Issue #5 establishes no accepted profile as of its comment 7836012789); runtime prerequisites below demonstrated. All are entry gates (section 6) |

**Ancestry (binding).** Original frozen comparison base `77820e4e1eb79291d03f8262f1dbada5966f50fb`. Original product candidate `789d9df82b390a554345183ee6898c66017a0327` (tree `5c896774b5c3c070e6438a12ffd96ae32f3db4f4`), which **no reviewer passed**. Delivery record commit `7b13bae505e6c7bba5d00024dde28a3ff15ee842` (tree `8749e5f6b4393b3ca571629c5af4dbbf37a76b3b`), which adds only the original order's records under `.forge/CRM-UX-001/` (ledger, five dispatch files, prompts, report) to the product candidate. This order starts from the record commit, so the product code is the candidate's, and **`.forge/CRM-UX-001/` is read-only evidence that no role may edit**; this order's own records go under `.forge/CRM-UX-001R1/`. Every U criterion that compares with "before" compares with `77820e4e`, not with the candidate.

## 2. What the successor must deliver

Every finding of the original review is assigned a disposition; **none is deferred by blanket advisory status**. A finding closed by evidence names the evidence; one that cannot close in the sandbox is assigned to the Runtime Reviewer with the exact check.

| # | Finding (roles that raised it) | Required disposition |
|---|---|---|
| F1 | brand-assets-missing, blocking (A, T, D) | Add the **four exact files** from `/srv/inputs/brand` (read-only; `SHA256SUMS` there equals the v1.1 section 4 values: 630x320, 440x93, 880x186, 32x32) to `client/custom/img/` with provenance in `docs/BRAND-ASSETS.md`. No other source, no download, no re-encode. The deploy script and provisioning must deliver them with no manual step (U4, U5) |
| F2 | brand-asset-test-skips (T blocking; A, D advisory) | The default suite **fails closed**: a missing, extra, resized or altered brand file, a favicon path that does not exist, and a deploy that would be refused for missing branding each fail a test with no skip path and no environment flag. The checksum test must assert a non-empty set equal to the four expected names |
| F3 | logo-idempotency-name-size (D) | The logo provisioning treats an existing attachment as current only when its **content hash** equals the file's. A same-name, same-size, different-content attachment is replaced; a second run changes nothing. Both cases are tested |
| F4 | js-php-rules-not-executed / client-rules-unverified (A, T) | The new-meeting rules (U6 to U8) and the PHP `MeetingKind` known-answer test and `TestApplyReleaseSettings` **must be executed**, by the route in section 4, not skipped. Every platform name, key, signature and hook the change relies on is **cited from the pinned platform reference** (`/srv/inputs/platform-reference`, read-only, tree digest `e7bb0919dffe4816274249283120d13ee56d9de37ac528cf09930c3715643abf`, 17,928 files) by file and line in `docs/CRM-UX-001-PLATFORM-CITATIONS.md`; J14's selectors are cited the same way |
| F5 | mutants M10 and M12 survived (T) | Add static rules or tests that kill **both**: (M10) a new meeting must not start with an invented default modality; (M12) a stored legacy type must not be dropped from the form's options. The Tester repeats the **same** 30-mutant set plus one mutant for each new control and reports each as killed or not |
| F6 | meetingtype-server-default and modality-client-only (A, T, D) | See section 3 |
| F7 | search-diagnosis-no-evidence (A) | `docs/SEARCH-DIAGNOSIS.md` stops being static. The Engineer records what is reproducible in code; the **runtime evidence per role** (Administrator and ER User, top-right and list searches, partial company, contact name and surname, firm, branch and contact distinction, permissions) is produced by the Runtime Reviewer on the unchanged candidate and attached as hashed evidence. "Not observed" is allowed only where the reviewer states why. The search known-answer data is synthetic, and the fixture states the expected hits (U13, U14) |
| F8 | contains-search-unmeasured (D) | Measured by the Runtime Reviewer where a volume fixture exists (U15); otherwise **not assessed**, recorded as the beta gate. Never claimed |
| F9 | wip-link-history-test (A, T) | The Runtime Reviewer runs `test_wip_link.TestClientDefs` on the **frozen base with git history** and on the candidate with history; the result is recorded. The disposition is then stated: pre-existing or attributable |
| F10 | the extra failure and error against base (T) | The Tester names **every failing and erroring test by full identity** for base and for the candidate in two lists, and diffs them. The original report said 24 failures and 2 errors on the candidate against 23 and 1 on base, 14 distinct tests failing on both for environmental reasons (no PHP; root in the sandbox), and two extra on the candidate: `test_wip_link.TestClientDefs.test_relationship_panels_is_byte_identical` (needs git history; the candidate changes neither the file nor the constant it reads) and `test_tooling_accounts` (a read-only worktree). Those two pass in a scratch copy of the candidate. This explanation is the Tester's claim, **not accepted until the named lists and the history-bearing run support it** |
| F11 | runner proceeds unbranded on a branding error (found by reading the original runbook change) | `scripts/browser_assurance_runner.py` must **not** continue silently without the logo: a branding failure fails the run (the runbook is otherwise unchanged: no Docker policy is loosened; the original diff to it only copies the stylesheet and images into the run's own container) |

## 3. Meeting type (ruling of 2026-12-18)

- A **new interactive meeting** (the form, the Contact-context quick-create and the list "create") requires an **explicit valid modality**, either Teams/Zoom Meeting or In Person Meeting. There is **no invented default** and no silent storage of the legacy `Meeting` on omitted input. The check is on the **server** for that path (a validation or hook on create where the request originates from the interactive workflow, identified by a mechanism the pinned platform supports and the Engineer cites from the platform reference), as well as the form.
- **Not changed:** historical records, import, sync and other non-interactive paths keep their stored values and mapping (`Meeting`, empty, Presentation, Bag drop and the rest) with **no backfill and no global validation** that would break them. The existing server default is changed only if it can be done without breaking those paths; otherwise the interactive-path validation alone carries the rule.
- **Tests (executed, not skipped):** omitted modality is refused on the interactive path; an invalid value is refused; each valid value is accepted; a record created through the import and sync paths without a modality is still accepted; a stored legacy record is unchanged by a read and by an unrelated edit; the report classification (U9) is unchanged.
- If the pinned platform makes this **genuinely incompatible**, the Engineer stops and reports the specific conflict. It is not silently waived and not worked around.

## 4. Inputs, tools and the runtime route (each demonstrated **before any Engineer execution**)

1. **Inputs visible to specialists:** `/srv/inputs/brand` and `/srv/inputs/platform-reference`, root-owned, read-only. Demonstrated by a read probe **in the specialists' own sandbox context** (the engine's launch path, fixture ledger, nothing from this order), recording hashes read, not just that the paths exist.
2. **PHP and Node execution:** the specialist sandbox has neither. The route: the Runtime Reviewer runs the PHP and Node test files of the candidate with the pinned application image (PHP) and the pinned runner image (Node and the browser), **network none, read-only mount of the candidate by hash, no published port**, with the exact commands listed in the approved text of the runbook annex (section 7), and returns hashed output. The Tester then reads that output against the tests it ran and names any test still unexecuted. This needs the existing Docker only; it does not depend on the Docker change below.
3. **Browser and runbook (U5 to U8, U12, U14, U15):** `scripts/browser_assurance.py` on a Docker Engine that gives the run network the isolated gateway mode. **The guest's Docker 20.10.24 cannot (the runbook failed closed on 2026-12-18); the remediation is a separate decision (#130) and is a gate here.** The runbook is not weakened. The **baseline run on the frozen base** must be demonstrated by the Runtime Reviewer **before** another Project Lead is dispatched; its limitations are stated.
4. **Dispatcher timeout:** the dispatcher stops a specialist at 1800 s. This order does not change it. The Engineer's work is ordered so that the first execution can finish within it: F1 and F2 first, then F6 and F5, then F3, F4 citations, F11, F7 and F9 documents last. If an execution is stopped, it counts; the Project Lead may not retry beyond the carried counts.

## 5. Role sequence, early runtime feedback and stop conditions

1. **Engineer (execution 3 overall)** builds on the record commit. The Project Lead records its result and commits the **first candidate**.
2. **Early runtime check on that first candidate, before any specialist verdict.** The Project Lead, after `forge-commit` and before dispatching reviewers, **holds**: it polls for the file `/srv/wo/early/CRM-UX-001R1.<candidate-sha>.done` (written by the Orchestrator from the Runtime Reviewer's hashed output), every 60 s, for at most 40 minutes, and records the hold, then proceeds with the reviewers whether or not it appears, naming the outcome in its report. **This hold is a procedure the engine's delivery skill does not define; it is stated here, applies to this order only, is part of the exceptional profile and needs the Architect's explicit approval with this text.** The Runtime Reviewer's early output is treated as **runtime feedback to the Engineer correction (execution 4 overall, if needed) and to the reviewers' inputs**; it is not a specialist verdict and not an execution.
3. Auditor, Tester, DevSecOps review the **same unchanged commit**; any Engineer change after a PASS restarts them on the changed commit. Browser behaviour in a specialist's own report is `inconclusive`, never passed.
4. **Final runtime proof** by the Runtime Reviewer on the unchanged candidate: before and after screenshots (U12), journeys, search for both roles, hashed evidence, outside the reviewer's control, before-and-after comparison; independent Auditor and Tester assessment of the early and the final unchanged runtime evidence, **including U14 and U15**.
5. Stop and escalate: a failed or unknown gate, any new credential, configuration or mount drift, a loosened Docker policy in the candidate's runbook change, an exhausted carried budget, a change outside scope, an unsafe or unavailable route. Nothing is bypassed, retried beyond the counts, or relocated. `INCONCLUSIVE` is intermediate, never final acceptance.

The Runtime Reviewer is a **separately launched session**, not an additional specialist execution, as bound in #130 comment 7834230836. **No privileged execution of any candidate script occurs unless its exact content and the Compose scope have been read and recorded by the Orchestrator beforehand** (the list in section 7), and the evidence is hashed by the Orchestrator outside the reviewer's control.

## 6. Entry gates (all must be observed, then recorded with the observation)

| Gate | Requirement | State at writing |
|---|---|---|
| G1 | Exact-version Architect approval of this text, with commit and SHA-256 | pending |
| G2 | **Renewed explicit Product Owner authority** for the exceptional profile for this order, naming the unchanged residual risks, or an accepted applicable profile and approved binding | pending |
| G3 | **Guest Docker remediation** done as ruled, then pinned image digests re-verified, **27 equivalent isolation checks** re-run, host health and non-interference observed, credential and configuration metadata compared (no token content), and a **disposable isolated-network negative control** passed | blocked: see #130 |
| G4 | The Runtime Reviewer has **demonstrated the committed baseline runbook** on the frozen base, safely, with failures preserved and its limitations stated | pending G3 |
| G5 | Section 4 items 1 and 2 demonstrated (specialist-context read of the two input trees; PHP and Node execution route) | pending |
| G6 | Engine and Foundry pins re-observed as installed; **no pin change by assumption.** ForgeV2 `main` has moved (merge `4aa09c848fd4fe28fed03dad0758d63fd6c3bc6e`, per the Architect's correction); the guest stays on `adb89037` and Foundry `30e6c20e` unless the Architect rules otherwise; no accepted profile or release is claimed | to observe |
| G7 | E4 to E9 of v1.1 re-observed: sign-in state, isolation, configuration baseline, one Project Lead, no other ledger or worktree for the project, the order read-only and byte-identical to the approved file, runtime reviewer binding | to observe |
| G8 | The carried counts are reconciled with the original order's committed ledger copy (E2/A1/T1/D1) and recorded | observed 2026-12-18 |

No Salesforce, beta, customer data, accounts, mail, publication, merge, deployment, push or new infrastructure is authorised by this order. H1 to H5 stay open. P0-06 (homepage and Quicklinks) remains the next increment.

## 7. Runbook annex (the exact scope the Runtime Reviewer may run with privilege)

To be fixed at approval from the committed candidate: the exact `browser_assurance.py run` and `verify` command lines; the PHP and Node test command lines with the pinned images by digest; the read-only candidate mount; no host network, no Docker socket, no privileged container, no host mount other than the candidate (read-only) and the evidence directory; output hashing outside the reviewer. The Orchestrator reads the candidate's changes to the runbook and runner before any run, and a loosened policy is a stop condition (section 5).

## 8. Completion and report

READY_FOR_CGPT only at an exact candidate commit with: the dispositions table, the named test lists (F10), executed PHP and Node results, early and final runtime evidence with hashes, screenshots before and after, the criteria table U1 to U15 with each area assessed, partly assessed or **not assessed (never PASS)**, the counts, the deviations (the original missed early gate; the modified boundary-test copy; shared configuration drift; the Docker change; the root profile), and the open items. Deployment to the evaluation stack is a separate step.
