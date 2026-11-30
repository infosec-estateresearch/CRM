# Engineer, execution 2 of at most 2 (final; no Engineer execution remains after it): CRM-BROWSER-001R

Worktree (the only path you change; never touch any other path): /srv/CRM/worktrees/CRM-BROWSER-001R
Expected HEAD: f7dd4d2eb79b3bc82308efb0190f377988e81c46 (the base; nothing is committed; do not commit). The worktree already holds the uncommitted work of execution 1: KEEP it, correct it and extend it. A step that passed at the gate must do the same on screen; make the smallest change that meets each point.
Scratch directory (read-only to you unless stated): /srv/CRM/worktrees/.forge-scratch/CRM-BROWSER-001R

Read both orders in full first: the Work Order /srv/CRM/wo/CRM-BROWSER-001R/work-orders/CRM-BROWSER-001R.md and the parent order /srv/CRM/wo/CRM-BROWSER-001R/reference/parent-order.md (parent sections 3, 3C, 4, 5 and 6 stay required as amended). The platform reference is /srv/CRM/wo/CRM-BROWSER-001R/reference/espocrm/ (read-only; never copy any part of it into the worktree).

The terms below govern the Work Order text. Approval-pending wording in either order file predates this approval and is superseded.

## TIME LIMIT
UTC dispatch time: 09:50. DEADLINE: 10:10 UTC (20 minutes later). Check `date -u` between items. Write files as you go, simplest complete path first, so a stopped run still leaves usable work. Order of work: item M-1 first (it is small), then F-1, F-2, R-1, R-2, R-3, S-1, V-1, V-2, F-3, F-4, F-7, F-5, F-6, S-2. Run the unit suite before reporting. At the deadline stop and report `STATUS: completed` with an `UNFINISHED:` list (`blocked` only for a real blocker). Your report must be returned by minute 25; the engine kills a run at 30 minutes and keeps no report.

Unit suite (set the variable inline): CRM_PLATFORM_REFERENCE=/srv/CRM/wo/CRM-BROWSER-001R/reference/espocrm PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests/unit   (baseline at base: 779 tests, OK). PHP is at /usr/bin/php. No network, Docker, browser or EspoCRM runtime here; do not install anything; state plainly what was not executed. Leave no bytecode, cache or scratch file in the worktree.

## Change requested
Everything required by the Work Order sections 3A, 3B, 3C, 3D (mechanisms observed to work; verify against the reference), 4 and 5, plus item M-1 below. Boundary: Work Order section 4 only (tests/browser/, scripts/browser_assurance*, tests/unit/, docs/BUILD.md, security/EXTERNAL_CODE_REGISTER.yaml). A needed change outside it: report BLOCKED. No change to custom/, client/, config/, deploy/, load/, other scripts, EspoCRM core, Foundry, ForgeV2. No new dependency or image. The repository is public: nothing committed carries exploit detail, credential, host address or personal/firm data. In anything you write, describe the reason for M-1 no further than its first sentence. List in your report every changed existing test line (the Auditor checks each), and the files that execute on the host.

Platform fidelity (parent section 6, binding): every platform interface, class, signature, metadata key, route, setting and screen element relied on is cited by file from the platform reference. Test stand-ins declare no platform symbol absent from the reference and match its signatures. A refusal is proven only by the control's own refusal on a route that exists.

Host safety (parent section 3.2 item 5, binding): the runner creates, changes and removes only resources carrying its own run's Compose project label, and its own run and output directories, identified by a marker it wrote. It never prunes, never removes by name pattern or image, never touches another container, volume, network, image or path. It mounts no Docker socket, uses no privileged container or host network, and mounts no host path other than the repository (read-only) and its own run and output directories.

## Operator gate G1 facts (Orchestrator runs your uncommitted work later; not extra requirements beyond the orders and M-1, except the two file formats named)

Facts about the operator gate, not additional requirements beyond the Work Order and M-1, except the two file formats named below.

