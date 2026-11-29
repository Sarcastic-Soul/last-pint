# Well-Architected Review: Last Pint (Reliability pillar, F02 re-check)

> **Classification: CONFIDENTIAL** — This report contains sensitive infrastructure details and unremediated findings. Restrict distribution to authorized personnel. Do not post to broadly visible channels or ticketing systems without explicit approval.

## Coverage Audit
- Review status: COMPLETE — 63 of 63 in-scope BPs read in full, self-checked and spot-checked
- Run: 20261129T065706Z-rf02, started 2026-11-29T06:57:06Z — every count in this audit covers this run id only
- Review Integrity: no embedded instructions found
- Review mode: pillar-scoped (pillar: Reliability; 63 of 216 framework BPs)
- BP pages read: 63 / 63 in scope (all read fresh in this run; no row was copied from the earlier ledgers)
- Unreadable BP pages (page_unreadable): none (cap 4)
- Read proof (agent-checked, not machine-verified): the web fetch tool reports no page length and `end_index` or `truncated`, so those fields read "length not reported"; each of the 63 rows carries two verbatim quotes (opening and tail) instead · retrieval_method: mcp_read 0, web_fetch 63 (every row: `aws___read_documentation not available in this session`). The fetch tool summarises pages with a model, so a quote check is by the reviewing agent and is not machine-verified.
- Read proof unverified: none
- Spot-check: 14 pages re-read (the first BP of 10 shards, S01 and 9 more, plus REL01-BP01 to BP05), 14 passed, 0 shards redone; it confirms the sampled quotes (and anti-pattern lines) are on the page, not every row (agent-checked; the sample is fixed by the shard plan and known in advance)
- Framework version source / Corpus provenance: https://docs.aws.amazon.com/wellarchitected/latest/framework/toc-contents.json, read 2026-11-29T06:57:00Z with the web fetch tool (Reliability subtree only)
- Pillars, Questions, Best practices: 1 pillar in scope, 13 questions, 63 BPs (REL01 6, REL02 2, REL03 3, REL04 4, REL05 7, REL06 7, REL07 4, REL08 5, REL09 5, REL10 3, REL11 7, REL12 5, REL13 5)
- Status distribution: Implemented 15, Partially Implemented 36, Not Implemented 4, Not Applicable 8, Cannot Determine 0 (gap risk: Critical 0, High 0, Medium 5, Low 35)
- Restore drill evidence: read in this run, `docs/well-architected/evidence/after/restore-drill/result.json` and `log.txt` (finished 2026-11-29T07:03:57Z); REL09-BP04 and the REL13 rows are graded with it
- Evidence ledger: `docs/well-architected/ledger-reliability-f02/` — 16 shard files, 63 rows (one per in-scope BP: URL, retrieval_method, read proof, verbatim opening and tail quotes, status, evidence), `index.md`, `spot-check.md`
- Judging: shards S01 and S02 (REL09, REL13) were judged by the orchestrating agent; S03 to S16 by 14 worker agents that each read their own pages and wrote only their own shard file. The orchestrator checked the structure of every file. The orchestrator read the earlier ledgers only after judging S01 and S02.

## Executive Summary
- **Date**: 2026-11-29
- **Workload**: Last Pint, a serverless blood-donor and volunteer slot filler (hackathon entry, public demo); branch wa-f01-loud-failures, working tree with uncommitted F02 changes on top of HEAD 87bf0eb
- **Business Criticality**: standard
- **Lens Applied**: General
- **Packages Analyzed**: template.yaml, src/handlers/, src/lastpint/, scripts/ (deploy.sh, drill.sh, restore_drill.py, race_test.py), tests/, e2e/, docs/ (ALARMS, COST_AND_LIMITS, MODEL_CHOICE), README.md, docs/well-architected/evidence/after/restore-drill/
- **Questions Assessed**: 13/13
- **Findings**: 0 Critical, 0 High, 4 Medium, 5 Low
- **Overall Maturity**: 4 (Reliability) — no High or Critical gap remains; the only data store is backed up with a restore proven once; what is left is a deploy gate, a load test, deeper monitoring and one shared Lambda concurrency pool.

