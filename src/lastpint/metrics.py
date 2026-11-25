"""Count things that go wrong quietly, so an alarm can see them.

Uses the CloudWatch embedded metric format (EMF): one JSON line on stdout.
Lambda ships stdout to CloudWatch Logs, and CloudWatch turns the line into a
metric. No extra API call, no extra IAM permission, no SDK.

Metrics (namespace LastPint, dimension Stack = the CloudFormation stack name):
  ModelCallFailed   one model attempt failed and the chain moved on
  AiUnavailable     every model failed or the daily AI budget is used up
  EmailSendFailed   SES refused an invite; it stayed in the outbox
"""

from __future__ import annotations

import json
import time

from . import config

NAMESPACE = "LastPint"


def emf(name: str, value: float = 1, unit: str = "Count") -> dict:
    return {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [{
                "Namespace": NAMESPACE,
                "Dimensions": [["Stack"]],
                "Metrics": [{"Name": name, "Unit": unit}],
            }],
        },
        "Stack": config.STACK,
        name: value,
    }


def count(name: str, value: int = 1) -> None:
    print(json.dumps(emf(name, value)), flush=True)