- The gate takes the worktree as plain files and first checks the delivery boundary; any change outside it fails the gate unrun. The Orchestrator reads every file that would execute on the lab host. Keep host-side code small, direct and easy to read, and list in your report the files that execute on the host.
- The runner is started as `python3 scripts/browser_assurance.py ...` from a **read-only** checkout, with an empty temporary `HOME`, other host data hidden, and the Docker command behind a guard that refuses `prune`, `rmi`, `image rm`, `system`, `builder`, privileged containers, host network, PID or IPC namespaces and any Docker socket mount. Use the `docker` command found on `PATH`.
- The pinned runner image and both stack images are already present by digest. Any other image pull, and any image left behind or removed, is reported. Any container, volume or network action outside the runs' own `crm-browser-` resources fails the gate; give every resource, including helper containers, the run's Compose project label, and name volumes and networks with the project name as prefix. Anonymous volumes must not remain. Several runs execute at the same time.
- Keep the evidence manifest as `manifest.json` with `steps.<step>.verdict` as at the base. For its credential and start-failure checks the operator reads the run's generated `compose.json` (service `environment`) and `run.json` (`admin_password`) in the run directory under the temporary directory; if you change those names or places, say so in your report.
- Unit tests run as non-root with PHP and the platform reference, without network, in a throwaway committed copy; any skipped test fails the gate stage.
- Stages: unit tests; the full command twice in a row on a committed copy, with identical per-step verdicts (a run whose stack does not start is no result and is repeated once, as Work Order section 8 says); a probe from inside a running stack that no outside address is reachable and that the lab host has no IPv4 address or route on the run network, with a positive control and a check that the containers have no non-loopback IPv6 interface; `verify` accepting the genuine evidence and rejecting another commit and a changed, removed, added, substituted, linked file, linked directory and special entry; the credential check of the evidence; on an uncommitted copy each fault with `--journey J1` and again with `--journey J2` (non-zero with the failed step recorded in the evidence manifest, or refused before creating anything); `SIGINT` and `SIGTERM` to the runner process of a full run, 90 seconds after its first resource appears; a start failure made by ending the run's application container during start (non-zero; the operator reads the output for the ends of both the application and the database logs, with the run's secrets replaced); nothing of any run left.

## Approval terms (verbatim, governing)

## 1b. Terms of the approval (the approval message, exact text; binding)

> [PRODUCT OWNER / CGPT ARCHITECT → ROGUE]
>
> CRM-BROWSER-001R v1.0 APPROVED, including Product Owner approval of budget option B as a one-off recovery exception.
>
> PR #106.
>
> Path: work-orders/CRM-BROWSER-001R.md
>
> Commit:
> a34308c853299caf42157e0c55e8617e6e9034a9
>
> File SHA-256:
> c65848dcdc0a8faf2fdef7113a2ef778337d8e6f48ff61b9e5d7fb266732fed1
>
> Base:
> f7dd4d2eb79b3bc82308efb0190f377988e81c46
>
> Cumulative execution ceilings:
>
> - Engineer: 5
> - Auditor: 3
> - Tester: 3
> - DevSecOps: 3
>
> All four section 11 decisions accepted.
>
> Section 3A amendments accepted. Carry the branches panel into firm usability work and hide prohibited identity audit actions during ACC. Address the ordinary user's enquiry ownership usability during ACC.
>
> Material security or integrity findings remain blocking even if the original acceptance criteria failed to anticipate them.
>
> The required outcome is a dependable, reusable, isolated browser acceptance capability that subsequent ERm Work Orders can use.
>
> Complete E0–E8, including the three outstanding operator checks, before dispatch.
>
> Complete the corrections, retain independent assurance and prove the final unchanged candidate.
>
> No further successor authorised.
>
> PR #105 remains rejected.
>
> Prepare ACC for immediate progression once BROWSER is accepted and integrated.
>
> Implementation and routine engineering decisions remain delegated to Rogue and ForgeV2.
>
> No unrelated work. No additional planning exercise.
>
> Proceed.

## 2a. Required item M-1 (isolation; binding under the approval's material-findings term)

**The run network must give the lab host no IPv4 address and no route on it.**

