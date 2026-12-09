"""Unit tests for input validation, persistence, analytics, and recommendations."""

from datetime import date, timedelta
import tempfile
import unittest
from pathlib import Path

from recommendation import ProgressionConfig
from tracker import GymTrackerController, WorkoutRecord


class TestGymTrackerController(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.json_path = Path(self.temporary_directory.name) / "workouts.json"
        self.controller = GymTrackerController(str(self.json_path))

    def _log(self, date: str, set_number: int, load: float, reps: int):
        return self.controller.log_set(
            date, "Bench Press", set_number, load, reps
        )

    def test_log_persists_and_reloads_validated_record(self) -> None:
        saved = self._log("2026-11-26", 1, 100.0, 6)
        reloaded = GymTrackerController(str(self.json_path))
        self.assertEqual(reloaded.search_history("bench press"), [saved])
        self.assertAlmostEqual(saved.e1rm, 120.0)

    def test_invalid_inputs_are_rejected_without_persistence_or_indexing(self) -> None:
        invalid_records = [
            (None, "Bench Press", 1, 100, 5),
            ("", "Bench Press", 1, 100, 5),
            ("2026-02-30", "Bench Press", 1, 100, 5),
            ("2026-11-26", None, 1, 100, 5),
            ("2026-11-26", " ", 1, 100, 5),
            ("2026-11-26", "Bench Press", 0, 100, 5),
            ("2026-11-26", "Bench Press", 1, "heavy", 5),
            ("2026-11-26", "Bench Press", 1, 0, 5),
            ("2026-11-26", "Bench Press", 1, -1, 5),
            ("2026-11-26", "Bench Press", 1, 100, "many"),
            ("2026-11-26", "Bench Press", 1, 100, 0),
            ("2026-11-26", "Bench Press", 1, 100, -1),
        ]
        for values in invalid_records:
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    self.controller.log_set(*values)

        self.assertFalse(self.json_path.exists())
        self.assertEqual(self.controller.search_history("Bench Press"), [])

    def test_future_workout_dates_are_rejected(self) -> None:
        future_date = (date.today() + timedelta(days=1)).isoformat()

        with self.assertRaisesRegex(ValueError, "cannot be in the future"):
            self.controller.log_set(future_date, "Bench Press", 1, 100, 8)

        self.assertFalse(self.json_path.exists())

    def test_search_and_range_queries_are_inclusive_and_empty_safely(self) -> None:
        self._log("2026-11-25", 1, 90.0, 5)
        self._log("2026-11-26", 1, 100.0, 6)
        self._log("2026-11-27", 1, 105.0, 5)

        self.assertEqual(len(self.controller.search_history("Bench Press", "2026-11-26", "2026-11-26")), 1)
        self.assertEqual(self.controller.search_history("Bench Press", "2025-01-01", "2025-12-31"), [])
        self.assertIsNone(self.controller.get_range_best_e1rm("Bench Press", "2025-01-01", "2025-12-31"))
        self.assertAlmostEqual(
            self.controller.get_range_best_e1rm("Bench Press", "2026-11-25", "2026-11-26"),
            120.0,
        )

    def test_progression_and_tied_prs(self) -> None:
        first = self._log("2026-11-25", 1, 100.0, 6)
        tied = self._log("2026-11-26", 1, 90.0, 10)
        summary = self.controller.get_progression("Bench Press")

        self.assertIsNotNone(summary)
        self.assertAlmostEqual(summary.first_e1rm, 120.0)
        self.assertAlmostEqual(summary.latest_e1rm, 120.0)
        self.assertEqual(self.controller.get_top_prs("Bench Press", 2), [first, tied])

    def test_recommendation_uses_latest_sessions_and_config(self) -> None:
        configured = GymTrackerController(
            str(self.json_path),
            ProgressionConfig(min_reps=8, max_reps=10, weight_increment=2.5),
        )
        configured.log_set("2026-11-25", "Squat", 1, 80, 10)
        configured.log_set("2026-11-26", "Squat", 1, 80, 10)
        configured.log_set("2026-11-26", "Squat", 2, 80, 10)
        load, sets, reps, _ = configured.recommend_next_session("Squat")
        self.assertEqual((load, sets, reps), (82.5, 2, 8))
        with self.assertRaises(ValueError):
            configured.recommend_next_session("Deadlift")

    def test_rep_range_defaults_and_custom_ranges(self) -> None:
        for set_number in range(1, 4):
            self.controller.log_set(
                "2026-11-26", "Bench Press", set_number, 80, 8
            )
            self.controller.log_set(
                "2026-11-26", "Squat", set_number, 80, 12
            )

        self.assertEqual(
            self.controller.recommend_next_session("Bench Press", "")[:3],
            (80, 3, 9),
        )
        self.assertEqual(
            self.controller.recommend_next_session("Bench Press", "5-8")[:3],
            (82.5, 3, 5),
        )
        self.assertEqual(
            self.controller.recommend_next_session("Squat", "10-15")[:3],
            (80, 3, 13),
        )

    def test_invalid_rep_ranges_are_rejected_without_saving_workouts(self) -> None:
        invalid_ranges = [
            "12-8",
            "0-5",
            "-1-8",
            "8--1",
            "eight-twelve",
            "8.5-12",
        ]
        for rep_range in invalid_ranges:
            with self.subTest(rep_range=rep_range):
                with self.assertRaises(ValueError):
                    self.controller.log_set(
                        "2026-11-26", "Bench Press", 1, 80, 8, rep_range
                    )

        self.assertFalse(self.json_path.exists())
        self.assertEqual(self.controller.search_history("Bench Press"), [])
        with self.assertRaisesRegex(ValueError, "min-max format"):
            self.controller.recommend_next_session("Bench Press", "invalid")

    def test_recommendation_ignores_future_records_and_adjusts_40kg_for_eight_reps(self) -> None:
        today = date.today().isoformat()
        future = (date.today() + timedelta(days=1)).isoformat()
        self.controller.storage.save_records(
            [
                WorkoutRecord(future, "Bench Press", 1, 50, 5),
                WorkoutRecord(today, "Bench Press", 1, 40, 6),
                WorkoutRecord(today, "Bench Press", 2, 40, 6),
                WorkoutRecord(today, "Bench Press", 3, 40, 6),
            ]
        )
        controller = GymTrackerController(str(self.json_path))

        load, sets, reps, explanation = controller.recommend_next_session("Bench Press")

        self.assertEqual(load, 37.5)
        self.assertEqual((sets, reps), (3, 8))
        self.assertIn("Epley", explanation)

    def test_csv_storage_round_trip(self) -> None:
        csv_path = Path(self.temporary_directory.name) / "workouts.csv"
        controller = GymTrackerController(str(csv_path))
        saved = controller.log_set("2026-11-26", "Deadlift", 1, 120, 5)
        loaded = GymTrackerController(str(csv_path))
        self.assertEqual(loaded.search_history("Deadlift"), [saved])
        self.assertEqual(
            csv_path.read_text(encoding="utf-8").splitlines()[0],
            "date,exercise,set_number,load,reps",
        )


if __name__ == "__main__":
    unittest.main()
