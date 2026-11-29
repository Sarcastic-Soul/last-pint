# Cost and abuse limits

Last Pint is a public demo with a Bedrock model behind a text box. Anyone who
finds the URL could try to run up the bill. Every layer below has a hard
ceiling, and they stack: a request must pass all of them before it costs
anything real.

## What one need costs

Measured on a real run (12 O- donors, 49 people asked over 3 waves):

| Item | Cost |
|---|---|
| Bedrock, Ministral 14B (4 calls, 3,618 tokens) | $0.00072 |
| Step Functions Standard (~24 transitions) | $0.00060 |
| Lambda, DynamoDB, API Gateway | well under $0.001 |
| **Total** | **about $0.002** |

So the daily caps below put the worst day at roughly 25 needs x $0.002 = $0.05,
plus a few cents of polling traffic.

Fixed monthly cost of the failure alarms (docs/ALARMS.md): 6 alarms that read
12 metrics at $0.10 per metric, plus one composite alarm at $0.50, about
**$1.70 per month**. The custom metrics
(`LastPint` namespace) are billed only for hours in which a failure is
recorded, so a healthy month adds close to nothing. SNS email and the SQS
dead-letter queue stay in the free tier at this volume.

## The layers

| # | Layer | Limit | What happens past it |
|---|---|---|---|
| 1 | API Gateway stage throttle | 10 req/s, burst 20, for the whole API | 429 from API Gateway, Lambda never runs |
| 2 | Route throttle `POST /api/needs` | 0.5 req/s, burst 2 | 429 from API Gateway |
| 3 | Route throttle `POST /r/{invite}` | 5 req/s, burst 10 | 429 from API Gateway |
| 4 | Per-IP create limit (DynamoDB counter) | 3 needs per IP per hour | 429 + `Retry-After`. Fails closed: if the limiter itself errors, creation is refused |
| 5 | Per-IP answer limit | 20 per IP per minute | 429 page |
| 6 | Per-IP read limit (pages, board polling) | 90 per IP per minute | 429; the board slows its polling |
| 7 | Global daily need budget | 25 needs per day, whole app | 429 "daily limit used up" |
| 8 | Global daily AI budget | 300 model calls per day | Parsing returns 503; wave planning falls back to fixed rules (no AI cost) |
| 9 | Global daily email budget | 60 emails per day | Invites go to the on-screen outbox instead |
| 10 | Real email allowlist | only `HERO_EMAILS` addresses, only when `MAIL_MODE=ses` | Everyone else is outbox only. SES sandbox also blocks unverified recipients |
| 11 | Input caps | 280 characters, 2 KB body, max 20 people, deadline 30 min to 14 days ahead | 400 / 413 / 422 before or right after the single parse call |
| 12 | Model output cap | `maxTokens` 400 per call, temperature 0, forced tool call | A runaway answer is cut off |
| 13 | Per-need caps | 3 waves, 40 invites per wave, each wave waits at most 75 real seconds | The workflow stops and marks the need SHORT |
| 14 | Workflow timeout | 1,800 s per execution | Step Functions ends the run |
| 15 | Lambda concurrency | account limit of 10 | Extra calls are throttled, not billed |
| 16 | DynamoDB on-demand ceiling | 200 read / 100 write units per second | Requests are throttled instead of scaling the bill |
| 17 | IAM | Bedrock access only to the two chosen model ARNs | Even a code bug cannot call a pricier model |
| 18 | Data lifetime | needs, invites and counters expire after 3 days (TTL); logs kept 7 days | Storage cannot grow without bound |
| 18b | Backup | DynamoDB point-in-time recovery, 7 days; `DeletionPolicy`/`UpdateReplacePolicy: Retain` | Lost or bad data is restored to any second in the last 7 days (about 5 min recovery point, about 5 min restore). Costs cents a month at this size |
| 19 | AWS Budget | $5 per month, email at 50% actual and 100% forecast (always on: `ALERT_EMAIL` is required) | A human finds out early |
| 19b | Failure alarms | 6 CloudWatch alarms behind one composite alarm that emails (docs/ALARMS.md) | A person is emailed within minutes of a failed workflow, crash, 5xx, dead-lettered simulator run, AI outage or refused email |
| 20 | Optional `CREATE_KEY` | `x-create-key` header required to create needs | 403 |

## Why the counters are safe under load

Each limit is a single DynamoDB `UpdateItem` with `ADD c :one` and the
condition `c < :limit`. Check and increment happen in one atomic write, so
100 parallel requests cannot all read "2" and all pass a limit of 3.
Counter items are keyed by window start (`RL#ip#<ip>#create#<hour>`) and expire
through TTL an hour after their window ends.

## Known limits of the limits

- Per-IP keys are weak against someone with many IPs (and some mobile networks
  rotate one user across several IPs). That is why the global daily budgets
  exist: they cap total spend no matter how many IPs are used.
- Invite links on the board: for the demo, invites to the marked "real inbox"
  donors show an "Open invite" button so a presenter can answer live. In a real
  deployment that button would be removed and links would only go by email.

## Booking cannot overbook

A yes is one DynamoDB transaction: invite SENT to CONFIRMED, and the need's
`filled + 1` only if `filled < count` and the need is still OPEN. Conflicting
transactions are retried with jitter. `scripts/race_test.py` fires 50 to 60
simultaneous yes answers at a need. Measured result: exactly `count` CONFIRMED,
everyone else TOO_LATE, no one left hanging.
