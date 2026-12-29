"""Bounded lookahead. Only public WEB references cross into the Gemini step."""
import json
import os
from pathlib import Path
from editorial import reviewed, validate, digest
from evergreen import extension, readings, reading_info
from gen_scripts import Hold
from queue_refill import norm

candidate = Path('candidate.json')
result = Path('reviewed.json')


def emit(key):
    with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
        print(key+'=yes', file=f)


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def matches(rows, ref):
    key = digest(ref)
    return [r for r in rows if r.get('appProperties', {}).get('kind') == 'story_review'
            and r['appProperties'].get('passage') == key]


def check_unique(script, ledger, queue):
    used = [r[2] for r in queue] + [' '.join(j['lines']) for j in ledger]
    if norm(script) in set(map(norm, used)):
        raise Hold('duplicate narration')


def select(s, rows, row, ledger, queue):
    original = reading_info(row)
    if original:
        try:
            item, = matches(rows, row[1])
            draft = s.read(item)
            checksum = digest(encode(draft))
            if checksum != item['appProperties']['digest']:
                raise Hold('checksum')
            script = validate(row, draft)
            check_unique(script, ledger, queue)
            print('Verified private retelling. Publication HOLD.')
            return script, dict(format='gemini-retelling', review_sha256=checksum,
                                **{k:draft[k] for k in ('model','source_sha256','script_sha256',
                                                        'policy','editorial','review_version')})
        except Exception:
            print('No unique validated draft. Using verified WEB reading.')
    return row[2], original


def supply(s, rows, ids, mode):
    from cycle import reserve
    def props(r):
        return r.get('appProperties', {})
    config, = [r for r in rows if props(r).get('plan') == 'story1']
    ledger = [s.read(r) for r in rows if props(r).get('kind') == 'reservation']
    used = {j['ref'] for j in ledger}
    queue = s.read(config) + reserve(s, 'tales')
    tail = [r for r in extension('tales', queue) if r[1] not in used][:3]
    slots = [r for r in tail if not matches(rows, r[1])]
    if mode == 'store-review':
        ref = json.loads(candidate.read_text())
        row = next((r for r in slots if r[1] == ref), None)
    else:
        # Rotate after a rejection so one difficult passage cannot starve the others.
        row = slots[int(os.getenv('GITHUB_RUN_NUMBER','0')) % len(slots)] if slots else None
    if not row:
        print('No empty slot in review window.')
        return
    if mode == 'prepare':
        candidate.write_text(json.dumps(row[1]))
        emit('needed')
        return
    draft = json.loads(result.read_text())
    script = validate(row, draft)
    check_unique(script, ledger, queue + tail)
    for other in tail:
        for item in matches(rows, other[1]):
            if norm(s.read(item)['lines'][0]) == norm(script):
                raise Hold('duplicate narration')
    body = encode(draft)
    key = digest(row[1])
    props_out = dict(kind='story_review', passage=key, digest=digest(body))
    s.put('review-'+key+'.json', body.encode(), 'application/json', props_out, ids(1)[0])
    print('Private draft saved and checked. Publication HOLD.')


def generate():
    try:
        ref = json.loads(candidate.read_text())
        row, = [r for r in readings() if r[1] == ref]
        draft = reviewed(row)
        result.write_text(encode(draft))
        emit('reviewed')
        print('Automated checks passed. Publication HOLD.')
    except Hold as exc:
        print('::warning::Draft HOLD -', exc, '- verified reserve retained')
    except Exception:
        print('::warning::Draft HOLD - malformed response or source - verified reserve retained')


if __name__ == '__main__':
    generate()
