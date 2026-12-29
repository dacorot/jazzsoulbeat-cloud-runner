"""Check earlier attempts before handing control to the Drive worker."""
import datetime as dt
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def audit_attempt(run):
    """Count only audits that reached the producer, including interrupted writes."""
    if run['conclusion']=='skipped':
        return False
    url='https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+'/actions/runs/'+str(int(run['id']))+'/jobs'
    with urlopen(Request(url,headers={'Authorization':'Bearer '+os.environ['GH_TOKEN']}),timeout=25) as response:
        page=json.load(response)
    if page['total_count']!=1 or run.get('run_attempt',1)!=1:
        raise ValueError('HOLD: ambiguous audit history')
    job,=page['jobs']
    step,=[s for s in job['steps'] if s['name']=='Select or resume']
    return step['conclusion']!='skipped'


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
        # An audit waiting behind the scheduled producer cannot write concurrently.
        if run.get('event')=='workflow_run' and run['status'] in ('queued','pending'):
            continue
        if run['status'] != 'completed' or run['conclusion'] == 'cancelled':
            return False
        if run['event']=='workflow_dispatch' or run['display_title']=='Scheduled recovery' or (
                run['event']=='workflow_run' and audit_attempt(run)):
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


def audit_retry(page,current,now):
    # Only catch up yesterday's Monday/Thursday slot from the next day's 05:37 UTC audit.
    if now.weekday() not in (1,4) or now.hour < 5 or not verified_page(page,current,now):
        return False
    audits = [r for r in page['workflow_runs'] if r['event']=='workflow_run'
              and r['status']!='completed']
    return len(audits)==1 and str(audits[0]['id'])==current and not any(
        r['event']=='workflow_run' and str(r['id'])!=current and
        r['created_at'][:10]==now.date().isoformat() and r['conclusion']!='skipped'
        for r in page['workflow_runs'])


if __name__=='__main__':
    now=dt.datetime.now(dt.timezone.utc)
    url='https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+'/actions/workflows/'+os.environ['FLOW']+'/runs?'+weekly_query(now)
    with urlopen(Request(url,headers={'Authorization':'Bearer '+os.environ['GH_TOKEN']}),timeout=25) as response:
        page=json.load(response)
    current=os.environ['GITHUB_RUN_ID']
    if os.getenv('GITHUB_EVENT_NAME')=='workflow_run':
        if not audit_retry(page,current,now):
            print('Audit recovery held: outside window, active producer or retry limit')
            with open(os.environ['GITHUB_OUTPUT'],'a') as f:print('hold=yes',file=f)
    elif not verified_page(page,current,now):
        raise SystemExit('Recovery held for review')
