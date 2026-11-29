"""Failures must leave a signal: a FAILED need, a metric, an alarm. Never a quiet "SHORT"."""

import json
import os
import re
from pathlib import Path

import pytest
import yaml
from botocore.exceptions import ClientError

os.environ.setdefault("TABLE_NAME", "test")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")

from handlers import workflow  # noqa: E402
from lastpint import bedrock, metrics  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def emitted(capsys) -> list[str]:
    """Metric names written as EMF lines to stdout."""
    names = []
    for line in capsys.readouterr().out.splitlines():
        doc = json.loads(line)
        names += [m["Name"] for m in doc["_aws"]["CloudWatchMetrics"][0]["Metrics"]]
    return names


def ccf():
    return ClientError({"Error": {"Code": "ConditionalCheckFailedException", "Message": "x"}}, "UpdateItem")


class FakeTable:
    """Just enough of a DynamoDB table for the workflow's conditional status updates."""

    def __init__(self, need: dict, invites: list[dict]):
        self.need = need
        self.invites = {i["key"]: i for i in invites}
        self.updates = []

    def update_item(self, Key, ExpressionAttributeValues, ConditionExpression=None, **kw):
        self.updates.append((Key["sk"], ExpressionAttributeValues))
        vals = ExpressionAttributeValues
        if Key["sk"] == "META":
            if ConditionExpression and self.need["status"] != vals[":open"]:
                raise ccf()
            self.need["status"] = vals.get(":failed", self.need["status"])
            return {}
        inv = self.invites[Key["sk"][4:]]
        if ConditionExpression and inv["status"] != vals[":sent"]:
            raise ccf()
        inv["status"] = vals[":c"]
        return {}


@pytest.fixture
def board(monkeypatch):
    need = {"id": "abc123", "status": "OPEN", "filled": 2, "count": 12}
    invites = [{"key": "k1", "status": "SENT"}, {"key": "k2", "status": "CONFIRMED"}, {"key": "k3", "status": "SENT"}]
    table = FakeTable(need, invites)
    events = []
    monkeypatch.setattr(workflow.store, "table", lambda: table)
    monkeypatch.setattr(workflow.store, "get_need", lambda _id: dict(table.need))
    monkeypatch.setattr(workflow.store, "load_partition",
                        lambda _id: {"invites": [dict(i) for i in table.invites.values()], "waves": []})
    monkeypatch.setattr(workflow.store, "add_event", lambda _id, text, kind="info": events.append((kind, text)))
    return table, events


# ---------- metrics ----------

def test_emf_line_is_a_cloudwatch_metric(capsys):
    metrics.count("EmailSendFailed")
    doc = json.loads(capsys.readouterr().out)
    spec = doc["_aws"]["CloudWatchMetrics"][0]
    assert spec["Namespace"] == "LastPint"
    assert spec["Dimensions"] == [["Stack"]]
    assert spec["Metrics"] == [{"Name": "EmailSendFailed", "Unit": "Count"}]
    assert doc["EmailSendFailed"] == 1 and doc["Stack"]
    assert isinstance(doc["_aws"]["Timestamp"], int)


# ---------- Bedrock fallbacks are counted ----------

def test_every_failed_model_is_counted(monkeypatch, capsys):
    monkeypatch.setattr(bedrock.limits, "daily", lambda *_: True)
    monkeypatch.setattr(bedrock.store, "table", lambda: None)
    monkeypatch.setattr(bedrock, "client", lambda: None)

    def broken(*_):
        raise RuntimeError("AccessDeniedException")

    with pytest.raises(bedrock.AiUnavailable):
        bedrock.call(broken)
    assert emitted(capsys) == ["ModelCallFailed", "ModelCallFailed", "AiUnavailable"]


def test_fallback_model_success_is_not_ai_unavailable(monkeypatch, capsys):
    monkeypatch.setattr(bedrock.limits, "daily", lambda *_: True)
    monkeypatch.setattr(bedrock.store, "table", lambda: None)
    monkeypatch.setattr(bedrock, "client", lambda: None)
    calls = []

    def first_fails(_client, model_id):
        calls.append(model_id)
        if len(calls) == 1:
            raise RuntimeError("throttled")
        return {"ok": True}, {"input_tokens": 1, "output_tokens": 1}

    result, usage = bedrock.call(first_fails)
    assert result == {"ok": True} and usage["model"] == calls[1]
    assert emitted(capsys) == ["ModelCallFailed"]


