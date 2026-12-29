import unittest
from datetime import date
from semester import DATES, END, START, covered, key, reconcile


class TestSemester(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.bank = {'tales': {}}
        for day in DATES:
            pair = self.bank['tales'][day] = {}
            for part in ('mp4', 'srt'):
                uid = day + '.' + part
                pair[part] = key('tales', day, part, uid, 'digest')
                self.rows.append(dict(name=uid, id=uid, shared=False, ownedByMe=True,
                                      sha256Checksum='digest', size=10))

    def check(self, today=END):
        return reconcile('tales', self.rows, today, self.bank)

    def test_late_replay(self):
        self.assertEqual(len(self.check(START)), 1)
        due = self.check(date(2027, 1, 6))
        self.assertEqual(len(due), 3)
        self.rows.reverse()
        self.assertEqual(self.check(date(2027, 1, 6)), due)
        self.assertEqual(len(self.check()), 78)

    def test_alternative(self):
        self.rows.append(dict(self.rows[0], id='alternative'))
        self.assertEqual(len(self.check()), 78)

    def test_corruption(self):
        for change in [dict(shared=True), dict(size=0), dict(sha256Checksum='changed'),
                       dict(ownedByMe=False),dict(trashed=True)]:
            self.setUp()
            self.rows[0].update(change)
            with self.assertRaises(ValueError):
                self.check()

    def test_duplicate(self):
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):
            self.check()

    def test_missing(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.check()

    def test_no_early_takeover(self):
        self.assertFalse(covered('tales', [], date(2026, 12, 31)))

    def test_actual_banks(self):
        from semester import Path, json
        bank = json.loads(Path(__file__).with_name('semester.json').read_text())
        self.assertEqual(set(bank), {'sinapsis', 'tales'})
        keys = []
        for channel in bank:
            self.assertEqual(sorted(bank[channel]), DATES)
            for pair in bank[channel].values():
                self.assertEqual(set(pair), {'mp4', 'srt'})
                keys.extend(pair.values())
        self.assertEqual(len(set(keys)), 312)

    def test_metadata_fallback(self):
        from unittest.mock import patch
        from semester import Path, json
        with patch.object(Path,'read_bytes',return_value=json.dumps(self.bank).encode()):
            self.assertTrue(covered('tales', [], START, reader=lambda: self.rows))
            with self.assertRaises(ValueError):
                covered('tales', [], START, reader=lambda: [])

    def test_snapshot_never_attests_live_access(self):
        import os, tempfile
        from pathlib import Path
        from unittest.mock import patch
        def restricted():
            raise ValueError('HOLD metadata consent missing')
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'output'
            with patch.dict(os.environ, GITHUB_OUTPUT=str(out), GITHUB_STEP_SUMMARY=''):
                for channel in ('sinapsis','tales'):
                    self.assertTrue(covered(channel, [], END, reader=restricted))
                    with self.assertRaises(ValueError):
                        covered(channel, self.rows[:1], END, reader=restricted)
            self.assertEqual(out.read_text(), 'covered=yes\nlive_verified=no\n'*2)
