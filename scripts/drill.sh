#!/usr/bin/env bash
# Failure drill: break one permission on purpose, watch what the stack does, put it back.
#
#   scripts/drill.sh start <fault>    add an explicit Deny to one function's role
#   scripts/drill.sh stop  <fault>    remove it
#   scripts/drill.sh status           list drills that are on
#
# Faults (each one is a real failure mode, nothing in the app code knows about drills):
#   send       workflow cannot start the simulator (lambda:InvokeFunction). The SendInvites
#              step fails after the invites are written.
#   simulator  simulator cannot read the table (dynamodb:Query), so it crashes and
#              simulated donors never answer.
#   ses        workflow cannot send email (ses:SendEmail). Needs MAIL_MODE=ses and hero inboxes.
#   bedrock    api and workflow cannot call Bedrock (bedrock:InvokeModel). New needs get a 503
#              (the sentence cannot be read), so use this one to test the AI alarm only.
#
# Uses STACK_NAME (default last-pint) and your current AWS profile.
# Run this on a test stack, not a live demo. IAM changes are eventually consistent:
# a new Deny applies within seconds, but after `stop` the Deny was seen still applying
# 6+ minutes later. Wait at least 10 minutes after `stop` (or redeploy) before the next run.
set -euo pipefail
cd "$(dirname "$0")/.."
# A STACK_NAME given on the command line wins over the one in .env, so a test stack
# (STACK_NAME=last-pint-test ...) can never fall through to the live one.
cli_stack=${STACK_NAME:-}
[ -f .env ] && set -a && . ./.env && set +a
STACK_NAME=${cli_stack:-${STACK_NAME:-last-pint}}

role_of() {
  aws lambda get-function-configuration --function-name "$STACK_NAME-$1" --query Role --output text | sed 's#.*/##'
}

fault_spec() {  # prints: <function...>|<action>
  case "$1" in
    send) echo "workflow|lambda:InvokeFunction" ;;
    simulator) echo "simulator|dynamodb:Query" ;;
    ses) echo "workflow|ses:SendEmail" ;;
    bedrock) echo "api workflow|bedrock:InvokeModel" ;;
    *) echo "unknown fault: $1 (use send, simulator, ses or bedrock)" >&2; exit 2 ;;
  esac
}

cmd=${1:-status}
case "$cmd" in
  start|stop)
    fault=${2:?fault name needed}
    spec=$(fault_spec "$fault")
    fns=${spec%%|*}
    action=${spec##*|}
    policy="lastpint-drill-$fault"
    for fn in $fns; do
      role=$(role_of "$fn")
      if [ "$cmd" = start ]; then
        doc=$(printf '{"Version":"2012-10-17","Statement":[{"Sid":"FailureDrill","Effect":"Deny","Action":"%s","Resource":"*"}]}' "$action")
        aws iam put-role-policy --role-name "$role" --policy-name "$policy" --policy-document "$doc"
        echo "drill ON:  $STACK_NAME-$fn denied $action ($role/$policy)"
      else
        aws iam delete-role-policy --role-name "$role" --policy-name "$policy" 2>/dev/null \
          && echo "drill OFF: $STACK_NAME-$fn ($role/$policy)" \
          || echo "no drill $policy on $role"
      fi
    done
    if [ "$cmd" = start ]; then echo "Wait about 15 s for IAM to apply, then create a need."
    else echo "IAM can keep applying the old Deny for several minutes. Wait 10 min before the next run."; fi
    ;;
  status)
    for fn in api workflow simulator; do
      role=$(role_of "$fn")
      aws iam list-role-policies --role-name "$role" --query "PolicyNames[?starts_with(@, 'lastpint-drill-')]" --output text \
        | tr '\t' '\n' | sed "/^$/d; s#^#$STACK_NAME-$fn: #"
    done
    ;;
  *) echo "usage: $0 start|stop <send|simulator|ses|bedrock> | status" >&2; exit 2 ;;
esac
