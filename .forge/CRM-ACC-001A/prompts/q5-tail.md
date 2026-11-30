

## Where things are (unchanged)
- Work Order (read in full): /srv/CRM/wo/CRM-ACC-001A/work-orders/CRM-ACC-001A.md . Its full text is also appended at the end of this prompt.
- Platform reference (read-only, authority for every platform name/signature/route/setting; never copy into the worktree): /srv/CRM/wo/CRM-ACC-001A/reference/espocrm/
- Current records (read-only): /srv/CRM/wo/CRM-ACC-001A/reference/records/
- Scratch directory: /srv/CRM/worktrees/.forge-scratch/CRM-ACC-001A
- Unit suite, from the worktree: CRM_PLATFORM_REFERENCE=/srv/CRM/wo/CRM-ACC-001A/reference/espocrm PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests/unit
- Leave no bytecode, cache or scratch file in the worktree. No network/Docker/browser/EspoCRM for you; install nothing. State plainly what you did not execute. Public repository: no secret, host address, personal or firm data.
- Boundary: Work Order section 4 only (custom/Espo/Custom/, client/custom/, config/, scripts/, tests/, docs/, load/examples/role-map.example.json, README.md). Hiding is never the control: every server refusal stays and is tested by direct request. The WIP handler file stays byte-identical.
- The browser command deploys custom/Espo/Custom and client/custom/src only; a client file elsewhere is not deployed by it.
- The gate will run again on a new lab run: the unit suite (0 skipped), the browser command twice with identical per-step verdicts and all steps passing, `verify`. Keep host-side code small and direct; list changed files that execute on the host. For the browser parts of A1, A2, A10, A15, A16, A18, A19 say whether your expectations and journeys exercise them (including a step proving the WIP item is absent for both types, a "different host name" step for the Admin entry if the runner can do it safely, a step where the creator saves an edit on the enquiry, and enquiry deletion not offered and refused by direct request for both types, with the server refusal for the administrator too).

## Final report requirements
- The report MUST END with exactly one line: `GATE-READY: yes` or `GATE-READY: no` (yes = everything the running application and the browser assurance command need is in place and the unit suite passes).
- Include suite counts, every changed existing test line (cumulative since the base), changed files that execute on the host, platform citations, the `UNFINISHED:` list, and what you did not execute.
