"""Unit tests for configured double progression recommendations."""

import unittest

from dsa_structures import WorkoutRecord
from recommendation import GreedyRecommender, ProgressionConfig


def record(date: str, set_number: int, load: float, reps: int) -> WorkoutRecord:
    return WorkoutRecord(date, "Squat", set_number, load, reps)


class TestGreedyRecommender(unittest.TestCase):
    def test_completed_target_reps_in_every_set_increases_load(self) -> None:
        recommender = GreedyRecommender(
            ProgressionConfig(min_reps=8, max_reps=10, weight_increment=2.5)
        )
        recommendation = recommender.recommend(
            [
                record("2026-12-01", 1, 80, 10),
                record("2026-12-01", 2, 80, 10),
            ]
        )

        self.assertEqual(recommendation[:3], (82.5, 2, 8))
        self.assertIn("Every set reached 10 reps", recommendation[3])
        self.assertIn("2 sets of 8 reps at 82.5 kg", recommendation[3])

    def test_in_range_adds_one_rep_based_on_the_lowest_set(self) -> None:
        recommendation = GreedyRecommender().recommend(
            [
                record("2026-12-01", 1, 100, 8),
                record("2026-12-01", 2, 100, 10),
            ]
        )

        self.assertEqual(recommendation[:3], (100, 2, 9))
        self.assertIn("2 sets of 9 reps at 100 kg", recommendation[3])

    def test_one_rep_below_minimum_keeps_load_and_targets_minimum(self) -> None:
        recommendation = GreedyRecommender().recommend(
            [record("2026-12-01", 1, 100, 7)]
        )

        self.assertEqual(recommendation[:3], (100, 1, 8))
        self.assertIn("narrowly missed", recommendation[3])

    def test_extremely_low_reps_adjust_load_using_epley(self) -> None:
        recommendation = GreedyRecommender().recommend(
            [record("2026-12-01", 1, 100, 1)]
        )

        self.assertEqual(recommendation[0], 80.0)
        self.assertEqual(recommendation[1:3], (1, 8))
        self.assertIn("Epley estimates", recommendation[3])
        self.assertIn("100 kg for 1 rep", recommendation[3])

    def test_two_reps_below_minimum_uses_epley_adjustment(self) -> None:
        recommendation = GreedyRecommender().recommend(
            [record("2026-12-01", 1, 100, 6)]
        )

        self.assertEqual(recommendation[0], 92.5)
        self.assertEqual(recommendation[1:3], (1, 8))

    def test_extremely_high_reps_adjust_load_using_epley(self) -> None:
        recommendation = GreedyRecommender().recommend(
            [record("2026-12-01", 1, 100, 32)]
        )

        self.assertEqual(recommendation[0], 162.5)
        self.assertEqual(recommendation[1:3], (1, 8))

    def test_epley_adjustment_uses_highest_e1rm_out_of_range_set(self) -> None:
        recommendation = GreedyRecommender().recommend(
            [
                record("2026-12-01", 1, 100, 6),
                record("2026-12-01", 2, 100, 32),
            ]
        )

        self.assertEqual(recommendation[:3], (162.5, 2, 8))
        self.assertIn("Set 2", recommendation[3])

    def test_recommendation_uses_latest_session_only(self) -> None:
        recommendation = GreedyRecommender().recommend(
            [
                record("2026-11-30", 1, 80, 12),
                record("2026-12-01", 1, 100, 7),
            ]
        )

        self.assertEqual(recommendation[:3], (100, 1, 8))

    def test_dynamic_custom_rep_ranges(self) -> None:
        records = [
            record("2026-12-01", 1, 80, 8),
            record("2026-12-01", 2, 80, 8),
            record("2026-12-01", 3, 80, 8),
        ]
        recommender = GreedyRecommender()

        short_range = recommender.recommend(
            records, ProgressionConfig(min_reps=5, max_reps=8)
        )
        self.assertEqual(short_range[:3], (82.5, 3, 5))

        wide_range = recommender.recommend(
            [
                record("2026-12-01", 1, 80, 12),
                record("2026-12-01", 2, 80, 14),
            ],
            ProgressionConfig(min_reps=10, max_reps=15),
        )
        self.assertEqual(wide_range[:3], (80, 2, 13))

    def test_default_rep_range_is_eight_to_twelve(self) -> None:
        recommendation = GreedyRecommender().recommend(
            [record("2026-12-01", 1, 80, 12)]
        )
        self.assertEqual(recommendation[:3], (82.5, 1, 8))

    def test_recommended_set_count_matches_latest_session_across_progression_rules(self) -> None:
        cases = [
            ("all max reps", 80, 12, 82.5, 8),
            ("in range", 80, 8, 80, 9),
            ("one below minimum", 80, 7, 80, 8),
            ("extreme low", 100, 6, 92.5, 8),
            ("extreme high", 100, 32, 162.5, 8),
        ]
        recommender = GreedyRecommender()

        for count in (2, 4):
            for label, load, reps, expected_load, expected_reps in cases:
                with self.subTest(count=count, case=label):
                    records = [
                        record("2026-12-01", set_number, load, reps)
                        for set_number in range(1, count + 1)
                    ]
                    recommendation = recommender.recommend(records)
                    self.assertEqual(
                        recommendation[:3],
                        (expected_load, count, expected_reps),
                    )

    def test_recommended_set_count_uses_only_latest_session(self) -> None:
        recommendation = GreedyRecommender().recommend(
            [
                record("2026-11-30", 1, 80, 12),
                record("2026-12-01", 1, 100, 8),
                record("2026-12-01", 2, 100, 9),
            ]
        )

        self.assertEqual(recommendation[:3], (100, 2, 9))

    def test_invalid_configuration_and_empty_history_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ProgressionConfig(min_reps=8.5)
        with self.assertRaises(ValueError):
            GreedyRecommender().recommend([])


if __name__ == "__main__":
    unittest.main()
