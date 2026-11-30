

## Report format (binding)
A report is complete only when it covers every verification assigned to your role below, on exactly this candidate, and says what was not executed. Finish with exactly one verdict line: `VERDICT: PASS`, `VERDICT: FINDINGS` or (Tester only, see below) `VERDICT: INCONCLUSIVE`, followed by `CANDIDATE: 73abcc6b07d6cc0d589d5aac6d26fb099c22aa2c`. List each finding with a short stable key, severity, file/line and evidence. A finding is **blocking** if it names the acceptance criterion or item of Work Order section 3 it shows unmet, or is a material security or identity-integrity finding (even if no criterion anticipated it); anything else is advisory. Do not mark a criterion as met on the strength of the Engineer's report or the tests' names: check the code and, where you can, run it.

Platform fidelity (Work Order section 6, binding): every platform interface, class, signature, metadata key, route, setting, selector and screen element relied on must be cited by file from the platform reference, and you check each there. Where the order adds or changes server code, the test that loads every custom class against the reference with PHP and CRM_PLATFORM_REFERENCE set must run unskipped; a skip is a blocking finding.

## Work Order text (verbatim)

