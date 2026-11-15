"""Generate the synthetic donor and volunteer pools (fixed seed, no real people).

Writes src/lastpint/data/donors.json and volunteers.json.
The O- share is raised to 18% (real-world share is about 7%) so the demo
has enough O- donors for a 12-slot need.
"""

import json
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "lastpint" / "data"
TODAY = date(2026, 11, 15)
rng = random.Random(20261115)

FIRST = """Aarav Asha Ben Chen Divya Elena Farah Gita Hana Ivan Jaya Kiran Leila Mateo Meera Nikhil Omar Priya
Quinn Ravi Sara Tariq Uma Vikram Wen Yusuf Zara Anil Bea Carlos Deepa Esther Femi Gopal Imran Joon Kavya Lucas
Maya Nadia Olu Pooja Rahul Sana Tomas Usha Varun Wei Yara Zoe Arjun Bina Chidi Dev Eshan Fatima Hugo Isha
Jonah Kofi Lina Manoj Neha Pablo Rhea Suresh Tara Vera Amit Bilal Cyrus Dina Ezra Gaurav Ines Jamal Kenji""".split()
LAST_INITIALS = "ABCDEGHIJKLMNPRSTVWY"

TYPES = [("O+", 0.27), ("O-", 0.18), ("A+", 0.18), ("B+", 0.20), ("AB+", 0.06), ("A-", 0.04), ("B-", 0.05), ("AB-", 0.02)]
SKILLS = ["spanish", "hindi", "tamil", "truck", "driving", "first_aid", "cooking", "lifting", "kids"]


def pick_type():
    r, acc = rng.random(), 0.0
    for t, p in TYPES:
        acc += p
        if r < acc:
            return t
    return "O+"


def history():
    asks = rng.randint(2, 14)
    yes_rate = round(min(0.9, max(0.08, rng.betavariate(3, 4))), 2)
    return {
        "past_asks": asks,
        "past_yes": round(asks * yes_rate),
        "yes_rate": yes_rate,
        "show_rate": round(rng.uniform(0.62, 0.98), 2),
        "reply_minutes": rng.choice([10, 15, 20, 30, 45, 60, 90, 120, 180, 240]),
        "asks_30d": rng.choice([0, 0, 0, 0, 1, 1, 2, 3]),
    }


def name():
    return f"{rng.choice(FIRST)} {rng.choice(LAST_INITIALS)}."


donors = []
for i in range(400):
    last = TODAY - timedelta(days=rng.randint(20, 400))
    donors.append({"id": f"d{i:03d}", "name": name(), "blood_type": pick_type(),
                   "last_donation": last.isoformat(), **history(), "hero": False})

# Three "hero" donors get real inboxes at deploy time (HERO_EMAILS). They are
# reliable and quick, so the planner tends to pick them in wave 1.
for i, hero_name in enumerate(["Asha R.", "Tariq M.", "Leila S."]):
    d = donors[i]
    d.update({"name": hero_name, "blood_type": "O-", "last_donation": (TODAY - timedelta(days=200 + i)).isoformat(),
              "yes_rate": 0.8, "show_rate": 0.95, "reply_minutes": 10, "asks_30d": 0, "past_asks": 10,
              "past_yes": 8, "hero": True})

volunteers = []
for i in range(150):
    volunteers.append({"id": f"v{i:03d}", "name": name(),
                       "skills": sorted(rng.sample(SKILLS, rng.randint(1, 3))), **history(), "hero": False})
    if i % 3 == 0:  # a food-bank roster: many members speak Spanish and own a truck
        volunteers[-1]["skills"] = sorted(set(volunteers[-1]["skills"]) | {"spanish", "truck"})
for i, hero_name in enumerate(["Mateo G.", "Sara L."]):
    v = volunteers[i]
    v.update({"name": hero_name, "skills": ["spanish", "truck", "driving"], "yes_rate": 0.8, "show_rate": 0.95,
              "reply_minutes": 10, "asks_30d": 0, "hero": True})

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "donors.json").write_text(json.dumps(donors, indent=0))
(OUT / "volunteers.json").write_text(json.dumps(volunteers, indent=0))
on = [d for d in donors if d["blood_type"] == "O-"]
elig = [d for d in on if (TODAY - date.fromisoformat(d["last_donation"])).days >= 90]
print(f"donors {len(donors)}, O- {len(on)}, O- eligible {len(elig)}, expected yes {sum(d['yes_rate'] for d in elig):.1f}")
sv = [v for v in volunteers if {"spanish", "truck"} <= set(v["skills"])]
print(f"volunteers {len(volunteers)}, spanish+truck {len(sv)}, expected yes {sum(v['yes_rate'] for v in sv):.1f}")
