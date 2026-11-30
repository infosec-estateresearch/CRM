

## Where things are
- Work Order (READ IT FIRST, in full): /srv/CRM/wo/CRM-ACC-001A/work-orders/CRM-ACC-001A.md . Its full text follows at the end of this prompt.
- Platform reference (read-only, authority for every platform name/signature/route/setting; never copy into the worktree): /srv/CRM/wo/CRM-ACC-001A/reference/espocrm/
- Current records (read-only): /srv/CRM/wo/CRM-ACC-001A/reference/records/
- Scratch directory (shared; notes allowed): /srv/CRM/worktrees/.forge-scratch/CRM-ACC-001A
- Unit suite, from the worktree (set the variable inline; PHP at /usr/bin/php; baseline 811 tests OK):
  CRM_PLATFORM_REFERENCE=/srv/CRM/wo/CRM-ACC-001A/reference/espocrm PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests/unit
- Leave no bytecode, cache or scratch file in the worktree. No network, Docker, browser or EspoCRM runtime exists for you; install nothing. State plainly what you did not execute.
- Public repository: no secret, credential, host address, personal/customer/firm data, exploit detail in anything you write.

## Recommended order of work (design is yours)
1. Roles and settings (items 1, 2, 11, 14): config/access/roles.json, dashboards.json, settings, release settings, role-map example, README sentence.
2. Screens (items 3, 12, 13, 15, 16).
3. Browser assurance command's two account kinds (Administrator, User), expectations, journeys including a new Admin-section journey (tests/browser/*, scripts/browser_assurance.py).
4. Remaining tests and documentation (list every changed existing test line in your report).

Files that mention the old role names or old browser account kinds (verify each): config/access/roles.json, config/access/dashboards.json, load/examples/role-map.example.json, README.md, docs/ACCESS.md, docs/ACTIVITIES.md, docs/BUILD.md, docs/ENQUIRIES.md, docs/IDENTITY-INTEGRITY.md, tests/acceptance/, tests/browser/accounts.json, tests/browser/expectations.json, tests/load/test_load.py, tests/unit/access_policy.py, tests/unit/activity_policy.py, tests/unit/test_activities.py, tests/unit/test_browser_assurance.py, tests/unit/test_identity.py, tests/unit/test_provision.py, tests/unit/fixtures/access_bad_*.json.

Observed facts (verify; they add no requirement):
- config/settings.json is applied by scripts/provision_access.py; config/release-settings.json is applied and read back by scripts/deploy_release.sh (apply_release_settings) and applied by the browser command.
- scripts/browser_assurance.py sets adminPanelIframeDisabled itself in its own stack (after release settings). While that override stays, a browser run cannot show whether the product's own configuration removes the frame (item 14, A18). Make the product configuration set it, make the configuration check cover it, and consider removing the command's own override so the run observes the product setting.
- Item 12: custom/Espo/Custom/Resources/metadata/clientDefs/Account.json and client/custom/src/handlers/account-open-wip.js (the handler file stays byte-identical to the base).
- The browser command deploys custom/Espo/Custom and client/custom/src; a client file elsewhere under client/custom/ is not deployed by it - check the release scripts and the command together if you add one.

## The operator runtime gate (facts, not extra requirements)
The Orchestrator will run your UNCOMMITTED worktree as plain files on a disposable lab. It first checks the delivery boundary (custom/Espo/Custom/, client/custom/, config/, scripts/, tests/, docs/, load/examples/role-map.example.json, README.md; any change outside fails the gate unrun) and reads every changed file that would execute on the lab host - keep host-side code small and direct, and LIST in your report the changed files that execute on the host. It then runs: the unit suite as non-root with PHP and the platform reference (any skipped test fails); `python3 scripts/browser_assurance.py run --out DIR` twice with identical per-step verdicts and every step passed; `verify` accepting genuine evidence and rejecting it for another commit; evidence free of credential patterns. Manifest is manifest.json with steps.<step>.verdict. The gate report states, for the browser parts of A1, A2, A10, A15, A16, A18, A19, whether your expectations and journeys exercise them; anything not exercised is unfinished.

## Final report requirements
- Your report MUST END with exactly one line: `GATE-READY: yes` or `GATE-READY: no`. Yes means every change the running application and the browser assurance command need (account kinds, expectations, journeys) is in place and the unit suite passes.
- Include: suite counts before and after, every changed existing test line, the list of changed files that execute on the host, platform citations (file in the reference) for each platform interface relied on, the `UNFINISHED:` list, and what you did not execute.

## Work Order text (verbatim, from the file named above)

