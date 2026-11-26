# Last Pint: Well-Architected review before and after the F01 fix

> Published on purpose by the project author. Everything in it can be found in this public repository; it holds no secrets and the account id is redacted.

- **Before**: run 20261125T133648Z-lp7f, `review-before.md` and `ledger-before/`.
- **After**: run 20261125T165325Z-af01, `review-after.md` and `ledger-after/`. Code at branch `wa-f01-loud-failures`, HEAD `1bd5c7b`. A cosmetic commit `1d7c583` (board message punctuation in src/handlers/workflow.py, one test) landed during the run. It changes no status; workflow.py line numbers after line 154 may be off by one in some rows.
- **The change**: commits `f49eb29` (drill script, STACK_NAME fix), `238df3a` (FAILED needs, simulator DLQ, metrics, alarms) and `1bd5c7b` (drill warning). 13 files, +711/-33.
- Both runs used the `aws-well-architected-review` skill in FULL mode: 216 BPs, 6 Cloud Workloads pillars, workload "Last Pint", criticality standard, lens General. Both read every BP page with a web-fetch tool, because `aws___read_documentation` was not available. The after run read all 216 pages fresh and copied no rows from the first run.

## Read this first

96 of 216 BPs have a different status or risk in the after run. **Only 24 of those moves come from the change.** The other 72 come from a second reviewer run judging the same, unchanged code differently. Most of those 72 are risk re-ratings, mostly Low to Medium. The after run used parallel worker agents and applied the skill's risk anchors more strictly (for example "no backup = Impact Severe" and "shared credential = Critical"). So the raw totals below mix two effects. The change-only section separates them.

## 1. F01 best practices (from the first run's finding F01, plus REL05-BP04 from F04)

| BP | Before | After | After evidence (file:line) | Moved because of the change? |
| --- | --- | --- | --- | --- |
| REL11-BP01 | Not Implemented / High | Partially Implemented / Medium | template.yaml:344-493 (6 alarms); src/lastpint/metrics.py:1-39 | Yes. The old top gap. Still no canary, dashboard, tracing or business KPI. |
| REL06-BP03 | Not Implemented / Medium | Partially Implemented / Medium | template.yaml:344-493 (Alarm and OK actions); :329-335 (email only if AlertEmail set) | Yes, status. Risk stays Medium: alerts reach nobody unless AlertEmail is set. |
| REL11-BP06 | Not Implemented / Medium | Partially Implemented / Medium | template.yaml:26-28, :329-335, :344-493; docs/ALARMS.md:47-48 | Yes, status. Risk stays Medium for the same AlertEmail reason. |
| SEC04-BP02 | Not Implemented / Medium | Partially Implemented / Medium | template.yaml:376-432; src/lastpint/metrics.py:1-39 | Yes, status. Still no dashboard and no security metric. |
| PERF01-BP04 | Not Implemented / Medium | Partially Implemented / Medium | template.yaml:344-493; docs/ALARMS.md:11-18 | Yes, status. Still no latency or 429 alarm. |
| PERF03-BP03 | Not Implemented / Medium | Partially Implemented / Medium | template.yaml:344-493 (none on AWS/DynamoDB); src/lastpint/metrics.py:1-39 | Yes, status. Still no DynamoDB metric or alarm. |
| REL05-BP04 | Partially Implemented / Medium | Implemented | template.yaml:184-192 (DLQ, max age 300 s), :434-453 (DLQ alarm) | Yes. Gap closed. |
| REL07-BP02 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:233-237, :329-335, :344-493; docs/ALARMS.md:11-38 | No. Got worse in risk. The after run rated it on "no automated response" and "alerts optional", which the change did not address. |
| OPS06-BP01 | Partially Implemented / Medium | Partially Implemented / Medium | docs/ALARMS.md:11-18, :85-86; template.yaml:329-335 | No change. Each alarm now has a documented response, but the row hit the anti-pattern "a burst of notifications for a single underlying problem" (one fault fires two alarms). |

