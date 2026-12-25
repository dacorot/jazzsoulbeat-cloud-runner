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
