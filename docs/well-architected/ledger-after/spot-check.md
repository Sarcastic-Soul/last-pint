# Spot-check — run 20261125T165325Z-af01 — CONFIDENTIAL

Fixed sample: first BP of S01 and of shards ceil(i x 57 / 10) for i = 2..10 (S12, S18, S23, S29, S35, S40, S46, S52, S57), plus the first 5 web_fetch rows in manifest order (OPS01-BP01..BP04, OPS02-BP01). No page_unreadable rows. Re-read fresh by the orchestrating agent with the web-fetch tool (not by the worker that wrote the row). Matching uses the verbatim rule.

| BP ID | shard | outcome quote found | tail quote found | total_length row / now | pass |
| --- | --- | --- | --- | --- | --- |
| REL11-BP01 | S01 | yes | yes | length not reported / length not reported | pass |
| SUS03-BP01 | S12 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| OPS05-BP01 | S18 | yes | yes | length not reported / length not reported | pass |
| PERF02-BP01 | S23 | yes | yes | length not reported / length not reported | pass |
| SEC01-BP01 | S29 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| SEC10-BP01 | S35 | yes | yes | length not reported / length not reported | pass |
| REL02-BP01 | S40 | yes | yes | length not reported / length not reported | pass |
| PERF04-BP01 | S46 | yes | yes | length not reported / length not reported | pass |
| COST05-BP04 | S52 | yes | yes | length not reported / length not reported | pass |
| SUS04-BP01 | S57 | yes | yes | length not reported / length not reported | pass |
| OPS01-BP01 | S08 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| OPS01-BP02 | S08 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| OPS01-BP03 | S08 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| OPS01-BP04 | S08 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| OPS02-BP01 | S17 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |

Totals: 15 sampled, 15 passed, 0 failed, 0 unreadable, 0 shards redone. The web-fetch tool reports no page length, so the length column cannot be compared; the rows rest on their two quotes. Agent-checked, not machine-verified.
