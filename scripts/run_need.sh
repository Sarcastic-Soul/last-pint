#!/usr/bin/env bash
# Create one need on a Last Pint stack, wait for it to finish, save evidence
# (board JSON and screenshot, Step Functions execution and history).
# Used for the drills in docs/well-architected/evidence/.
# usage: AWS_PROFILE=... ./scripts/run_need.sh <out-dir> <app-url> <stack> "<need sentence>"
set -euo pipefail
out=$(realpath -m "$1") url=$2 stack=$3 text=$4
mkdir -p "$out"
export AWS_REGION=${AWS_REGION:-us-east-1}
E2E=$(cd "$(dirname "$0")/../e2e" && pwd)

started=$(date -u +%FT%TZ)
resp=$(curl -s -X POST "$url/api/needs" -H 'content-type: application/json' \
  --data "$(python3 -c 'import json,sys; print(json.dumps({"text": sys.argv[1]}))' "$text")")
echo "$resp" > "$out/create.json"
id=$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("id",""))' <<<"$resp")
[ -n "$id" ] || { echo "create failed: $resp"; exit 1; }
echo "need $id  board $url/n/$id"

for _ in $(seq 1 60); do
  st=$(curl -s "$url/api/needs/$id" | python3 -c 'import json,sys; print(json.load(sys.stdin)["need"]["status"])')
  [ "$st" != OPEN ] && break
  sleep 5
done
finished=$(date -u +%FT%TZ)
curl -s "$url/api/needs/$id" | python3 -m json.tool > "$out/board.json"
python3 - "$out/board.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
n = d["need"]
print(f"need status: {n['status']}  filled {n['filled']}/{n['count']}  waves {n['waveNo']}  failedStep {n.get('failedStep')}")
for e in d["events"][-4:]:
    print(f"  [{e['kind']}] {e['text']}")
PY

arn="arn:aws:states:$AWS_REGION:$(aws sts get-caller-identity --query Account --output text):execution:$stack-flow:$id"
aws stepfunctions describe-execution --execution-arn "$arn" \
  --query '{status:status,error:error,cause:cause,start:startDate,stop:stopDate}' --output json > "$out/execution.json"
echo "execution: $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["status"], d.get("error") or "")' "$out/execution.json")"
aws stepfunctions get-execution-history --execution-arn "$arn" --max-results 200 \
  --query 'events[].{t:timestamp,type:type,state:stateEnteredEventDetails.name}' --output json > "$out/history.json"
echo "$started $finished $id" > "$out/times.txt"

(cd "$E2E" && npx playwright screenshot --full-page --wait-for-timeout 4000 --viewport-size 1280,900 \
  "$url/n/$id" "$out/board.png" >/dev/null 2>&1) && echo "screenshot $out/board.png"