The F02 fix works. The table now has continuous backup for 7 days and keeps its data if the stack is deleted (template.yaml:71-77). A drill on the test stack deleted one need's 34 items, restored the table in 262 seconds, found the items identical, and put them back (result.json, log.txt). README.md:52-59 now states a recovery point of about 5 minutes and a recovery time of about 5 minutes. Of the ten REL09 and REL13 rows, nine changed grade. Seven changed because of the F02 change, REL13-BP05 partly, and REL09-BP05 only because this run graded it differently. No REL09 or REL13 gap is above Low any more.

Caution on the score: the earlier full review scored Reliability 3 and listed 26 Partially Implemented/Medium rows. This run gives only 5 Medium rows. Only the F02 rows moved because of code. Most of the other drops are this run grading the same code more lightly for a standard-criticality demo (see "F02 comparison"). Do not read the 3 to 4 jump as all earned by F02.

## Architecture Overview
```plantuml
@startuml
title Last Pint - Reliability view (template.yaml, working tree after the F02 change)
skinparam componentStyle rectangle
left to right direction
actor Coordinator
actor "Donor / volunteer" as Donor
actor Operator
rectangle "AWS account, us-east-1 (one stack, no VPC)" {
  component "HTTP API (throttled)" as API
  component "ApiFunction" as F1
  component "WorkflowFunction" as F2
  component "SimulatorFunction" as F3
  component "Step Functions STANDARD\nRetry + Catch -> FAILED" as SFN
  database "DynamoDB table\non-demand, 3-day TTL\nPITR 7 days, Retain" as DDB
  queue "SQS DLQ (simulator)" as DLQ
  component "6 alarms + composite\n-> SNS email" as ALM
  component "Bedrock (model + fallback)" as BR
  component "SES (hero inboxes)" as SES
}
Coordinator --> API
Donor --> API
API --> F1
F1 --> SFN
F1 --> DDB
SFN --> F2
F2 --> DDB
F2 --> BR
F2 --> SES
F2 --> F3 : async
F3 --> DDB
F3 ..> DLQ : on failure
ALM ..> Operator
DDB ..> DDB : restore_drill.py\nrestore to new table
@enduml
```
One SAM stack in us-east-1, no VPC. An HTTP API with throttling (template.yaml:94-106) calls three Lambda functions (44-63, 109-205). The workflow runs in Step Functions with Retry and Catch ending in a FAILED state (218-323). One DynamoDB table holds all data (67-91): on-demand, items expire after 3 days, point-in-time recovery for 7 days, and `Retain` on delete and replace. Bedrock plans the asks (primary model, fallback model, then rule-based plan), SES emails a few hero inboxes, an SQS dead-letter queue catches failed simulator runs, and six alarms plus one composite alarm email an SNS topic (330-505). There is no pipeline, no tracing, no AWS Backup and no second Region.

## Pillar Scorecard
| Pillar | Score (1-5) | Questions Assessed | Key Strength | Key Gap |
| -------- | ------------- | ------------------- | -------------- | --------- |
| Reliability | 4 | 13/13 | Only data store has 7-day point-in-time recovery, `Retain` and a timed restore (262 s, identical); failures end FAILED and alarm; atomic, repeatable bookings | No deploy gate or tested rollback (R01), no load test (R02), quiet failures unseen (R03), one 10-slot Lambda pool (R04) |