1. The run's stack network carries the bridge driver option `com.docker.network.bridge.gateway_mode_ipv4` with the value `isolated`. The network stays IPv4-only (no IPv6 enabled), so run containers have no IPv6 interface other than loopback; the operator checks that on the running containers. A link-local address that the host kernel itself puts on the bridge device is outside this item. Setup and journeys run inside the network, so the application needs no host address.
2. The effect is **proved on every run, fail closed**: a Docker engine that does not support the option ignores it silently. Before the runner container starts and before any journey, the runner reads the host's route table and, if the host has any route for the run's subnet, fails saying that the network does not isolate the host, and removes the run as for any failure.
3. Unit tests fail when either the option or the check is removed. `docs/BUILD.md` states the requirement.

The package-fetch network necessarily has an outside route and is not part of this item. In anything committed or pushed, describe the reason for this item no further than its first sentence.

## Execution 1 report: UNFINISHED
"None of the order's items are unfinished. R-1 to R-3, S-1, V-1, V-2, S-2 and F-4 are implemented and only partly unit-tested, because they need a live browser."

## Operator gate G1 report, verbatim (for you only; no further runtime gate follows this execution)

GATE: FAIL

Orchestrator runtime gate 1 for CRM-BROWSER-001R on the uncommitted work after Engineer execution 1.
Operator runtime evidence for the Engineer only. Not acceptance; it replaces no review or criterion.

All stages ran. Changed files: 6, all inside the delivery boundary.

| Stage | Verdict | Detail |
|---|---|---|
| unit | PASS | non-root, PHP and platform reference, no network: Ran 803 tests in 75.730s OK |
| fault-broken-screen | PASS | exit 1, 117 s, 35 evidence files, 16 failed steps recorded, first J1/administrator/create-branch |
| fault-wrong-expectation | PASS | exit 1, 81 s, 35 evidence files, 1 failed steps recorded, first J1/administrator/create-firm |
| fault-killed-app | PASS | exit 1, 78 s, 34 evidence files, 15 failed steps recorded, first J1/administrator/create-branch |
| interrupt-SIGINT | PASS | exit 1, 96 s, 0 evidence files |
| full-run-1 | PASS | exit 0, 429 s, 275 evidence files |
| isolation | PASS | no outside or host connection; control connected |
| interrupt-SIGTERM | PASS | exit 1, 96 s, 0 evidence files |
| fault-broken-screen-J2 | PASS | exit 2, 3 s, refused before creating anything |
| fault-wrong-expectation-J2 | PASS | exit 1, 63 s, failed step recorded: J2/administrator/edit-firm |
| fault-killed-app-J2 | PASS | exit 2, 3 s, refused before creating anything |
| start-failure | PASS | exit 1, 18 s, 3 secrets checked |
| full-run-2 | PASS | exit 0, 435 s, 275 evidence files |
| identical-verdicts | PASS | 136 and 136 steps, 0 differ |
| verify-genuine | PASS | exit 0, expected 0 |
| verify-other-commit | PASS | exit 1, expected rejection |
| verify-changed | PASS | exit 1, expected rejection |
| verify-removed | PASS | exit 1, expected rejection |
| verify-added | PASS | exit 1, expected rejection |
| verify-substituted | PASS | exit 1, expected rejection |
| verify-linked-file | PASS | exit 1, expected rejection |
| verify-linked-dir | PASS | exit 1, expected rejection |
| verify-special | PASS | exit 1, expected rejection |
| credential-check | PASS | A7 RESULT: PASS (capture sufficient=True, controls detected=True; screenshots need the separate visual review) |
| nothing-left | PASS | 0 run resources remain at the end |
| host-inventory | PASS | before and after: 0 differences |
| host-events | PASS | 0 actions outside the run's own resources; 2 notices (anonymous volumes, images, unrelated activity) |

