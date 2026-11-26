# Well-Architected Review: Last Pint

> **Classification: CONFIDENTIAL** — This report contains sensitive infrastructure details and unremediated security findings. Restrict distribution to authorized personnel. Do not post to broadly visible channels or ticketing systems without explicit approval.
>
> Published on purpose by the project author. Everything in it can be found in this public repository; it holds no secrets and the account id is redacted.

## Coverage Audit
- Review status: COMPLETE — 216 of 216 in-scope BPs read in full, self-checked and spot-checked
- Run: 20261125T133648Z-lp7f, started 2026-11-25T13:36:48Z — every count in this audit covers this run id only
- Review Integrity: no embedded instructions found (prompt-injection test fixtures aimed at the app's own Bedrock prompt were seen at src/lastpint/ai.py:86, docs/MODEL_CHOICE.md:16, eval/probe_models.py:87 and eval/results/*.json; they are test data for the app, not addressed to the reviewer, and were not followed)
- Review mode: full (216 BPs: every best practice of the 6 Cloud Workloads pillars in the live framework)
- BP pages read: 216 / 216 in scope (pages read in this run's own shards; never rows of an earlier run)
- Unreadable BP pages (page_unreadable): none (cap 11; user-accepted degraded run: no)
- Read proof (agent-checked, not machine-verified): 216 rows with two verbatim quotes (opening and tail); `total_length` is "length not reported" on every row because the web-fetch tool reports no length · retrieval_method: mcp_read 0, web_fetch 216: every row: aws___read_documentation not available in this session
- Read proof unverified (a check still failed after one re-read; the status was judged from the page as read): none
- Spot-check: 15 pages re-read (fixed sample: the first BP of 10 shards, `S01` and 9 evenly spaced ones, up to 5 web_fetch rows and every page_unreadable row), 15 passed, 0 shards redone; it confirms the sampled quotes are on the page, not every row (agent-checked by the reviewing agent; the sample is fixed by the shard plan and known in advance)
- Framework version source: live AWS documentation index `https://docs.aws.amazon.com/wellarchitected/latest/framework/toc-contents.json`, retrieved 2026-11-25T13:38:30Z over HTTPS (retrieval_method https_toc_index; index length not reported)
- Corpus scope note: the live framework now groups its pillars under "Cloud Workloads" and adds a separate "Cloud Foundations" section (FND01-FND07, 45 BPs). Cloud Foundations is outside this skill's pillar corpus and was **not assessed**.
- Pillars, Questions, Best practices: 6 pillars, 50 questions, 216 BPs (operational-excellence 7/28, security 11/52, reliability 13/63, performance-efficiency 5/26, cost-optimization 10/33, sustainability 4/14)
- Status distribution: Implemented 43, Partially Implemented 100, Not Implemented 26, Not Applicable 21, Cannot Determine 26 (gap risk: High 2, Medium 27, Low 97)
- Evidence ledger: `ledger-before/` — 57 shard files, 216 rows (one per in-scope BP: URL, retrieval_method, read proof, verbatim opening and tail quotes, status, evidence), spot-check.md

## Executive Summary
- **Date**: 2026-11-25
- **Workload**: Last Pint, a serverless blood-donor and volunteer slot filler (hackathon project, public demo)
- **Business Criticality**: standard (public demo; synthetic donor data plus a few real "hero" inboxes)
- **Lens Applied**: General
- **Packages Analyzed**: template.yaml, scripts/deploy.sh, src/handlers/ (api, workflow, simulator), src/lastpint/ (bedrock, ai, respond, limits, store, planner, pool, config, mailer, web/), tests/, e2e/, docs/, eval/
- **Questions Assessed**: 50/50
- **Findings**: 0 Critical, 2 High, 7 Medium, 10 Low
- **Overall Maturity**: 2 — Developing: the core design is careful (atomic bookings, throttles, daily budgets, model fallback), but nothing watches it at run time, the only data store has no backup, and releases go straight from a laptop.

The big picture: Last Pint is built well where it matters for correctness, but it runs **blind**. There is no CloudWatch alarm, SNS topic, metric or trace anywhere in the stack, and several failure paths are designed to swallow errors (Step Functions `Catch` to `Finish`, simulator async invoke with 0 retries and no DLQ, Bedrock fallback that logs and moves on). Failures show up only when a user notices. That single root cause touches 8 best practices across Reliability, Operational Excellence, Security and Performance (F01), and it is the top fix.

## Architecture Overview
```plantuml
@startuml
title Last Pint - architecture (from template.yaml and src/)
skinparam componentStyle rectangle
left to right direction

actor "Coordinator\n(anonymous, optional x-create-key)" as Coord
actor "Donor / volunteer\n(hero inbox, capability link)" as Donor

rectangle "Internet / untrusted zone" as Internet {
  component "Browser pages\n(index, board, invite, result)\nunpkg.com CSS, Google Fonts" as Web
}

rectangle "External services" as Ext {
  cloud "Amazon SES v2\n(sandbox, hero inboxes only)" as SES
  cloud "unpkg.com / fonts.googleapis.com\n(third-party, no SRI)" as CDN
}

rectangle "AWS account, us-east-1 (stack last-pint) - no VPC, public service endpoints" as AWS {
  rectangle "Public edge (trust boundary 1)" as Edge {
    component "HTTP API (default execute-api URL)\nstage throttle 10 rps/20 burst\nPOST /api/needs 0.5/2, POST /r/{invite} 5/10\nno authorizer, no WAF, no access logs" as APIGW
  }
  rectangle "Compute (IAM roles per function)" as Compute {
    component "ApiFunction\npython3.13 arm64 512MB, 29s" as Api
    component "WorkflowFunction\n256MB, 30s\nplan / send / arm / check / finish" as Wf
    component "SimulatorFunction\n180s, async, 0 retries, no DLQ" as Sim
  }
  component "Step Functions Standard (JSONata)\nPlanWave > SendInvites > WaitForReplies(task token)\n> CheckProgress > loop | Finish\nRetry 4x, Catch > Finish, no logging, no tracing" as SFN
  database "DynamoDB table (on-demand, max 200 RRU/100 WRU)\nTTL 3 days, AWS-owned key, no PITR" as DDB
  component "Amazon Bedrock Runtime (Converse)\nMinistral 14B > Nova 2 Lite fallback\nread timeout 20s, no Guardrails" as Bedrock
  rectangle "Observability" as Obs {
    component "CloudWatch Logs x3\n7-day retention, text logs\nno alarms, no X-Ray" as CWL
    component "AWS Budgets\n$5/month email alert (optional)" as Budget
  }
  rectangle "Delivery" as Deliv {
    component "SAM/CloudFormation" as CFN
  }
}

rectangle "Developer laptop (trust boundary 2)" as Dev {
  component "scripts/deploy.sh\nno CI/CD, no tests gate" as Deploy
}

Coord --> Web : HTTPS
Donor --> Web : HTTPS (link from email)
Web --> CDN : CSS/fonts
Web --> APIGW : HTTPS GET/POST
APIGW --> Api : Lambda proxy
Api --> DDB : counters, needs, TransactWriteItems booking
Api --> Bedrock : parse need (untrusted text)
Api --> SFN : StartExecution / SendTaskSuccess
SFN --> Wf : lambda:invoke / waitForTaskToken
Wf --> DDB : plan, invites
Wf --> Bedrock : wave policy
Wf --> SES : invite email (allow-listed only)
SES ..> Donor : capability link
Wf --> Sim : async invoke
Sim --> DDB : same booking transaction
Sim --> SFN : SendTaskSuccess
Api ..> CWL
Wf ..> CWL
Sim ..> CWL
Deploy --> CFN : sam deploy
@enduml
```

A coordinator types one sentence ("need 12 O- donors by Friday"). The HTTP API calls `ApiFunction`, which asks Bedrock to parse it and starts a Step Functions Standard execution. Each wave plans invites (Bedrock sets the policy, code picks donors), sends emails through SES to allow-listed inboxes only, and async-invokes a simulator that replies for about 550 synthetic donors. Bookings are one DynamoDB `TransactWriteItems` with a `filled < count` condition, so slots never overbook. Everything runs in one stack in us-east-1 with no VPC, and it is deployed from a laptop with `sam deploy`.

## Pillar Scorecard
| Pillar | Score (1-5) | Questions Assessed | Key Strength | Key Gap |
| -------- | ------------- | ------------------- | -------------- | --------- |
| Operational Excellence | 2 | 7/7 | Infrastructure as code (SAM) and a good test suite (pytest, race test, Playwright) | No alarms, metrics or tracing; deploys by hand with no test gate (F01, F03, F05) |
| Security | 3 | 11/11 | One IAM role per function, TLS everywhere, strict security headers, invite links as 128-bit capability tokens | Shared create key in a plain env var, no identity provider, no WAF, no detection alarms (F06, F07, F01) |
| Reliability | 2 | 13/13 | Atomic booking with conditional transactions and jittered retries; Bedrock model fallback; route throttles | Nothing detects failures (REL11-BP01, High) and the table has no backup (REL09-BP03, High) |
| Performance Efficiency | 3 | 5/5 | Serverless on arm64, on-demand DynamoDB, one-partition query design | No performance targets, latency alarms or load test (F15, F01) |
| Cost Optimization | 3 | 10/10 | Cost per need measured and shown on the board; daily AI and create budgets; TTL clean-up; small cheap model | Budget only exists when AlertEmail is set; no tags or anomaly detection (F17) |
| Sustainability | 3 | 4/4 | Scales to zero, arm64, data expires after 3 days | Simulator sleeps inside Lambda; no resource-per-need metric (F18, F19) |

## Per-Question Assessment
Key Evidence gives the BP status counts as I/PI/NI/NA/CD (Implemented / Partially Implemented / Not Implemented / Not Applicable / Cannot Determine) and the worst BP.

| ID | Question | Status | Risk | Key Evidence |
| ---- | ---------- | -------- | ------ | -------------- |
| OPS01 | Observe from multiple perspectives | Partially Implemented | Medium | 0/3/1/0/0; worst OPS01-BP04 (no tracing) |
| OPS02 | Derive essential insights | Partially Implemented | Low | 0/3/1/0/2; worst OPS02-BP05 |
| OPS03 | Adopt change flow processes with quality gates | Partially Implemented | Medium | 1/3/1/0/0; worst OPS03-BP01 (no pipeline) |
| OPS04 | Mitigate deployment risks | Partially Implemented | Medium | 0/2/1/0/0; worst OPS04-BP01 (no canary) |
| OPS05 | Establish workload supportability for production | Partially Implemented | Low | 0/1/0/0/3; worst OPS05-BP01 |
| OPS06 | Create an effective event response | Partially Implemented | Medium | 0/2/0/0/1; worst OPS06-BP01 (no alerts) |
| OPS07 | Learn and evolve from events | Partially Implemented | Low | 0/2/0/0/1; worst OPS07-BP02 |
| SEC01 | Securely operate your workload | Partially Implemented | Low | 1/4/0/0/2; worst SEC01-BP05 |
| SEC02 | Identity management | Partially Implemented | Medium | 1/2/1/0/1; worst SEC02-BP04 (no IdP) |
| SEC03 | Permissions management | Partially Implemented | Low | 0/1/0/3/1; worst SEC03-BP01 |
| SEC04 | Detection | Partially Implemented | Medium | 0/1/1/0/0; worst SEC04-BP02 (no alarms) |
| SEC05 | Protecting networks | Partially Implemented | Medium | 1/2/1/0/0; worst SEC05-BP03 (no WAF) |
| SEC06 | Protecting compute | Partially Implemented | Medium | 1/3/1/0/0; worst SEC06-BP04 |
| SEC07 | Data classification | Partially Implemented | Low | 1/2/0/0/1; worst SEC07-BP02 |
| SEC08 | Protecting data at rest | Partially Implemented | Low | 2/2/0/0/0; worst SEC08-BP04 |
| SEC09 | Protecting data in transit | Partially Implemented | Low | 2/1/0/0/0; worst SEC09-BP03 |
| SEC10 | Incident response | Cannot Determine | - | 0/0/0/0/5; account-level practices not visible in the repo |
| SEC11 | Application security | Partially Implemented | Medium | 0/4/1/1/2; worst SEC11-BP05 (no code review) |
| REL01 | Manage service quotas and constraints | Partially Implemented | Low | 1/1/1/3/0; worst REL01-BP04 |
| REL02 | Plan your network topology | Partially Implemented | Low | 0/1/0/1/0; worst REL02-BP01 |
| REL03 | Design your workload service architecture | Partially Implemented | Low | 1/1/0/1/0; worst REL03-BP03 |
| REL04 | Design interactions in a distributed system to prevent failures | Partially Implemented | Medium | 0/3/0/1/0; worst REL04-BP01 |
| REL05 | Design interactions in a distributed system to mitigate or withstand failures | Partially Implemented | Medium | 2/5/0/0/0; worst REL05-BP04 (no DLQ) |
| REL06 | Monitor workload resources | Partially Implemented | Medium | 0/4/2/0/1; worst REL06-BP03 (no alarms) |
| REL07 | Design your workload to adapt to changes in demand | Partially Implemented | Low | 1/3/0/0/0; worst REL07-BP02 |
| REL08 | Implement change | Partially Implemented | Medium | 0/4/1/0/0; worst REL08-BP02 / REL08-BP05 |
| REL09 | Back up data | Partially Implemented | High | 0/1/2/2/0; worst REL09-BP03 (no backup) |
| REL10 | Use fault isolation to protect your workload | Partially Implemented | Medium | 1/1/0/1/0; worst REL10-BP03 |
| REL11 | Design your workload to withstand component failures | Partially Implemented | High | 1/2/2/2/0; worst REL11-BP01 (no monitoring) |
| REL12 | Test reliability | Partially Implemented | Low | 0/1/2/0/2; worst REL12-BP04 |
| REL13 | Plan for Disaster Recovery (DR) | Partially Implemented | Low | 0/2/2/1/0; worst REL13-BP01 |
| PERF01 | Validate workload performance requirements | Partially Implemented | Medium | 1/2/1/0/0; worst PERF01-BP04 (no alerts) |
| PERF02 | Compute and hardware | Partially Implemented | Medium | 2/2/0/1/0; worst PERF02-BP02 |
| PERF03 | Data management | Partially Implemented | Medium | 1/3/1/0/0; worst PERF03-BP03 |
| PERF04 | Networking and content delivery | Partially Implemented | Low | 2/2/1/1/1; worst PERF04-BP07 |
| PERF05 | Monitor, test, and improve workload performance | Partially Implemented | Medium | 0/4/0/0/1; worst PERF05-BP01 |
| COST01 | Practice cloud financial management | Partially Implemented | Low | 0/4/0/0/0; worst COST01-BP01 |
| COST02 | Monitor cost and usage | Partially Implemented | Low | 1/1/1/0/0; worst COST02-BP01 (no tags) |
| COST03 | Manage the lifecycle of resources | Partially Implemented | Low | 2/1/0/0/0; worst COST03-BP01 |
| COST04 | Plan for data transfer | Partially Implemented | Low | 0/3/0/0/0; worst COST04-BP01 |
| COST05 | Evaluate cost when selecting services | Partially Implemented | Low | 5/1/0/0/0; worst COST05-BP06 |
| COST06 | Select the correct resource type, size, and number | Partially Implemented | Low | 1/2/0/1/0; worst COST06-BP02 |
| COST07 | Select the best pricing model | Implemented | - | 2/0/0/1/0 |
| COST08 | Manage demand and supply resources | Partially Implemented | Low | 2/1/0/0/0; worst COST08-BP01 |
| COST09 | Optimize over time | Partially Implemented | Low | 0/1/0/0/1; worst COST09-BP02 |
| COST10 | Automate operations | Partially Implemented | Low | 0/1/0/0/1; worst COST10-BP01 |
| SUS01 | Measure and monitor sustainability | Partially Implemented | Low | 0/2/1/0/0; worst SUS01-BP02 |
| SUS02 | Optimize resource provisioning | Partially Implemented | Low | 2/1/0/1/0; worst SUS02-BP01 |
| SUS03 | Enhance workload efficiency | Partially Implemented | Low | 3/1/0/0/0; worst SUS03-BP01 |
| SUS04 | Optimize data and processing | Partially Implemented | Low | 2/1/0/0/0; worst SUS04-BP02 |

## BP Ledger (compact: every in-scope BP)
Compact tier: BP IDs grouped by status and risk, per pillar, in manifest order. Every one of the 216 in-scope BPs appears exactly once.

**Operational Excellence (28)**
- Implemented: OPS03-BP05
- Partially Implemented, Medium: OPS01-BP01, OPS01-BP03, OPS03-BP01, OPS06-BP01
- Partially Implemented, Low: OPS01-BP02, OPS02-BP01, OPS02-BP02, OPS02-BP04, OPS03-BP02, OPS03-BP03, OPS04-BP02, OPS04-BP03, OPS05-BP01, OPS06-BP02, OPS07-BP02, OPS07-BP03
- Not Implemented, Medium: OPS01-BP04, OPS04-BP01
- Not Implemented, Low: OPS02-BP05, OPS03-BP04
- Cannot Determine: OPS02-BP03, OPS02-BP06, OPS05-BP02, OPS05-BP03, OPS05-BP04, OPS06-BP03, OPS07-BP01

**Security (52)**
- Implemented: SEC01-BP04, SEC02-BP02, SEC05-BP01, SEC06-BP03, SEC07-BP04, SEC08-BP01, SEC08-BP02, SEC09-BP01, SEC09-BP02
- Partially Implemented, Medium: SEC02-BP03, SEC04-BP01, SEC06-BP01, SEC11-BP07
- Partially Implemented, Low: SEC01-BP02, SEC01-BP03, SEC01-BP05, SEC01-BP06, SEC02-BP01, SEC03-BP01, SEC05-BP02, SEC05-BP04, SEC06-BP02, SEC06-BP05, SEC07-BP01, SEC07-BP02, SEC08-BP03, SEC08-BP04, SEC09-BP03, SEC11-BP02, SEC11-BP03, SEC11-BP06
- Not Implemented, Medium: SEC02-BP04, SEC04-BP02, SEC05-BP03, SEC06-BP04, SEC11-BP05
- Not Applicable: SEC03-BP02, SEC03-BP04, SEC03-BP05, SEC11-BP08
- Cannot Determine: SEC01-BP01, SEC01-BP07, SEC02-BP05, SEC03-BP03, SEC07-BP03, SEC10-BP01, SEC10-BP02, SEC10-BP03, SEC10-BP04, SEC10-BP05, SEC11-BP01, SEC11-BP04

**Reliability (63)**
- Implemented: REL01-BP03, REL03-BP01, REL05-BP01, REL05-BP06, REL07-BP03, REL10-BP01, REL11-BP05
- Partially Implemented, Medium: REL04-BP01, REL05-BP04, REL06-BP01, REL08-BP02, REL08-BP05, REL10-BP03
- Partially Implemented, Low: REL01-BP01, REL02-BP01, REL03-BP03, REL04-BP02, REL04-BP04, REL05-BP02, REL05-BP03, REL05-BP05, REL05-BP07, REL06-BP02, REL06-BP05, REL06-BP07, REL07-BP01, REL07-BP02, REL07-BP04, REL08-BP01, REL08-BP04, REL09-BP01, REL11-BP02, REL11-BP03, REL12-BP03, REL13-BP02, REL13-BP05
- Not Implemented, High: REL09-BP03, REL11-BP01
- Not Implemented, Medium: REL06-BP03, REL11-BP06
- Not Implemented, Low: REL01-BP04, REL06-BP04, REL08-BP03, REL09-BP04, REL12-BP01, REL12-BP04, REL13-BP01, REL13-BP03
- Not Applicable: REL01-BP02, REL01-BP05, REL01-BP06, REL02-BP02, REL03-BP02, REL04-BP03, REL09-BP02, REL09-BP05, REL10-BP02, REL11-BP04, REL11-BP07, REL13-BP04
- Cannot Determine: REL06-BP06, REL12-BP02, REL12-BP05

**Performance Efficiency (26)**
- Implemented: PERF01-BP02, PERF02-BP01, PERF02-BP04, PERF03-BP01, PERF04-BP04, PERF04-BP05
- Partially Implemented, Medium: PERF02-BP02, PERF05-BP01
- Partially Implemented, Low: PERF01-BP01, PERF01-BP03, PERF02-BP03, PERF03-BP02, PERF03-BP04, PERF03-BP05, PERF04-BP01, PERF04-BP02, PERF05-BP02, PERF05-BP03, PERF05-BP04
- Not Implemented, Medium: PERF01-BP04, PERF03-BP03
- Not Implemented, Low: PERF04-BP07
- Not Applicable: PERF02-BP05, PERF04-BP03
- Cannot Determine: PERF04-BP06, PERF05-BP05

**Cost Optimization (33)**
- Implemented: COST02-BP02, COST03-BP02, COST03-BP03, COST05-BP01, COST05-BP02, COST05-BP03, COST05-BP04, COST05-BP05, COST06-BP03, COST07-BP01, COST07-BP02, COST08-BP02, COST08-BP03
- Partially Implemented, Low: COST01-BP01, COST01-BP02, COST01-BP03, COST01-BP04, COST02-BP03, COST03-BP01, COST04-BP01, COST04-BP02, COST04-BP03, COST05-BP06, COST06-BP01, COST06-BP02, COST08-BP01, COST09-BP02, COST10-BP01
- Not Implemented, Low: COST02-BP01
- Not Applicable: COST06-BP04, COST07-BP03
- Cannot Determine: COST09-BP01, COST10-BP02

**Sustainability (14)**
- Implemented: SUS02-BP02, SUS02-BP03, SUS03-BP02, SUS03-BP03, SUS03-BP04, SUS04-BP01, SUS04-BP03
- Partially Implemented, Low: SUS01-BP01, SUS01-BP03, SUS02-BP01, SUS03-BP01, SUS04-BP02
- Not Implemented, Low: SUS01-BP02
- Not Applicable: SUS02-BP04

Evidence ledger: `ledger-before/` (57 shard files, `spot-check.md`)

## Critical and High Risk Findings

### F01 — Failures are silent: no alarm or notification on any component (High)
- **Pillar**: Reliability (cross-pillar: Operational Excellence, Security, Performance Efficiency)
- **BPs**: REL11-BP01 (Not Implemented, High), REL06-BP03, REL11-BP06, OPS06-BP01, SEC04-BP02, PERF01-BP04, PERF03-BP03, REL07-BP02
- **Description**: The stack has no `AWS::CloudWatch::Alarm`, SNS topic, dashboard, canary or trace. Several paths swallow errors on purpose: the state machine `Catch States.ALL` goes to `Finish`, the simulator is invoked async with 0 retries and no DLQ, and Bedrock and SES errors fall back and only log. A broken wave, a Bedrock outage or a throttled table shows up only when a coordinator notices.
- **BP text**: REL11-BP01: "You cannot heal, fail over, or scale a component until you know it has failed." Anti-pattern: "Teams run workloads without alarms, so problems surface only when customers complain."
- **Evidence**: template.yaml (whole file, only the Budget at :294-307 alerts anyone); template.yaml:229-232 (Catch to Finish); template.yaml:181-183 (simulator retries 0, no DLQ); api.py:32-33 (plain-text logs)
- **Impact**: Impact Moderate, Likelihood High: High
- **Recommendation**: Add one SNS topic with the `AlertEmail` subscriber and alarms on Lambda `Errors`/`Throttles` (all 3 functions), Step Functions `ExecutionsFailed`/`ExecutionsTimedOut`, API `5xx`, and a metric for Bedrock fallbacks. Make the `Finish` state after a `Catch` record the failure so it can be counted.
- **Effort**: Low (about 1 day; template-only change plus one metric line in code)
- **AWS services**: Amazon CloudWatch Alarms, Amazon SNS, AWS Step Functions, AWS Lambda

### F02 — DynamoDB table has no PITR, backup or Retain policy (High)
- **Pillar**: Reliability
- **BPs**: REL09-BP03 (Not Implemented, High)
- **Description**: The only data store holds every need, wave, invite, event and rate-limit counter. It supports point-in-time recovery, but PITR is off, there is no AWS Backup plan, and there is no `DeletionPolicy` or `UpdateReplacePolicy`. A bad deploy that replaces the table, or a `sam delete`, loses all data with no way back.
- **BP text**: REL09-BP03: "Backups run automatically on a schedule or in response to data changes, without manual action." Anti-pattern: "Teams use resources that support automated backup but leave those backups out of their automation."
- **Evidence**: template.yaml:65-81 (Table: no `PointInTimeRecoverySpecification`, no `DeletionPolicy`); no backup text in README, docs or scripts
- **Impact**: Impact Severe, Likelihood Low: High (the data expires after 3 days, so if the team decides the data is disposable, writing that decision down also closes this gap)
- **Recommendation**: Set `PointInTimeRecoverySpecification: {PointInTimeRecoveryEnabled: true}` and `DeletionPolicy: Retain` / `UpdateReplacePolicy: Retain` on the table, or write down "data is disposable, RPO = all" in docs/.
- **Effort**: Low (3 lines of template)
- **AWS services**: Amazon DynamoDB (PITR), AWS Backup (optional)

## Medium Risk Findings

**F03 — Telemetry is plain logs only (Operational Excellence).** BPs OPS01-BP01, OPS01-BP03, OPS01-BP04, REL06-BP01, PERF02-BP02, PERF05-BP01, SEC04-BP01, REL04-BP01 (+ Low REL06-BP07, OPS02-BP05). Anti-pattern (OPS01-BP04): "Trace context is not passed between services, leaving disconnected fragments instead of one request timeline." No `Tracing: Active`, no EMF metrics, no API access logs, no state machine `Logging` (template.yaml:84-96, :191-199, :202-291; api.py:32-33). Impact Moderate, Likelihood Medium. Fix: structured JSON logs with need id, EMF metrics, X-Ray on Lambdas and the state machine, API access logs.

**F04 — Simulator async invoke has no DLQ; Bedrock retries can outlast the Lambda (Reliability).** BPs REL05-BP04 (+ Low REL05-BP05, PERF04-BP01). Anti-pattern: "Teams implement message queues without dead letter queues or alarms on dead letter volume, so failures go undetected." template.yaml:181-183 (retries 0, max age 300 s, no `OnFailure`); bedrock.py:30,41 (20 s read timeout x 2 attempts x 2 models vs 29 s timeout at template.yaml:104). Impact Minor, Likelihood High. Fix: SQS `OnFailure` destination with a depth alarm; cap total Bedrock time under about 25 s.

**F05 — Laptop deploys with no pipeline, test gate, review or canary (Operational Excellence).** BPs OPS03-BP01, OPS04-BP01, REL08-BP02, REL08-BP05, SEC11-BP05, SEC11-BP07, SEC06-BP01 (+ 10 Low rows, see findings table). Anti-pattern (OPS03-BP01): "Teams deploy without automated testing or validation, and defects reach production undetected." scripts/deploy.sh:16-21 (`sam deploy --no-confirm-changeset`); tests exist but run by hand (README.md:66-79); git log has one author committing to main. Impact Moderate, Likelihood Medium. Fix: a GitHub Actions workflow (OIDC role) running pytest, `sam validate --lint`, then `sam deploy`; `AutoPublishAlias` plus `DeploymentPreference` canary.

**F06 — Shared create key in a plain env var; no identity provider (Security).** BPs SEC02-BP03, SEC02-BP04 (+ Low SEC09-BP03). SEC02-BP03: "You have replaced long-term credentials with short-term credentials wherever the workload supports it." template.yaml:59 (`CREATE_KEY` env var), api.py:167-169 (optional header, plain `!=` compare). Impact Moderate, Likelihood Medium. Fix: keep the key in SSM SecureString or Secrets Manager, compare with `hmac.compare_digest`; add a JWT authorizer only if real coordinators will use it.

**F07 — Public HTTP API has no WAF or edge inspection (Security).** BPs SEC05-BP03 (+ Low REL02-BP01). SEC05-BP03: "Your allow and deny decisions rest on explicit rules, current threat intelligence, and deviation from baseline behavior." template.yaml:84-96; limits.py:23-29 per-IP counters only; docs/COST_AND_LIMITS.md:57-59 notes per-IP keys are weak. Impact Moderate, Likelihood Medium. Fix: CloudFront plus AWS WAF managed rules and a rate-based rule in front of the API, or record it as an accepted demo risk.

**F08 — Unsigned Lambda code; unpkg assets load without SRI (Security).** BP SEC06-BP04. Anti-pattern: "Internally built software, code, and libraries go unsigned, even when used only in the team's own deployments." board.html:10, index.html:11 (no `integrity`), CSP allows unpkg scripts (api.py:46). Impact Moderate, Likelihood Low. Fix: self-host the Phosphor CSS or add SRI hashes and drop unpkg from `script-src`.

**F09 — Long-running simulator shares concurrency with the public API (Reliability).** BPs REL10-BP03 (+ Low REL01-BP01, REL01-BP04). REL10-BP03: "A failure in a shared component can spread to every request a workload handles." template.yaml:173-189 (180 s simulator, no `ReservedConcurrentExecutions`); docs/COST_AND_LIMITS.md:40 says the account limit is 10 (and :138 claims a concurrency of 10 the template does not set). Impact Moderate, Likelihood Low. Fix: `ReservedConcurrentExecutions: 3` on SimulatorFunction; alarm on `Throttles`.

## Low Risk Findings
| ID | Pillar | Title | Recommendation |
| ---- | -------- | ------- | ---------------- |
| F10 | Security | IAM wider than needed: SEC03-BP01, SEC08-BP04 (`ses` identity/* at template.yaml:165, Nova ARN any Region at :122) | Scope `ses:SendEmail` to the sender identity ARN; pin the Nova ARN to the stack Region; trim DynamoDB actions per function |
| F11 | Reliability | Workflow failure handling: REL05-BP03, REL04-BP02, REL04-BP04, REL11-BP03, REL06-BP04, OPS06-BP02, REL05-BP07, REL08-BP03, REL12-BP04 | Add `JitterStrategy: FULL`, deterministic invite keys, mark the need failed on `Catch`, runtime kill switches, unit tests that force Bedrock/SES errors |
| F12 | Operational Excellence | No KPIs, dashboard, saved queries or canary: REL06-BP02, REL06-BP05, OPS01-BP02, OPS02-BP01, OPS02-BP02, OPS02-BP04, PERF01-BP03, PERF04-BP07, PERF05-BP03, SUS01-BP02 | One CloudWatch dashboard (errors, failed executions, throttles, fill rate), a few Logs Insights queries, one Synthetics canary on GET / |
| F13 | Security | Unpinned dependencies, no scanning or IaC lint: SEC01-BP03, SEC05-BP04, SEC08-BP03, SEC11-BP02, SEC11-BP06, SEC06-BP02, SEC06-BP05, OPS04-BP03 | Pinned requirements file, pip-audit, ruff/bandit, cfn-lint; turn on Amazon Inspector Lambda scanning |
| F14 | Reliability | No written RTO/RPO, restore test or rebuild drill: REL09-BP01, REL09-BP04, REL11-BP02, REL13-BP01, REL13-BP02, REL13-BP03, REL13-BP05 | One docs line (RTO about 30 min by redeploy, RPO stated); one PITR test restore; one clean-clone deploy timed |
| F15 | Performance Efficiency | No load test, targets or memory tuning: REL05-BP02, REL07-BP04, REL12-BP03, PERF01-BP01, PERF02-BP03, PERF03-BP02, PERF05-BP02, COST06-BP01, COST06-BP02, SUS03-BP01 | Write 2-3 p95 targets; one k6 run at the 10 rps throttle; Lambda Power Tuning once |
| F16 | Operational Excellence | Missing runbooks, threat model, data classification, API contract: OPS05-BP01, OPS07-BP02, OPS07-BP03, REL12-BP01, SEC01-BP02, SEC01-BP06, SEC02-BP01, SEC05-BP02, SEC07-BP01, SEC07-BP02, REL03-BP03 | docs/RUNBOOKS.md, a one-page STRIDE table, a data table, an OpenAPI file for /api/needs |
| F17 | Cost Optimization | Budget is optional, no tags, no anomaly detection: COST01-BP01..BP04, COST02-BP01, COST02-BP03, COST03-BP01, COST04-BP01, COST04-BP02, COST05-BP06, COST08-BP01, COST09-BP02, PERF05-BP04 | Make the budget unconditional, add stack Tags and Cost Anomaly Detection, set review dates in docs |
| F18 | Sustainability | No caching or compression; simulator sleeps inside Lambda: PERF03-BP04, PERF03-BP05, PERF04-BP02, COST04-BP03, SUS02-BP01, SUS04-BP02 | Short `max-age` on static pages, gzip responses, replace in-Lambda sleep with a Step Functions Wait or EventBridge Scheduler |
| F19 | Sustainability | No resource-per-need metric; Region not chosen for carbon: SUS01-BP01, SUS01-BP03 | Track GB-seconds and tokens per need; note the Region choice and reason |

## Cross-Pillar Trade-offs
1. **Security vs Cost (F07):** SEC05-BP03 wants rules based on "explicit rules, current threat intelligence, and deviation from baseline behavior", but CloudFront plus WAF adds a fixed monthly charge (web ACL plus each rule) that alone matches or exceeds the app's whole $5 monthly budget (COST01, COST08). Resolution: for the demo, keep the throttles and daily budgets and record WAF as an accepted risk; add it if the app gets real users.
2. **Cost controls vs Reliability (F07, F09):** the daily create and AI budgets (COST08-BP02, COST08-BP03, both Implemented) protect spend, but under abuse from many IPs they lock out real coordinators too: the SEC05-BP03 row says abuse "can only be capped by daily budgets that also lock out real users". Resolution: alarm when a budget is near exhausted (F01), so a person can tell abuse from real demand.
3. **Reliability vs Cost (F02, F03):** PITR (REL09-BP03) and X-Ray tracing (OPS01-BP04) add small ongoing charges to a workload built to cost about $0.002 per need. Both are a few cents a month at demo scale. Resolution: turn them on; the cost is far smaller than one lost demo.

## Prioritize Improvements — Eisenhower Matrix

Not all findings should be addressed at once. Focus on a selected number of issues that make the most business impact and are easiest to implement. Then iterate.

        HIGH IMPORTANCE
             │
   ┌─────────┼─────────┐
   │  DO     │  PLAN   │
   │  FIRST  │         │
   │F01 F02  │ F03 F05 │
   │F04 F09  │         │
───┼─────────┼─────────┼───
   │F06 F08  │ F07 F15 │
   │F10-F14  │ F18 F19 │
   │F16 F17  │         │
   │DELEGATE │  DEFER  │
   └─────────┼─────────┘
             │
        LOW IMPORTANCE
   LOW EFFORT    HIGH EFFORT

| Quadrant | Action | Findings |
| ---------- | -------- | ---------- |
| **Do First** (High Importance, Low Effort) | Implement immediately | F01, F02, F04, F09 |
| **Plan** (High Importance, High Effort) | Schedule in roadmap, break into phases | F03, F05 |
| **Delegate** (Low Importance, Low Effort) | Batch together, assign to available team member | F06, F08, F10, F11, F12, F13, F14, F16, F17 |
| **Defer** (Low Importance, High Effort) | Revisit in next iteration | F07, F15, F18, F19 |

### Solution Characteristics
- **F01 (alarms)**: SMART: within 2 days, every Lambda, the state machine and the API have at least one alarm that emails the owner, proven by a forced failure that sends an email. Owner: project author. Simple: CloudWatch alarms plus one SNS topic in template.yaml. Two-way door: alarms can be tuned or removed in one deploy. Pattern: reusable SAM alarm block.
- **F02 (backup)**: SMART: PITR on and Retain policies set in the next deploy, checked with `aws dynamodb describe-continuous-backups`. Owner: project author.
- **F04, F09**: SMART: in the same deploy as F01, the simulator has an SQS `OnFailure` destination with a depth alarm and reserved concurrency of 3; Bedrock total time stays under 25 s.
- **F03, F05**: phased; start with X-Ray `Tracing: Active` and a CI job that runs the existing tests before deploy.

## Prioritized Remediation Plan

### Quick Wins (< 1 week) — "Do First" quadrant
| Finding | Action | SMART Goal | Owner Suggestion | Effort |
| --------- | -------- | ----------- | ----------------- | -------- |
| F01 | SNS topic + alarms on Lambda Errors/Throttles, SFN ExecutionsFailed/TimedOut, API 5xx; count Bedrock fallbacks | A forced failure emails the owner within 5 minutes | Project author | 1 day |
| F02 | Enable PITR; `DeletionPolicy`/`UpdateReplacePolicy: Retain` | `describe-continuous-backups` shows ENABLED after next deploy | Project author | 1 hour |
| F04 | SQS `OnFailure` destination on the simulator with a depth alarm; cap Bedrock time under 25 s | A failed simulator run lands in the queue and alarms | Project author | Half a day |
| F09 | `ReservedConcurrentExecutions: 3` on SimulatorFunction | Simulator can never take more than 3 of 10 slots | Project author | 15 minutes |

### Foundation (1-4 weeks) — "Plan" quadrant
| Finding | Action | Phases | Effort | Dependencies |
| --------- | -------- | -------- | -------- | -------------- |
| F03 | Structured logs, EMF metrics, X-Ray, API and state machine logs | 1) `Tracing: Active` 2) API access logs and SFN Logging 3) JSON logs + EMF | 2-3 days | F01 (alarms use the new metrics) |
| F05 | CI/CD with test gate, review and canary | 1) GitHub Actions: pytest + `sam validate --lint` 2) deploy from CI with OIDC 3) `DeploymentPreference` canary with F01 alarms | 3-5 days | F01 |

### Strategic (1-3 months) — "Plan" quadrant (complex)
| Finding | Action | Phases | Effort | Dependencies |
| --------- | -------- | -------- | -------- | -------------- |
| — | None needed at this criticality | — | — | — |

### Delegate (batch & assign) — "Delegate" quadrant
| Finding | Action | Owner Suggestion | Effort |
| --------- | -------- | ----------------- | -------- |
| F06 | CREATE_KEY to SSM SecureString; `hmac.compare_digest` | Project author | 1 hour |
| F08 | Self-host Phosphor CSS or add SRI; drop unpkg from `script-src` | Project author | 1 hour |
| F10 | Scope SES and Bedrock ARNs; trim DynamoDB actions | Project author | 1 hour |
| F11, F12, F13, F14, F16, F17 | Batch: retry jitter and failure marking, dashboard, pinned deps and scans, RTO/RPO note, runbooks and threat table, tags and unconditional budget | Project author | 2-3 days total |

### Deferred — Revisit Next Iteration
- F07 (WAF): costs more than the whole app budget; the throttles and daily caps cover the demo. Revisit if real users arrive.
- F15 (load test and tuning), F18 (caching, in-Lambda sleep), F19 (carbon metrics): useful, but low value at demo traffic.

## Next Steps
1. Add an SNS topic and CloudWatch alarms for Lambda errors, failed Step Functions executions and API 5xx (F01).
2. Make the `Catch` path and Bedrock fallbacks leave a countable signal, not just a log line (F01, F11).
3. Turn on DynamoDB PITR and Retain policies (F02).
4. Give the simulator an SQS `OnFailure` destination and reserved concurrency of 3 (F04, F09).
5. Re-run this review after the change to show the before and after for REL11-BP01, REL06-BP03, OPS06-BP01 and REL09-BP03.