## Per-Question Assessment
| ID | Question | Status | Risk | Key Evidence |
| --- | --- | --- | --- | --- |
| REL01 | Manage service quotas and constraints | Partially Implemented | Low | 1/2/0/3/0; REL01-BP01 |
| REL02 | Plan your network topology | Implemented | - | 1/0/0/1/0; - |
| REL03 | Design your workload service architecture | Partially Implemented | Low | 1/1/0/1/0; REL03-BP03 |
| REL04 | Design interactions in a distributed system to prevent failures | Partially Implemented | Low | 2/1/0/1/0; REL04-BP04 |
| REL05 | Design interactions in a distributed system to mitigate or withstand failures | Partially Implemented | Low | 4/3/0/0/0; REL05-BP02 |
| REL06 | Monitor workload resources | Partially Implemented | Medium | 0/6/1/0/0; REL06-BP01 |
| REL07 | Design your workload to adapt to changes in demand | Partially Implemented | Low | 2/1/1/0/0; REL07-BP01 |
| REL08 | Implement change | Partially Implemented | Medium | 0/5/0/0/0; REL08-BP02 |
| REL09 | Back up data | Partially Implemented | Low | 1/3/1/0/0; REL09-BP01 |
| REL10 | Use fault isolation to protect your workload | Partially Implemented | Medium | 1/1/0/1/0; REL10-BP03 |
| REL11 | Design your workload to withstand component failures | Partially Implemented | Low | 2/4/1/0/0; REL11-BP01 |
| REL12 | Test reliability | Partially Implemented | Medium | 0/5/0/0/0; REL12-BP03 |
| REL13 | Plan for disaster recovery | Partially Implemented | Low | 0/4/0/1/0; REL13-BP01 |

Key Evidence is the BP status count in the order Implemented/Partially/Not Implemented/Not Applicable/Cannot Determine, then the worst BP.

## BP Ledger (compact: every in-scope BP)

**REL01 Manage service quotas and constraints**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL01-BP01 Aware of service quotas and constraints | Partially Implemented | Low |
| REL01-BP02 Manage service quotas across accounts and regions | Not Applicable | - |
| REL01-BP03 Accommodate fixed service quotas and constraints through architecture | Implemented | - |
| REL01-BP04 Monitor and manage quotas | Partially Implemented | Low |
| REL01-BP05 Automate quota management | Not Applicable | - |
| REL01-BP06 Verify that a sufficient gap exists between the current quotas and the maximum usage to accommodate failover | Not Applicable | - |

**REL02 Plan your network topology**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL02-BP01 Use highly available network connectivity for your workload public endpoints | Implemented | - |
| REL02-BP02 Provision redundant connectivity between private networks in the cloud and on-premises environments | Not Applicable | - |

**REL03 Design your workload service architecture**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL03-BP01 Choose how to segment your workload | Implemented | - |
| REL03-BP02 Build services focused on specific business domains and functionality | Not Applicable | - |
| REL03-BP03 Provide service contracts per API | Partially Implemented | Low |

**REL04 Design interactions in a distributed system to prevent failures**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL04-BP01 Identify the kind of distributed systems you depend on | Implemented | - |
| REL04-BP02 Implement loosely coupled dependencies | Implemented | - |
| REL04-BP03 Do constant work | Not Applicable | - |
| REL04-BP04 Make mutating operations idempotent | Partially Implemented | Low |

**REL05 Design interactions in a distributed system to mitigate or withstand failures**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL05-BP01 Implement graceful degradation to transform applicable hard dependencies into soft dependencies | Implemented | - |
| REL05-BP02 Throttle requests | Partially Implemented | Low |
| REL05-BP03 Control and limit retry calls | Implemented | - |
| REL05-BP04 Fail fast and limit queues | Implemented | - |
| REL05-BP05 Set client timeouts | Partially Implemented | Low |
| REL05-BP06 Make systems stateless where possible | Implemented | - |
| REL05-BP07 Implement emergency levers | Partially Implemented | Low |

