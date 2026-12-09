"""Tests for verified synthetic algorithm comparison helpers."""

import unittest

from benchmark import run_comparison


class TestAlgorithmComparison(unittest.TestCase):
    def test_all_comparisons_return_correctness_and_display_metadata(self) -> None:
        result = run_comparison(100, "all")

        self.assertEqual(len(result["datasets"]), 1)
        dataset = result["datasets"][0]
        self.assertEqual(dataset["size"], 100)
        self.assertEqual(len(dataset["rows"]), 8)
        for row in dataset["rows"]:
            with self.subTest(algorithm=row["algorithm"]):
                self.assertTrue(row["correct"])
                self.assertGreaterEqual(row["measured_avg_ms"], 0)
                self.assertTrue(row["complexity"])
                self.assertTrue(row["why"])

    def test_run_all_dataset_sizes_and_tasks(self) -> None:
        result = run_comparison("all", "all")

        self.assertEqual(
            [dataset["size"] for dataset in result["datasets"]],
            [100, 1_000, 10_000],
        )
        self.assertTrue(
            all(len(dataset["rows"]) == 8 for dataset in result["datasets"])
        )
        self.assertTrue(
            all(row["correct"] for dataset in result["datasets"] for row in dataset["rows"])
        )

    def test_invalid_dataset_size_and_task_are_rejected(self) -> None:
        for size in (1, "500", "100.5"):
            with self.subTest(size=size), self.assertRaises(ValueError):
                run_comparison(size, "lookup")
        for task in ("search", "", None):
            with self.subTest(task=task), self.assertRaises(ValueError):
                run_comparison(100, task)


if __name__ == "__main__":
    unittest.main()
