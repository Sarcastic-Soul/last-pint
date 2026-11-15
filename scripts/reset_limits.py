"""Clear this machine's per-IP create limit for the current hour, so live e2e
tests can run again. Only touches the IPs this machine is seen from, plus any
passed on the command line. Needs AWS credentials for the stack.

    python scripts/reset_limits.py [ip ...]
"""

from __future__ import annotations

import os
import sys
import time
import urllib.request

import boto3

STACK = os.environ.get("STACK_NAME", "last-pint")


def my_ips(tries: int = 10) -> set[str]:
    # Outbound traffic can leave from more than one address, so ask a few times.
    ips = set()
    for _ in range(tries):
        with urllib.request.urlopen("https://checkip.amazonaws.com", timeout=5) as r:
            ips.add(r.read().decode().strip())
    return ips


def table_name() -> str:
    if os.environ.get("TABLE_NAME"):
        return os.environ["TABLE_NAME"]
    res = boto3.client("cloudformation").describe_stack_resources(StackName=STACK)
    return next(r["PhysicalResourceId"] for r in res["StackResources"] if r["ResourceType"] == "AWS::DynamoDB::Table")


def main() -> None:
    ips = set(sys.argv[1:]) | my_ips()  # plus any IPs passed in
    table = boto3.resource("dynamodb").Table(table_name())
    window = int(time.time() // 3600) * 3600
    for ip in sorted(ips):
        key = {"pk": f"RL#ip#{ip}#create#{window}", "sk": "RL"}
        old = table.get_item(Key=key).get("Item")
        table.delete_item(Key=key)
        print(f"{ip}: cleared (was {old['c'] if old else 0})")


if __name__ == "__main__":
    main()