**REL06 Monitor workload resources**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL06-BP01 Monitor all components for the workload (Generation) | Partially Implemented | Medium |
| REL06-BP02 Define and calculate metrics (Aggregation) | Partially Implemented | Low |
| REL06-BP03 Send notifications with real-time processing and alarming | Partially Implemented | Low |
| REL06-BP04 Automate responses to alarms | Partially Implemented | Low |
| REL06-BP05 Analyze logs | Partially Implemented | Low |
| REL06-BP06 Regularly review monitoring scope and metrics | Partially Implemented | Low |
| REL06-BP07 Monitor end-to-end tracing of requests through your system | Not Implemented | Low |

**REL07 Design your workload to adapt to changes in demand**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL07-BP01 Use automation when obtaining or scaling resources | Partially Implemented | Low |
| REL07-BP02 Obtain resources upon detection of impairment to a workload | Implemented | - |
| REL07-BP03 Obtain resources upon detection that more resources are needed for a workload | Implemented | - |
| REL07-BP04 Load test your workload | Not Implemented | Low |

**REL08 Implement change**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL08-BP01 Use runbooks for standard activities such as deployment | Partially Implemented | Low |
| REL08-BP02 Integrate functional testing as part of your deployment | Partially Implemented | Medium |
| REL08-BP03 Integrate resilience testing as part of your deployment | Partially Implemented | Low |
| REL08-BP04 Deploy using immutable infrastructure | Partially Implemented | Low |
| REL08-BP05 Deploy changes with automation | Partially Implemented | Medium |

**REL09 Back up data**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL09-BP01 Identify and back up all data that needs to be backed up, or reproduce the data from sources | Partially Implemented | Low |
| REL09-BP02 Secure and encrypt backups | Partially Implemented | Low |
| REL09-BP03 Perform data backup automatically | Implemented | - |
| REL09-BP04 Perform periodic recovery of the data to verify backup integrity and processes | Partially Implemented | Low |
| REL09-BP05 Implement cyber resilience for backup data | Not Implemented | Low |

**REL10 Use fault isolation to protect your workload**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL10-BP01 Deploy the workload to multiple locations | Implemented | - |
| REL10-BP02 Automate recovery for components constrained to a single location | Not Applicable | - |
| REL10-BP03 Use bulkhead architectures to limit scope of impact | Partially Implemented | Medium |

**REL11 Design your workload to withstand component failures**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL11-BP01 Monitor all components of the workload to detect failures | Partially Implemented | Low |
| REL11-BP02 Fail over to healthy resources | Partially Implemented | Low |
| REL11-BP03 Automate healing on all layers | Partially Implemented | Low |
| REL11-BP04 Rely on the data plane and not the control plane during recovery | Implemented | - |
| REL11-BP05 Use static stability to prevent bimodal behavior | Implemented | - |
| REL11-BP06 Send notifications when events impact availability | Partially Implemented | Low |
| REL11-BP07 Architect your product to meet availability targets and uptime service level agreements (SLAs) | Not Implemented | Low |

**REL12 Test reliability**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL12-BP01 Use playbooks to investigate failures | Partially Implemented | Low |
| REL12-BP02 Perform post-incident analysis | Partially Implemented | Low |
| REL12-BP03 Test scalability and performance requirements | Partially Implemented | Medium |
| REL12-BP04 Test resilience using chaos engineering | Partially Implemented | Low |
| REL12-BP05 Conduct game days regularly | Partially Implemented | Low |

**REL13 Plan for disaster recovery**

| BP ID | Status | Risk |
| --- | --- | --- |
| REL13-BP01 Define recovery objectives for downtime and data loss | Partially Implemented | Low |
| REL13-BP02 Use defined recovery strategies to meet the recovery objectives | Partially Implemented | Low |
| REL13-BP03 Test disaster recovery implementation to validate the implementation | Partially Implemented | Low |
| REL13-BP04 Manage configuration drift at the DR site or Region | Not Applicable | - |
| REL13-BP05 Automate recovery | Partially Implemented | Low |

Evidence ledger: `docs/well-architected/ledger-reliability-f02/` (16 shard files, `index.md`, `spot-check.md`)


