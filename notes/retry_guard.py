"""Check earlier attempts before handing control to the Drive worker."""
import datetime as dt
import json
import os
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


if __name__=='__main__':
    now=dt.datetime.now(dt.timezone.utc)
    url='https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+'/actions/workflows/'+os.environ['FLOW']+'/runs?branch=main&per_page=100'
    with urlopen(Request(url,headers={'Authorization':'Bearer '+os.environ['GH_TOKEN']}),timeout=25) as response:
        runs=json.load(response)['workflow_runs']
    if not runs or len(runs)>=100 or not clear(runs,os.environ['GITHUB_RUN_ID'],now):
        raise SystemExit('Recovery held for review')
