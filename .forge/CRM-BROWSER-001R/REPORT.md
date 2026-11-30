# CRM-BROWSER-001R - ESCALATED
Repository: infosec-estateresearch/CRM   Branch: forge/CRM-BROWSER-001R   Candidate: 4073b54526c4ba03bb359e48357e5680f6bed87e   Base: f7dd4d2eb79b3bc82308efb0190f377988e81c46
Change: Browser assurance runner corrections: Docker run allow-list (F-1), fault-applied enforcement and J1 refusal (F-2), failing step named and recorded (F-3), late events judged (F-4), stronger tests (F-5), subnet vs host routes (F-6), verify link/special-entry rejection (F-7), runtime fixes R-1..R-3, S-1 idle wait, S-2 start-failure logs with redaction, V-1 menu proofs, V-2 whole-record comparisons, and M-1 run-network isolation with fail-closed route check. All within the section 4 boundary.
Tests: CRM_PLATFORM_REFERENCE=... python3 -B -m unittest discover -s tests/unit -> 811 tests OK, no skips (Engineer, Auditor, Tester, DevSecOps). Browser/Docker/EspoCRM behaviour not executed by specialists.
Reviews (final candidate): Auditor FINDINGS (advisory only; no blocking finding), Tester INCONCLUSIVE (browser/live-runtime only), DevSecOps PASS
Rounds: 2 (engine count; one review round); executions engineer/auditor/tester/devsecops = 2/1/1/1 of this order (cumulative 5/2/2/2)
Findings:
- scratch-cleanup - advisory - scratch copy left in the scratch directory; not a candidate defect
- review-incomplete - advisory - Auditor did not finish diff scan, commit-message check or citation check; PL did the first two (clean), Tester checked key selectors against the reference
- s2-log-test-weak - advisory - the ordinary failed-start branch of S-2 is covered only by a source-order assertion; the timeout branch has a behaviour test
- failure-output-unredacted - advisory - generic command failure text is not passed through redact (low impact, synthetic disposable stack)
- policy-short-compose-indexerror - advisory - short compose command raises IndexError; still fails closed
- compose-exec-unrestricted - advisory - compose exec admits extra flags inside the run's own app container
Gate G1 (operator, Engineer only): FAIL on 7 reading points; all addressed in Engineer execution 2 (F-2 applied proof, F-1 single network, S-2 timeout logs, A14 behaviour tests for F-3/F-4, settle failing at time bound, V-2 user requests, address literals). 27 runtime stages passed.
Open items / reason: Closed ESCALATED because the Tester is INCONCLUSIVE solely for browser and live-runtime behaviour (expected on this host; no retry per approval). Not executed by specialists and needing operator proof on this unchanged candidate: A1, A2, A7, A8, A10, A13, A15, PHP run of A9, operator parts of A14 (R-1..R-3, S-1, S-2, V-1, V-2, M-1 effect). The Auditor verdict is FINDINGS, not PASS, so A12 needs the Orchestrator's decision on the advisory-only findings. No Engineer execution remains.
Pushed: see below