def test_used_up_ai_budget_is_counted(monkeypatch, capsys):
    monkeypatch.setattr(bedrock.limits, "daily", lambda *_: False)
    monkeypatch.setattr(bedrock.store, "table", lambda: None)
    with pytest.raises(bedrock.AiUnavailable):
        bedrock.call(lambda *_: None)
    assert emitted(capsys) == ["AiUnavailable"]


# ---------- a failed step marks the need FAILED ----------

def test_fail_marks_need_failed_and_closes_open_invites(board):
    table, events = board
    out = workflow.fail("abc123", {"failedState": "SendInvites", "error": "AccessDeniedException",
                                   "cause": "arn:aws:iam::123456789012:role/secret-role is not authorized"})
    assert out == {"needId": "abc123", "status": "FAILED", "failedStep": "SendInvites"}
    assert table.need["status"] == "FAILED"
    assert {k: i["status"] for k, i in table.invites.items()} == {"k1": "CLOSED", "k2": "CONFIRMED", "k3": "CLOSED"}
    kind, text = events[-1]
    assert kind == "fail"
    assert "SendInvites" in text and "AccessDeniedException" in text and "not a donor shortage" in text
    assert "2 open invites were closed" in text
    # The board is public: the raw cause (ARNs, account ids) stays in the log.
    assert "arn:aws" not in text and "123456789012" not in text


def test_fail_keeps_a_need_that_already_filled(board):
    table, events = board
    table.need["status"] = "FILLED"
    out = workflow.fail("abc123", {"failedState": "CheckProgress", "error": "Lambda.Unknown"})
    assert out["status"] == "FILLED"
    assert table.need["status"] == "FILLED"
    assert all(i["status"] != "CLOSED" for i in table.invites.values())
    assert events == []


def test_fail_tolerates_missing_error_fields(board):
    table, events = board
    out = workflow.fail("abc123", {})
    assert out["status"] == "FAILED"
    assert "unknown step" in events[-1][1]


def test_finish_still_reports_short_for_a_real_shortage(board):
    table, events = board
    out = workflow.finish("abc123", {})
    assert out["status"] == "SHORT"
    assert events[-1][0] == "short"


# ---------- SES refusals are visible ----------

@pytest.mark.parametrize("name", ["Asha Rao", "Asha R."])
def test_refused_email_is_counted_and_shown(monkeypatch, capsys, name):
    need = {"id": "abc123", "kind": "blood", "count": 3, "bloodType": "O-", "deadlineLocal": "2026-11-28T10:00"}
    inv = {"key": "k1", "donorId": "h1", "name": name, "wave": 1, "channel": "pending", "hero": True}
    channels, events = [], []

    class T:
        def query(self, **_):
            return {"Items": [inv]}

        def update_item(self, ExpressionAttributeValues, **_):
            channels.append(ExpressionAttributeValues[":c"])

    def refuse(*_):
        raise ClientError({"Error": {"Code": "MessageRejected", "Message": "Email address is not verified."}}, "SendEmail")

    monkeypatch.setattr(workflow.store, "table", lambda: T())
    monkeypatch.setattr(workflow.store, "get_need", lambda _id: need)
    monkeypatch.setattr(workflow.store, "add_event", lambda _id, text, kind="info": events.append((kind, text)))
    monkeypatch.setattr(workflow.pool, "by_id", lambda _kind: {"h1": {"name": "Asha Rao", "email": "a@example.com"}})
    monkeypatch.setattr(workflow.mailer, "can_email", lambda _p: True)
    monkeypatch.setattr(workflow.mailer, "send_email", refuse)
    monkeypatch.setattr(workflow.limits, "daily", lambda *_: True)
    monkeypatch.setattr(workflow.config, "SIMULATE", False)

    workflow.send("abc123", {"wave": 1, "waitSeconds": 30})
    assert channels == ["outbox"]
    assert emitted(capsys) == ["EmailSendFailed"]
    assert events == [("guard", f"Email could not be sent to {name.rstrip('.')}. The invite is in the outbox instead.")]


# ---------- the stack wires it all to alarms ----------

class CfnLoader(yaml.SafeLoader):
    pass


CfnLoader.add_multi_constructor("!", lambda loader, suffix, node: (
    loader.construct_scalar(node) if isinstance(node, yaml.ScalarNode)
    else loader.construct_sequence(node) if isinstance(node, yaml.SequenceNode)
    else loader.construct_mapping(node)))


@pytest.fixture(scope="module")
def template():
    return yaml.load((ROOT / "template.yaml").read_text(), Loader=CfnLoader)


