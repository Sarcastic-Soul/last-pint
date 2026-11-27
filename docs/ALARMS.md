# Alarms and failure drills

Before this, nothing in the stack watched for failures. Every error path ended
quietly: the workflow caught all errors and ran `Finish`, so a broken need was
shown as "Stopped short" (a donor shortage) and the execution was marked
SUCCEEDED. The simulator was run with 0 retries and no dead-letter queue. A
failed Bedrock or SES call only wrote a log line.

Now every failure leaves a signal a person gets by email:

| Alarm | Fires when | What the user sees | Check first |
|---|---|---|---|
| `<stack>-workflow-failed` | A Step Functions execution FAILED or TIMED_OUT | Board: red "Failed: system fault" pill and the failed step, open invites closed | Step Functions console, the failed execution: which state, and the `cause` |
| `<stack>-lambda-errors` | Any of api, workflow, simulator crashed, timed out or was throttled | Depends on the function | The function's log group (`/aws/lambda/<stack>-<fn>`) |
| `<stack>-api-5xx` | The HTTP API returned a 5xx | An error page or "AI is busy" when creating a need | API log group; often the same cause as `ai-unavailable` |
| `<stack>-simulator-dlq` | A failed simulator run is waiting in the dead-letter queue | Simulated donors in that wave never answer, so the need ends short | Read the message in `<stack>-simulator-dlq`: it holds the event and the error. Purge the queue when done; the alarm stays on until then |
| `<stack>-ai-unavailable` | Both Bedrock models failed, or the daily AI budget is used up | Waves use the fixed-rule plan; new needs get "AI is busy" | Bedrock model access and quotas; the `day#ai` counter |
| `<stack>-email-failed` | SES refused an invite | Board event "Email could not be sent to ...", invite stays in the outbox | SES sandbox and identity verification; the workflow log |

All six use 1-minute periods, fire on 1 bad data point in the last 3 minutes
and treat "no data" as OK. The 3-minute look-back matters: AWS metrics can land
a minute late, and with a 1-minute window a drill showed `lambda-errors` missing
a real Lambda error (the point arrived after that minute was checked). They email nobody themselves. One fault often trips two of them (a
workflow crash is both a failed execution and a Lambda error), so the email
comes from one composite alarm, `<stack>-system-fault`. It fires when any of the
six does, its email names the alarm that tripped it (the state reason, with
`triggeringAlarms`), and it emails again when everything is clear. One fault,
one email.

While `system-fault` is in ALARM, a second fault sends no new email. Fix the
first cause and purge the simulator DLQ, or `simulator-dlq` keeps it in ALARM.
The six alarms still show every fault in the CloudWatch console.

The email goes to the SNS topic `<stack>-alerts`. `ALERT_EMAIL` is required:
the template rejects a deploy without a valid address and `scripts/deploy.sh`
stops early. Click the confirmation link SNS sends after the first deploy;
until then the alarms change state but email nobody.

## The failure path in the workflow

```
PlanWave / SendInvites / WaitForReplies / CheckProgress
   │ any error after retries
   ▼
RecordFailure  (need -> FAILED, failedStep, open invites closed, board event)
   ▼
Failed         (Fail state: the execution ends FAILED, so ExecutionsFailed counts it)
```

A real shortage (waves ran, not enough yes answers) still ends in `Finish`
with SHORT. A system fault no longer looks like one.

The board only shows the failed step and the error type. The full error
cause (it can hold ARNs and account ids) goes to the workflow log.

## Custom metrics

Written as CloudWatch embedded metric format lines (`src/lastpint/metrics.py`),
namespace `LastPint`, dimension `Stack`:

- `ModelCallFailed`: one model attempt failed and the chain moved on. No alarm:
  the fallback model covers a single failure.
- `AiUnavailable`: no model could answer (or the AI budget is used up).
- `EmailSendFailed`: SES refused an invite.

## Drills

`scripts/drill.sh` breaks one permission with an explicit IAM Deny on one
function's role, so you can watch an alarm fire end to end. The app code does
not know about drills.

```bash
STACK_NAME=last-pint-test ./scripts/drill.sh start send   # workflow cannot start the simulator
# create a need in the app, watch the board and your inbox
STACK_NAME=last-pint-test ./scripts/drill.sh stop send
STACK_NAME=last-pint-test ./scripts/drill.sh status
```

| Drill | Breaks | Expected |
|---|---|---|
| `send` | workflow `lambda:InvokeFunction` | SendInvites fails, need FAILED, `workflow-failed` and `lambda-errors` fire, one `system-fault` email |
| `simulator` | simulator `dynamodb:Query` | Simulator crashes, event lands in the DLQ, `lambda-errors` and `simulator-dlq` fire; the need ends SHORT because nobody answered |
| `ses` | workflow `ses:SendEmail` | Hero invite stays in the outbox with a board event, `email-failed` fires (needs `MAIL_MODE=ses`) |
| `bedrock` | api and workflow `bedrock:InvokeModel` | Creating a need returns 503, `ai-unavailable` and `api-5xx` fire |

A command-line `STACK_NAME` wins over the one in `.env`, so a drill on a test
stack cannot reach the live one.

IAM is eventually consistent. A new Deny applies within seconds, but after
`stop` it was seen still applying more than 6 minutes later (wave 1 worked, wave
2 was denied). Wait at least 10 minutes after `stop` before the next drill, or
run one fault per deploy.

## Known gaps

- If `RecordFailure` itself fails (for example DynamoDB is down), the need
  stays OPEN on the board. The execution still fails, so the alarm still fires.
- SQS queue metrics can lag up to about 15 minutes after a queue has been idle
  for hours; the `lambda-errors` alarm catches the same simulator crash within
  minutes.
- The alert topic is not KMS-encrypted: CloudWatch cannot publish to a topic
  that uses the AWS managed SNS key, and alerts carry no donor data.
