"""Call the model with a daily budget and a fallback chain.

Order: MODEL_ID, then FALLBACK_MODEL_ID. The caller decides what to do when
both fail (rule-based plan for waves, a 503 for parsing).
"""

from __future__ import annotations

import logging

import boto3
from botocore.config import Config

from . import ai, config, limits, metrics, store

log = logging.getLogger()
_client = None


class AiUnavailable(Exception):
    pass


def client():
    global _client
    if _client is None:
        _client = boto3.client(
            "bedrock-runtime",
            region_name=config.REGION,
            config=Config(retries={"max_attempts": 2, "mode": "standard"}, read_timeout=20, connect_timeout=5),
        )
    return _client


def call(fn, *args) -> tuple[dict, dict]:
    """Run ai.parse_need or ai.plan_wave. Returns (result, usage incl. model).

    Each attempt spends one unit of the global daily AI budget.
    """
    last = None
    for model_id in (config.MODEL_ID, config.FALLBACK_MODEL_ID):
        if not model_id:
            continue
        if not limits.daily(store.table(), "ai"):
            metrics.count("AiUnavailable")
            raise AiUnavailable("daily AI budget used up")
        try:
            result, usage = fn(client(), model_id, *args)
            usage["model"] = model_id
            return result, usage
        except Exception as e:  # noqa: BLE001 - any model failure moves to the next model
            log.warning("model %s failed: %s", model_id, e)
            metrics.count("ModelCallFailed")
            last = e
    metrics.count("AiUnavailable")
    raise AiUnavailable(str(last))
