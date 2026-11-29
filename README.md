# Last Pint

A blood bank coordinator types one sentence: "short on O-negative, need 12 donors
by Friday". Last Pint reads it, asks donors in small waves, books each yes
atomically, and stops the moment the last slot fills. Then it tells everyone
still waiting that they are no longer needed.

The same engine fills volunteer shifts ("5 Spanish-speaking volunteers with a
truck, Saturday 8am").

## How it works

```
browser ── HTTP API (throttled) ── api Lambda ── Bedrock (parse the sentence)
                                        │
                                        └── Step Functions (Standard, JSONata)
                                              PlanWave ─ Bedrock sets the wave policy,
                                                │        code picks the donors
                                              SendInvites ─ SES (real inboxes) / outbox
                                                │           + simulator for synthetic donors
                                              WaitForReplies (task token, wakes early
                                                │             when the last slot fills)
                                              CheckProgress ─ filled? next wave? stop?
                                              Finish ─ FILLED or SHORT, close open invites

donor clicks yes ── api Lambda ── DynamoDB transaction:
                                    invite SENT -> CONFIRMED
                                    need.filled + 1  only if filled < count
```

- **The model proposes, code decides.** Bedrock (Ministral 14B) only returns a
  policy per wave: how much to over-ask, who to ask first, whether to include
  donors asked recently, how long to wait. Code checks every number, picks the
  actual people, and falls back to fixed rules if the model is unavailable.
  See `docs/MODEL_CHOICE.md` for how the model was chosen from 21 candidates.
- **No overbooking.** A yes is one DynamoDB transaction. `scripts/race_test.py`
  fires 50 simultaneous yes answers at 5 slots: exactly 5 are booked.
- **The workflow stops itself.** The wait step holds a task token. The yes that
  fills the last slot sends it, so the workflow ends immediately instead of
  waiting out the wave.
- **Cost is capped at every layer.** See `docs/COST_AND_LIMITS.md`. One need
  costs about $0.002.
- **Failures are loud.** A step that fails after its retries marks the need
  FAILED (not "short"), closes its open invites and ends the execution FAILED.
  Six CloudWatch alarms watch failed workflows, Lambda errors, API 5xx, a
  dead-lettered simulator run, Bedrock outages and refused emails; one composite
  alarm emails `ALERT_EMAIL` once per fault and names the alarm that tripped it.
  `scripts/drill.sh` breaks one permission on purpose to prove it. See
  `docs/ALARMS.md`. This came out of an AWS Well-Architected review; the
  reports, the before/after drills and both deployments are in
  `docs/well-architected/`.
- **Data can be restored.** The table has point-in-time recovery (7 days) and
  `Retain` on delete and replace, so a bad deploy or `sam delete` cannot take
  the bookings with it. Recovery point: about 5 minutes (how far PITR lags).
  Recovery time: about 5 minutes; a drill restored a need's 34 items in 262 s,
  identical to the copy taken before they were deleted
  (`scripts/restore_drill.py`, evidence in
  `docs/well-architected/evidence/after/restore-drill/`). Because of `Retain`,
  `sam delete` leaves the table behind; delete it by hand if you mean to.

## What is real and what is simulated

- Real: Bedrock, Step Functions, DynamoDB, SES email to the inboxes in
  `HERO_EMAILS`, the booking transaction.
- Simulated: most donors. They are a synthetic pool of 400 people
  (`scripts/make_pool.py`, fixed seed) who reply on their own based on their
  history, through the same code path as a real click. They are labelled
  "simulated" on the board.
- A demo clock runs time fast (1 real second = 3 minutes), so a 5-day need
  plays out in about two minutes.

## Deploy

Needs AWS CLI, SAM CLI, and Bedrock model access in `us-east-1` for
`mistral.ministral-3-14b-instruct` and `us.amazon.nova-2-lite-v1:0`.

```bash
cp .env.example .env     # set ALERT_EMAIL (required); SES sender and hero inboxes are optional
./scripts/deploy.sh      # prints the app URL
STACK_NAME=last-pint-test ./scripts/deploy.sh   # a second stack; this name wins over .env
```

SNS sends a confirmation email to `ALERT_EMAIL` on the first deploy.
Click it, or the alarms will change state without emailing anyone.

## Test

```bash
uv venv && uv pip install boto3 pytest pyyaml "botocore[crt]"
.venv/bin/python -m pytest -q                        # unit tests
TABLE_NAME=<table> .venv/bin/python scripts/race_test.py 5 50   # live overbooking test
```

Browser tests (Playwright) live in `e2e/` and run against the deployed app
(`BASE_URL` picks another stack):

```bash
cd e2e && npm ci
npm test            # pages with the JSON API mocked, plus desktop and phone layout checks
npm run test:live   # real AWS: creates 3 needs, answers a hero invite, waits for each need to finish
```

`npm test` costs nothing and checks loaders, skeletons, error states, escaping,
security headers and layout at 1440px and phone width. `npm run test:live` uses
the full 3-per-hour create limit for your IP and sends one real email to the hero
inbox. To run it again within the hour, clear your own limit first:
`.venv/bin/python scripts/reset_limits.py`.

## Layout

```
src/handlers/api.py        HTTP routes, per-IP limits, input checks
src/handlers/workflow.py   plan / send / arm / check / finish steps
src/handlers/simulator.py  synthetic donors for one wave
src/lastpint/              model calls, planner, booking, limits, storage, pages
template.yaml              the whole stack (SAM)
eval/probe_models.py       the model comparison
e2e/                       Playwright browser tests (mocked and live)
```