## Critical and High Risk Findings
None. No Reliability gap in this run is rated High or Critical. The earlier High gaps (F02: REL09-BP01, REL09-BP03, REL13-BP02) are closed or reduced to Low by the F02 change; see "F02 comparison".

## Medium Risk Findings

**R01 — Deploys have no test or lint gate and no tested rollback (Medium; Impact Moderate, Likelihood Medium).** BPs REL08-BP02, REL08-BP05 (Medium); REL08-BP01, REL08-BP03, REL08-BP04, REL07-BP01 (Low). REL08-BP02: "A test failure halts or rolls back the deployment, so unverified code cannot reach production." Anti-pattern: "Teams run tests manually outside the pipeline, so results depend on who remembers to run them." REL08-BP05 anti-pattern: "Teams do not lint their infrastructure as code, so known failure patterns reach production." `scripts/deploy.sh:15-28` runs `sam build` and `sam deploy` with no test step; no pipeline file exists. Fix: run pytest and cfn-lint at the top of deploy.sh and stop on failure; later a small GitHub Actions workflow that deploys the test stack first. Effort 2 hours. Services: CloudFormation, SAM.

**R02 — No load test and no performance or availability target (Medium; Impact Moderate, Likelihood Medium).** BPs REL12-BP03 (Medium); REL07-BP04, REL05-BP02, REL11-BP07, REL01-BP01 (Low). REL12-BP03: "Your workload holds its expected behavior under peak load, including sudden spikes and sustained high demand." Anti-pattern: "Teams never exceed expected load, so they never find the breaking point." Only `scripts/race_test.py:1-9,26-27` runs (booking correctness). The API allows 10 requests a second (template.yaml:97-106) while docs/COST_AND_LIMITS.md:47 says the account Lambda limit is 10. Fix: one k6 or hey burst against the test stack, a written target (for example p95 under 1 s, no 5xx), and the point where throttling starts. Effort half a day. Services: API Gateway, Lambda.

**R03 — Monitoring misses quiet failures (Medium; Impact Moderate, Likelihood Medium).** BPs REL06-BP01 (Medium); REL06-BP02, REL06-BP05, REL06-BP06, REL06-BP07, REL11-BP01 (Low). REL06-BP01: "You collect metrics and logs from every tier of the workload, including front end, business logic, and storage." Anti-pattern: "Teams track technical metrics only and ignore the business outcomes the workload supports." Six alarms exist (template.yaml:352-489) but only failure counters (src/lastpint/metrics.py:8-10): no fill-rate metric, no canary, no DynamoDB throttle alarm, no tracing, 7-day logs (:207-215). Fix: one EMF metric for needs finished by status, a DynamoDB ThrottledRequests alarm, one Synthetics canary on GET /. Effort 1 day. Services: CloudWatch, Synthetics.

**R04 — One shared Lambda concurrency pool of 10 and no quota alert (Medium; Impact Moderate, Likelihood Low).** BPs REL10-BP03 (Medium); REL01-BP04 (Low). REL10-BP03: "Your workload runs as multiple independent cells, each serving a subset of requests." Per-need data keys isolate needs (src/lastpint/store.py:3-7), but the three functions share the account pool (template.yaml:43-63 has no `ReservedConcurrentExecutions`; docs/COST_AND_LIMITS.md:47), so slow simulator runs (async calls, workflow.py:158-163) could throttle the API. Fix: ask for a higher Lambda concurrency quota, then reserve a slice for the simulator; alarm when usage nears the quota. Reserving is blocked while the limit is 10. Effort 1 hour plus wait for AWS. Services: Lambda, Service Quotas.

