"""Read-only recovery decision. No credential, media write, or workflow dispatch."""
import json
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

SLOTS = {"sinapsis": (0, 3), "tales": (1, 4)}


def norm(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if c.isalnum())


def decide(channel, today, jobs, files, *, complete, active, busy, attempted):
    """One channel. Call after both daily timers. Dates follow producer UTC day."""
    if complete is not True or active is not True or not jobs:
        return "HOLD_INPUT"
    if busy is not False or attempted is not False:
        return "WAIT"
    start = today - timedelta(days=today.weekday())
    due = sum(day <= today.weekday() for day in SLOTS[channel])
    if not due:
        return "WAIT"
    lookup = {f["id"]: f for f in files}
    if len(lookup) != len(files):
        return "HOLD_LIST"
    used, keys, scripts, pending = set(), set(), set(), []
    count = 0
    reserved_today = False
    delivered_today = False
    for job in jobs:
        day = date.fromisoformat(job["day"])
        key = norm(job["ref"] if channel == "tales" else job["key"])
        script = norm(" ".join(job["lines"]))
        pair = job["ids"]
        if (not key or not script or key in keys or script in scripts or day > today
                or len(pair) != 2 or len(set(pair)) != 2 or used.intersection(pair)
                or any(not isinstance(uid, str) or not uid for uid in pair)):
            return "HOLD_CONFLICT"
        keys.add(key)
        scripts.add(script)
        used.update(pair)
        reserved_today |= day == today
        for uid, suffix in zip(pair, (".srt", ".mp4")):
            f = lookup.get(uid)
            if f and (int(f["size"]) <= 0 or not f["title"].lower().endswith(suffix)):
                return "HOLD_FILE"
        if not all(uid in lookup for uid in pair):
            if day >= start and pair[0] in lookup:
                return "HOLD_ORPHAN_SRT"
            pending.append(day)
            continue
        delivered = max(date.fromisoformat(lookup[uid]["created_time"][:10]) for uid in pair)
        if delivered < day or delivered > today:
            return "HOLD_DATE"
        count += delivered >= start
        delivered_today |= delivered == today
    if len(pending) > 1 or (pending and pending[0] < start):
        return "HOLD_RESERVATION"
    if count >= due:
        return "COVERED"
    if delivered_today:
        return "WAIT"
    if pending:
        return "RESUME"
    return "WAIT" if reserved_today else "RECOVER"


