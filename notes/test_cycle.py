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

    def test_weekly_filter_and_incomplete_history(self):
        from retry_guard import weekly_query, verified_page
        from urllib.parse import parse_qs
        from datetime import datetime
        now = datetime(2027,1,3,19)
        self.assertEqual(parse_qs(weekly_query(now))['created'],['>=2026-12-28'])
        self.assertEqual(parse_qs(weekly_query(datetime(2027,1,4)))['created'],['>=2027-01-04'])
        page = dict(total_count=1, workflow_runs=[dict(id=42)])
        self.assertTrue(verified_page(page,'42',now))
        self.assertFalse(verified_page(page,'41',now))
        self.assertFalse(verified_page(dict(page,total_count=101),'42',now))
        self.assertFalse(verified_page(dict(total_count=2,workflow_runs=[dict(id=42)]*2),'42',now))

    def test_delayed_and_repeated_recovery(self):
        from unittest.mock import patch
        import cycle
        from datetime import datetime, timezone
        from delivery_pair import binding, digest
        import zlib,base64
        for story in (False,True):
            job = dict(day='2026-12-29' if story else '2026-12-28', ref='reference',key='lesson@test',lines=['test'],ids=['sub.srt','film.mp4'])
            def row(uid,props,sha=''):
                return dict(id=uid,name=uid,createdTime=job['day'],size=10,appProperties=props,sha256Checksum=sha)
            rows=[row('cfg',dict(plan='story1' if story else 'en01')),
                  row('job',dict(kind='reservation') if story else dict(series='charts1',part='job'))]
            class Reader:
                def read(self,r):return job
            def allowed(hour,day=28+int(story)):
                with patch.object(cycle.dt,'datetime') as clock:
                    clock.now.return_value=datetime(2026,12,day,hour,tzinfo=timezone.utc)
                    return cycle.allow(Reader(),rows,story,'retry')
            self.assertFalse(allowed(17))
            self.assertTrue(allowed(23))
            self.assertTrue(allowed(20))
            body=b'original captions'
            props=dict(series='story1' if story else 'charts1',part='mp4',captionId='sub.srt',chunks='1',
                       c0=base64.b64encode(zlib.compress(body)).decode(),pair=binding(job,digest(b'video'),body))
            rows.append(row('film.mp4',props,digest(b'video')))
            self.assertTrue(allowed(1,29+int(story)))
            rows.append(row('sub.srt',dict(part='srt'),digest(body)))
            self.assertFalse(allowed(1,29+int(story)))
            for r in rows[-2:]:
                with patch.dict(r,sha256Checksum='0'*64):
                    with self.assertRaises(ValueError):
                        allowed(1,29+int(story))

    def test_scheduled_delay_and_week_boundary(self):
        from datetime import datetime
        from cycle import retry_window
        for channel,stamp in [('sinapsis','2026-12-29T00:58'),('tales','2026-12-30T01:10'),
                              ('sinapsis','2027-01-01T00:58'),('tales','2027-01-02T01:10')]:
            self.assertTrue(retry_window(channel,datetime.fromisoformat(stamp)))
        for channel in ('sinapsis','tales'):
            self.assertTrue(retry_window(channel,datetime(2027,1,3,5,59)))
            self.assertFalse(retry_window(channel,datetime(2027,1,3,6)))
            self.assertFalse(retry_window(channel,datetime(2027,1,4,1)))

class AuditRecovery(unittest.TestCase):
    def test_gate(self):
        from retry_guard import audit_retry
        from datetime import datetime
        current=dict(id=8,event='workflow_run',status='in_progress',created_at='2026-12-29T12:00:00Z')
        def ok(day,*prior):
            return audit_retry(dict(total_count=1+len(prior),workflow_runs=[current,*prior]),'8',datetime.fromisoformat(day))
        tue='2026-12-29T12:00'
        self.assertTrue(ok(tue))
        self.assertTrue(ok('2026-12-29T05:37'))
        self.assertTrue(ok('2027-01-01T05:37'))
        self.assertFalse(ok('2026-12-28T21:00'))
        self.assertFalse(ok('2026-12-29T04:59'))
        self.assertFalse(ok(tue,dict(current,id=7,event='schedule')))
        from unittest.mock import patch
        with patch('retry_guard.audit_attempt',return_value=True):
            self.assertFalse(ok(tue,dict(current,id=7,status='completed',conclusion='success',display_title='Audit recovery')))
        self.assertFalse(ok(tue,dict(current,id=7,event='workflow_dispatch',status='completed',conclusion='success')))
    def test_repeat(self):
        from datetime import datetime,timezone
        from unittest.mock import patch
        import cycle
        job=dict(day='2026-12-27',key='lesson@one',lines=['a'],ids=['s','v'])
        class Reader:
            def read(self,r):return job
        def row(uid,p,day='2026-12-27'):
            return dict(id=uid,name=uid,size=50,createdTime=day,appProperties=p)
        rows=[row('cfg',dict(plan='en01')),row('job',dict(series='charts1',part='job')),row('s.srt',{}),row('v.mp4',{})]
        job['ids']=['s.srt','v.mp4']
        with patch.object(cycle.dt,'datetime') as clock:
            clock.now.return_value=datetime(2026,12,29,13,tzinfo=timezone.utc)
            self.assertTrue(cycle.allow(Reader(),rows,False,'catchup'))
            job['day']='2026-12-28'
            rows.pop()
            rows.pop()
            self.assertTrue(cycle.allow(Reader(),rows,False,'catchup'))
            rows.extend([row('s.srt',{},job['day']),row('v.mp4',{},job['day'])])
            for mode in ('catchup','primary'):
                self.assertFalse(cycle.allow(Reader(),rows,False,mode))

class MixedRetryLimit(unittest.TestCase):
    def test_audit_budget(self):
        import io,json,os
        from unittest.mock import patch
        from datetime import datetime
        from retry_guard import clear
        now=datetime(2027,1,2,19)
        def run(i,day,event='schedule'):
            return dict(id=i,created_at=day,status='completed',conclusion='success',event=event,
                        display_title='Audit recovery' if event=='workflow_run' else 'Scheduled recovery')
        runs=[run(1,'2026-12-28'),run(2,'2026-12-29','workflow_run'),run(3,'2026-12-31')]
        def check(rows,result):
            page=dict(total_count=1,jobs=[dict(steps=[dict(name='other' if result=='unknown' else 'Select or resume',conclusion=result)])])
            with patch.dict(os.environ,GITHUB_REPOSITORY='fixture/repo',GH_TOKEN='fixture'),patch(
                'retry_guard.urlopen',return_value=io.StringIO(json.dumps(page))):
                return clear(rows,'4',now)
        self.assertFalse(check(runs,'success'))
        self.assertFalse(check(runs,'failure'))
        self.assertTrue(check(runs,'skipped'))
        self.assertFalse(check([run(5,'2027-01-02','workflow_run')],'success'))
        with self.assertRaises(ValueError):check(runs,'unknown')
