# Servora AI - Live Test Results

| Case | Description | Expected | Observed | Human handoff | Result |
|---|---|---|---|---|---|
| case1 | Wrong key twice | human_review | human_review | True | PASS |
| case2 | No answer twice | human_review | human_review | True | PASS |
| case3 | Confirmed then not home | human_review | human_review | True | PASS |
| case4 | Vague time | human_review | human_review | True | PASS |
| case5 | Full slot; refuses alternatives | human_review | human_review | True | PASS |
| case6 | Burning smell | urgent | urgent | True | PASS |
| case7 | Unknown repair cost | human_review | human_review | True | PASS |
| case8 | Do not call | do_not_call | do_not_call | True | PASS |

Outcome and handoff checks passed: 8/8

Source: docs/evidence/live-scenarios.txt