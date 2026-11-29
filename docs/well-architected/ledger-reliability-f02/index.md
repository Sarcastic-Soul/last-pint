# Evidence ledger (Reliability pillar re-review after the F02 fix) — CONFIDENTIAL

> **Classification: CONFIDENTIAL** — sensitive infrastructure details and unremediated findings.

- Workload: Last Pint (branch wa-f01-loud-failures, working tree with uncommitted F02 changes on top of HEAD 87bf0eb)
- Run id: 20261129T065706Z-rf02
- Review mode: pillar-scoped, Reliability only (63 BPs, 16 shards), criticality standard, lens General

Each `Snn.md` file holds the rows of one shard (one block per BP: URL, retrieval_method, read proof, verbatim opening and tail quotes, anti-pattern hit, status, risk, evidence, reason, recommendation); `spot-check.md` holds the re-read sample. The rows were checked by the reviewing agent, not machine-verified. Every page was read fresh in this run (web fetch tool, which reports no page length); no row was copied from the earlier ledgers. Shards S03 to S16 were judged by worker agents that read the pages and wrote their own shard file; the orchestrator checked each file.
