import unittest
from cycle import project
from recovery import decide
from datetime import date

class Cycle(unittest.TestCase):
    def test_queue_replay(self):
        for channel in ('sinapsis','tales'):
            story = channel=='tales'
            rows = [[str(i),'ref'+str(i),'script'+str(i)] if story else dict(name=str(i),key='lesson@'+str(i),lines=['script'+str(i)]) for i in range(19)]
            cfg = rows[:15] if story else dict(lessons=rows[:15])
            jobs = [dict(ref='ref'+str(i),key='lesson@'+str(i)) for i in range(19)]
            for n,expected in [(5,10),(6,12),(7,11),(8,10),(9,10),(16,3),(19,0)]:
                result = project(channel,cfg,jobs[:n],rows[15:])
                self.assertEqual(result[1],expected)
                self.assertEqual(result,project(channel,cfg,jobs[:n],rows[15:]))
            self.assertEqual(len(cfg if story else cfg['lessons']),15)

    def test_recovery(self):
        for channel in ('sinapsis','tales'):
            job=dict(day='2026-12-29',ref='passage',key='topic',lines=['script'],ids=['s','m'])
            files=[dict(id=k,title=t,size=100,created_time=job['day']) for k,t in [('s','test.srt'),('m','test.mp4')]]
            for data,expected in [(files,'COVERED'),(files[1:],'RESUME'),(files[:1],'HOLD_ORPHAN_SRT'),([], 'RESUME')]:
                self.assertEqual(decide(channel,date(2026,12,29),[job],data,complete=True,active=True,busy=False,attempted=False),expected)

    def test_retry_limits(self):
        from retry_guard import clear
        from datetime import datetime
        day = datetime(2026,12,31,19)
        def earlier(d):
            return dict(id=d,created_at='2026-12-'+str(d),status='completed',conclusion='success',event='schedule',display_title='Scheduled recovery')
        self.assertTrue(clear([earlier(28)],'31',day))
        self.assertFalse(clear([earlier(31)],'99',day))
        self.assertFalse(clear([earlier(28),earlier(29),earlier(30)],'31',day))
        self.assertFalse(clear([dict(earlier(28),conclusion='cancelled')],'31',day))
