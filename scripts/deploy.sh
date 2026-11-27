#!/usr/bin/env bash
# Build and deploy with SAM. Secrets and inboxes come from .env (never committed).
set -euo pipefail
cd "$(dirname "$0")/.."
# A STACK_NAME given on the command line wins over the one in .env, so a test stack
# (STACK_NAME=last-pint-test ...) can never fall through to the live one.
cli_stack=${STACK_NAME:-}
[ -f .env ] && set -a && . ./.env && set +a
STACK_NAME=${cli_stack:-${STACK_NAME:-last-pint}}
if [ -z "${ALERT_EMAIL:-}" ]; then
  echo "ALERT_EMAIL is not set (in .env or the environment). It is required: the failure" >&2
  echo "alarm and the budget alert email it. Example: ALERT_EMAIL=you@example.com" >&2
  exit 1
fi
sam build --cached
# SAM rejects empty overrides, so pass only the parameters that are set.
params=()
add() { [ -n "${2:-}" ] && params+=("$1=$2"); return 0; }
add SenderEmail "${SENDER_EMAIL:-}"
add HeroEmails "${HERO_EMAILS:-}"
add MailMode "${MAIL_MODE:-log}"
add CreateKey "${CREATE_KEY:-}"
add AlertEmail "${ALERT_EMAIL:-}"
sam deploy \
  --stack-name "$STACK_NAME" \
  --resolve-s3 \
  --capabilities CAPABILITY_IAM \
  --no-confirm-changeset --no-fail-on-empty-changeset \
  --parameter-overrides "${params[@]}"
aws cloudformation describe-stacks --stack-name "$STACK_NAME" \
  --query "Stacks[0].Outputs[?OutputKey=='AppUrl'].OutputValue" --output text
