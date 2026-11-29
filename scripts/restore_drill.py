"""Restore drill: lose one need's data on purpose, get it back from point-in-time recovery.

1. Save every item of the need (NEED#<id>) as the "before" copy.
2. Wait until PITR can restore to a moment after that copy, then delete the items.
3. Check the board now answers 404.
4. Restore the table to the moment before the delete, into a new table. Time it.
5. Compare the restored items with the "before" copy.
6. Copy the items back into the live table and check the board answers again.
7. Delete the restored table.

usage: AWS_PROFILE=... python scripts/restore_drill.py <stack> <app-url> <need-id> <out-dir>
Run it on a test stack. It deletes and rewrites real items.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import boto3
from boto3.dynamodb.conditions import Key


def now() -> datetime:
    return datetime.now(timezone.utc)


def board_status(url: str, need_id: str) -> int:
    try:
        with urllib.request.urlopen(f"{url}/api/needs/{need_id}") as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def need_items(table, need_id: str) -> list[dict]:
    items, kw = [], {"KeyConditionExpression": Key("pk").eq(f"NEED#{need_id}"), "ConsistentRead": True}
    while True:
        page = table.query(**kw)
        items += page["Items"]
        if "LastEvaluatedKey" not in page:
            return sorted(items, key=lambda i: i["sk"])
        kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def main(stack: str, url: str, need_id: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def log(msg: str) -> None:
        line = f"{now():%H:%M:%S}Z  {msg}"
        print(line)
        log_lines.append(line)

    cfn, ddb_client = boto3.client("cloudformation"), boto3.client("dynamodb")
    outputs = cfn.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    table_name = next(o["OutputValue"] for o in outputs if o["OutputKey"] == "TableName")
    ddb = boto3.resource("dynamodb")
    table = ddb.Table(table_name)

    before = need_items(table, need_id)
    assert before, f"need {need_id} has no items in {table_name}"
    (out / "before-items.json").write_text(json.dumps(before, indent=1, default=str))
    log(f"need {need_id}: {len(before)} items in {table_name}, board answers {board_status(url, need_id)}")

    # PITR lags real time by a few minutes. Wait until it can restore to a moment
    # after the copy was taken, so the restore point really holds the data.
    snapshot_at = now()
    log("waiting until point-in-time recovery covers that moment")
    while True:
        latest = ddb_client.describe_continuous_backups(TableName=table_name)[
            "ContinuousBackupsDescription"]["PointInTimeRecoveryDescription"]["LatestRestorableDateTime"]
        if latest >= snapshot_at:
            break
        time.sleep(15)
    restore_point = latest.astimezone(timezone.utc)
    log(f"restore point {restore_point:%H:%M:%S}Z")

    time.sleep(2)
    with table.batch_writer() as bw:
        for item in before:
            bw.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
    deleted_at = now()
    lost = board_status(url, need_id)
    log(f"deleted {len(before)} items, board answers {lost}")
    assert lost == 404, f"board still answers {lost} after the delete"

    target = f"{stack}-restore-drill-{deleted_at:%m%d%H%M}"
    t0 = time.monotonic()
    ddb_client.restore_table_to_point_in_time(
        SourceTableName=table_name, TargetTableName=target,
        RestoreDateTime=restore_point, BillingModeOverride="PAY_PER_REQUEST")
    log(f"restore started into {target}")
    ddb_client.get_waiter("table_exists").wait(TableName=target, WaiterConfig={"Delay": 15, "MaxAttempts": 240})
    while ddb_client.describe_table(TableName=target)["Table"]["TableStatus"] != "ACTIVE":
        time.sleep(15)
    restore_s = round(time.monotonic() - t0)
    log(f"restored table ACTIVE after {restore_s} s")

    restored = need_items(ddb.Table(target), need_id)
    (out / "restored-items.json").write_text(json.dumps(restored, indent=1, default=str))
    same = restored == before
    log(f"restored {len(restored)} items, identical to the copy: {same}")
    assert same, "restored items differ from the copy taken before the delete"

    with table.batch_writer() as bw:
        for item in restored:
            bw.put_item(Item=item)
    back = board_status(url, need_id)
    log(f"items copied back into {table_name}, board answers {back}")

    ddb_client.delete_table(TableName=target)
    log(f"deleted {target}")

    result = {
        "stack": stack, "table": table_name, "need": need_id, "items": len(before),
        "restorePoint": restore_point.isoformat(), "deletedAt": deleted_at.isoformat(),
        "restoreSeconds": restore_s, "identical": same, "boardAfterDelete": lost, "boardAfterCopyBack": back,
    }
    (out / "result.json").write_text(json.dumps(result, indent=1))
    (out / "log.txt").write_text("\n".join(log_lines) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2].rstrip("/"), sys.argv[3], Path(sys.argv[4]))
