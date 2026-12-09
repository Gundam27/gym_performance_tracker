"""Unit tests for the custom structures and analytics."""

import unittest
from dataclasses import fields

from analytics import StrengthAnalytics
from dsa_structures import (
    ExerciseHashIndex,
    MaxHeapPR,
    SessionSegmentTree,
    WorkoutRecord,
)


def record(date: str, load: float, reps: int, set_number: int = 1) -> WorkoutRecord:
    return WorkoutRecord(date, "Bench Press", set_number, load, reps)


class TestWorkoutRecord(unittest.TestCase):
    def test_record_contains_only_workout_set_fields(self) -> None:
        self.assertEqual(
            [field.name for field in fields(WorkoutRecord)],
            ["date", "exercise", "set_number", "load", "reps"],
        )

    def test_e1rm_calculation(self) -> None:
        self.assertAlmostEqual(record("2026-11-26", 100.0, 6).e1rm, 120.0)


class TestExerciseHashIndex(unittest.TestCase):
    def test_exercise_and_exact_date_lookups(self) -> None:
        index = ExerciseHashIndex()
        later = record("2026-11-27", 100.0, 5, 1)
        earlier = record("2026-11-26", 90.0, 5, 1)
        index.insert(later)
        index.insert(earlier)

        self.assertEqual(index.get_by_exercise(" bench press "), [earlier, later])
        self.assertEqual(index.get_by_exercise_and_date("BENCH PRESS", "2026-11-27"), [later])
        self.assertEqual(index.get_by_exercise("Squat"), [])

    def test_index_keeps_session_best_tree_current(self) -> None:
        index = ExerciseHashIndex()
        index.insert(record("2026-11-26", 80.0, 5))
        index.insert(record("2026-11-26", 100.0, 5, 2))
        index.insert(record("2026-11-25", 90.0, 5))

        tree = index.get_tree("Bench Press")
        self.assertIsNotNone(tree)
        self.assertEqual(tree.dates, ["2026-11-25", "2026-11-26"])
        self.assertAlmostEqual(tree.query_date_range("2026-11-26", "2026-11-26"), 116.6666666667)
        self.assertEqual(len(index.get_recent_records("Bench Press", 1)), 2)


class TestSessionSegmentTree(unittest.TestCase):
    def test_inclusive_ranges_empty_ranges_and_updates(self) -> None:
        tree = SessionSegmentTree(
            [("2026-01-01", 100.0), ("2026-01-03", 120.0), ("2026-01-05", 110.0)]
        )
        self.assertEqual(tree.query_date_range("2026-01-02", "2026-01-04"), 120.0)
        self.assertEqual(tree.query_date_range("2025-12-01", "2025-12-31"), None)
        self.assertEqual(tree.query_date_range("2026-01-05", "2026-01-01"), None)
        tree.update_by_date("2026-01-01", 130.0)
        self.assertEqual(tree.query_date_range("2026-01-01", "2026-01-01"), 130.0)

    def test_empty_tree_query(self) -> None:
        self.assertIsNone(SessionSegmentTree().query_date_range("2026-01-01", "2026-12-31"))


class TestMaxHeapPR(unittest.TestCase):
    def test_top_k_is_stable_for_tied_prs_and_non_destructive(self) -> None:
        first = record("2026-01-01", 100.0, 6)
        tied = record("2026-01-02", 90.0, 10)
        lower = record("2026-01-03", 90.0, 5)
        heap = MaxHeapPR([first, tied, lower])
        self.assertEqual(heap.top_k(2), [first, tied])
        self.assertEqual(heap.peek(), first)
        self.assertEqual(heap.pop(), first)
        self.assertEqual(heap.pop(), tied)
        self.assertEqual(heap.pop(), lower)
        self.assertIsNone(heap.pop())

    def test_heap_can_rank_by_load(self) -> None:
        records = [record("2026-01-01", 100.0, 5), record("2026-01-02", 110.0, 3)]
        self.assertEqual(MaxHeapPR(records, metric="load").peek(), records[1])


class TestStrengthAnalytics(unittest.TestCase):
    def test_empty_progression_and_top_k(self) -> None:
        analytics = StrengthAnalytics()
        self.assertIsNone(analytics.analyze_progression([]))
        self.assertEqual(analytics.get_top_prs([], 5), [])


if __name__ == "__main__":
    unittest.main()