Summary for F01: 7 of 9 BPs improved in status. Only REL11-BP01 dropped in risk (High to Medium), and only REL05-BP04 closed fully. REL07-BP02 got worse in risk. OPS06-BP01 did not move. The finding "failures are silent" is fixed. The new top Operational gap is "alarms email nobody by default and nothing acts on them" (after-run F03, Medium).

## 2. Other BPs that moved because of the change (17)

| BP | Before | After | After evidence (file:line) |
| --- | --- | --- | --- |
| OPS05-BP02 | Cannot Determine | Partially Implemented / Low | docs/ALARMS.md:11-18, :53-79; template.yaml:348-481 |
| OPS05-BP04 | Cannot Determine | Partially Implemented / Medium | tests/test_failure_path.py:73-250; docs/ALARMS.md:53-79 |
| OPS06-BP03 | Cannot Determine | Partially Implemented / Low | template.yaml:329-335; docs/ALARMS.md:11-18 |
| PERF02-BP02 | Partially Implemented / Medium | Partially Implemented / Low | template.yaml:376-412; src/lastpint/metrics.py:1-39 |
| PERF04-BP07 | Not Implemented / Low | Partially Implemented / Low | template.yaml:414-432 |
| PERF05-BP05 | Cannot Determine | Partially Implemented / Low | docs/ALARMS.md:11-18, :81-91 |
| REL01-BP04 | Not Implemented / Low | Partially Implemented / Medium | template.yaml:376-412, :455-473; docs/ALARMS.md:11-18 |
| REL04-BP02 | Partially Implemented / Low | Implemented | src/handlers/api.py:209-224; template.yaml:211-316 |
| REL06-BP04 | Not Implemented / Low | Partially Implemented / Medium | docs/ALARMS.md:11-18, :83-84; template.yaml:344-493 |
| REL06-BP06 | Cannot Determine | Partially Implemented / Low | src/lastpint/metrics.py:1-39; tests/test_failure_path.py:242-250; docs/ALARMS.md:81-91 |
| REL08-BP03 | Not Implemented / Low | Partially Implemented / Medium | scripts/drill.sh:1-74; docs/ALARMS.md:53-79, :81-91 |
| REL12-BP01 | Not Implemented / Low | Partially Implemented / Medium | docs/ALARMS.md:11-18, :26-38; template.yaml:200-208 |
| REL12-BP04 | Not Implemented / Low | Partially Implemented / Medium | scripts/drill.sh:1-74; docs/ALARMS.md:53-79 |
| REL13-BP03 | Not Implemented / Low | Partially Implemented / Medium | README.md:69; scripts/drill.sh:1-74 |
| SEC01-BP01 | Cannot Determine | Partially Implemented / Low | scripts/deploy.sh:5-9; scripts/drill.sh:17-27; docs/ALARMS.md:73-74 |
| SEC10-BP03 | Cannot Determine | Partially Implemented / Medium | docs/ALARMS.md:11-18, :53-79 |
| SEC10-BP04 | Cannot Determine | Partially Implemented / Medium | scripts/drill.sh:1-74; docs/ALARMS.md:66-79 |

Note: several of these went from Not Implemented / Low to Partially Implemented / Medium. The status got better because drills, runbooks and alarms now exist. The risk label went up because the after run rated the remaining gap (manual, not scheduled, not in a pipeline) as Moderate impact.

## 3. BPs that changed for other reasons (71)

The code behind these did not change, or the change is not what the row's reason is about. They reflect the second reviewer run, not the fix. 34 are risk-only re-ratings with the same status (33 up, 1 down); 37 changed status.

