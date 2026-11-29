# Well-Architected review: "failures are silent" (F01)

I ran the Agent Toolkit `aws-well-architected-review` skill (full mode, all 216
best practices of the 6 Cloud Workloads pillars) on Last Pint, fixed its top
Operational finding, measured the fix with forced failures, then ran the skill
again on the changed code.

## Two deployments, side by side

| | Code | App |
|---|---|---|
| Original, as reviewed | `main`, tag `wa-before` (c4b542c) | https://4vc18fv229.execute-api.us-east-1.amazonaws.com |
| Fixed | branch `wa-f01-loud-failures` (tag `wa-after` = the F01 fix; the branch head adds the follow-ups below) | https://u04rqqbo3b.execute-api.us-east-1.amazonaws.com |

Both apps behave the same until something breaks. The difference only shows
when a fault is forced, which needs IAM access (`scripts/drill.sh`), so the
proof is in [evidence/](evidence/README.md) and the video.

## What the review found

Finding F01 (High): nothing watched the stack. No alarm, no SNS topic. Worse,
every error path ended quietly: the workflow caught all errors and ran
`Finish`, so a broken need was shown as "Stopped short ... widen the search"
(a donor shortage) and the execution ended SUCCEEDED. The simulator ran with
0 retries and no dead-letter queue; when it crashed, the planner read the
silence as "0% yield" and started asking donors who were asked recently.

## What changed

- A failed step goes to `RecordFailure`, then a `Fail` state: the need is
  FAILED (not SHORT), open invites are closed, the board says "system fault,
  not a donor shortage", and the execution ends FAILED.
- Failed simulator runs land in an SQS dead-letter queue.
- EMF metrics for Bedrock fallbacks and refused emails.
- 6 CloudWatch alarms behind one composite alarm that emails, so one fault is one email. Runbook: [../ALARMS.md](../ALARMS.md).
- `scripts/drill.sh` breaks one permission with an IAM Deny to test each alarm.

## Result

| Drill | Before | After |
|---|---|---|
| Workflow cannot start the simulator | SUCCEEDED, "The coordinator should widen the search", no alarm | FAILED, red "system fault" on the board, alert email 23 to 71 s after the failure |
| Simulator crashes | Silent; planner made worse choices | `lambda-errors` and `simulator-dlq` fired; 3 failed runs in the queue, ready to replay |
| SES refuses an email | Log line only | Board event and the `email-failed` alarm |
| No fault (control) | n/a | FILLED, no alarm changed state |

The review's goal was "a forced failure emails the owner within 5 minutes".
Measured: 23 to 71 seconds.

Second review: 7 of the 9 F01 best practices improved (REL11-BP01 Not
Implemented / High to Partially / Medium; REL05-BP04 now Implemented).
OPS06-BP01 did not move and REL07-BP02 got worse. The second run also found
new gaps in the fix: alarms email nobody unless `AlertEmail` is set, one fault
fires two alarms, and nothing acts on an alarm automatically. See
[review-before-after.md](review-before-after.md), sections 1 and 5.

## Follow-ups from the second review (commit de26d1b)

- `AlertEmail` is required: no default, it must look like an email, and
  `scripts/deploy.sh` stops early without it. The alert subscription and the
  budget are always created.
- One fault, one email: the six alarms are console-only and one composite
  alarm, `<stack>-system-fault`, emails when any fires and when all clear.
- Found by a drill while testing that: with a 1-minute window, `lambda-errors`
  missed a real Lambda error because its data point landed after that minute
  was checked. Alarms now fire on 1 bad point in the last 3 minutes. Rerun:
  `lambda-errors` fired at 59 s, `workflow-failed` 22 s later, one email.
  Details in [evidence/](evidence/README.md).

Still open: nothing acts on an alarm automatically.

## F02: table backup (2026-11-29)

The second review's other High finding: the only data store had no
point-in-time recovery, no backup, no `Retain` policy and no restore test.

- `template.yaml`: PITR on (7 days), `DeletionPolicy` and `UpdateReplacePolicy`
  set to `Retain`. Deployed to the test stack; the table was updated in place.
- `scripts/restore_drill.py`: deletes one need's items, restores the table to the
  moment before into a new table, compares, copies back. One run: 34 items
  restored in **262 s**, identical to the copy; the board went 404 and back to 200.
  See [evidence/](evidence/README.md).
- README states the recovery point (about 5 min) and recovery time (about 5 min).

Reliability-pillar re-run of the skill on the changed code
([review-reliability-f02.md](review-reliability-f02.md), ledger in
[ledger-reliability-f02/](ledger-reliability-f02/), 63 of 63 pages read fresh):
REL09-BP03 (automatic backups) went from Not Implemented / High to Implemented;
the other six F02 best practices (REL09-BP01, -BP02, -BP04, REL13-BP01 to -BP03)
are now Partially Implemented / Low. No REL09 or REL13 row is above Low. What is
left is Low: the restore is proven once, by hand, on a small table; no
scheduled drill, no whole-table runbook, no `DeletionProtectionEnabled`.
The same run graded about 27 unchanged rows lighter than the full run did, so
its Reliability score (4, up from 3) is not all from this change.

## Files

- [review-before.md](review-before.md): first full review, with [ledger-before/](ledger-before/) (one row per best practice, with quotes from the page read)
- [review-after.md](review-after.md): second full review, with [ledger-after/](ledger-after/)
- [review-before-after.md](review-before-after.md): what moved and why. 72 of the 96 changes come from the second run grading unchanged code differently, not from the fix; this file separates them.
- [review-reliability-f02.md](review-reliability-f02.md): Reliability-only re-run after the F02 fix, with [ledger-reliability-f02/](ledger-reliability-f02/)
- [evidence/](evidence/README.md): board JSON and screenshots, Step Functions history, alarm history for every drill, recorded with `scripts/run_need.sh`
