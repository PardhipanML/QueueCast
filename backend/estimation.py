"""Queue estimation and historical analysis (synopsis, sections 4 and 9)."""
from datetime import datetime, timedelta
from . import config, db

FMT = "%Y-%m-%d %H:%M:%S"


def now():
    return datetime.now().replace(microsecond=0)


def ts(dt):
    return dt.strftime(FMT)


def parse(value):
    return value if isinstance(value, datetime) else datetime.strptime(value, FMT)


def slot_for(dt):
    for name, start, end in config.SLOTS:
        if start <= dt.hour < end:
            return name
    return config.SLOTS[-1][0]


def level_for(minutes):
    if minutes < 20:
        return "fast"
    if minutes < 45:
        return "moderate"
    return "busy"


def _round5(x):
    return int(5 * round(x / 5.0))


# ---------------------------------------------------------------- feedback
def feedback_state(location_id, at=None):
    """Confirm/dispute counts in the last 30 minutes and the effective window."""
    at = at or now()
    since = ts(at - timedelta(minutes=30))
    rows = db.query(
        "SELECT report_type, COUNT(*) AS n FROM Reports "
        "WHERE location_id = ? AND created_at >= ? GROUP BY report_type",
        (location_id, since),
    )
    counts = {r["report_type"]: int(r["n"]) for r in rows}
    confirms, disputes = counts.get("confirm", 0), counts.get("dispute", 0)
    window = config.FRESHNESS_WINDOW_MIN
    net = disputes - confirms
    if net >= 1:  # repeated disputes shorten the freshness window
        window = max(config.MIN_WINDOW_MIN, window - 10 * net)
    unreliable = disputes >= 2 and disputes > confirms
    return {"confirms": confirms, "disputes": disputes,
            "window": window, "unreliable": unreliable}


# ---------------------------------------------------------------- live estimate
def compute_estimate(location_id, at=None):
    at = at or now()
    loc = db.query("SELECT * FROM Locations WHERE location_id = ?", (location_id,), one=True)
    fb = feedback_state(location_id, at)
    W = fb["window"]

    since = ts(at - timedelta(minutes=W))
    rows = db.query(
        "SELECT people_ahead, wait_so_far, created_at FROM Queue_Checkins "
        "WHERE location_id = ? AND created_at >= ? ORDER BY created_at",
        (location_id, since),
    )
    base = {"has_live": False, "reports": 0, "confirms": fb["confirms"],
            "disputes": fb["disputes"], "unreliable": fb["unreliable"], "window": W}
    if not rows:
        return base

    pts = []
    for r in rows:
        t = parse(r["created_at"])
        age = max(0.0, (at - t).total_seconds() / 60.0)
        pts.append((t, age, r["people_ahead"]))

    # Weight: w = 1 - age / W (newer reports count for more)
    weights = [max(0.02, 1 - age / W) for _, age, _ in pts]
    Q = sum(w * p for w, (_, _, p) in zip(weights, pts)) / sum(weights)

    # Service rate: r = (p1 - p2) / (t2 - t1) between oldest and newest report
    rate, rate_source = None, "history"
    if len(pts) >= 2:
        (t1, _, p1), (t2, _, p2) = pts[0], pts[-1]
        minutes = (t2 - t1).total_seconds() / 60.0
        if minutes >= 2 and p1 > p2:
            rate, rate_source = (p1 - p2) / minutes, "live"
    if rate is None:
        rate = float(loc["default_rate"])
    rate = min(max(rate, 0.05), 3.0)

    E = min(Q / rate, 300.0)
    newest_age = min(age for _, age, _ in pts)

    if E < 3:
        low, high = 0, 5
    else:
        low = max(0, _round5(E * (1 - config.BAND)))
        high = max(low + 5, _round5(E * (1 + config.BAND)))

    if newest_age < 10:
        fresh = "fresh"
    elif newest_age < 25:
        fresh = "ok"
    else:
        fresh = "stale"
    if fb["unreliable"]:
        fresh = "stale"

    base.update({
        "has_live": True,
        "reports": len(pts),
        "minutes": round(E),
        "low": low, "high": high,
        "level": level_for(E),
        "queue_length": round(Q),
        "rate": round(rate, 2),
        "rate_source": rate_source,
        "newest_age": int(round(newest_age)),
        "freshness": fresh,
        "freshness_pct": int(max(0, min(100, 100 * (1 - newest_age / W)))),
    })
    return base


# ---------------------------------------------------------------- history
def rebuild_history(location_id):
    """Recompute Historical_Data for a location from every stored check-in."""
    loc = db.query("SELECT default_rate FROM Locations WHERE location_id = ?",
                   (location_id,), one=True)
    rate = max(0.05, float(loc["default_rate"]))
    rows = db.query(
        "SELECT people_ahead, wait_so_far, created_at FROM Queue_Checkins WHERE location_id = ?",
        (location_id,),
    )
    groups = {}
    for r in rows:
        t = parse(r["created_at"])
        total = r["wait_so_far"] + r["people_ahead"] / rate
        groups.setdefault((t.weekday(), slot_for(t)), []).append(total)

    db.execute("DELETE FROM Historical_Data WHERE location_id = ?", (location_id,))
    db.executemany(
        "INSERT INTO Historical_Data (location_id, day_of_week, time_slot, average_wait, sample_count) "
        "VALUES (?, ?, ?, ?, ?)",
        [(location_id, d, s, round(sum(v) / len(v), 1), len(v)) for (d, s), v in groups.items()],
    )


def history_summary(location_id, at=None):
    at = at or now()
    rows = db.query(
        "SELECT day_of_week, time_slot, average_wait, sample_count FROM Historical_Data "
        "WHERE location_id = ?", (location_id,))
    cells = [{"day": r["day_of_week"], "slot": r["time_slot"],
              "avg": round(float(r["average_wait"])), "n": int(r["sample_count"])} for r in rows]
    out = {"days": config.DAYS, "slots": [s[0] for s in config.SLOTS],
           "cells": cells, "fastest": None, "slowest": None, "typical_now": None}
    solid = [c for c in cells if c["n"] >= 2] or cells
    if len(solid) >= 2:
        out["fastest"] = min(solid, key=lambda c: c["avg"])
        out["slowest"] = max(solid, key=lambda c: c["avg"])
    here = (at.weekday(), slot_for(at))
    for c in cells:
        if (c["day"], c["slot"]) == here:
            out["typical_now"] = c
    return out
