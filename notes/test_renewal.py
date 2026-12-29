import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import editorial as ed
import renewal as rn
from evergreen import readings

ROW = next(readings())
TEXT = ('A wise man built his house on the rock. The rain came down and floods rose, '
        'but even the winds could not bring the house down. A foolish man built his house '
        'on the sand. When rain, floods and winds struck, the house fell with a great crash. '
        'Hearing these words and acting on them is like building on rock. Hearing them '
        'without acting is like building a house on sand.')
REPORT = dict.fromkeys(ed.CHECKS, True)
REPORT['evidence'] = ['a wise man who built', 'it didn’t fall', 'a foolish man',
                      'its fall was great', 'and does them', 'and doesn’t do them']


def response(text):
    return dict(candidates=[dict(finishReason='STOP', content=dict(parts=[dict(text=text)]))])


class Renewal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.out = root/'output'
        for p in [patch.dict(os.environ, GITHUB_OUTPUT=str(self.out), GITHUB_RUN_NUMBER='0',
                             GEMINI_MODEL='gemini-3.1-flash-lite', GEMINI_FREE_ONLY_CONFIRMED='1'),
                  patch.object(rn,'candidate',root/'candidate'), patch.object(rn,'result',root/'result'),
                  patch('cycle.reserve',return_value=[])]:
            p.start()
            self.addCleanup(p.stop)
        self.rows = [dict(appProperties=dict(plan='story1'), data=[])]
        self.s = Mock()
        self.s.read.side_effect = lambda item:item['data']
        self.s.put.side_effect = lambda n,b,m,p,i:self.rows.append(dict(appProperties=p,data=json.loads(b)))
        self.run_supply('prepare')

    def run_supply(self, mode):
        rn.supply(self.s,self.rows,lambda n:['id'],mode)

    def generate(self, report=REPORT):
        with patch('gen_scripts.request',return_value=response(TEXT)), patch(
                'editorial.request',return_value=response(json.dumps(report))):
            rn.generate()

    def pick(self, ledger=()):
        return rn.select(self.s,self.rows,ROW,ledger,[ROW])

    def test_private_replay_and_tampering(self):
        self.generate()
        self.run_supply('store-review')
        self.run_supply('store-review')
        self.s.put.assert_called_once()
        self.assertEqual(self.pick()[0],TEXT)
        self.assertEqual(self.pick()[1]['editorial'],'HOLD')
        self.assertEqual(self.pick([{'lines':[TEXT]}])[0],ROW[2])
        self.rows.append(self.rows[-1])
        self.assertEqual(self.pick()[0],ROW[2])
        self.rows.pop()
        self.rows[-1]['data']['lines']=['changed']
        self.assertEqual(self.pick()[0],ROW[2])

    def test_quota_at_either_step(self):
        for stage in ('gen_scripts.request','editorial.request'):
            with patch('gen_scripts.request',return_value=response(TEXT)), patch(
                    stage,side_effect=ed.Hold('HTTP 429')) as failed:
                rn.generate()
                failed.assert_called_once()
                self.assertEqual(self.pick()[1]['format'],'web-reading')
                self.assertFalse(rn.result.exists())
                self.assertNotIn('reviewed=yes',self.out.read_text())
        self.s.put.assert_not_called()

    def test_editorial_hold(self):
        for report in [dict(REPORT, faithful=False), dict(REPORT,evidence=[]),
                       dict(REPORT,evidence=['not in scripture']*6),dict(REPORT,natural_english='true')]:
            self.generate(report)
            self.assertFalse(rn.result.exists())
        self.assertEqual(self.pick()[0],ROW[2])

    def test_previous_scripts_unchanged(self):
        self.assertEqual(rn.select(self.s,[],['Prior','John 1:1',TEXT],[],[]),(TEXT,{}))

    def test_outside_catalog(self):
        rn.candidate.write_text('"Private input"')
        with patch('gen_scripts.request') as api:
            rn.generate()
            api.assert_not_called()
