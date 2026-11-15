from handlers.simulator import plan_replies


def test_replies_sorted_and_scaled():
    need = {"id": "abc123", "scale": 180, "createdAt": 0}
    people = {f"d{i}": {"yes_rate": 0.5, "reply_minutes": 60} for i in range(40)}
    invites = [{"donorId": f"d{i}", "key": f"k{i}"} for i in range(40)]
    out = plan_replies(need, invites, people, 0.6)
    times = [t for t, _, _ in out]
    assert times == sorted(times)
    assert all(4 <= t <= 22.1 for t in times)  # 60 min x 0.2..1.1 at 180x = 4..22 s
    assert 0.7 * 40 < len(out) <= 40


def test_deterministic():
    need = {"id": "abc123", "scale": 180, "createdAt": 0}
    people = {"d1": {"yes_rate": 0.5, "reply_minutes": 60}}
    inv = [{"donorId": "d1", "key": "k"}]
    assert plan_replies(need, inv, people, 0.6) == plan_replies(need, inv, people, 0.6)
