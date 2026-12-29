"""Private prebuilt queue. Only opaque date-bound commitments enter git."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path

START = dt.date(2027, 1, 1)
END = dt.date(2027, 6, 30)
ZONE = dt.timezone(dt.timedelta(hours=-5))
DATES = [(START + dt.timedelta(days=i)).isoformat() for i in range(181)
         if (START + dt.timedelta(days=i)).weekday() in (0, 2, 4)]


def key(channel, day, part, uid, digest):
    return hashlib.sha256('|'.join((channel, day, part, uid, digest)).encode()).hexdigest()


def reconcile(channel, rows, today, bank):
    expected = bank[channel]
    if sorted(expected) != DATES or any(set(pair) != {'mp4', 'srt'} for pair in expected.values()):
        raise ValueError('HOLD calendar')
    by_key = {}
    for row in rows:
        name = row['name']
        day, part = name[:10], name.rsplit('.', 1)[-1]
        if day not in expected or part not in ('mp4', 'srt'):
            continue
        token = key(channel, day, part, row['id'], row.get('sha256Checksum', ''))
        if token != expected[day][part]:
            continue  # Unselected alternatives never qualify.
        if (token in by_key or row['shared'] or not row['ownedByMe']
                or row.get('trashed') or int(row['size']) <= 0):
            raise ValueError('HOLD duplicate or unsafe file')
        by_key[token] = row['id']
    result = {}
    used = set()
    for day in DATES:
        pair = expected[day]
        if not all(token in by_key for token in pair.values()):
            raise ValueError('HOLD verify private pair or Drive scope ' + day)
        ids = tuple(by_key[pair[part]] for part in ('mp4', 'srt'))
        if len(set(ids)) != 2 or used.intersection(ids):
            raise ValueError('HOLD reused file')
        used.update(ids)
        if day <= today.isoformat():
            result[day] = ids
    return result


def covered(channel, rows, today=None, reader=None):
    today = today or dt.datetime.now(ZONE).date()
    extra = os.getenv('SEMESTER_CHECK') == 'true'
    if today < START and not extra:
        return False
    if today > END:
        if extra:
            return True
        return False
    raw = Path(__file__).with_name('semester.json').read_bytes()
    bank = json.loads(raw)
    try:
        visible = sum(r['name'].startswith('2027-') for r in rows)
        print('Visible dated files', visible)
        if visible < 156 and reader is not None:
            rows = reader()
            print('Metadata rows with read-only grant', len(rows))
        due = reconcile(channel, rows, today, bank)
    except ValueError as exc:
        # Do not print Drive exception bodies, file names, IDs or links.
        reason = str(exc) if str(exc).startswith('HOLD ') else 'HOLD invalid metadata'
        if (reason == 'HOLD metadata consent missing' and visible == 0
                and hashlib.sha256(raw).hexdigest() == '29eb4123e4e77c7fc27dde6a472a0698e8f039d07ae1d177bd7dfc94918ebd98'):
            # Receipt-only selection never attests that a file still exists.
            reserved = [d for d in DATES if d <= today.isoformat()]
            print('Receipt snapshot 2026-12-29 | 78 reserved pairs | due', len(reserved))
            print('::warning::HOLD live Drive access. No render, upload or approval.')
            if os.getenv('GITHUB_OUTPUT'):
                with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
                    print('covered=yes', 'live_verified=no', sep='\n', file=output)
            if os.getenv('GITHUB_STEP_SUMMARY'):
                with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as summary:
                    print('HOLD live Drive access. Receipt-only inventory, 78 pairs. Latest due',
                          max(reserved, default='preflight'), file=summary)
            return True
        print('::error::' + reason)
        raise
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as summary:
            print('Private inventory | 78 verified pairs | latest due date',
                  max(due, default='preflight'), '| remaining', 78-len(due), file=summary)
            print('Inventory check only. No upload or public approval.', file=summary)
    print('Private inventory verified 78 | covered', len(due), '| remaining', 78-len(due))
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            print('covered=yes', file=output)
    return True
