"""Scheduled preflight, without any API keys other than the existing Drive host."""
import datetime as dt

BANK_DIGESTS = {
    "sinapsis": "3d4be9e6c6d3bbadb9ecdbabd5743fda6b9317bb130614c0900957775f264e42",
    "tales": "5355d980b2738665b1748863972b7ae248b10d4ac7f6f5ac34ceb277a10d4f6c",
}

from queue_refill import prepare, require
from recovery import SLOTS, decide
from delivery_pair import verify_completed


def retry_window(channel, now):
    """Accept a delayed evening timer only through the following 05:59 UTC."""
    if 6 <= now.hour < 18:
        return False
    origin = now.date() - dt.timedelta(days=int(now.hour < 6))
    return origin.weekday() in (*SLOTS[channel], 5)


def allow(store, rows, story, mode):
    if not mode or mode=='manual':
        return True
    channel = 'tales' if story else 'sinapsis'
    config, = [r for r in rows if r.get('appProperties',{}).get('plan')==('story1' if story else 'en01')]
    jobs = []
    for row in rows:
        p = row.get('appProperties',{})
        if (p.get('kind')=='reservation' if story else
                p.get('series')=='charts1' and p.get('part')=='job'):
            jobs.append(store.read(row))
    now = dt.datetime.now(dt.timezone.utc)
    files = [dict(id=r['id'],title=r['name'],size=r.get('size',0),created_time=r['createdTime']) for r in rows]
    state = decide(channel, now.date(), jobs, files, complete=True, active=True, busy=False, attempted=False)
    verify_completed(rows, jobs, 'story1' if story else 'charts1')
    print('Delivery check',state)
    require(state in ('RECOVER','RESUME','WAIT','COVERED'), 'inventory blocked')
    if mode in ('renew','audit'):
        effective(store,channel,config,jobs,True)
        return False
    require(mode in ('primary','retry','catchup'), 'unexpected event')
    if mode=='catchup':
        require(not story,'wrong producer')
        if now.weekday() not in (1,4) or now.hour < 5:return False
    if mode=='retry' and not retry_window(channel, now):
        print('::warning::Outside recovery window')
        return False
    return state in ('RECOVER','RESUME')

def project(channel, cfg, jobs, pool):
    """Replay the virtual queue from immutable rows and the reservation ledger."""
    story = channel == 'tales'
    rows = cfg if story else cfg['lessons']
    key = (lambda x:x[1]) if story else (lambda x:x['key'])
    known = {key(row) for row in rows}
    pending = len(rows)-sum(story or j['key'].startswith('lesson@') for j in jobs)
    extra = [x for x in pool if key(x) not in known]
    # First activation at nine left. Keep each block visible in later runs.
    count = min(len(extra), max(0, ((12-pending)//3)*3))
    combined = rows+extra[:count]
    updated = combined if story else dict(cfg,lessons=combined)
    _, stats = prepare(channel,updated,jobs)
    if stats['available_before'] < 10:
        print('::warning::Low queue, more reviewed scripts required')
    return updated,stats['available_before']


def reserve(store,channel):
    from storage import private_folders
    folders=private_folders(store,'reserve','private-v1')
    folder, = folders
    require(not folder['shared'], 'private only')
    bank, = [r for r in store.rows("'"+folder['id']+"' in parents")
             if r.get('appProperties',{}).get('bank') == channel]
    require(not bank['shared'], 'private only')
    import hashlib, json
    data = store.read(bank)
    require(hashlib.sha256(json.dumps(data,ensure_ascii=False).encode()).hexdigest()==BANK_DIGESTS[channel], 'reserve changed')
    return data


def effective(store,channel,config,jobs,force=False):
    require(not config['shared'],'private only')
    cfg = store.read(config)
    story = channel=='tales'
    rows = cfg if story else cfg['lessons']
    need = len(rows)-sum(story or j['key'].startswith('lesson@') for j in jobs)<10
    pool = reserve(store,channel) if need or force else []
    if pool:
        # Validate the complete reserve independently of today's consumption.
        require(3<=len(pool)<=12,'unexpected reserve size')
        mock = [dict(ref=x[1]) if story else dict(key=x['key']) for x in rows[:len(rows)-12+len(pool)]]
        prepare(channel,cfg,mock,pool)
        # Preserve the existing bank and reservation order. Additional items
        # are reconstructed locally and never written into the approved files.
        from evergreen import extension
        tail = extension(channel, rows+pool)
        pool = pool + tail
        if force:
            # Exercise the transition past the original reserve without writes.
            field='ref' if story else 'key'
            consumed=[{field:r[1] if story else r['key']} for r in rows+pool[:-len(tail)]] if tail else []
            require(bool(consumed),'extension exhausted')
            proof=project(channel,cfg,consumed,pool)
            require(proof[1]>0 and proof==project(channel,cfg,consumed,pool),'extension replay')
            print('Verified extension replay',len(tail))
    effective_cfg,n = project(channel,cfg,jobs,pool)
    print('Available',n)
    if force:
        mock = [dict(ref=x[1]) if story else dict(key=x['key']) for x in rows[:-9]]
        trial = project(channel,cfg,mock,pool)
        require(trial[1]==12 and trial==project(channel,cfg,mock,pool),'refill replay')
        print('Verified 9 -> 12 -> unchanged')
    return effective_cfg