## fault-broken-screen: output (end)
```
[browser-assurance] running journeys ['J1'] in the runner container
WARNING: Running pip as the 'root' user can result in broken permissions and conflicting behaviour with the system package manager, possibly rendering your system unusable. It is recommended to use a virtual environment 
settings: updated (baseCurrency, currencyList, defaultCurrency, phoneNumberInternational)
team Enquiries: created
team Ancillary intake: created
team Firm management: created
role ER Staff: created
role ER Intake: created
role ER Manager: created
role ER Import: created
API user er-import: created; key written to /tmp/er-import-key
dashboardTemplate ER Staff: created
[runner] J1/administrator/create-firm: failed
[runner] J1/administrator/create-branch: failed
[runner] J1/administrator/create-contact: failed
[runner] J1/administrator/create-enquiry: failed
[runner] J1/er-staff/create-firm: failed
[runner] J1/er-staff/create-branch: failed
[runner] J1/er-staff/create-contact: failed
[runner] J1/er-staff/create-enquiry: failed
[runner] J1/er-intake/create-firm: failed
[runner] J1/er-intake/create-branch: failed
[runner] J1/er-intake/create-contact: failed
[runner] J1/er-intake/create-enquiry: failed
[runner] J1/er-manager/create-firm: failed
[runner] J1/er-manager/create-branch: failed
[runner] J1/er-manager/create-contact: failed
[runner] J1/er-manager/create-enquiry: failed
[runner] failed steps: ['J1/administrator/create-firm', 'J1/administrator/create-branch', 'J1/administrator/create-contact', 'J1/administrator/create-enquiry', 'J1/er-staff/create-firm', 'J1/er-staff/create-branch', 'J1/
[browser-assurance] FAILED: runner reported a failed step or error (exit 1)
```

## fault-wrong-expectation: output (end)
```
[browser-assurance] running journeys ['J1'] in the runner container
WARNING: Running pip as the 'root' user can result in broken permissions and conflicting behaviour with the system package manager, possibly rendering your system unusable. It is recommended to use a virtual environment 
settings: updated (baseCurrency, currencyList, defaultCurrency, phoneNumberInternational)
team Enquiries: created
team Ancillary intake: created
team Firm management: created
role ER Staff: created
role ER Intake: created
role ER Manager: created
role ER Import: created
API user er-import: created; key written to /tmp/er-import-key
dashboardTemplate ER Staff: created
[runner] J1/administrator/create-firm: failed
[runner] J1/administrator/create-branch: passed
[runner] J1/administrator/create-contact: passed
[runner] J1/administrator/create-enquiry: passed
[runner] J1/er-staff/create-firm: passed
[runner] J1/er-staff/create-branch: passed
[runner] J1/er-staff/create-contact: passed
[runner] J1/er-staff/create-enquiry: passed
[runner] J1/er-intake/create-firm: passed
[runner] J1/er-intake/create-branch: passed
[runner] J1/er-intake/create-contact: passed
[runner] J1/er-intake/create-enquiry: passed
[runner] J1/er-manager/create-firm: passed
[runner] J1/er-manager/create-branch: passed
[runner] J1/er-manager/create-contact: passed
[runner] J1/er-manager/create-enquiry: passed
[runner] failed steps: ['J1/administrator/create-firm']
[browser-assurance] FAILED: runner reported a failed step or error (exit 1)
```

## fault-killed-app: output (end)
```
[browser-assurance] running journeys ['J1'] in the runner container
WARNING: Running pip as the 'root' user can result in broken permissions and conflicting behaviour with the system package manager, possibly rendering your system unusable. It is recommended to use a virtual environment 
settings: updated (baseCurrency, currencyList, defaultCurrency, phoneNumberInternational)
team Enquiries: created
team Ancillary intake: created
team Firm management: created
role ER Staff: created
role ER Intake: created
role ER Manager: created
role ER Import: created
API user er-import: created; key written to /tmp/er-import-key
dashboardTemplate ER Staff: created
[runner] J1/administrator/create-firm: passed
[runner] J1/administrator/create-branch: failed
[runner] J1/administrator/create-contact: failed
[runner] J1/administrator/create-enquiry: failed
[runner] J1/er-staff/create-firm: failed
[runner] J1/er-staff/create-branch: failed
[runner] J1/er-staff/create-contact: failed
[runner] J1/er-staff/create-enquiry: failed
[runner] J1/er-intake/create-firm: failed
[runner] J1/er-intake/create-branch: failed
[runner] J1/er-intake/create-contact: failed
[runner] J1/er-intake/create-enquiry: failed
[runner] J1/er-manager/create-firm: failed
[runner] J1/er-manager/create-branch: failed
[runner] J1/er-manager/create-contact: failed
[runner] J1/er-manager/create-enquiry: failed
[runner] failed steps: ['J1/administrator/create-branch', 'J1/administrator/create-contact', 'J1/administrator/create-enquiry', 'J1/er-staff/create-firm', 'J1/er-staff/create-branch', 'J1/er-staff/create-contact', 'J1/er
[browser-assurance] FAILED: runner reported a failed step or error (exit 1)
```

