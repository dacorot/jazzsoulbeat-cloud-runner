import unittest
from unittest.mock import Mock,patch
from datetime import datetime,timezone,timedelta
import storage as s

class TestChart(unittest.TestCase):
    def test_release_filter(self):
        now=datetime.now(timezone.utc)
        rows=[dict(draft=False,prerelease=False,published_at=(now-timedelta(days=k*2)).isoformat(),tag_name='v3.'+str(9-k),html_url='fixture') for k in range(6)]
        rows[0]['prerelease']=True
        with patch.object(s,'call',return_value=rows):
            args=['sample/tool','Sample','Sample','Question?','Detail.']
            job=s.proposal(args,set(),'Test')
            self.assertEqual(job['gaps'],[2]*4)
            self.assertEqual(job['tag'],'v3.8')
            self.assertIsNone(s.proposal(args,{job['key']},'Test'))

    def test_resume_no_duplicates(self):
        store=Mock()
        today=datetime.now(timezone.utc).date().isoformat()
        job={'ids':['a','b'],'day':today}
        store.read.return_value=job
        store.rows_in_folder=[dict(id='j',appProperties=dict(series='charts1',part='job')),dict(id='a',appProperties=dict(series='charts1',part='srt'))]
        self.assertEqual(s.plan(store),job)
        store.rows_in_folder.append(dict(id='b',appProperties=dict(series='charts1',part='mp4')))
        self.assertIsNone(s.plan(store))
        store.put.assert_not_called()

    def test_shared_or_incomplete(self):
        store=s.Store.__new__(s.Store)
        for response in [{'incompleteSearch':True},{'files':[{'ownedByMe':True,'shared':True}]}]:
            store.get=Mock(return_value=response)
            with self.assertRaises(ValueError):store.rows('query')

    def test_rotation(self):
        cfg=dict(brand='sample',projects=[['code']],lessons=[dict(unit='x',key='lesson@a'),dict(unit='y',key='lesson@b')])
        today='2026-01-05'
        history=[]
        with patch.object(s,'proposal',return_value=dict(key='code@1')):
            for key in ['lesson@a','code@1','lesson@b']:
                job=s.choose(cfg,history,today)
                self.assertEqual(job['key'],key)
                history.append(dict(job,day=today))
            self.assertIsNone(s.choose(cfg,history,today))

    def test_access(self):
        owner=dict(role='owner')
        reader=dict(role='reader',type='user',emailAddress='test@demo.iam.gserviceaccount.com')
        item=dict(ownedByMe=True,shared=True,mimeType='video/mp4',permissions=[owner,reader])
        with self.assertRaises(ValueError):s.private(item)
        with patch.object(s,'READER_PIN',s.hashlib.sha256(reader['emailAddress'].encode()).hexdigest()):
            s.private(item)
            for change in [dict(ownedByMe=False),dict(mimeType='application/json'),dict(permissions=[owner,reader,reader]),dict(permissions=[owner,dict(reader,role='writer')])]:
                with self.assertRaises(ValueError):s.private(dict(item,**change))

    def test_extra_preview_once(self):
        store=Mock()
        today=datetime.now(timezone.utc).date().isoformat()
        store.read.return_value=dict(day=today,extra=True,ids=['x'])
        store.rows_in_folder=[dict(id='x',appProperties=dict(series='charts1',part='job'))]
        with patch.dict(s.os.environ,{'EXTRA_PREVIEW':'true'}):
            self.assertIsNone(s.plan(store))
            store.put.assert_not_called()

class ReleaseOutage(unittest.TestCase):
    def test_offline_selection(self):
        cfg = dict(brand='Test',projects=[['app']],lessons=[dict(key='lesson@used'),dict(key='lesson@next')])
        history = [dict(key='lesson@used',unit='seconds',day='2026-12-26')]
        for failure in (s.URLError('offline'),TimeoutError(),s.HTTPError('feed',429,'limited',{},None)):
            with self.subTest(failure=type(failure)), patch.object(s,'proposal',side_effect=failure) as get:
                self.assertEqual(s.choose(cfg,history,'2026-12-28')['key'],'lesson@next')
                get.assert_called_once()

    def test_no_fallback_when_exhausted_or_invalid(self):
        cfg = dict(brand='Test',projects=[['app']],lessons=[])
        with patch.object(s,'proposal',side_effect=s.URLError('offline')):
            with self.assertRaises(s.URLError):
                s.choose(cfg,[],'2026-12-28')
        cfg['lessons']=[dict(key='lesson@next')]
        with patch.object(s,'proposal',side_effect=ValueError()):
            with self.assertRaises(ValueError):
                s.choose(cfg,[dict(key='lesson@prev',unit='seconds',day='2026-12-26')],'2026-12-28')

class FolderLocation(unittest.TestCase):
    def find(self, changes=None, copies=1):
        from storage import private_folders
        for key,value in [('drafts','en01'),('drafts','story1'),('reserve','private-v1')]:
            row=dict(id='same',parents=['nested'],ownedByMe=True,shared=False,
                     trashed=False,mimeType='application/vnd.google-apps.folder',appProperties={key:value})
            row.update(changes or {})
            store=Mock()
            store.rows.return_value=[row]*copies
            result=private_folders(store,key,value)
            query=store.rows.call_args.args[0]
            self.assertNotIn('parents',query)
            self.assertIn("key='%s' and value='%s'"%(key,value),query)
            self.assertEqual(result,[row]*copies)
    def test_moved_and_root(self):
        self.find()
        self.find({'parents':['root']})
    def test_reject_duplicates(self):
        with self.assertRaises(ValueError):self.find(copies=2)
    def test_fail_closed(self):
        for change in [dict(shared=True),dict(ownedByMe=False),dict(trashed=True),
                       dict(mimeType='text/plain'),dict(appProperties={})]:
            with self.assertRaises(ValueError):self.find(change)