def test_no_error_path_ends_in_a_successful_execution(template):
    states = template["Resources"]["Flow"]["Properties"]["Definition"]["States"]
    for name, st in states.items():
        for c in st.get("Catch", []):
            if c["ErrorEquals"] == ["States.ALL"]:
                assert c["Next"] == "RecordFailure", f"{name} catches all errors into {c['Next']}"
    assert states["RecordFailure"]["Next"] == "Failed"
    assert states["Failed"]["Type"] == "Fail"
    # Every Task that can fail (other than the two terminal ones) is caught.
    for name, st in states.items():
        if st["Type"] == "Task" and name not in ("Finish", "RecordFailure"):
            assert any(c["ErrorEquals"] == ["States.ALL"] for c in st.get("Catch", [])), name


def test_simulator_failures_land_in_a_queue(template):
    cfg = template["Resources"]["SimulatorFunction"]["Properties"]["EventInvokeConfig"]
    assert cfg["DestinationConfig"]["OnFailure"]["Type"] == "SQS"
    assert template["Resources"]["SimulatorDlq"]["Type"] == "AWS::SQS::Queue"


def test_one_fault_sends_one_email(template):
    res = template["Resources"]
    alarms = {k: v for k, v in res.items() if v["Type"] == "AWS::CloudWatch::Alarm"}
    assert len(alarms) == 6
    for name, a in alarms.items():
        # The single alarms are for the console; emailing from each would send two
        # emails for one workflow crash (failed execution + Lambda error).
        assert "AlarmActions" not in a["Properties"] and "OKActions" not in a["Properties"], name
        assert a["Properties"]["TreatMissingData"] == "notBreaching", name
        # 1 of the last 3 minutes: a data point that lands late still trips the alarm.
        # With 1 of 1, a Lambda error published after the minute's evaluation was missed.
        assert a["Properties"]["EvaluationPeriods"] == 3 and a["Properties"]["DatapointsToAlarm"] == 1, name
    composite = [v for v in res.values() if v["Type"] == "AWS::CloudWatch::CompositeAlarm"]
    assert len(composite) == 1
    props = composite[0]["Properties"]
    assert props["AlarmActions"] == ["AlertTopic"] and props["OKActions"] == ["AlertTopic"]
    rule = props["AlarmRule"]
    for name in alarms:
        assert f'ALARM("${{{name}}}")' in rule, name
    assert rule.count("ALARM(") == 6 and " AND " not in rule


def test_alert_email_is_required(template):
    param = template["Parameters"]["AlertEmail"]
    assert "Default" not in param
    pattern = re.compile(param["AllowedPattern"])
    assert pattern.match("ops@example.com")
    assert not pattern.match("") and not pattern.match("not-an-email")
    # Nothing that emails is optional any more.
    for name in ("AlertSubscription", "MonthlyBudget"):
        assert "Condition" not in template["Resources"][name], name
    assert "HasAlertEmail" not in (ROOT / "template.yaml").read_text()


def test_deploy_script_stops_without_alert_email(tmp_path):
    import subprocess
    script = (ROOT / "scripts" / "deploy.sh").read_text()
    head = script[:script.index("sam build")]  # everything before anything touches AWS
    (tmp_path / "head.sh").write_text(head.replace('cd "$(dirname "$0")/.."', f'cd "{tmp_path}"'))
    env = {"PATH": os.environ["PATH"]}
    run = subprocess.run(["bash", str(tmp_path / "head.sh")], env=env, capture_output=True, text=True)
    assert run.returncode == 1 and "ALERT_EMAIL is not set" in run.stderr
    run = subprocess.run(["bash", str(tmp_path / "head.sh")], env={**env, "ALERT_EMAIL": "ops@example.com"},
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr


def test_every_custom_metric_the_code_emits_has_an_alarm_or_is_listed(template):
    emitted_names = set()
    for f in (ROOT / "src").rglob("*.py"):
        emitted_names |= set(re.findall(r'metrics\.count\("(\w+)"', f.read_text()))
    alarmed = {a["Properties"].get("MetricName") for a in template["Resources"].values()
               if a["Type"] == "AWS::CloudWatch::Alarm" and a["Properties"].get("Namespace") == "LastPint"}
    assert emitted_names == {"ModelCallFailed", "AiUnavailable", "EmailSendFailed"}
    # One failed model is normal (the fallback covers it); only the user-visible ones page.
    assert alarmed == {"AiUnavailable", "EmailSendFailed"}


def test_table_survives_a_bad_deploy_and_can_be_restored(template):
    table = template["Resources"]["Table"]
    # A stack delete or a replacing change must not take the only data store with it.
    assert table["DeletionPolicy"] == "Retain" and table["UpdateReplacePolicy"] == "Retain"
    pitr = table["Properties"]["PointInTimeRecoverySpecification"]
    assert pitr["PointInTimeRecoveryEnabled"] is True
