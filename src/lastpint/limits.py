"""Rate limits and daily budgets, stored as DynamoDB counters.

Each counter is one item per key per time window. A conditional ADD makes the
check-and-increment atomic, so parallel requests cannot slip past a limit.
Items expire through DynamoDB TTL shortly after their window ends.
"""

from __future__ import annotations

import time

from botocore.exceptions import ClientError

from . import config


def _hit(table, key: str, limit: int, window_s: int, now: float | None = None) -> tuple[bool, int]:
    """Count one hit. Returns (allowed, seconds until the window resets)."""
    now = now or time.time()
    start = int(now // window_s) * window_s
    retry_after = start + window_s - int(now)
    try:
        table.update_item(
            Key={"pk": f"RL#{key}#{start}", "sk": "RL"},
            UpdateExpression="ADD c :one SET #ttl = :ttl",
            ConditionExpression="attribute_not_exists(c) OR c < :limit",
            ExpressionAttributeNames={"#ttl": "ttl"},
            ExpressionAttributeValues={":one": 1, ":limit": limit, ":ttl": start + window_s + 3600},
        )
        return True, retry_after
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False, retry_after
        raise


def per_ip(table, action: str, ip: str) -> tuple[bool, int]:
    if action == "create":
        return _hit(table, f"ip#{ip}#create", config.RL_CREATE_PER_HOUR, 3600)
    if action == "respond":
        return _hit(table, f"ip#{ip}#respond", config.RL_RESPOND_PER_MIN, 60)
    return _hit(table, f"ip#{ip}#read", config.RL_READ_PER_MIN, 60)


def daily(table, budget: str, amount_limit: int | None = None) -> bool:
    """Spend one unit of a global daily budget ("needs", "ai", "emails")."""
    limit = amount_limit or {
        "needs": config.DAILY_NEEDS,
        "ai": config.DAILY_AI_CALLS,
        "emails": config.DAILY_EMAILS,
    }[budget]
    ok, _ = _hit(table, f"day#{budget}", limit, 86400)
    return ok
