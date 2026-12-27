"""Validate private append-only updates before a Drive host writes the same file ID."""
from copy import deepcopy
import json
from math import isfinite
import re
import unicodedata


def norm(value):
    return "".join(c for c in unicodedata.normalize("NFKD",value.casefold()) if c.isalnum())


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def prepare(channel, original, reservations, additions=()):
    require(channel in ("tales", "sinapsis"), "channel")
    story = channel == "tales"
    updated = deepcopy(original)
    rows = updated if story else updated["lessons"]
    field = "ref" if story else "key"
    known = [r[field] for r in reservations]
    if not story:
        known = [key for key in known if key.startswith("lesson@")]
    require(len(known) == len(set(known)), "duplicate_reservation")
    def key(row):
        return row[1] if story else row["key"]
    require(set(known) <= {key(r) for r in rows}, "untracked_reservation")
    pending = len(rows) - len(known)
    needed = 12 - pending if pending < 10 else 0
    require(not additions or len(additions) == needed, "unexpected_batch_size")
    seen = [set(),set(),set()]
    for i,r in enumerate([*rows,*additions]):
        name = r[0] if story else r["name"]
        script = r[2] if story else " ".join(r["lines"])
        for group, value in zip(seen, (name,key(r),script)):
            token = norm(value)
            require(token and token not in group, "duplicate_or_empty")
            group.add(token)
        if i < len(rows):
            continue
        require(65 <= len(script.split()) <= 110 and len(name)<= (25 if story else 19), "length")
        if story:
            require(len(r)==3 and re.search(r"\d",key(r)), "reference")
        else:
            require(re.fullmatch(r"lesson@[a-z0-9-]+",key(r)), "key")
            require(len(r["lines"])==len(r["gaps"])==len(r["labels"])==4, "chart")
            require(all(type(v) in (float,int) and isfinite(v) and v>0 for v in r["gaps"]), "values")
            require(r["sources"] and r["rule"] and r["tag"] and r["unit"], "source")
    rows.extend(deepcopy(additions))
    require(len(json.dumps(updated,ensure_ascii=False).encode()) < 5000000, "size")
    return updated, {"available_before":pending, "requested":needed,
                     "available_after":pending+len(additions)}
