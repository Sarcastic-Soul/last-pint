"""DynamoDB access. One table, one partition per need:

  pk=NEED#<id>  sk=META            the need (count, filled, status, wave token, ...)
  pk=NEED#<id>  sk=WAVE#<n>        a wave's policy, reasoning and expected yes count
  pk=NEED#<id>  sk=INV#<key>       one invite (donor, wave, status, message)
  pk=NEED#<id>  sk=EVT#<ms>#<r>    board event log
  pk=RL#...     sk=RL              rate-limit and budget counters (limits.py)

The invite link id is "<needId>.<key>", so one GetItem finds an invite.
"""

from __future__ import annotations

import secrets
import time
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

from . import config

_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb", region_name=config.REGION).Table(config.TABLE)
    return _table


def new_need_id() -> str:
    return secrets.token_urlsafe(9).replace("-", "a").replace("_", "b")


def new_invite_key() -> str:
    return secrets.token_urlsafe(16)


def ttl_epoch() -> int:
    return int(time.time()) + config.NEED_TTL_DAYS * 86400


def to_plain(v):
    """Convert DynamoDB Decimals back to int/float, recursively."""
    if isinstance(v, list):
        return [to_plain(x) for x in v]
    if isinstance(v, dict):
        return {k: to_plain(x) for k, x in v.items()}
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def to_dynamo(v):
    if isinstance(v, float):
        return Decimal(str(v))
    if isinstance(v, list):
        return [to_dynamo(x) for x in v]
    if isinstance(v, dict):
        return {k: to_dynamo(x) for k, x in v.items()}
    return v


def get_need(need_id: str, consistent: bool = True) -> dict | None:
    item = table().get_item(Key={"pk": f"NEED#{need_id}", "sk": "META"}, ConsistentRead=consistent).get("Item")
    return to_plain(item) if item else None


def put_need(need: dict) -> None:
    table().put_item(Item=to_dynamo({"pk": f"NEED#{need['id']}", "sk": "META", "ttl": ttl_epoch(), **need}),
                     ConditionExpression="attribute_not_exists(pk)")


def load_partition(need_id: str) -> dict:
    """Everything about a need in one query: meta, waves, invites, events."""
    items, kwargs = [], {"KeyConditionExpression": Key("pk").eq(f"NEED#{need_id}")}
    while True:
        resp = table().query(**kwargs)
        items.extend(resp["Items"])
        if "LastEvaluatedKey" not in resp:
            break
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
    out = {"meta": None, "waves": [], "invites": [], "events": []}
    for it in to_plain(items):
        sk = it["sk"]
        if sk == "META":
            out["meta"] = it
        elif sk.startswith("WAVE#"):
            out["waves"].append(it)
        elif sk.startswith("INV#"):
            out["invites"].append(it)
        elif sk.startswith("EVT#"):
            out["events"].append(it)
    out["waves"].sort(key=lambda w: w["wave"])
    return out


def add_event(need_id: str, text: str, kind: str = "info") -> None:
    ms = int(time.time() * 1000)
    table().put_item(Item={
        "pk": f"NEED#{need_id}", "sk": f"EVT#{ms:013d}#{secrets.token_hex(2)}",
        "text": text[:300], "kind": kind, "at": ms, "ttl": ttl_epoch(),
    })


def put_wave(need_id: str, wave: dict) -> None:
    table().put_item(Item=to_dynamo({"pk": f"NEED#{need_id}", "sk": f"WAVE#{wave['wave']:02d}", "ttl": ttl_epoch(), **wave}))


def put_invites(need_id: str, invites: list[dict]) -> None:
    with table().batch_writer() as bw:
        for inv in invites:
            bw.put_item(Item=to_dynamo({"pk": f"NEED#{need_id}", "sk": f"INV#{inv['key']}", "ttl": ttl_epoch(), **inv}))


def get_invite(need_id: str, key: str) -> dict | None:
    item = table().get_item(Key={"pk": f"NEED#{need_id}", "sk": f"INV#{key}"}, ConsistentRead=True).get("Item")
    return to_plain(item) if item else None


def add_usage(need_id: str, tokens_in: int, tokens_out: int) -> None:
    table().update_item(
        Key={"pk": f"NEED#{need_id}", "sk": "META"},
        UpdateExpression="ADD tokensIn :i, tokensOut :o, aiCalls :one",
        ExpressionAttributeValues={":i": tokens_in, ":o": tokens_out, ":one": 1},
    )


def add_counter(need_id: str, field: str, amount: int = 1) -> None:
    table().update_item(
        Key={"pk": f"NEED#{need_id}", "sk": "META"},
        UpdateExpression="ADD #f :n",
        ExpressionAttributeNames={"#f": field},
        ExpressionAttributeValues={":n": amount},
    )
