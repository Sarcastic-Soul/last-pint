"""A donor answers an invite. Shared by the web link handler and the simulator.

The yes path is one DynamoDB transaction:
  - invite SENT -> CONFIRMED
  - need.filled + 1, only if filled < count and the need is still OPEN
If the need part fails, the slot is gone and the invite becomes TOO_LATE.
So 50 people clicking at once can never book more than `count` slots.
"""

from __future__ import annotations

import json
import random
import time

import boto3
from botocore.exceptions import ClientError

from . import config, store

_ddb = None
_sfn = None


def _clients():
    global _ddb, _sfn
    if _ddb is None:
        _ddb = boto3.client("dynamodb", region_name=config.REGION)
        _sfn = boto3.client("stepfunctions", region_name=config.REGION)
    return _ddb, _sfn


def wake_workflow(need: dict, reason: str) -> bool:
    """Tell the waiting wave that the need is full. Safe to call twice."""
    token = need.get("waveToken")
    if not token:
        return False
    _, sfn = _clients()
    try:
        sfn.send_task_success(taskToken=token, output=json.dumps({"woken": reason}))
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] in ("TaskTimedOut", "InvalidToken", "TaskDoesNotExist"):
            return False
        raise


def respond(need_id: str, key: str, answer: str, simulated: bool = False) -> dict:
    """Return {"status": CONFIRMED|DECLINED|TOO_LATE|CLOSED|NOT_FOUND, "filled", "count"}."""
    inv = store.get_invite(need_id, key)
    if not inv:
        return {"status": "NOT_FOUND"}
    if inv["status"] != "SENT":
        return {"status": inv["status"], "name": inv["name"]}

    ddb, _ = _clients()
    now = int(time.time())
    pk = {"S": f"NEED#{need_id}"}
    who = f"{inv['name']} (wave {inv['wave']}{', simulated' if simulated else ''})"

    if answer != "yes":
        try:
            ddb.update_item(
                TableName=config.TABLE,
                Key={"pk": pk, "sk": {"S": f"INV#{key}"}},
                UpdateExpression="SET #s = :d, respondedAt = :t",
                ConditionExpression="#s = :sent",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":d": {"S": "DECLINED"}, ":t": {"N": str(now)}, ":sent": {"S": "SENT"}},
            )
            store.add_event(need_id, f"{who} can't come", "no")
            return {"status": "DECLINED", "name": inv["name"]}
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                cur = store.get_invite(need_id, key)
                return {"status": cur["status"], "name": inv["name"]}
            raise

    items = [
        {"Update": {
            "TableName": config.TABLE,
            "Key": {"pk": pk, "sk": {"S": f"INV#{key}"}},
            "UpdateExpression": "SET #s = :c, respondedAt = :t",
            "ConditionExpression": "#s = :sent",
            "ExpressionAttributeNames": {"#s": "status"},
            "ExpressionAttributeValues": {":c": {"S": "CONFIRMED"}, ":t": {"N": str(now)}, ":sent": {"S": "SENT"}},
        }},
        {"Update": {
            "TableName": config.TABLE,
            "Key": {"pk": pk, "sk": {"S": "META"}},
            "UpdateExpression": "SET filled = filled + :one",
            "ConditionExpression": "filled < #count AND #s = :open",
            "ExpressionAttributeNames": {"#count": "count", "#s": "status"},
            "ExpressionAttributeValues": {":one": {"N": "1"}, ":open": {"S": "OPEN"}},
        }},
    ]
    for attempt in range(8):
        try:
            ddb.transact_write_items(TransactItems=items)
            break
        except ClientError as e:
            if e.response["Error"]["Code"] != "TransactionCanceledException":
                raise
            reasons = [r.get("Code") for r in e.response.get("CancellationReasons", [])]
            if "TransactionConflict" in reasons or "ThrottlingError" in reasons:
                # Another yes touched the need at the same moment. Back off and try again.
                time.sleep(random.uniform(0.02, 0.1) * (attempt + 1))
                continue
            if len(reasons) > 1 and reasons[1] == "ConditionalCheckFailed" and reasons[0] in ("None", None):
                return _too_late(ddb, pk, need_id, key, now, who, inv)
            # The invite itself changed under us (double click). Report its current state.
            cur = store.get_invite(need_id, key)
            return {"status": cur["status"], "name": inv["name"]}
    else:
        return {"status": "SENT", "name": inv["name"], "error": "busy"}

    need = store.get_need(need_id)
    store.add_event(need_id, f"{who} said yes. {need['filled']}/{need['count']} booked", "yes")
    if need["filled"] >= need["count"] and _claim_full_notice(need_id):
        store.add_event(need_id, f"All {need['count']} slots filled. Stopping outreach.", "done")
        wake_workflow(need, "filled")
    return {"status": "CONFIRMED", "name": inv["name"], "filled": need["filled"], "count": need["count"]}


def _claim_full_notice(need_id: str) -> bool:
    """Two yeses racing for the last slots can both see the need as full.
    Only the first to set this marker logs "all filled" and wakes the workflow.
    (If the token is not armed yet, the arm step sees the full need and wakes itself.)"""
    try:
        store.table().update_item(
            Key={"pk": f"NEED#{need_id}", "sk": "META"},
            UpdateExpression="SET fullNoticed = :t",
            ConditionExpression="attribute_not_exists(fullNoticed)",
            ExpressionAttributeValues={":t": True},
        )
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def _too_late(ddb, pk, need_id, key, now, who, inv) -> dict:
    """The slot was gone (need full or closed): mark the invite TOO_LATE."""
    try:
        ddb.update_item(
            TableName=config.TABLE,
            Key={"pk": pk, "sk": {"S": f"INV#{key}"}},
            UpdateExpression="SET #s = :late, respondedAt = :t",
            ConditionExpression="#s = :sent",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":late": {"S": "TOO_LATE"}, ":t": {"N": str(now)}, ":sent": {"S": "SENT"}},
        )
        store.add_event(need_id, f"{who} said yes, but all slots were already filled", "late")
    except ClientError as e2:
        if e2.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
    cur = store.get_invite(need_id, key)
    return {"status": cur["status"], "name": inv["name"]}