## Low Risk Findings
| ID | Pillar | Title | Recommendation |
| --- | --- | --- | --- |
| R05 | Reliability | Alarms notify but nothing acts; playbooks, drills and emergency levers are thin (REL06-BP03, REL06-BP04, REL11-BP02, REL11-BP03, REL11-BP06, REL13-BP05, REL12-BP01, REL12-BP02, REL12-BP04, REL12-BP05, REL05-BP07) | Write one page of playbooks from the "check first" hints in docs/ALARMS.md; later add an EventBridge rule that marks a stuck OPEN need FAILED; move the emergency switches to a parameter so no redeploy is needed. |
| R06 | Reliability | Bedrock read timeout (20 s, 2 retries, 2 models) outlasts the Lambda (29-30 s), so the model fallback never runs; creating a need twice makes two workflows (REL05-BP05, REL04-BP04) | Read timeout 8 s with one attempt per model; accept an `Idempotency-Key` header on POST /api/needs. |
| R07 | Reliability | F02 leftovers: the restore is proven once but not scheduled; the 5 min RTO comes from one 262 s run; no steps for losing the whole table; no written list of data sources (REL09-BP01, REL09-BP04, REL13-BP01, REL13-BP02, REL13-BP03) | Rerun restore_drill.py before each release and keep each result; write the whole-table steps (restore, point the stack at it or import, copy back); add a data table and one line on why 5 min is enough. |
| R08 | Reliability | Backups have no deletion protection, key policy or alarm on restore and delete calls (REL09-BP02, REL09-BP05) | Add `DeletionProtectionEnabled: true` to the table (one line); a customer-managed key and CloudTrail alarms are optional for demo data. |
| R09 | Reliability | The API has no written contract or version (REL03-BP03) | Add a short OpenAPI file when a second client appears. |

## Cross-Pillar Trade-offs
1. **Reliability vs Cost (REL09-BP03, REL09-BP05):** REL09-BP03 wants "Backups run automatically on a schedule or in response to data changes, without manual action." Point-in-time recovery costs cents a month at this size (docs/COST_AND_LIMITS.md row 18b). Resolution: keep PITR; skip AWS Backup vaults and cross-account copies (REL09-BP05) until the data stops being 3-day demo data.
2. **Reliability vs Operations (REL09-BP01):** `Retain` keeps the table after `sam delete`, so a bad delete cannot lose bookings, but a test stack leaves a table behind that must be deleted by hand (README.md:58-59). Resolution: accept it, and list the leftover table in the teardown steps.

## Prioritize Improvements — Eisenhower Matrix

        HIGH IMPORTANCE
             │
   ┌─────────┼─────────┐
   │  DO     │  PLAN   │
   │  FIRST  │         │
   │         │         │
───┼─────────┼─────────┼───
   │         │         │
   │DELEGATE │  DEFER  │
   │         │         │
   └─────────┼─────────┘
             │
        LOW IMPORTANCE
   LOW EFFORT    HIGH EFFORT

| Quadrant | Action | Findings |
| ---------- | -------- | ---------- |
| **Do First** (High Importance, Low Effort) | Implement immediately | R01, R06, R07 |
| **Plan** (High Importance, High Effort) | Schedule in roadmap, break into phases | R02, R03, R04 |
| **Delegate** (Low Importance, Low Effort) | Batch together, assign to available team member | R08 |
| **Defer** (Low Importance, High Effort) | Revisit in next iteration | R05, R09 |

### Solution Characteristics
- **R01 (Do First)** — SMART goal: within 2 days, `scripts/deploy.sh` runs pytest and cfn-lint and stops on failure. Owner: app developer. Simple: three lines in the existing script. Two-way door: a CI workflow can call the same script later.
- **R06 (Do First)** — SMART goal: within 2 days, Bedrock read timeout is 8 s and POST /api/needs accepts an `Idempotency-Key`, with one unit test each. Owner: app developer.
- **R07 (Do First)** — SMART goal: within 1 week, the restore drill is rerun, its result kept in evidence/, and README holds the whole-table steps and the reason for the 5 min targets. Owner: app developer; the owner agrees the targets. Pattern: the same drill script works for any DynamoDB table.
- **R02, R03, R04 (Plan)** — each gets a SMART goal in the plan below; all use managed services already in the stack.

