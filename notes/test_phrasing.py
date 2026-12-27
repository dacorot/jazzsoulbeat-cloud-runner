import unittest
from phrasing import groups, timed, wrap

class CaptionTests(unittest.TestCase):
    def test_preposition(self):
        parts = groups('We walked together on the path in open country and went looking.')
        self.assertTrue(all(not p.endswith(' in') for p in parts))

    def test_complete(self):
        for script in ('Is it true?', 'One day, a traveler set out to cross the valley and climbed up the mountain.'):
            parts = groups(script)
            self.assertEqual(' '.join(parts), script)
            cues = list(timed(parts, 2, 9))
            self.assertEqual((cues[0][0], cues[-1][1]), (2, 9))
            for previous, following in zip(cues,cues[1:]):
                self.assertEqual(previous[1],following[0])
            for start,end,text in cues:
                self.assertLess(start,end)
                self.assertEqual(' '.join(wrap(text,lambda s:20*len(s))),text)

    def test_balance(self):
        self.assertEqual(wrap('alpha bravo case',lambda s:30*len(s)),['alpha','bravo case'])
