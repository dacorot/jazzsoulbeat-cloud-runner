"""Check earlier attempts before handing control to the Drive worker."""
import datetime as dt
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def clear(runs, current, now):
    today = now.date()
    start = today - dt.timedelta(days=today.weekday())
    attempts = []
    for run in runs:
        if str(run['id']) == current:
            continue
        day = dt.date.fromisoformat(run['created_at'][:10])
        if day < start:
            continue
        if run['status'] != 'completed' or run['conclusion'] == 'cancelled':
            return False
        if run['event']=='workflow_dispatch' or run['display_title']=='Scheduled recovery':
            attempts.append(day)
    return len(attempts)<3 and today not in attempts


def weekly_query(now):
    monday = now.date() - dt.timedelta(days=now.weekday())
    return urlencode(dict(branch='main', per_page=100, created='>='+monday.isoformat()))


def verified_page(page, current, now):
    runs = page['workflow_runs']
    return (len(runs) == page['total_count'] <= 100
            and len({r['id'] for r in runs}) == len(runs)
            and any(str(r['id']) == current for r in runs)
            and clear(runs, current, now))


if __name__=='__main__':
    now=dt.datetime.now(dt.timezone.utc)
    url='https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+'/actions/workflows/'+os.environ['FLOW']+'/runs?'+weekly_query(now)
    with urlopen(Request(url,headers={'Authorization':'Bearer '+os.environ['GH_TOKEN']}),timeout=25) as response:
        page=json.load(response)
    if not verified_page(page,os.environ['GITHUB_RUN_ID'],now):
        raise SystemExit('Recovery held for review')
