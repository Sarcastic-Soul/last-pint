import threading

from botocore.exceptions import ClientError

from lastpint import limits


class FakeTable:
    """Mimics the conditional ADD used by limits._hit, with a lock for atomicity."""

    def __init__(self):
        self.items, self.lock = {}, threading.Lock()

    def update_item(self, Key, ExpressionAttributeValues, **_):
        with self.lock:
            k = (Key["pk"], Key["sk"])
            c = self.items.get(k, 0)
            if c >= ExpressionAttributeValues[":limit"]:
                raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
            self.items[k] = c + 1


def test_window_limit():
    t = FakeTable()
    results = [limits._hit(t, "ip#1#create", 3, 3600, now=1000.0)[0] for _ in range(5)]
    assert results == [True, True, True, False, False]


def test_new_window_resets():
    t = FakeTable()
    for _ in range(3):
        limits._hit(t, "k", 3, 60, now=10.0)
    assert limits._hit(t, "k", 3, 60, now=70.0)[0] is True


def test_retry_after():
    ok, retry = limits._hit(FakeTable(), "k", 1, 60, now=130.0)
    assert ok and retry == 50
