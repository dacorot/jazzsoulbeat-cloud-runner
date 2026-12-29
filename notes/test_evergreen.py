import unittest
from unittest.mock import patch
import evergreen as e
from cycle import project

class AutomaticSupply(unittest.TestCase):
    def test_source_and_reference(self):
        source=e.scripture()
        title,ref,text=next(e.readings())
        e.verify_reading([title,ref,text],source)
        for row in ([title,ref,text+' extra'],[title,'Matthew 7:24–26',text]):
            with self.assertRaises(ValueError):e.verify_reading(row,source)
        with patch.object(e,'WEB','0'*64),self.assertRaises(ValueError):e.scripture()

    def test_exclude_overlap_and_duplicate(self):
        rows=e.extension('tales',[['Existing','Matthew 7:27-28','Other']])
        self.assertNotIn('Matthew 7:24–27',[r[1] for r in rows])
        self.assertFalse(e.extension('sinapsis',list(e.lessons())))

    def test_reject_wrong_chart(self):
        bad=list(e.EXPERIMENTS)
        bad[0]=(*bad[0][:6],[1,2,3,4],*bad[0][7:])
        with patch.object(e,'EXPERIMENTS',bad),self.assertRaises(ValueError):
            list(e.lessons())

    def test_tail_replay(self):
        for channel,size in [('tales',24),('sinapsis',12)]:
            story=channel=='tales'
            key=lambda row:row[1] if story else row['key']
            base=[[f'Title {i}',f'Book {i}','Sample '+str(i)] if story else
                  dict(name=f'Title {i}',key='lesson@demo'+str(i),lines=['Sample '+str(i)]) for i in range(1,20)]
            cfg=base[:15] if story else dict(lessons=base[:15])
            tail=e.extension(channel,base)
            self.assertEqual(len(tail),size)
            jobs=[]
            for row in base+tail:
                a=project(channel,cfg,jobs,base[15:]+tail)
                self.assertEqual(a,project(channel,cfg,jobs,base[15:]+tail))
                rows=a[0] if story else a[0]['lessons']
                self.assertEqual(rows[len(jobs)],row)
                jobs.append(dict(ref=key(row),key=key(row)))
            self.assertEqual(project(channel,cfg,jobs,base[15:]+tail)[1],0)

    def test_formats(self):
        self.assertEqual(e.reading_info(['Test','Book 1','A separate narrative']),{})
        row=next(e.readings())
        self.assertEqual(e.reading_info(row),dict(format='web-reading',source_sha256=e.WEB))
        with self.assertRaises(ValueError):e.reading_info([row[0],row[1],row[2]+' altered'])
