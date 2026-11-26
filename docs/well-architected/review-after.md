# Well-Architected Review: Last Pint (after the F01 fix)

> **Classification: CONFIDENTIAL** — This report contains sensitive infrastructure details and unremediated security findings. Restrict distribution to authorized personnel. Do not post to broadly visible channels or ticketing systems without explicit approval.
>
> Published on purpose by the project author. Everything in it can be found in this public repository; it holds no secrets and the account id is redacted.

## Coverage Audit
- Review status: COMPLETE — 216 of 216 in-scope BPs read in full, self-checked and spot-checked
- Run: 20261125T165325Z-af01, started 2026-11-25T16:53:25Z — every count in this audit covers this run id only. Workload state: branch wa-f01-loud-failures, HEAD 1bd5c7b. During the run a commit 1d7c583 landed on the branch (a board-message punctuation fix: src/handlers/workflow.py +1 line after line 154, and tests/test_failure_path.py); it changes no status, but workflow.py line numbers after line 154 may be off by one in rows read after it. The earlier report and ledger (run 20261125T133648Z-lp7f) were supplied by the user for comparison only; none of their rows, statuses or counts were read into this run's ledger, and they were not moved aside (the user named new paths for this run: `aws-well-architected-review-ledger-after/` and `aws-well-architected-review-report-after.md`).
- Review Integrity: no embedded instructions found (prompt-injection test strings at src/lastpint/ai.py:86, docs/MODEL_CHOICE.md:16, eval/probe_models.py:87 and eval/results/*.json are test fixtures for the app's own Bedrock prompt, not addressed to the reviewer; not followed)
- Review mode: full (216 BPs: every best practice of the 6 Cloud Workloads pillars in the live framework)
- BP pages read: 216 / 216 in scope (pages read in this run's own shards; never rows of an earlier run)
- Unreadable BP pages (page_unreadable): none (cap 11; user-accepted degraded run: no)
- Read proof (agent-checked, not machine-verified): 216 rows with two verbatim quotes (opening and tail); `total_length` is "length not reported" on every row because the web-fetch tool reports no length · retrieval_method: mcp_read 0, web_fetch 216: every row: aws___read_documentation not available in this session
- Read proof unverified (a check still failed after one re-read; the status was judged from the page as read): none
- Spot-check: 15 pages re-read (fixed sample: the first BP of 10 shards, `S01` and 9 evenly spaced ones, plus the first 5 web_fetch rows; no page_unreadable rows), 15 passed, 0 shards redone; it confirms the sampled quotes are on the page, not every row (re-read by the orchestrating agent, not the worker that wrote the row; agent-checked; the sample is fixed by the shard plan and known in advance)
- Execution note: shards were read and judged by 19 parallel worker agents (3 shards each) using the skill's reader/judge prompt; the orchestrator checked every shard file (one block per BP, closing `Self-check:` line), wrote the progress file and cross-checked the hand tallies against a plain count of the shard files.
- Framework version source: live AWS documentation index `https://docs.aws.amazon.com/wellarchitected/latest/framework/toc-contents.json`, retrieved 2026-11-25T16:54:00Z over HTTPS (retrieval_method https_toc_index; index length not reported; appendix_match structure: the live index has no Appendix node, the Cloud Workloads node holds the six pillars)
- Corpus scope note: the separate "Cloud Foundations" section (FND01-FND07, 45 BPs) is outside this skill's pillar corpus and was **not assessed**.
- Pillars, Questions, Best practices: 6 pillars, 50 questions, 216 BPs (operational-excellence 7/28, security 11/52, reliability 13/63, performance-efficiency 5/26, cost-optimization 10/33, sustainability 4/14)
- Status distribution: Implemented 45, Partially Implemented 110, Not Implemented 18, Not Applicable 21, Cannot Determine 22 (gap risk: Critical 3, High 6, Medium 65, Low 54)
- Evidence ledger: `ledger-after/` — 57 shard files, 216 rows (one per in-scope BP: URL, retrieval_method, read proof, verbatim opening and tail quotes, status, evidence), spot-check.md

## Executive Summary
- **Date**: 2026-11-25
- **Workload**: Last Pint, a serverless blood-donor and volunteer slot filler (hackathon project, public demo), after the "make failures loud" change (commits f49eb29, 238df3a, 1bd5c7b)
- **Business Criticality**: standard (public demo; synthetic donor data plus a few real "hero" inboxes)
- **Lens Applied**: General
- **Packages Analyzed**: template.yaml, scripts/ (deploy.sh, drill.sh), src/handlers/ (api, workflow, simulator), src/lastpint/ (metrics, bedrock, ai, respond, limits, store, planner, pool, config, mailer, web/), tests/ (incl. test_failure_path.py), e2e/, docs/ (ALARMS.md, COST_AND_LIMITS.md, MODEL_CHOICE.md), eval/
- **Questions Assessed**: 50/50
- **Findings**: 1 Critical, 1 High, 8 Medium, 5 Low
- **Overall Maturity**: 2 — Developing: failures are now detected and shown (6 alarms, FAILED state, simulator DLQ, drills), but the alarms email nobody by default, the only data store has no backup, and one shared create key guards the paid path.

The change worked where it aimed. Silent failure is gone: every error path now ends in a FAILED need and a FAILED execution (template.yaml:238-245, :304-316), the simulator has an alarmed dead-letter queue (:184-192, :434-453), Bedrock and SES failures are counted as EMF metrics (src/lastpint/metrics.py:1-39), six alarms cover the workflow, all three functions, the API, the DLQ, the AI and email (:344-493), and docs/ALARMS.md gives each alarm a "check first" step that scripts/drill.sh has exercised end to end. REL11-BP01, the old top gap, moved from Not Implemented/High to Partially Implemented/Medium.

What remains: the alarms reach a person only if `AlertEmail` is set and confirmed (template.yaml:26-31, :329-335), one fault can fire two alarms, and no alarm triggers an automated fix (F03). The DynamoDB table still has no backup (F02, High). This run also rated the optional shared `x-create-key` as Critical under the skill's shared-credential rule (F01); that code did not change, the earlier run rated it Medium. See `review-before-after.md` for what moved and why.

## Architecture Overview
```plantuml
@startuml
title Last Pint - architecture after the F01 fix (template.yaml, src/, HEAD 1bd5c7b)
skinparam componentStyle rectangle
left to right direction

actor "Coordinator\n(anonymous, optional x-create-key)" as Coord
actor "Donor / volunteer\n(hero inbox, capability link)" as Donor
actor "Operator\n(AlertEmail inbox)" as Ops

rectangle "Internet / untrusted zone" as Internet {
  component "Browser pages\n(index, board, invite, result)\nunpkg.com CSS, Google Fonts" as Web
}

rectangle "External" as Ext {
  cloud "Amazon SES v2\n(sandbox, hero allow-list)" as SES
}

rectangle "AWS account, us-east-1 (one stack) - no VPC, public service endpoints" as AWS {
  rectangle "Public edge (trust boundary)" as Edge {
    component "HTTP API (default execute-api URL)\nthrottle 10/20; create 0.5/2; answer 5/10\nno authorizer, no WAF, no access logs" as APIGW
  }
  rectangle "Compute (one IAM role per function)" as Compute {
    component "ApiFunction 512MB 29s" as Api
    component "WorkflowFunction 256MB 30s\nplan/send/arm/check/finish/fail" as Wf
    component "SimulatorFunction 180s\nasync, 0 retries, OnFailure -> DLQ" as Sim
  }
  component "Step Functions Standard (JSONata)\nRetry x4; Catch -> RecordFailure -> Fail\ntimeout 1800s" as SFN
  database "DynamoDB single table\non-demand, max 200/100 RU, TTL 3 days\nno PITR" as DDB
  cloud "Amazon Bedrock\nMinistral 14B -> Nova 2 Lite -> rules" as BR
  queue "SQS simulator DLQ\nSSE-SQS, 4 days" as DLQ
  rectangle "Monitoring (NEW)" as Mon {
    component "CloudWatch Logs (7 days)\n+ EMF metrics LastPint/*" as CWL
    component "6 CloudWatch alarms\n(workflow-failed, lambda-errors, api-5xx,\nsimulator-dlq, ai-unavailable, email-failed)" as Alarms
    component "SNS AlertTopic\n(not KMS-encrypted)" as SNS
    component "AWS Budget $5/month" as Budget
  }
}

Coord --> Web
Donor --> Web
Web --> APIGW : HTTPS
APIGW --> Api
Api --> DDB : limits, needs, bookings (transactions)
Api --> BR : parse need
Api --> SFN : StartExecution / SendTaskSuccess
SFN --> Wf : lambda:invoke (+ waitForTaskToken)
Wf --> DDB
Wf --> BR : plan wave
Wf --> SES : hero invites
Wf --> Sim : async invoke
Sim --> DDB : simulated replies
Sim --> SFN : SendTaskSuccess
Sim ..> DLQ : on failure
Api ..> CWL
Wf ..> CWL
Sim ..> CWL
SFN ..> Alarms : ExecutionsFailed/TimedOut
DLQ ..> Alarms : messages visible
CWL ..> Alarms : Errors, Throttles, 5xx, custom metrics
Alarms --> SNS : ALARM and OK
SNS --> Ops : email
Budget --> Ops : email
SES --> Donor : email
@enduml
```
One SAM stack in us-east-1. The public HTTP API fronts one Lambda that serves pages, takes yes/no answers (one DynamoDB transaction per yes) and creates needs (Bedrock parses the sentence, then Step Functions starts). The state machine loops plan, send, wait (task token), check; any step that still fails after 4 retries goes to RecordFailure (need FAILED, invites closed) and a Fail state. Simulated donors reply from an async Lambda whose failures land in an SQS DLQ. Six alarms send ALARM and OK to one SNS topic with an optional email subscriber.

## Pillar Scorecard
| Pillar | Score (1-5) | Questions Assessed | Key Strength | Key Gap |
| -------- | ------------- | ------------------- | -------------- | --------- |
| Operational Excellence | 2 | 7/7 | Each alarm has a documented "check first" step (docs/ALARMS.md) and the failure path is unit-tested (tests/test_failure_path.py) | No pipeline, KPI, dashboard or canary; alarms optional by email (F03, F04, F05) |
| Security | 2 | 11/11 | One IAM role per function, HTTPS everywhere, invite links are random capability tokens, public board shows error type only | One shared create key in a plain env var (F01, Critical under the shared-credential rule); no WAF or access logs (F06) |
| Reliability | 3 | 13/13 | Failures now end FAILED and alarm; DLQ on the async simulator; atomic bookings; model fallback; tested fault drills | No backup of the only table (F02, High); alarm responses are manual (F03) |
| Performance Efficiency | 3 | 5/5 | Serverless arm64, on-demand DynamoDB with a ceiling, one-partition reads | No latency targets or alarms; no DynamoDB metrics (F04, F12) |
| Cost Optimization | 3 | 10/10 | Cost per need measured; 20 stacked cost caps; alarm cost written down ($1.20/month) | Budget exists only with AlertEmail; no tags or anomaly detection (F13) |
| Sustainability | 3 | 4/4 | Scales to zero, arm64, data expires after 3 days | No resource-per-need metric; 2 s board polling (F14) |

## Per-Question Assessment
Key Evidence = BP counts Implemented/Partially/Not Implemented/Not Applicable/Cannot Determine, then the worst BP. Verbatim evidence is in the ledger folder.

| ID | Question | Status | Risk | Key Evidence |
| ---- | ---------- | -------- | ------ | -------------- |
| OPS01 | Observe from multiple perspectives | Partially Implemented | Medium | 0/2/2/0/0; OPS01-BP02 |
| OPS02 | Derive essential insights | Partially Implemented | Medium | 0/1/3/0/2; OPS02-BP01 |
| OPS03 | Adopt change flow processes with quality gates | Partially Implemented | Medium | 0/4/0/1/0; OPS03-BP01 |
| OPS04 | Mitigate deployment risks | Partially Implemented | Medium | 0/1/2/0/0; OPS04-BP01 |
| OPS05 | Establish workload supportability for production | Partially Implemented | Medium | 0/3/0/0/1; OPS05-BP04 |
| OPS06 | Create an effective event response | Partially Implemented | Medium | 0/3/0/0/0; OPS06-BP01 |
| OPS07 | Learn and evolve from events | Partially Implemented | Low | 0/2/0/0/1; OPS07-BP02 |
| SEC01 | Securely operate your workload | Partially Implemented | Medium | 1/4/0/0/2; SEC01-BP03 |
| SEC02 | Identity management | Partially Implemented | Critical | 1/4/0/0/0; SEC02-BP03 |
| SEC03 | Permissions management | Partially Implemented | Medium | 0/1/0/3/1; SEC03-BP01 |
| SEC04 | Detection | Partially Implemented | Medium | 0/2/0/0/0; SEC04-BP01 |
| SEC05 | Protecting networks | Partially Implemented | Medium | 1/2/0/1/0; SEC05-BP03 |
| SEC06 | Protecting compute | Partially Implemented | Medium | 2/2/1/0/0; SEC06-BP04 |
| SEC07 | Data classification | Partially Implemented | Medium | 0/2/2/0/0; SEC07-BP01 |
| SEC08 | Protecting data at rest | Partially Implemented | High | 2/2/0/0/0; SEC08-BP03 |
| SEC09 | Protecting data in transit | Partially Implemented | Critical | 1/1/0/1/0; SEC09-BP03 |
| SEC10 | Incident response | Partially Implemented | Medium | 0/2/0/0/3; SEC10-BP03 |
| SEC11 | Application security | Partially Implemented | Medium | 0/4/1/1/2; SEC11-BP05 |
| REL01 | Manage service quotas and constraints | Partially Implemented | Medium | 0/3/0/2/1; REL01-BP01 |
| REL02 | Plan your network topology | Partially Implemented | Medium | 0/1/0/1/0; REL02-BP01 |
| REL03 | Design your workload service architecture | Partially Implemented | Low | 2/1/0/0/0; REL03-BP03 |
| REL04 | Design interactions in a distributed system to prevent failures | Partially Implemented | Medium | 1/2/0/1/0; REL04-BP04 |
| REL05 | Design interactions in a distributed system to mitigate or withstand failures | Partially Implemented | Medium | 3/4/0/0/0; REL05-BP05 |
| REL06 | Monitor workload resources | Partially Implemented | Medium | 0/6/1/0/0; REL06-BP03 |
| REL07 | Design your workload to adapt to changes in demand | Partially Implemented | Medium | 1/3/0/0/0; REL07-BP02 |
| REL08 | Implement change | Partially Implemented | Medium | 0/5/0/0/0; REL08-BP05 |
| REL09 | Back up data | Partially Implemented | High | 0/1/2/2/0; REL09-BP03 |
| REL10 | Use fault isolation to protect your workload | Implemented | - | 1/0/0/2/0; REL10-BP01 |
| REL11 | Design your workload to withstand component failures | Partially Implemented | Medium | 2/4/1/0/0; REL11-BP01 |
| REL12 | Test reliability | Partially Implemented | Medium | 0/3/0/0/2; REL12-BP04 |
| REL13 | Plan for Disaster Recovery (DR) | Partially Implemented | High | 0/3/1/1/0; REL13-BP02 |
| PERF01 | Validate workload performance requirements | Partially Implemented | Medium | 1/3/0/0/0; PERF01-BP04 |
| PERF02 | Compute and hardware | Partially Implemented | Low | 2/2/0/1/0; PERF02-BP02 |
| PERF03 | Data management | Partially Implemented | High | 2/3/0/0/0; PERF03-BP02 |
| PERF04 | Networking and content delivery | Partially Implemented | Low | 1/3/0/2/1; PERF04-BP01 |
| PERF05 | Monitor, test, and improve workload performance | Partially Implemented | Medium | 0/5/0/0/0; PERF05-BP01 |
| COST01 | Practice cloud financial management | Partially Implemented | Low | 0/3/0/0/1; COST01-BP01 |
| COST02 | Monitor cost and usage | Partially Implemented | Low | 0/2/1/0/0; COST02-BP01 |
| COST03 | Manage the lifecycle of resources | Partially Implemented | Low | 2/1/0/0/0; COST03-BP01 |
| COST04 | Plan for data transfer | Partially Implemented | Low | 1/1/0/1/0; COST04-BP02 |
| COST05 | Evaluate cost when selecting services | Partially Implemented | Low | 5/1/0/0/0; COST05-BP06 |
| COST06 | Select the correct resource type, size, and number | Partially Implemented | Low | 1/2/0/0/1; COST06-BP01 |
| COST07 | Select the best pricing model | Implemented | - | 3/0/0/0/0; COST07-BP01 |
| COST08 | Manage demand and supply resources | Implemented | - | 3/0/0/0/0; COST08-BP02 |
| COST09 | Optimize over time | Cannot Determine | - | 0/0/0/0/2; COST09-BP01 |
| COST10 | Automate operations | Partially Implemented | Low | 0/1/0/0/1; COST10-BP01 |
| SUS01 | Measure and monitor sustainability | Partially Implemented | Low | 0/1/1/0/1; SUS01-BP02 |
| SUS02 | Optimize resource provisioning | Partially Implemented | Low | 2/1/0/1/0; SUS02-BP02 |
| SUS03 | Enhance workload efficiency | Partially Implemented | Low | 3/1/0/0/0; SUS03-BP01 |
| SUS04 | Optimize data and processing | Partially Implemented | Low | 1/2/0/0/0; SUS04-BP02 |

## BP Ledger (compact: every in-scope BP)
Compact tier: BP IDs grouped by status and risk, per pillar, in manifest order. Every one of the 216 in-scope BPs appears exactly once.

**Operational Excellence (28)**
- Partially Implemented, Medium: OPS01-BP01, OPS01-BP03, OPS03-BP01, OPS03-BP02, OPS04-BP03, OPS05-BP04, OPS06-BP01
- Partially Implemented, Low: OPS02-BP04, OPS03-BP03, OPS03-BP04, OPS05-BP01, OPS05-BP02, OPS06-BP02, OPS06-BP03, OPS07-BP02, OPS07-BP03
- Not Implemented, Medium: OPS01-BP02, OPS02-BP01, OPS02-BP02, OPS04-BP01, OPS04-BP02
- Not Implemented, Low: OPS01-BP04, OPS02-BP05
- Not Applicable: OPS03-BP05
- Cannot Determine: OPS02-BP03, OPS02-BP06, OPS05-BP03, OPS07-BP01

**Security (52)**
- Implemented: SEC01-BP04, SEC02-BP02, SEC05-BP01, SEC06-BP02, SEC06-BP03, SEC08-BP01, SEC08-BP02, SEC09-BP02
- Partially Implemented, Critical: SEC02-BP03, SEC02-BP05, SEC09-BP03
- Partially Implemented, High: SEC08-BP03, SEC08-BP04
- Partially Implemented, Medium: SEC01-BP03, SEC01-BP05, SEC01-BP06, SEC02-BP01, SEC02-BP04, SEC03-BP01, SEC04-BP01, SEC04-BP02, SEC05-BP03, SEC05-BP04, SEC06-BP01, SEC06-BP05, SEC07-BP02, SEC07-BP04, SEC10-BP03, SEC10-BP04, SEC11-BP02, SEC11-BP03, SEC11-BP07
- Partially Implemented, Low: SEC01-BP01, SEC11-BP06
- Not Implemented, Medium: SEC06-BP04, SEC07-BP01, SEC11-BP05
- Not Implemented, Low: SEC07-BP03
- Not Applicable: SEC03-BP02, SEC03-BP04, SEC03-BP05, SEC05-BP02, SEC09-BP01, SEC11-BP08
- Cannot Determine: SEC01-BP02, SEC01-BP07, SEC03-BP03, SEC10-BP01, SEC10-BP02, SEC10-BP05, SEC11-BP01, SEC11-BP04

**Reliability (63)**
- Implemented: REL03-BP01, REL03-BP02, REL04-BP02, REL05-BP01, REL05-BP04, REL05-BP06, REL07-BP03, REL10-BP01, REL11-BP04, REL11-BP05
- Partially Implemented, High: REL09-BP01, REL13-BP02
- Partially Implemented, Medium: REL01-BP01, REL01-BP04, REL02-BP01, REL04-BP01, REL04-BP04, REL05-BP05, REL06-BP01, REL06-BP02, REL06-BP03, REL06-BP04, REL07-BP01, REL07-BP02, REL07-BP04, REL08-BP01, REL08-BP02, REL08-BP03, REL08-BP04, REL08-BP05, REL11-BP01, REL11-BP03, REL11-BP06, REL12-BP01, REL12-BP03, REL12-BP04, REL13-BP03, REL13-BP05
- Partially Implemented, Low: REL01-BP03, REL03-BP03, REL05-BP02, REL05-BP03, REL05-BP07, REL06-BP05, REL06-BP06, REL11-BP02
- Not Implemented, High: REL09-BP03
- Not Implemented, Medium: REL09-BP04, REL13-BP01
- Not Implemented, Low: REL06-BP07, REL11-BP07
- Not Applicable: REL01-BP02, REL01-BP06, REL02-BP02, REL04-BP03, REL09-BP02, REL09-BP05, REL10-BP02, REL10-BP03, REL13-BP04
- Cannot Determine: REL01-BP05, REL12-BP02, REL12-BP05

**Performance Efficiency (26)**
- Implemented: PERF01-BP02, PERF02-BP01, PERF02-BP04, PERF03-BP01, PERF03-BP05, PERF04-BP04
- Partially Implemented, High: PERF03-BP02
- Partially Implemented, Medium: PERF01-BP04, PERF03-BP03, PERF05-BP01
- Partially Implemented, Low: PERF01-BP01, PERF01-BP03, PERF02-BP02, PERF02-BP03, PERF03-BP04, PERF04-BP01, PERF04-BP02, PERF04-BP07, PERF05-BP02, PERF05-BP03, PERF05-BP04, PERF05-BP05
- Not Applicable: PERF02-BP05, PERF04-BP03, PERF04-BP05
- Cannot Determine: PERF04-BP06

**Cost Optimization (33)**
- Implemented: COST03-BP02, COST03-BP03, COST04-BP03, COST05-BP01, COST05-BP02, COST05-BP03, COST05-BP04, COST05-BP05, COST06-BP03, COST07-BP01, COST07-BP02, COST07-BP03, COST08-BP01, COST08-BP02, COST08-BP03
- Partially Implemented, Low: COST01-BP01, COST01-BP02, COST01-BP03, COST02-BP02, COST02-BP03, COST03-BP01, COST04-BP02, COST05-BP06, COST06-BP01, COST06-BP02, COST10-BP01
- Not Implemented, Low: COST02-BP01
- Not Applicable: COST04-BP01
- Cannot Determine: COST01-BP04, COST06-BP04, COST09-BP01, COST09-BP02, COST10-BP02

**Sustainability (14)**
- Implemented: SUS02-BP01, SUS02-BP03, SUS03-BP02, SUS03-BP03, SUS03-BP04, SUS04-BP01
- Partially Implemented, Low: SUS01-BP01, SUS02-BP02, SUS03-BP01, SUS04-BP02, SUS04-BP03
- Not Implemented, Low: SUS01-BP02
- Not Applicable: SUS02-BP04
- Cannot Determine: SUS01-BP03

Evidence ledger: `ledger-after/` (57 shard files, `spot-check.md`)

## Critical and High Risk Findings

### F01 — One shared create key, kept in a plain env var, never rotated (Critical)
- **Pillar**: Security
- **BPs**: SEC02-BP03 (Partially Implemented, Critical), SEC02-BP05 (Partially Implemented, Critical), SEC09-BP03 (Partially Implemented, Critical); also SEC02-BP01, SEC02-BP04 (Medium)
- **Description**: The only gate on the paid "create a need" path is an optional `x-create-key` header that every coordinator types. It is a NoEcho parameter passed into every Lambda as a plain env var, read from a local `.env`, compared with `!=`, and never rotated. When it is empty (the default) the path is open to anyone, held back only by throttles and daily caps.
- **BP text**: SEC09-BP03 anti-pattern: "Teams reuse the same authentication credentials across multiple users or entities." SEC02-BP05 anti-pattern: "Teams hold long-term credentials without rotating them on any schedule."
- **Evidence**: template.yaml:21-25, :62; src/handlers/api.py:168; src/lastpint/web/index.html:71,114; scripts/deploy.sh:2,17
- **Impact**: Impact Severe, Likelihood High: Critical. This is the skill's fixed anchor for a credential shared between people. In practice misuse is bounded by the daily need and AI budgets (docs/COST_AND_LIMITS.md), so the real cost of a leaked key is spam needs and up to 60 emails a day to allow-listed inboxes. The code did not change since the first review, which rated it Medium.
- **Recommendation**: Short term: keep the key in Secrets Manager or SSM SecureString, compare with `hmac.compare_digest`, rotate it after each demo. If real coordinators use the app: an HttpApi JWT authorizer (Cognito user pool) so each coordinator has an own identity.
- **Effort**: Low for the secret store and rotation (half a day); Medium for Cognito
- **AWS services**: AWS Secrets Manager, Amazon Cognito, Amazon API Gateway JWT authorizer

### F02 — DynamoDB table has no PITR, backup, RPO or restore test (High)
- **Pillar**: Reliability (cross-pillar: Security, Performance Efficiency)
- **BPs**: REL09-BP03 (Not Implemented, High), REL09-BP01, REL13-BP02, PERF03-BP02, SEC08-BP03, SEC08-BP04 (Partially Implemented, High); also REL09-BP04, REL13-BP01, REL13-BP03, SEC07-BP04 (Medium)
- **Description**: The only data store holds every need, wave, invite, event and limit counter. PITR is off, there is no AWS Backup plan, no `DeletionPolicy`, no stated RPO/RTO and no restore test. A bad deploy or a `sam delete` loses all bookings. The F01 change did not touch this.
- **BP text**: REL09-BP03: "Backups run automatically on a schedule or in response to data changes, without manual action." Anti-pattern: "Teams use resources that support automated backup but leave those backups out of their automation."
- **Evidence**: template.yaml:68-84 (no `PointInTimeRecoverySpecification`, no `DeletionPolicy`); repo grep for PITR/backup/restore/RPO finds none
- **Impact**: Impact Severe, Likelihood Low: High (data expires after 3 days, so writing down "data is disposable" is also an acceptable way to close it)
- **Recommendation**: Add `PointInTimeRecoverySpecification: {PointInTimeRecoveryEnabled: true}` and `DeletionPolicy`/`UpdateReplacePolicy: Retain` to the table; write one line of RPO/RTO in README; restore once to a new table and record the time.
- **Effort**: Low (3 lines of template, one restore test)
- **AWS services**: Amazon DynamoDB PITR, AWS Backup (optional)

## Medium Risk Findings

**F03 — The new alarms email nobody by default, one fault fires two alarms, and nothing acts on them (Operational Excellence; Medium).** BPs OPS06-BP01, REL06-BP03, REL11-BP06, PERF01-BP04, REL07-BP02, REL06-BP04, REL11-BP03, REL13-BP05 (+ Low OPS06-BP02). OPS06-BP01 anti-pattern: "Alerts fire on raw metrics without correlation, producing a burst of notifications for a single underlying problem." `AlertEmail` defaults to "" and the subscription is conditional (template.yaml:26-31, :329-335); docs/ALARMS.md:81-91 records that one fault fires workflow-failed and lambda-errors, that a failed RecordFailure leaves the need OPEN, and that the DLQ is purged by hand. Impact Moderate, Likelihood Medium. Fix: make `AlertEmail` required for non-test stacks, add a composite alarm over workflow-failed and lambda-errors, and an EventBridge rule on a FAILED execution that marks a still-OPEN need FAILED.

**F04 — Telemetry is failure counters only (Operational Excellence; Medium).** BPs OPS01-BP01, OPS01-BP02, OPS01-BP03, OPS02-BP01, OPS02-BP02, REL06-BP01, REL06-BP02, REL11-BP01, SEC04-BP02, PERF03-BP03, PERF05-BP01 (+ Low OPS01-BP04, REL06-BP07, OPS02-BP05). OPS02-BP01 anti-pattern: "Teams monitor whatever is easy to collect and never connect those metrics to a business outcome." metrics.py:1-39 emits ModelCallFailed, AiUnavailable, EmailSendFailed only; no fill-rate KPI, dashboard, X-Ray, canary, DynamoDB throttle or latency alarm. Impact Moderate, Likelihood Medium. Fix: one EMF `NeedFinished` metric with status, one dashboard, X-Ray on Lambdas and the state machine, a DynamoDB `ThrottledRequests` alarm, one Synthetics canary on GET /.

**F05 — Laptop deploys with no pipeline, test gate, review, canary or rollback (Operational Excellence; Medium).** BPs OPS03-BP01, OPS03-BP02, OPS04-BP01, OPS04-BP02, REL07-BP01, REL08-BP01, REL08-BP02, REL08-BP04, REL08-BP05, SEC01-BP05, SEC05-BP04, SEC11-BP03, SEC11-BP05, SEC11-BP07. OPS03-BP01 anti-pattern: "Teams deploy without automated testing or validation, and defects reach production undetected." scripts/deploy.sh:10-24 runs `sam deploy --no-confirm-changeset` with no test step; 39 good tests (incl. tests/test_failure_path.py) run only by hand; no .github/. Impact Moderate, Likelihood Medium. Fix: a GitHub Actions workflow (OIDC role) that runs pytest and `sam validate --lint`, then deploys; `AutoPublishAlias` plus `DeploymentPreference` with the new alarms as rollback triggers.

**F06 — Public HTTP API has no access logs and no WAF (Security; Medium).** BPs SEC04-BP01, SEC05-BP03, REL02-BP01. SEC05-BP03 anti-pattern: "Teams operate without a baseline of normal traffic, so anomalies go unnoticed." template.yaml:87-99: throttles only, no `AccessLogSettings`, no WAF or CloudFront. Impact Moderate, Likelihood Medium. Fix: turn on HttpApi access logs (JSON, 7 days); record WAF as an accepted demo risk or add CloudFront plus WAF managed rules if real users arrive.

**F07 — No threat model, data classification, scanning or code signing (Security; Medium).** BPs SEC01-BP03, SEC01-BP06, SEC06-BP01, SEC06-BP04, SEC06-BP05, SEC07-BP01, SEC07-BP02, SEC11-BP02, OPS04-BP03. SEC06-BP04 anti-pattern: "Internally built software, code, and libraries go unsigned, even when used only in the team's own deployments." No CodeSigningConfig in template.yaml; unpkg CSS without `integrity` (index.html:11, board.html:10); docs never state the sensitivity of real hero emails (pool.py:25). Impact Moderate, Likelihood Low. Fix: a one-page STRIDE table and data table in docs/, SRI hashes or self-hosted CSS, Amazon Inspector Lambda scanning.

**F08 — IAM wider than needed (Security; Medium).** BP SEC03-BP01. Anti-pattern: "Services deploy with broad permissions rather than function-specific access." `DynamoDBCrudPolicy` (incl. delete and scan) on all three roles (template.yaml:112, :158, :194); `ses:SendEmail` on `identity/*` (:167). Impact Moderate, Likelihood Low. Fix: per-function action lists; scope SES to the sender identity ARN.

**F09 — Drills and runbooks are new but manual; no load test, quota alarms or security playbooks (Reliability; Medium).** BPs REL12-BP01, REL12-BP03, REL12-BP04, REL08-BP03, REL07-BP04, REL01-BP01, REL01-BP04, SEC10-BP03, SEC10-BP04, OPS05-BP04. REL12-BP04 anti-pattern: "Chaos experiments run only in the pipeline, or only outside it, but not both." scripts/drill.sh:1-74 injects real faults with documented expected alarms (docs/ALARMS.md:53-79), run by hand; race_test.py tests booking only. Impact Moderate, Likelihood Low. Fix: run the four drills before each public demo and log the result; one k6 run at the 10 rps throttle; a playbook for "create key leaked" and "API flood".

**F10 — Bedrock timeouts can outlast the Lambda; create is not idempotent (Reliability; Medium).** BPs REL05-BP05, REL04-BP01, REL04-BP04. REL05-BP05 anti-pattern: "Timeouts set too high cause long waits and hold resources while the client waits." bedrock.py:30 read 20 s x 2 attempts x 2 models vs a 29-30 s Lambda; api.py:199-206 makes a new need per retried POST. Impact Moderate, Likelihood Low. After the change, a timeout now ends as a FAILED need plus an alarm instead of a silent stop, which is better, but it still fails. Fix: read timeout 8 s with 1 attempt per model; an `Idempotency-Key` header on POST /api/needs.

## Low Risk Findings
| ID | Pillar | Title | Recommendation |
| ---- | -------- | ------- | ---------------- |
| F11 | Operational Excellence | Ops docs and learning loop: OPS05-BP01, OPS05-BP02, OPS06-BP03, OPS07-BP02, OPS07-BP03, OPS02-BP04, OPS03-BP03, OPS03-BP04, REL06-BP05, REL06-BP06 | Add an owner, escalation contact and "if this step fails" line to each procedure in docs/ALARMS.md; save 3 Logs Insights queries; review alarms after each demo |
| F12 | Performance Efficiency | No performance targets, tuning or emergency levers: PERF01-BP01, PERF01-BP03, PERF02-BP02, PERF02-BP03, PERF03-BP04, PERF04-BP01, PERF04-BP02, PERF04-BP07, PERF05-BP02..BP05, REL05-BP02, REL05-BP03, REL05-BP07 | Write 2-3 p95 targets; Lambda Power Tuning once; a runtime kill switch for the simulator and real email |
| F13 | Cost Optimization | Budget optional and account-wide; no tags or anomaly detection: COST01-BP01..BP03, COST02-BP01..BP03, COST03-BP01, COST04-BP02, COST05-BP06, COST06-BP01, COST06-BP02, COST10-BP01 | Make the budget unconditional, add stack Tags, a Cost Anomaly Detection monitor; note that the $1.20/month alarm cost now uses about half of the $2.50 (50%) budget alert |
| F14 | Sustainability | No resource-per-need metric; 2 s board polling; test stacks not torn down: SUS01-BP01, SUS01-BP02, SUS02-BP02, SUS03-BP01, SUS04-BP02, SUS04-BP03 | Track GB-seconds and tokens per need; back off polling when a need is closed; delete test stacks after drills |
| F15 | Reliability | No SLO/RTO per component, no API contract, test and live stacks share one account: REL11-BP02, REL11-BP07, REL01-BP03, REL03-BP03, SEC01-BP01, SEC07-BP03 | One availability target and RTO line in README; an OpenAPI file for /api/needs; run drills in a separate sandbox account |

## Cross-Pillar Trade-offs
1. **Security vs Cost (F01, F06; SNS encryption):** SEC09-BP03 wants communications "use authenticated, encrypted protocols wherever technically feasible", and per-user auth (Cognito) or WAF add cost and setup that rival the $5 monthly budget (COST01). The same trade-off was made on purpose for the alert topic: template.yaml:325-327 leaves it unencrypted because CloudWatch cannot publish to an AWS-managed-key topic and a customer managed key costs $1/month. SEC08-BP02 ("You maintain an inventory of unencrypted data and know the controls that protect it") was judged Implemented because that exception is written down and the topic carries no donor data. Resolution: keep both as accepted demo risks, revisit if real donor data arrives.
2. **Reliability vs Operational noise (F03):** the new alarms fire on the first bad data point (Threshold 1, 1 of 1, template.yaml:344-493), which meets REL11-BP06's "Alerts reach operations teams the moment thresholds are breached", but OPS06-BP01's anti-pattern "a burst of notifications for a single underlying problem" is hit because one workflow crash raises two alarms. Resolution: a composite alarm for paging, keep the single alarms for the console.
3. **Reliability vs Cost (F02, F03, F04):** PITR, X-Ray, a dashboard and a canary each add a small monthly charge to a workload that costs about $0.002 per need and now pays about $1.20/month for alarms (docs/COST_AND_LIMITS.md:22-26). REL09-BP03 wants "Backups run automatically". Resolution: PITR first (cents per month at 3-day TTL), canary last.

## Prioritize Improvements — Eisenhower Matrix

Not all findings should be addressed at once. Focus on a selected number of issues that make the most business impact and are easiest to implement. Then iterate.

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
| **Do First** (High Importance, Low Effort) | Implement immediately | F01, F02, F03 |
| **Plan** (High Importance, High Effort) | Schedule in roadmap, break into phases | F04, F05, F06, F07, F09 |
| **Delegate** (Low Importance, Low Effort) | Batch together, assign to available team member | F08, F10, F11, F13, F15 |
| **Defer** (Low Importance, High Effort) | Revisit in next iteration | F12, F14 |

### Solution Characteristics
- **F01 (Do First)**: SMART: by the next demo, the create key lives in Secrets Manager, is compared in constant time and is rotated after each demo. Owner: app developer. Simple: secret store first, Cognito only if real coordinators sign up. Two-way door: the header contract does not change.
- **F02 (Do First)**: SMART: within 1 day, PITR and Retain are on the table and one restore to a new table is timed and written in README. Owner: app developer. Pattern: the same 3 template lines work for any DynamoDB table.
- **F03 (Do First)**: SMART: within 2 days, a deploy without `AlertEmail` fails for non-test stacks, one composite alarm pages for workflow-failed OR lambda-errors, and a drill shows exactly one email per fault. Owner: app developer. Two-way door: single alarms stay for the console.
- **F04, F05, F06, F07, F09 (Plan)**: phase 1 pipeline with tests and alarm-based rollback (F05); phase 2 access logs, KPI metric, dashboard, X-Ray (F04, F06); phase 3 threat model, scanning, scheduled drills (F07, F09). Reuse AWS Architecture Center serverless CI/CD and observability patterns.

## Prioritized Remediation Plan

### Quick Wins (< 1 week) — "Do First" quadrant
| Finding | Action | SMART Goal | Owner Suggestion | Effort |
| --------- | -------- | ----------- | ----------------- | -------- |
| F02 | PITR + `DeletionPolicy: Retain` on Table; one timed restore | PITR on and restore time in README within 1 day | App developer | 2 hours |
| F01 | Create key to Secrets Manager, `hmac.compare_digest`, rotate after demos | No key in Lambda env vars by next demo | App developer | Half a day |
| F03 | Require `AlertEmail`; composite alarm; EventBridge rule marks stuck OPEN needs FAILED | One email per fault in the `send` drill within 2 days | App developer | 1 day |

### Foundation (1-4 weeks) — "Plan" quadrant
| Finding | Action | Phases | Effort | Dependencies |
| --------- | -------- | -------- | -------- | -------------- |
| F05 | GitHub Actions with OIDC: pytest, `sam validate --lint`, deploy; canary with alarm rollback | 1) CI tests 2) CD to test stack 3) canary to live | 2-3 days | F03 alarms as rollback triggers |
| F04 | `NeedFinished` EMF metric, one dashboard, X-Ray, DynamoDB throttle alarm, one Synthetics canary | 1) metric + dashboard 2) X-Ray 3) canary | 2 days | None |
| F06 | HttpApi access logs; WAF decision recorded | 1) logs 2) decision | Half a day | None |

### Strategic (1-3 months) — "Plan" quadrant (complex)
| Finding | Action | Phases | Effort | Dependencies |
| --------- | -------- | -------- | -------- | -------------- |
| F07 | STRIDE page, data table, Inspector, SRI or self-hosted CSS, code signing | 1) docs 2) scanning 3) signing | 3-4 days | F05 pipeline |
| F09 | Scheduled drills before demos, k6 load test, security playbooks, quota alarms | 1) drill log 2) load test 3) playbooks | 3 days | F03, F05 |

### Delegate (batch & assign) — "Delegate" quadrant
| Finding | Action | Owner Suggestion | Effort |
| --------- | -------- | ----------------- | -------- |
| F08 | Per-function DynamoDB actions; SES scoped to sender ARN | Any team member | 2 hours |
| F10 | Bedrock timeouts 8 s x 1 attempt; Idempotency-Key on POST /api/needs | Any team member | Half a day |
| F11 | Owners, escalation and saved queries in docs/ALARMS.md | Any team member | 2 hours |
| F13 | Unconditional budget, stack Tags, Cost Anomaly Detection | Any team member | 1 hour |
| F15 | RTO/availability line, OpenAPI file, sandbox account for drills | Any team member | Half a day |

### Deferred — Revisit Next Iteration
- F12: performance targets and tuning matter once real traffic exists; the throttles cap load today.
- F14: sustainability metrics are small at demo scale; revisit with real users.

## Next Steps
1. Turn on PITR and Retain on the table and time one restore (F02).
2. Move the create key into Secrets Manager with a constant-time compare and rotate it (F01).
3. Make `AlertEmail` required for live stacks and confirm the SNS subscription before the next demo (F03).
4. Add a composite alarm so one fault sends one email, then re-run `scripts/drill.sh start send` to prove it (F03).
5. Add a CI workflow that runs the 39 pytest tests and `sam validate --lint` before any deploy (F05).
