"""Demo data so the app looks alive the first time it runs."""
import random
from datetime import timedelta
from werkzeug.security import generate_password_hash
from . import db, estimation as est

# name, category, address, default service rate (people per minute)
PLACES = [
    ("City RTO - Driving Licence Counter", "RTO", "Transport Office Road, City Centre", 0.60),
    ("Zonal RTO - Vehicle Registration", "RTO", "Industrial Area, North Zone", 0.55),
    ("District Government Hospital - OPD", "Hospital", "Hospital Road, Old Town", 0.35),
    ("Community Health Centre - OPD", "Hospital", "Lake View Layout", 0.30),
    ("State Bank - Main Road Branch", "Bank", "Main Road, Market Area", 0.50),
    ("Co-operative Bank - Market Branch", "Bank", "Gandhi Market", 0.45),
    ("Passport Seva Kendra", "Passport office", "Tech Park Junction", 0.45),
    ("Regional Passport Office", "Passport office", "Civil Lines", 0.40),
    ("Sub-Registrar Office", "Other", "Court Complex Road", 0.35),
    ("Electricity Board - Bill Counter", "Other", "Power House Road", 0.50),
]

# location index -> live reports as (people_ahead, minutes_ago)
LIVE = {
    0: [(25, 20), (20, 8), (15, 3)],   # the worked example from the synopsis
    1: [(6, 12), (4, 5)],
    2: [(48, 30), (40, 18), (33, 6)],
    4: [(9, 14), (7, 4)],
    6: [(16, 22), (13, 9)],
    9: [(3, 2)],
}

# Waiting-time shape: weekday (0=Mon) x slot multipliers, so the history has a pattern
DAY_MULT = [1.15, 1.45, 0.75, 1.0, 1.1, 1.25, 0.6]
SLOT_MULT = {"Morning": 0.85, "Afternoon": 1.25, "Evening": 0.9}


def seed_if_empty():
    if db.query("SELECT COUNT(*) AS n FROM Locations", one=True)["n"]:
        return
    rng = random.Random(42)
    now = est.now()

    uid = db.execute(
        "INSERT INTO Users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
        ("Demo User", "demo@queuecast.test", generate_password_hash("demo1234"), est.ts(now)))

    ids = []
    for name, cat, addr, rate in PLACES:
        ids.append(db.execute(
            "INSERT INTO Locations (location_name, category, address, default_rate) VALUES (?, ?, ?, ?)",
            (name, cat, addr, rate)))

    rows = []
    for i, lid in enumerate(ids):
        if i == len(ids) - 2:       # leave one place with no data at all
            continue
        rate = PLACES[i][3]
        base = 22 + 18 * rng.random()
        for day_back in range(1, 22):
            day = now - timedelta(days=day_back)
            for hour in rng.sample([9, 10, 11, 12, 13, 14, 15, 16, 17], 4):
                t = day.replace(hour=hour, minute=rng.randint(0, 59), second=0)
                slot = est.slot_for(t)
                total = base * DAY_MULT[t.weekday()] * SLOT_MULT[slot] * rng.uniform(0.85, 1.15)
                waited = int(total * rng.uniform(0.15, 0.5))
                ahead = max(0, round((total - waited) * rate))
                rows.append((lid, None, ahead, waited, est.ts(t)))

    for i, reports in LIVE.items():
        for ahead, ago in reports:
            rows.append((ids[i], None, ahead, rng.randint(8, 30), est.ts(now - timedelta(minutes=ago))))

    db.executemany(
        "INSERT INTO Queue_Checkins (location_id, user_id, people_ahead, wait_so_far, created_at) "
        "VALUES (?, ?, ?, ?, ?)", rows)
    for lid in ids:
        est.rebuild_history(lid)
