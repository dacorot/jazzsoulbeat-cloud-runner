"""Musical brief contracts: genre identity, real song form, safe original-only prompts."""
import unittest

from scripts.music_briefs import (BRIEFS, JAZZ_COMPOSITION_BRIEFS, choose_brief,
                                  choose_composition_brief)


class MusicBriefTests(unittest.TestCase):
    def test_five_editorial_channel_categories_have_distinct_arrangements(self):
        self.assertEqual(set(BRIEFS), {
            "coffee_time", "work_study", "sleep", "chill", "christian_jazz_worship"
        })
        self.assertEqual(len({b.title for b in BRIEFS.values()}), len(BRIEFS))
        self.assertEqual(len({b.arrangement for b in BRIEFS.values()}), len(BRIEFS))
        for brief in BRIEFS.values():
            self.assertGreater(len(brief.arrangement), 80)
            self.assertTrue(65 <= brief.bpm <= 85)
            prompt = brief.prompt(240)
            self.assertIn("original instrumental jazz/soul", prompt.lower())
            self.assertIn("natural ending", prompt.lower())
            self.assertIn("no cover", prompt.lower())

    def test_reject_short_loops_and_too_long_songs(self):
        for value in (0, 120, 239, 481, 500, 240.1, True, "240"):
            for brief in BRIEFS.values():
                with self.subTest(category=brief.slug, duration=value):
                    with self.assertRaises(ValueError):
                        brief.prompt(value)

    def test_six_minute_song_allowed(self):
        for brief in BRIEFS.values():
            self.assertIn("360-second original", brief.prompt(360))

    def test_invalid_category_is_not_silently_replaced(self):
        for value in ("", "coffee", "../chill", "christian", "christian_instrumental", None, 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                choose_brief(value)

    def test_prompts_are_in_english_and_do_not_imitate_named_artist(self):
        forbidden = ("fly me to the moon", "the girl from ipanema", "frank sinatra",
                     "astrud gilberto", "what a wonderful world")
        for brief in BRIEFS.values():
            p = brief.prompt(240).lower()
            self.assertTrue(all(t not in p for t in forbidden))
            self.assertNotIn("©", p)
            self.assertIn("not background music created by looping", p)

    def test_composition_slots_have_distinct_musical_directions(self):
        self.assertEqual(set(JAZZ_COMPOSITION_BRIEFS), {"J01", "J02", "J03"})
        slots = [choose_composition_brief(i, "jazz") for i in ("J01", "J02", "J03")]
        for field in ("title", "bpm", "key", "ensemble", "arrangement"):
            self.assertEqual(len({getattr(b, field) for b in slots}), 3)
        for b in slots:
            self.assertIn("360-second original", b.prompt(360))
            self.assertIn("Authentic soft jazz identity", b.prompt(360))
            self.assertIn("no cover", b.prompt(360))
        self.assertEqual(len({b.prompt(360) for b in slots}), 3)

    def test_section_plans_are_distinct_and_legacy_briefs_unchanged(self):
        slots = [choose_composition_brief(i, "jazz") for i in ("J01", "J02", "J03")]
        self.assertEqual(len({b.section_plan for b in slots}), 3)
        for brief in slots:
            self.assertEqual(len(brief.section_plan), 6)
            self.assertIn("Section plan: " + "; ".join(brief.section_plan), brief.prompt(360))
        for brief in BRIEFS.values():
            self.assertEqual(brief.section_plan, ())
            self.assertNotIn("Section plan:", brief.prompt(360))

    def test_unknown_or_wrong_genre_composition_is_not_replaced(self):
        for composition_id, genre in (("J99", "jazz"), ("J01", "soul"), ("J01", ""), ("../J01", "jazz")):
            with self.subTest(composition_id=composition_id, genre=genre), self.assertRaises(ValueError):
                choose_composition_brief(composition_id, genre)


if __name__ == "__main__":
    unittest.main()
