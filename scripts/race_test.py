"""Overbooking test against the real DynamoDB table.

Creates a test need with COUNT slots and N invites, then has N threads say
"yes" at the same moment through the same respond() code the web handler uses.
Passes only if exactly COUNT people are CONFIRMED and everyone else is TOO_LATE.

Usage: TABLE_NAME=<table> python scripts/race_test.py [count] [people]
"""

import os
import sys
import threading
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("AWS_REGION", "us-east-1")

from lastpint import store  # noqa: E402
from lastpint.respond import respond  # noqa: E402

COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 5
PEOPLE = int(sys.argv[2]) if len(sys.argv) > 2 else 50

need_id = "race" + store.new_need_id()[:8]
store.put_need({"id": need_id, "kind": "blood", "bloodType": "O-", "count": COUNT, "filled": 0, "status": "OPEN",
                "createdAt": time.time(), "scale": 1, "deadlineEpoch": int(time.time()) + 3600, "text": "race test"})
keys = [store.new_invite_key() for _ in range(PEOPLE)]
store.put_invites(need_id, [{"key": k, "donorId": f"t{i}", "name": f"Tester {i}", "wave": 1, "status": "SENT",
                             "hero": False, "simulated": True} for i, k in enumerate(keys)])

go = threading.Barrier(PEOPLE)
results = [None] * PEOPLE


def click(i):
    go.wait()
    results[i] = respond(need_id, keys[i], "yes", simulated=True)["status"]


threads = [threading.Thread(target=click, args=(i,)) for i in range(PEOPLE)]
t0 = time.time()
for t in threads:
    t.start()
for t in threads:
    t.join()

need = store.get_need(need_id)
stored = Counter(i["status"] for i in store.load_partition(need_id)["invites"])
print(f"need {need_id}: {PEOPLE} people said yes at once for {COUNT} slots in {time.time() - t0:.1f}s")
print(f"  replies: {dict(Counter(results))}")
print(f"  stored:  {dict(stored)}  filled={need['filled']}")
ok = need["filled"] == COUNT and stored["CONFIRMED"] == COUNT and stored["TOO_LATE"] == PEOPLE - COUNT
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