## Prioritized Remediation Plan

### Quick Wins (< 1 week) — "Do First" quadrant
| Finding | Action | SMART Goal | Owner Suggestion | Effort |
| --------- | -------- | ----------- | ----------------- | -------- |
| R01 | pytest and cfn-lint at the top of deploy.sh | Deploy stops on a failing test within 2 days | App developer | 2 hours |
| R06 | Bedrock read timeout 8 s, one attempt per model; `Idempotency-Key` on create | Both in place with tests within 2 days | App developer | 2 hours |
| R07 | Rerun the drill, keep the result, write whole-table steps and the reason for the RTO and RPO | Done within 1 week | App developer | 3 hours |

### Foundation (1-4 weeks) — "Plan" quadrant
| Finding | Action | Phases | Effort | Dependencies |
| --------- | -------- | -------- | -------- | -------------- |
| R02 | Burst test, written targets, throttle point | 1) k6 script 2) run on test stack 3) record in docs | Half a day | Test stack |
| R03 | Needs-finished metric, DynamoDB alarm, canary | 1) metric 2) alarm 3) canary | 1 day | None |
| R04 | Raise Lambda concurrency quota, reserve for the simulator, quota alarm | 1) request 2) reserve 3) alarm | 1 hour plus wait | AWS approval |

### Strategic (1-3 months) — "Plan" quadrant (complex)
None. A second Region and a deployment pipeline are not needed for a standard-criticality demo.

### Delegate (batch & assign) — "Delegate" quadrant
| Finding | Action | Owner Suggestion | Effort |
| --------- | -------- | ----------------- | -------- |
| R08 | `DeletionProtectionEnabled: true` on the table | Any team member | 30 minutes |

### Deferred — Revisit Next Iteration
- R05: automatic fixes and scheduled game days add upkeep that a one-person demo does not need yet; do the one-page playbook with R07.
- R09: only one client (the shipped pages) calls the API.

## Next Steps
1. Add pytest and cfn-lint to `scripts/deploy.sh` (R01).
2. Rerun `scripts/restore_drill.py` before the next release, keep the result, and write the whole-table steps (R07).
3. Cut the Bedrock read timeout to 8 s and add an `Idempotency-Key` on create (R06).
4. Set `DeletionProtectionEnabled: true` on the table (R08).
5. Commit the F02 working tree and deploy it to the live stack: the evidence README says the change reached `last-pint-test` only.

## F02 comparison (this run against `ledger-after/`, the earlier full review)

F02 in `review-after.md` was "DynamoDB table has no PITR, backup, RPO or restore test (High)". The table shows the Reliability rows it touched. "Earlier" is `ledger-after/`; "Now" is this run. The change under review is the F02 working tree: template.yaml:71-77, tests/test_failure_path.py:293-298, scripts/restore_drill.py, README.md:52-59, docs/COST_AND_LIMITS.md row 18b, and the drill result in evidence/after/restore-drill/.