| BP | Before | After | After evidence (file:line) | Why it moved |
| --- | --- | --- | --- | --- |
| COST01-BP04 | Partially Implemented / Low | Cannot Determine | docs/MODEL_CHOICE.md:6,35-64 | Judged a people process |
| COST02-BP02 | Implemented | Partially Implemented / Low | docs/COST_AND_LIMITS.md:8-20 | No recurring cost-per-need tracking |
| COST04-BP01 | Partially Implemented / Low | Not Applicable | template.yaml:87-99 | No shared network parts |
| COST04-BP03 | Partially Implemented / Low | Implemented | template.yaml:87-99, :496-509 | Re-judged |
| COST06-BP04 | Not Applicable | Cannot Determine | template.yaml (no tags) | Org-level, outside repo |
| COST07-BP03 | Not Applicable | Implemented | docs/MODEL_CHOICE.md:3,35-41,68 | Bedrock model treated as third-party |
| COST08-BP01 | Partially Implemented / Low | Implemented | docs/COST_AND_LIMITS.md:8-20, :30-52 | Re-judged |
| COST09-BP02 | Partially Implemented / Low | Cannot Determine | docs/MODEL_CHOICE.md; eval/ | Ongoing review not visible |
| OPS01-BP02 | Partially Implemented / Low | Not Implemented / Medium | repo grep: no canary or RUM | Stricter (worse) |
| OPS01-BP04 | Not Implemented / Medium | Not Implemented / Low | template.yaml:101-198 (no Tracing) | Risk re-rated down |
| OPS02-BP01 | Partially Implemented / Low | Not Implemented / Medium | src/lastpint/metrics.py:1-11 | Failure counters are not KPIs (worse) |
| OPS02-BP02 | Partially Implemented / Low | Not Implemented / Medium | template.yaml (no dashboard) | Stricter (worse) |
| OPS03-BP02 | Partially Implemented / Low | Partially Implemented / Medium | tests/test_failure_path.py:73-250; scripts/deploy.sh:10-24 | Tests exist but do not gate deploys |
| OPS03-BP04 | Not Implemented / Low | Partially Implemented / Low | scripts/deploy.sh:1-26 | Scripted deploy credited |
| OPS03-BP05 | Implemented | Not Applicable | template.yaml:44-48 | No patchable hosts |
| OPS04-BP02 | Partially Implemented / Low | Not Implemented / Medium | scripts/deploy.sh:10-24 | Stricter (worse) |
| OPS04-BP03 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:54-55; src/lastpint/bedrock.py:45-55 | Risk re-rated up |
| PERF03-BP02 | Partially Implemented / Low | Partially Implemented / High | template.yaml:70-84 (no PITR) | No-backup anchor (Severe) |
| PERF03-BP05 | Partially Implemented / Low | Implemented | src/lastpint/pool.py:22; src/handlers/api.py:57 | Re-judged |
| PERF04-BP05 | Implemented | Not Applicable | template.yaml:87-99 | Re-judged |
| REL01-BP01 | Partially Implemented / Low | Partially Implemented / Medium | docs/COST_AND_LIMITS.md:41,46-47 | Risk re-rated up |
| REL01-BP03 | Implemented | Partially Implemented / Low | template.yaml:106; src/lastpint/bedrock.py:30 | Bedrock chain can exceed the 29 s Lambda (pre-existing) |
| REL01-BP05 | Not Applicable | Cannot Determine | template.yaml (no quota resources) | Re-judged |
| REL02-BP01 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:87-99 | Risk re-rated up |
| REL03-BP02 | Not Applicable | Implemented | src/lastpint/*.py; scripts/deploy.sh:1-26 | Re-judged |
| REL04-BP04 | Partially Implemented / Low | Partially Implemented / Medium | src/handlers/api.py:199-206 | Risk re-rated up |
| REL05-BP05 | Partially Implemented / Low | Partially Implemented / Medium | src/lastpint/bedrock.py:30,41-56 | Risk re-rated up |
| REL06-BP02 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:200-208; src/handlers/workflow.py:38 | Risk re-rated up |
| REL06-BP07 | Partially Implemented / Low | Not Implemented / Low | repo grep: no X-Ray | Stricter (worse) |
| REL07-BP01 | Partially Implemented / Low | Partially Implemented / Medium | scripts/deploy.sh:1-26 | Risk re-rated up |
| REL07-BP04 | Partially Implemented / Low | Partially Implemented / Medium | scripts/race_test.py:1-30 | Risk re-rated up |
| REL08-BP01 | Partially Implemented / Low | Partially Implemented / Medium | README.md:61-74; scripts/deploy.sh:1-26 | Risk re-rated up |
| REL08-BP04 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml (no AutoPublishAlias); scripts/deploy.sh:19-24 | Risk re-rated up |
| REL09-BP01 | Partially Implemented / Low | Partially Implemented / High | template.yaml:68-84 | No-backup anchor (Severe) |
| REL09-BP04 | Not Implemented / Low | Not Implemented / Medium | template.yaml:68-84 | Risk re-rated up |
| REL10-BP03 | Partially Implemented / Medium | Not Applicable | template.yaml:68-84, :211-223 | Re-judged (better); shared Lambda concurrency not flagged this time |
| REL11-BP03 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:233-237; docs/ALARMS.md:81-91 | Risk re-rated up; no auto-remediation |
| REL11-BP04 | Not Applicable | Implemented | template.yaml:233-237; src/lastpint/bedrock.py:30-55 | Re-judged |
| REL11-BP07 | Not Applicable | Not Implemented / Low | README.md, docs/ (no SLA/SLO) | Stricter (worse) |
| REL12-BP03 | Partially Implemented / Low | Partially Implemented / Medium | scripts/race_test.py; src/lastpint/config.py:1-65 | Risk re-rated up |
| REL13-BP01 | Not Implemented / Low | Not Implemented / Medium | repo grep: no RTO/RPO | Risk re-rated up |
| REL13-BP02 | Partially Implemented / Low | Partially Implemented / High | template.yaml:68-84 | No-backup anchor (Severe) |
| REL13-BP05 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:233-245 | Risk re-rated up |
| SEC01-BP02 | Partially Implemented / Low | Cannot Determine | template.yaml (no Config/Security Hub) | Judged account-level |
| SEC01-BP03 | Partially Implemented / Low | Partially Implemented / Medium | src/lastpint/ai.py:86 | Risk re-rated up |
| SEC01-BP05 | Partially Implemented / Low | Partially Implemented / Medium | scripts/deploy.sh:10-24; scripts/drill.sh:55 | Risk re-rated up; also notes drills edit IAM by CLI |
| SEC01-BP06 | Partially Implemented / Low | Partially Implemented / Medium | docs/COST_AND_LIMITS.md:3-52 | Risk re-rated up |
| SEC02-BP01 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:111-198; src/handlers/api.py:168 | Risk re-rated up |
| SEC02-BP03 | Partially Implemented / Medium | Partially Implemented / Critical | template.yaml:21-25, :62; scripts/deploy.sh:2,17 | Shared-credential anchor (Severe + High) |
| SEC02-BP04 | Not Implemented / Medium | Partially Implemented / Medium | template.yaml:111-198; src/handlers/api.py:168 | IAM machine identity credited |
| SEC02-BP05 | Cannot Determine | Partially Implemented / Critical | template.yaml:21-25 | Shared-credential anchor |
| SEC03-BP01 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:112, :158, :167, :194 | Risk re-rated up |
| SEC05-BP02 | Partially Implemented / Low | Not Applicable | template.yaml (no VPC) | Re-judged |
| SEC05-BP03 | Not Implemented / Medium | Partially Implemented / Medium | template.yaml:87-99; src/handlers/api.py:103-109 | Throttles credited |
| SEC05-BP04 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:90-99; scripts/deploy.sh:19-24 | Risk re-rated up |
| SEC06-BP02 | Partially Implemented / Low | Implemented | template.yaml:46-48 | Managed runtime credited |
| SEC06-BP05 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:46-48 | Risk re-rated up |
| SEC07-BP01 | Partially Implemented / Low | Not Implemented / Medium | repo grep: no classification; src/lastpint/pool.py:25 | Stricter (worse) |
| SEC07-BP02 | Partially Implemented / Low | Partially Implemented / Medium | template.yaml:68-84; src/handlers/workflow.py:144 | Risk re-rated up |
| SEC07-BP03 | Cannot Determine | Not Implemented / Low | repo grep: no Macie or data protection policy | Stricter |
| SEC07-BP04 | Implemented | Partially Implemented / Medium | src/lastpint/config.py:55; template.yaml:68-84 | No backups in the lifecycle (worse) |
| SEC08-BP03 | Partially Implemented / Low | Partially Implemented / High | template.yaml:68-84; scripts/deploy.sh:1-26 | No-backup anchor (Severe) |
| SEC08-BP04 | Partially Implemented / Low | Partially Implemented / High | template.yaml:68-84, :112 | No-backup anchor (Severe) |
| SEC09-BP01 | Implemented | Not Applicable | template.yaml:87-99 (no own certificates) | Re-judged |
| SEC09-BP03 | Partially Implemented / Low | Partially Implemented / Critical | src/handlers/api.py:168; src/lastpint/web/index.html:71,114 | Shared-credential anchor |
| SEC11-BP02 | Partially Implemented / Low | Partially Implemented / Medium | src/handlers/api.py:43-51, :170-180 | Risk re-rated up |
| SEC11-BP03 | Partially Implemented / Low | Partially Implemented / Medium | tests/test_failure_path.py:73-250; scripts/deploy.sh:1-26 | Tests exist but no pipeline |
| SUS01-BP03 | Partially Implemented / Low | Cannot Determine | README.md:63; src/lastpint/config.py:18 | Re-judged |
| SUS02-BP01 | Partially Implemented / Low | Implemented | template.yaml:68-84, :102-198 | Re-judged |
| SUS02-BP02 | Implemented | Partially Implemented / Low | README.md:69; scripts/deploy.sh:1-26 | Test stacks not torn down |
| SUS04-BP03 | Implemented | Partially Implemented / Low | src/lastpint/web/board.html:249-253 | 2 s polling loads the full partition |

## 4. Totals before and after

### Status distribution (216 BPs)
| Status | Before | After |
| --- | --- | --- |
| Implemented | 43 | 45 |
| Partially Implemented | 100 | 110 |
| Not Implemented | 26 | 18 |
| Not Applicable | 21 | 21 |
| Cannot Determine | 26 | 22 |

### Risk of gap rows
| Risk | Before | After |
| --- | --- | --- |
| Critical | 0 | 3 |
| High | 2 | 6 |
| Medium | 27 | 65 |
| Low | 97 | 54 |

Change-only view (the 24 moves in sections 1 and 2): 13 BPs went from Not Implemented to Partially Implemented, 8 from Cannot Determine to Partially Implemented, 2 from Partially Implemented to Implemented, and 1 dropped a risk level. One High row (REL11-BP01) went away. No change-driven move made a status worse. The new Critical and the extra High rows all come from section 3 (the shared create key and the missing table backup), and that code is the same in both runs.

### Findings by severity
| Severity | Before | After |
| --- | --- | --- |
| Critical | 0 | 1 (F01 shared create key) |
| High | 2 (F01 failures silent, F02 no backup) | 1 (F02 no backup) |
| Medium | 7 | 8 |
| Low | 10 | 5 |
| Total | 19 | 15 |

The finding "failures are silent" (before F01, High) is gone. Its leftovers are the new F03 (Medium). The after run grouped Low rows into fewer, larger findings, so the Low count is not a like-for-like comparison.

### Maturity (1-5)
| Pillar | Before | After | Why |
| --- | --- | --- | --- |
| Operational Excellence | 2 | 2 | Alarms, runbook table and drills added, but no pipeline, KPI or dashboard, and alerts are optional |
| Security | 3 | 2 | Not from the change. The after run rated the unchanged shared create key Critical |
| Reliability | 2 | 3 | Failures are now detected, end FAILED and alarm; DLQ added; drills tested. Backup still missing |
| Performance Efficiency | 3 | 3 | No change |
| Cost Optimization | 3 | 3 | No change; alarm cost written down |
| Sustainability | 3 | 3 | No change |
| **Overall** | **2** | **2** | Reliability is better, but one Critical and one High finding are still open |

## 5. New findings about the change itself

1. **Alarms email nobody by default (Medium).** `AlertEmail` defaults to "" and the SNS subscription and the budget are created only when it is set (template.yaml:26-31, :42, :329-335, :498). Someone must also click the SNS confirmation link. Raised in OPS06-BP01, REL06-BP03, REL11-BP06, PERF01-BP04 and REL07-BP02. Fix: fail the deploy for live stacks when it is empty.
2. **One fault fires two alarms (Medium).** A workflow crash raises both `workflow-failed` and `lambda-errors` (docs/ALARMS.md:85-86). OPS06-BP01 matched the anti-pattern "a burst of notifications for a single underlying problem". All alarms also fire on 1 of 1 data points at threshold 1 (template.yaml:351-355 and the same block in each alarm), so they can be noisy. Fix: one composite alarm for email, keep the single alarms for the console.
3. **Nothing acts on an alarm (Medium).** Alarm actions are SNS only. If `RecordFailure` itself fails, the need stays OPEN on the board (docs/ALARMS.md:83-84; `Finish` and `RecordFailure` have Retry but no Catch, template.yaml:295-312). The DLQ must be read and purged by hand, and its alarm stays on until then (template.yaml:437-441). Raised in REL06-BP04, REL11-BP03, REL13-BP05 and OPS06-BP02.
4. **SNS topic is not KMS-encrypted (not rated a gap in this run; Low observation).** template.yaml:321-327 and docs/ALARMS.md:90-91 explain why: CloudWatch alarms cannot publish to a topic that uses the AWS managed SNS key, a customer managed key costs about $1/month, and alerts carry alarm names and counts only. SEC08-BP02 was judged Implemented because the unencrypted store is listed with its reason. The topic also has no explicit topic policy that limits publishers with `aws:SourceAccount` and `aws:SourceArn`. If donor data ever goes into an alert, add a customer managed key with a key policy for `cloudwatch.amazonaws.com`.
5. **Alarm cost of about $1.20/month (not a gap; Low observation).** docs/COST_AND_LIMITS.md:21-26 states 6 alarms read 12 metrics at $0.10 each. COST06-BP01 cites it as part of a good cost model. Side effect: the $5 budget's first alert fires at 50% actual ($2.50), and the alarms alone now use about half of that. Custom `LastPint` metrics add cost only in hours when a failure is counted.
6. **Drills change IAM by hand in the same account as the live stack (Low).** scripts/drill.sh:55 adds an explicit Deny with the AWS CLI on the role of a live or test stack, using the current profile. The command-line `STACK_NAME` fix lowers the risk of hitting the live stack, but test and live stacks still share one account (SEC01-BP01, SEC01-BP05). A removed Deny was seen applying for 6+ minutes (docs/ALARMS.md:76-79).
7. **Bedrock timeouts still exceed the Lambda timeout (Medium, pre-existing).** bedrock.py:30 allows 20 s reads x 2 attempts x 2 models against a 29-30 s Lambda (REL05-BP05, REL01-BP03). After the change, this ends as a FAILED need plus an alarm instead of a silent stop. That is better, but the request still fails.

## 6. Honest limits of this comparison

- Two separate reviewer runs judged the same rubric. Even on unchanged code they disagree on 71 BPs. Treat single-BP moves outside sections 1 and 2 as noise, not as progress or regression.
- Both runs used a web-fetch tool. Page lengths were not reported, so read proof rests on the two verbatim quotes per row and a 15-page spot-check (15 of 15 passed in the after run).
- No AWS API calls were made. Nothing was checked against the deployed stack: whether `AlertEmail` is set or confirmed in the live account is unknown.
