import unittest
from narrators import choose,SIDS

class Selection(unittest.TestCase):
    def test_story(self):
        self.assertEqual(choose('A parable about forgiveness and love',[]),'Sarah')
        self.assertEqual(choose('A king in battle',[]),'Michael')
        with self.assertRaises(ValueError):choose('Dreams',['Joe'])
    def test_balance(self):
        for text in ('mercy','king','hope'):
            h=[]
            for i in range(40):
                name=choose(text,h)
                self.assertIn(name,SIDS)
                self.assertEqual(name,choose(text,h))
                h.append(name)
                self.assertLessEqual(abs(h.count('Sarah')-h.count('Michael')),1)
                if i>=2:self.assertGreater(len(set(h[-3:])),1)

    def test_lost_reservation_ack(self):
        import os,tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        from test_pair import Disk
        from story_store import run
        cwd=os.getcwd()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,dict(GITHUB_OUTPUT='out',CYCLE='')):
            try:
                os.chdir(tmp)
                store=Disk()
                Path('config').write_text(json.dumps([['Hope','ref','hope '*70]]))
                with self.assertRaises(ConnectionError):
                    run(store,store.rows_in_folder,lambda n:['record','srt','video'],'plan')
                run(store,store.rows_in_folder,None,'plan')
                self.assertEqual(json.loads(Path('job.json').read_text())['narrator'],'Sarah')
                self.assertEqual(store.calls,['record'])
            finally:
                os.chdir(cwd)
