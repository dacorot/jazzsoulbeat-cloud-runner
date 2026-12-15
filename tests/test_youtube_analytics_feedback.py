import unittest

from scripts.youtube_analytics_feedback import analyze


class YouTubeAnalyticsFeedbackTests(unittest.TestCase):
    def test_low_retention_becomes_music_correction(self):
        result = analyze({
            "title": "Midnight Jazz & Soul Beats",
            "video_duration_seconds": 3600,
            "average_view_duration_seconds": 275,
            "average_percentage_viewed": 7.65,
            "impressions": 2601,
            "impressions_ctr": 1.23,
        })
        self.assertEqual(result["interpretation"]["retention_class"], "EARLY_ABANDONMENT")
        self.assertEqual(result["interpretation"]["packaging_class"], "LOW_PACKAGING_APPEAL")

    def test_strong_retention_is_not_rejected_for_metric_arithmetic(self):
        result = analyze({
            "title": "Autumn Coffeehouse Jazz & Soul",
            "video_duration_seconds": 3600,
            "average_view_duration_seconds": 2416,
            "average_percentage_viewed": 67.09,
            "watch_time_hours": 4.04,
            "views": 14,
            "impressions": 27,
            "impressions_ctr": 7.41,
        })
        self.assertEqual(result["interpretation"]["retention_class"], "STRONG_RETENTION")
        self.assertEqual(result["interpretation"]["packaging_class"], "INSUFFICIENT_REACH_SAMPLE")
        self.assertIn("Do not reconcile", result["interpretation"]["metric_math_policy"])


if __name__ == "__main__":
    unittest.main()
