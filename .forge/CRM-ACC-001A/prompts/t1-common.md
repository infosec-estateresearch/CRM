# Independent review - Work Order CRM-ACC-001A

You review one candidate commit. Assess independently.

- Worktree (read it; do not modify tracked files): /srv/CRM/worktrees/CRM-ACC-001A
- Candidate commit: 73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c (the worktree is exactly this commit)
- Base commit: 4073b54526c4ba03bb359e48357e5680f6bed87e (compare with `git diff 4073b54526c4ba03bb359e48357e5680f6bed87e 73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c`)
- Scratch directory (shared by the reviewers of this round; write scratch copies or notes only here): /srv/CRM/worktrees/.forge-scratch/CRM-ACC-001A
- Work Order (read in full; its text is also appended below): /srv/CRM/wo/CRM-ACC-001A/work-orders/CRM-ACC-001A.md
- Platform reference (read-only authority for every platform name, signature, route and setting; never copy it into the worktree): /srv/CRM/wo/CRM-ACC-001A/reference/espocrm/
- Current records (read-only): /srv/CRM/wo/CRM-ACC-001A/reference/records/
- Unit suite, from a copy or the worktree, with the variable set inline (PHP is at /usr/bin/php): `CRM_PLATFORM_REFERENCE=/srv/CRM/wo/CRM-ACC-001A/reference/espocrm PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests/unit`
- You have no network, Docker, browser or EspoCRM runtime. Install nothing. State plainly what you did not execute. Behaviour that needs a browser or live runtime is proved by the operator, not by you; never report it as passed.
- Leave no bytecode or cache in the worktree (use PYTHONDONTWRITEBYTECODE and -B). Run mutation or scratch experiments only on a copy under the scratch directory. Keep file removals out of your check commands (a compound command that deletes can be denied and cost the check); leave your scratch files.
- The repository is public: put no secret, host address, personal or firm data in your report.

## Independence (binding)
Do not read or rely on: delivery records under `.forge/`, statuses, verdicts or findings in older Work Order files, documents, product records or code comments, the Git history of earlier reviews, or another specialist's output or scratch files (including any other file in the scratch directory that you did not write). Form your own view from the Work Order, the candidate and the platform reference only.

## Governing approval (binding, verbatim; it governs the Work Order text)
Wording in the Work Order that says it is for approval or not yet in force predates this approval and is superseded and is not a finding. Items 4 to 10 and 17, the firm branches related panel and the other exclusions of Work Order section 4 are not work for this order and not findings against it. The lines of the approval addressed to the Orchestrator (withdrawing the earlier order, preparing other orders, assigning the branches panel, entry gates and dispatch) are not specialist work.

