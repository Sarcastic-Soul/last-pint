# Before / after evidence: Last Pint F01 ("failures are silent")

Test stack `last-pint-test` (us-east-1), created 2026-11-25 so the live `last-pint`
stack (still being judged in another hackathon until Nov 27) was never touched.
Faults were staged with `scripts/drill.sh` and each run was recorded with `scripts/run_need.sh` (an explicit IAM Deny on one function
role). Each folder has `board.json`, `board.png`, `execution.json`, `history.json`
and, after the fix, the alarm state and SNS action history.

- Before = commit f49eb29 (app code identical to c4b542c, plus the drill script).
- After = commit 1bd5c7b (the fix), redeployed at 1d7c583 (text fix only).

## Results

| Drill | Before | After |
|---|---|---|
| `send`: workflow cannot invoke the simulator | Execution **SUCCEEDED**. Board: "Stopped short ... The coordinator should widen the search". No alarm, no topic existed. 14 invites closed as if the need just ran out of donors. | Execution **FAILED** (`WaveFailed`). Board: red "Failed: system fault", "Stopped by a system fault in SendInvites (ClientError) ... This is not a donor shortage". `lambda-errors` alarm fired 38 s after the failure, `workflow-failed` 71 s after, both published to SNS. |
| `simulator`: simulator cannot query the table | Simulator crashed in every wave (retries 0, no destination). Nobody was told. The planner read the silence as "Past waves had 0% yield" and started asking donors who were asked recently. Need ended SHORT, execution SUCCEEDED. | Same crash, but `lambda-errors` (22:17) and `simulator-dlq` (22:17) fired and published to SNS. 3 failed events (one per wave) sat in the DLQ with need id, wave and the exact AccessDenied error, ready to replay. The board still shows SHORT: this is the simulator (demo infrastructure), not the workflow. |
| `ses`: workflow cannot send email | Not re-run on the old code. In the old code a refused email only wrote a log line (`workflow.py` `send`, `log.warning`) and quietly went to the outbox. | Board event "Email could not be sent to Asha R. The invite is in the outbox instead." `EmailSendFailed` EMF metric = 1, `email-failed` alarm fired at 22:34:41 and published to SNS. Need still FILLED 6/6 from other donors. |
| Control: no fault | n/a | Need FILLED 3/3 in 1 wave, execution SUCCEEDED, no alarm changed state: no false alarms. |

## Follow-up after the second review (2026-11-27, commit de26d1b)

The second review found that one fault fired two emails and that the alert email was
optional. The fix: one composite alarm, `system-fault`, is the only thing that emails; the
six alarms are console-only; `AlertEmail` is required. Two `send` drills on the fixed stack:

| Run | What happened |
|---|---|
| `after/send-drill-one-email` (alarms looked at 1 of 1 minutes) | Failure 05:15:42 UTC. `workflow-failed` fired, `system-fault` emailed at 05:16:05 (23 s) and again when it cleared. But `lambda-errors` **never fired**, although the Lambda `Errors` metric shows 1 for 05:15. Its data point landed after the 05:16:19 check of the 05:15 minute, and the next check looked only at 05:16. A real Lambda error, missed. |
| `after/send-drill-lookback` (alarms look at the last 3 minutes, 1 bad point fires) | Failure 05:22:19 UTC. `lambda-errors` fired at 05:23:18 (59 s), `system-fault` emailed at 05:23:18, `workflow-failed` fired 22 s later at 05:23:40 and sent **no second email**. All cleared by 05:26:40, one "OK" email. One fault, two child alarms, one alert. |

The review's SMART goal for F01 was "a forced failure emails the owner within 5 minutes".
Measured: 23 to 71 seconds from failure to the SNS publish across all `send` runs.

## Notes

- `before/simulator-drill-mixed-*`: two early runs where an IAM Deny that had been removed
  minutes earlier was still applied to wave 2 (IAM is eventually consistent). Kept for
  honesty; use `simulator-drill-clean` instead. The drill script and docs now warn about it.
- The SNS email subscription was still "PendingConfirmation" during these runs (it was
  confirmed on 2026-11-26), so the proof of notification here is the alarm history
  ("Successfully executed action arn:aws:sns:...:last-pint-test-alerts"), not an inbox screenshot.
- Each O- run sent 1 real invite email to a hero inbox (MAIL_MODE=ses), except the `ses` drill.

## F02: restore drill (2026-11-29)

The second review's other High finding, F02, was that the only table had no
point-in-time recovery, no backup, no `Retain` policy and no restore test. The fix
turns on PITR (7 days) and sets `DeletionPolicy` and `UpdateReplacePolicy` to
`Retain`. It was deployed to `last-pint-test` only. CloudFormation updated the
table in place, with no replacement.

`after/restore-drill/` records one run of `scripts/restore_drill.py` on need
`XsxpJzZkYzzN` (FILLED 3/3, recorded first with `run_need.sh` in `need/`):

| Step | Time (UTC) | Result |
|---|---|---|
| Copy the need's items | 06:54:21 | 34 items, board answers 200 |
| Wait until PITR covers that moment | 06:54:21 to 06:59:27 | Restore point 06:54:27 (PITR lags real time by about 5 minutes) |
| Delete the items | 06:59:31 | Board answers 404: the need is gone |
| Restore the table to 06:54:27 into a new table | 06:59:32 to 07:03:54 | ACTIVE after **262 s** |
| Compare | 07:03:55 | 34 items, **identical** to the copy |
| Copy back, delete the restored table | 07:03:56 | Board answers 200 again |

Recovery point about 5 minutes, recovery time about 5 minutes for this table.
