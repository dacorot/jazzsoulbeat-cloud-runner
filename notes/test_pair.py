import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import storage
import story_store


class Disk:
    def __init__(self):
        self.rows_in_folder = [dict(id='config', appProperties=dict(plan='story1'))]
        self.calls = []

    def read(self, row):
        return json.loads(Path(row['id']).read_bytes())

    def sync_readers(self):
        pass

    def put(self, name, body, mime, props, uid):
        self.calls.append(uid)
        with open(uid, 'xb') as f:
            f.write(body)
        assert len(props) <= 30 and all(len(k+v) <= 124 for k,v in props.items())
        self.rows_in_folder.append(dict(id=uid, appProperties=props,
            sha256Checksum=hashlib.sha256(body).hexdigest()))
        raise ConnectionError('Simulated lost acknowledgement')


class Recovery(unittest.TestCase):
    def test_chart(self):
        self.exercise(False)

    def test_story(self):
        self.exercise(True)

    def exercise(self, story):
        store = Disk()
        rows = store.rows_in_folder
        job = dict(ids=['captions','video'], day=(storage.dt.datetime.now(storage.dt.timezone.utc).date() if not story else storage.dt.date.today()).isoformat(),
                   name='Test', tag='Test', index=1)
        props = dict(kind='reservation') if story else dict(series='charts1', part='job')
        rows.append(dict(id='reservation', appProperties=props))

        def run(mode):
            if story:
                story_store.run(store, rows, None, mode)
            else:
                with patch('semester.covered', return_value=False), patch.object(storage, 'Store', return_value=store), patch('sys.argv',['storage',mode]):
                    storage.main()

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, GITHUB_OUTPUT='out'):
            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                Path('reservation').write_text(json.dumps(job))
                run('plan')
                video = b'isolated video fixture'
                srt = b'1\n00:00:00,000 --> 00:00:01,000\nTest\n'
                if os.getenv('PAIR_FIXTURE'):
                    prefix = Path(os.environ['PAIR_FIXTURE']) / ('tales' if story else 'sinapsis')
                    video = (prefix/'mp4').read_bytes()
                    srt = (prefix/'srt').read_bytes()
                Path('draft.mp4').write_bytes(video)
                Path('draft.srt').write_bytes(srt)
                with self.assertRaises(ConnectionError):
                    run('save')
                for name in ('job.json','draft.mp4','draft.srt','out'):
                    Path(name).unlink()
                with patch.dict(rows[-1], sha256Checksum='0'*64):
                    with self.assertRaises(ValueError):
                        run('plan')
                with self.assertRaises(ConnectionError):
                    run('plan')
                run('plan')
                self.assertFalse(Path('job.json').exists() or Path('out').exists())
                self.assertEqual(store.calls, ['video','captions'])
                self.assertEqual(Path('captions').read_bytes(), srt)
                self.assertEqual(Path('video').read_bytes(), video)
                print('PASS original bytes, one video, one caption, tamper blocked')
            finally:
                os.chdir(cwd)

class PrivateReadback(unittest.TestCase):
    @patch('storage.call')
    def test_verified_upload(self, send):
        from unittest.mock import Mock
        s=object.__new__(storage.Store)
        s.headers={}
        s.parent='folder'
        body=b'fixture'
        for mime in ('video/mp4','application/x-subrip','application/json'):
            props={'kind':'story_review'} if mime=='application/json' else {'series':'story1'}
            row=dict(ownedByMe=True,shared=False,trashed=False,parents=[s.parent],
                     appProperties=props,md5Checksum=hashlib.md5(body).hexdigest(),
                     id='fixed',size=str(len(body)),sha256Checksum=hashlib.sha256(body).hexdigest())
            for change in ({},{'id':'other'},{'sha256Checksum':'changed'},{'size':'0'},{'shared':True}):
                s.get=Mock(return_value=dict(row,**change))
                if change:
                    with self.assertRaises(ValueError):
                        s.put('test',body,mime,props,'fixed')
                else:
                    s.put('test',body,mime,props,'fixed')
