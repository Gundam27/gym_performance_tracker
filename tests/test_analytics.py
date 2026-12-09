"""Tests for daily e1RM analytics."""

import unittest

from analytics import StrengthAnalytics
from dsa_structures import WorkoutRecord


class TestDailyBestE1RM(unittest.TestCase):
    def setUp(self) -> None:
        self.analytics = StrengthAnalytics()

    def test_groups_by_date_uses_daily_peak_and_sorts_chronologically(self) -> None:
        records = [
            WorkoutRecord("2026-12-03", "Bench Press", 1, 100, 8),
            WorkoutRecord("2026-12-01", "Bench Press", 2, 90, 8),
            WorkoutRecord("2026-12-03", "Bench Press", 2, 110, 8),
            WorkoutRecord("2026-12-01", "Bench Press", 1, 100, 5),
        ]

        points = self.analytics.get_daily_best_e1rm(records)
        self.assertEqual([point["date"] for point in points], ["2026-12-01", "2026-12-03"])
        self.assertAlmostEqual(points[0]["best_e1rm"], 100 * (1 + 5 / 30))
        self.assertAlmostEqual(points[1]["best_e1rm"], 110 * (1 + 8 / 30))

    def test_empty_records_return_no_trend_points(self) -> None:
        self.assertEqual(self.analytics.get_daily_best_e1rm([]), [])

    def test_single_day_returns_one_peak_point(self) -> None:
        records = [
            WorkoutRecord("2026-12-02", "Squat", 1, 80, 8),
            WorkoutRecord("2026-12-02", "Squat", 2, 100, 8),
        ]

        points = self.analytics.get_daily_best_e1rm(records)
        self.assertEqual(len(points), 1)
        self.assertEqual(points[0]["date"], "2026-12-02")
        self.assertAlmostEqual(points[0]["best_e1rm"], 100 * (1 + 8 / 30))


if __name__ == "__main__":
    unittest.main()
