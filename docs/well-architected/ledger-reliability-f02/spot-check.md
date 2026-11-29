# Spot-check — run 20261129T065706Z-rf02 — CONFIDENTIAL

Sample: first BP of S01 and of 9 other shards (S04, S05, S07, S08, S10, S12, S13, S15, S16) and the first 5 BPs in manifest order (REL01-BP01..BP05), 14 distinct pages. No page_unreadable rows. Each page was re-read fresh by the orchestrating agent with the web fetch tool (not by the worker that wrote the row) and the outcome quote, the tail quote and, where the row has one, the antipattern_hit line were each checked on the page. Matching uses the verbatim rule.

| BP ID | shard | outcome quote found | tail quote found | total_length row / now | pass |
| --- | --- | --- | --- | --- | --- |
| REL09-BP01 | S01 | yes | yes | length not reported / length not reported | pass |
| REL11-BP05 | S04 | yes | yes | length not reported / length not reported | pass |
| REL05-BP01 | S05 | yes | yes | length not reported / length not reported | pass |
| REL06-BP01 | S07 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| REL06-BP05 | S08 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| REL08-BP01 | S10 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| REL12-BP01 | S12 | yes | yes | length not reported / length not reported | pass |
| REL01-BP01 | S13 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| REL01-BP02 | S13 | yes | yes | length not reported / length not reported | pass |
| REL01-BP03 | S13 | yes | yes | length not reported / length not reported | pass |
| REL01-BP04 | S14 | yes | yes (antipattern_hit found) | length not reported / length not reported | pass |
| REL01-BP05 | S14 | yes | yes | length not reported / length not reported | pass |
| REL02-BP01 | S15 | yes | yes | length not reported / length not reported | pass |
| REL07-BP01 | S16 | yes | yes | length not reported / length not reported | pass |

Totals: 14 sampled, 14 passed, 0 failed, 0 unreadable, 0 shards redone. The web fetch tool reports no page length, so the length column cannot be compared; the rows rest on their quotes. The fetch tool summarises pages with a model, so the check is agent-checked, not machine-verified.