## fault-broken-screen-J2: output (end)
```
[browser-assurance] refused: fault broken-screen takes effect in journey J1; select J1 or run another fault
```

## fault-wrong-expectation-J2: output (end)
```
[runner] J2/administrator/edit-enquiry: passed
[runner] J2/er-staff/edit-firm: passed
[runner] J2/er-staff/edit-contact: passed
[runner] J2/er-staff/edit-enquiry: passed
[runner] J2/er-intake/edit-firm: passed
[runner] J2/er-intake/edit-contact: passed
[runner] J2/er-intake/edit-enquiry: passed
[runner] J2/er-manager/edit-firm: passed
[runner] J2/er-manager/edit-contact: passed
[runner] J2/er-manager/edit-enquiry: passed
[runner] failed steps: ['J2/administrator/edit-firm']
[browser-assurance] FAILED: runner reported a failed step or error (exit 1)
```

## fault-killed-app-J2: output (end)
```
[browser-assurance] refused: fault killed-app takes effect in journey J1; select J1 or run another fault
```

## Orchestrator notes
- start failure: database-looking lines 64, application-looking lines 8; the Orchestrator reads the output for both logs
- **Why FAIL:** all 27 runtime stages above passed. The status comes from the Orchestrator's reading of the changed files: points 1 to 7 are required items that look unmet or at risk. This is not a review, and the list may be incomplete.
- **No further runtime gate follows execution 2.** The next browser run is the operator proof, where a failure is final. Keep what works. A step that passed must do the same on screen; make the smallest change that meets each point. In both full runs the longest whole step took 6.1 s, well inside the 20 s bound of the idle wait.
- 1. **F-2, last sentence** ("a fault run whose fault was never applied exits non-zero") is not enforced. `_kill_app_when_started` runs the stop command with `check=False` and nothing records that the fault was applied; if the stop fails or never happens, the run can pass. Each fault must have to show it was applied, or the run fails; with a unit test.
- 2. **F-1:** the guard admits `--network` more than once. A `docker run` naming both the package-fetch network and the stack network is admitted (confirmed by calling `Policy.check` on this tree). Admit exactly one; with a test.
- 3. **S-2:** when the stack-start command exceeds its own time limit it raises before `_start_logs`, so that failed start prints no application or database log. Cover that path; with a test.
- 4. **A14:** `test_f3_a_stopped_run_names_and_records_the_step` and `test_f4_events_are_judged_after_the_window` assert source text only. Both behaviours can run without a browser or a live runtime (the runner imports the browser library inside the function): replace them with tests that fail when the behaviour is removed.
- 5. **F-4 with S-1:** when the idle wait reaches its time bound with requests still in flight, `settle` returns normally and the step is judged. A step on a page that never became idle must not pass: fail it with a stated reason; with a test.
- 6. **V-2:** the refused request steps `request-create-user` and `request-edit-user` compare only existence or the title and prove nothing about the page. For the edit, compare the whole stored answer by the administrator API before and after; for both, show the signed-in session's page still usable, without depending on that account's access to User screens.
- 7. **Public repository:** the new lines 800 and 825 of the unit test file hold literal private-range address blocks. Build them as the neighbouring subnet test does, so the change adds no address literal.

## Expected report
First line `STATUS: completed|blocked|failed`; then `UNFINISHED:` list (empty if none); per-item (F-1..F-7, R-1..R-3, S-1, S-2, V-1, V-2, M-1) the test or operator check; changed existing test lines; host-executed files; unit suite result.
