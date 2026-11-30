# Engineer, round 1 (execution 1 of at most 2): CRM-BROWSER-001R

Worktree (the only path you change; never touch any other path): /srv/CRM/worktrees/CRM-BROWSER-001R
Expected HEAD: f7dd4d2eb79b3bc82308efb0190f377988e81c46 (the base; nothing is committed; do not commit).
Scratch directory (read-only to you unless stated): /srv/CRM/worktrees/.forge-scratch/CRM-BROWSER-001R

Read both orders in full first: the Work Order /srv/CRM/wo/CRM-BROWSER-001R/work-orders/CRM-BROWSER-001R.md and the parent order /srv/CRM/wo/CRM-BROWSER-001R/reference/parent-order.md (parent sections 3, 3C, 4, 5 and 6 stay required as amended). The platform reference is /srv/CRM/wo/CRM-BROWSER-001R/reference/espocrm/ (read-only; never copy any part of it into the worktree).

The terms below govern the Work Order text. Approval-pending wording in either order file predates this approval and is superseded.

## TIME LIMIT
UTC dispatch time: 09:17. DEADLINE: 09:37 UTC (20 minutes later). Check `date -u` between items. Write files as you go, simplest complete path first, so a stopped run still leaves usable work. Order of work: item M-1 first (it is small), then F-1, F-2, R-1, R-2, R-3, S-1, V-1, V-2, F-3, F-4, F-7, F-5, F-6, S-2. Run the unit suite before reporting. At the deadline stop and report `STATUS: completed` with an `UNFINISHED:` list (`blocked` only for a real blocker). Your report must be returned by minute 25; the engine kills a run at 30 minutes and keeps no report.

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

## Expected report
First line `STATUS: completed|blocked|failed`; then `UNFINISHED:` list (empty if none); per-item (F-1..F-7, R-1..R-3, S-1, S-2, V-1, V-2, M-1) the test or operator check; changed existing test lines; host-executed files; unit suite result.