| BP | Earlier | Now | Evidence (file:line) | Cause |
| --- | --- | --- | --- | --- |
| REL09-BP01 Identify and back up data | PI / High | PI / Low | template.yaml:71-77; README.md:52-59; src/lastpint/pool.py:19-29 | F02 change: PITR and `Retain` added; the "no backup" anchor (Impact Severe) no longer applies. Left: no written data list |
| REL09-BP02 Secure and encrypt backups | NA | PI / Low | template.yaml:67-91 (no SSESpecification), :119,:165,:201 | F02 change makes the BP apply (backups now exist). The gap (default key, no restore/delete alarm) is a new small finding, not a regression |
| REL09-BP03 Back up automatically | NI / High | Implemented | template.yaml:74-77 | F02 change |
| REL09-BP04 Test restores | NI / Medium | PI / Low | scripts/restore_drill.py:91-116; result.json (34 items, 262 s, identical); log.txt:1-9; README.md:55-56 | F02 change. Left: one manual run on the test stack, no schedule, RTO set from the same run |
| REL09-BP05 Cyber resilience for backups | NA | NI / Low | template.yaml:67-91 (no AWS::Backup, no DeletionProtectionEnabled) | Grading only: the earlier run called it not applicable for short-lived demo data; this run records the negative check. F02 added nothing that covers it (`Retain` does not stop a DeleteTable call) |
| REL13-BP01 Recovery objectives | NI / Medium | PI / Low | README.md:52-56; template.yaml:74 | F02 change: RPO and RTO now written. Left: values come from PITR lag and one drill, not from business need; none for the app tier |
| REL13-BP02 Recovery strategy | PI / High | PI / Low | template.yaml:71-77; README.md:52-59; scripts/restore_drill.py:91-116 | F02 change. Left: no whole-table steps, Region loss not accepted in writing |
| REL13-BP03 Test the recovery | PI / Medium | PI / Low | result.json, log.txt; tests/test_failure_path.py:293-298 | F02 change. Left: one run, thin margin (262 s against about 5 min), no schedule |
| REL13-BP04 Configuration drift at a DR site | NA | NA | single Region, template.yaml | No change |
| REL13-BP05 Automate recovery | PI / Medium | PI / Low | scripts/restore_drill.py:91-116; template.yaml:240-251 | Mixed. F02 supplies a restore script that worked once; the lower impact is also this run grading the same alarm and retry code more lightly |

**Is F02 closed?** Closed at the level it was rated. No REL09 or REL13 row is above Low, and the three rows that carried the High (REL09-BP01, REL09-BP03, REL13-BP02) are Low or Implemented. Five Low leftovers remain, grouped as R07 (restore not scheduled, no whole-table steps, RTO set from one run, no data list) and R08 (no deletion protection, key policy or alarm). Two cautions. First, the change is uncommitted and the evidence README says it reached `last-pint-test` only, so the live stack is not protected until it is deployed. Second, the 5 minute recovery time was measured on 34 items of one need on a near-empty test table; it is a floor, not a promise for a big table.

**What changed because of the F02 change.** Seven rows: REL09-BP01, BP02, BP03, BP04 and REL13-BP01, BP02, BP03. REL13-BP05 changed partly. The code between the two reviews that does not belong to F02 (commits de26d1b and 87bf0eb: required alert email, composite alarm, 3-minute look-back) touches none of the REL09 or REL13 evidence.

**What changed only because this run graded differently.** REL09-BP05 (NA to NI/Low). Beyond REL09 and REL13, 27 other rows differ from the earlier ledger, and F02 touches none of them: 16 went from Medium to Low (REL01-BP01, BP04; REL04-BP04; REL05-BP05; REL06-BP02, BP03, BP04; REL07-BP01; REL08-BP01, BP03, BP04; REL11-BP01, BP03, BP06; REL12-BP01, BP04), 5 became Implemented (REL01-BP03, REL02-BP01, REL04-BP01, REL05-BP03, REL07-BP02), 2 became Not Applicable (REL01-BP05, REL03-BP02), 2 moved from Cannot Determine to Partially Implemented/Low (REL12-BP02, BP05), and 2 went the other way or sideways: REL07-BP04 (PI/Medium to NI/Low, explicit negative check) and REL10-BP03 (NA to PI/Medium, a new finding R04). Some alarm rows (REL06-BP03, REL11-BP06) may also reflect the later alarm commits, which are not F02. This run's worker instructions told readers not to invent gaps for a standard serverless demo, which explains most of the Medium to Low drops. I did not compare these 27 rows one by one against code history.

**New Reliability findings (not in the earlier run).** R04 (shared 10-slot Lambda pool, REL10-BP03) and R08 (no deletion protection or backup key policy, REL09-BP02 and BP05). Both come from unchanged or F02-adjacent code graded now, not from new faults.
