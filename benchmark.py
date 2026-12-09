"""Synthetic comparisons for approved workout-tracker algorithms.

Run with ``python benchmark.py`` for the command-line timing summary. The web
application imports ``run_comparison`` to provide its authenticated demo view.
"""

from __future__ import annotations

import time
from datetime import date, timedelta
from typing import Callable, List, Optional, Tuple, TypeVar

from dsa_structures import ExerciseHashIndex, MaxHeapPR, WorkoutRecord

T = TypeVar("T")
DATASET_SIZES = (100, 1_000, 10_000)
TASKS = ("lookup", "ranking", "range", "all")
EXERCISES = (
    "Bench Press",
    "Back Squat",
    "Deadlift",
    "Overhead Press",
    "Barbell Row",
    "Lat Pulldown",
    "Leg Press",
    "Dumbbell Press",
    "Romanian Deadlift",
    "Cable Row",
    "Incline Press",
    "Leg Curl",
)
BASE_DATE = date(2020, 1, 1)

WHY = {
    "Hash Table Index": (
        "Chosen for average O(1) exercise-bucket access; returning ordered records "
        "also includes the cost of ordering that bucket."
    ),
    "Linear Scan": (
        "Simple O(n) baseline that checks each workout record without extra index storage."
    ),
    "Binary Max-Heap (top-k)": (
        "Heapify costs O(n), then only the best k records are extracted in O(k log n), "
        "avoiding a full ranking when k is small."
    ),
    "Merge Sort": (
        "Stable O(n log n) sorting with a guaranteed bound, useful as a dependable "
        "full-ranking comparison."
    ),
    "Quick Sort": (
        "Usually fast with O(n log n) average time, but unlike merge sort its worst case is O(n^2)."
    ),
    "Insertion Sort": (
        "Very simple and effective on tiny or nearly sorted inputs, but O(n^2) on "
        "average and in the worst case."
    ),
    "Segment Tree + Binary Search": (
        "Binary search finds the session interval and the segment tree returns its maximum "
        "in O(log N) after O(N) construction; it also supports session-value updates."
    ),
    "Linear Range Scan": (
        "Straightforward O(n) baseline that checks each record against the exercise and date range."
    ),
}


def _synthetic_records(count: int) -> List[WorkoutRecord]:
    """Generate deterministic records across twelve exercises and dated sessions."""
    records: List[WorkoutRecord] = []
    records_per_session = len(EXERCISES) * 5
    for index in range(count):
        session = index // records_per_session
        exercise_index = index % len(EXERCISES)
        set_number = (index // len(EXERCISES)) % 5 + 1
        records.append(
            WorkoutRecord(
                date=(BASE_DATE + timedelta(days=session)).isoformat(),
                exercise=EXERCISES[exercise_index],
                set_number=set_number,
                load=float(40 + (index * 7) % 161),
                reps=5 + (index * 13) % 8,
            )
        )
    return records


def _measure(function: Callable[[], T], repeats: int) -> float:
    """Return average elapsed milliseconds measured with a monotonic high-resolution clock."""
    started = time.perf_counter()
    for _ in range(repeats):
        function()
    return (time.perf_counter() - started) * 1000.0 / repeats


def _linear_lookup(records: List[WorkoutRecord], exercise: str) -> List[WorkoutRecord]:
    """Return an exercise's records by scanning the full input. Time: O(n)."""
    key = exercise.casefold()
    return [record for record in records if record.exercise.casefold() == key]


def _linear_range_max(
    records: List[WorkoutRecord], exercise: str, start_date: str, end_date: str
) -> Optional[float]:
    """Return the date-range e1RM maximum by scanning the records. Time: O(n)."""
    values = [
        record.e1rm
        for record in records
        if record.exercise.casefold() == exercise.casefold()
        and start_date <= record.date <= end_date
    ]
    return max(values) if values else None


def _ranked_pairs(records: List[WorkoutRecord]) -> List[Tuple[float, int, WorkoutRecord]]:
    """Decorate records with a total ranking key, preserving input order for ties."""
    return [(-record.e1rm, index, record) for index, record in enumerate(records)]


def _merge_sort(records: List[WorkoutRecord]) -> List[WorkoutRecord]:
    """Stable merge sort by descending e1RM. Time: O(n log n)."""
    values = _ranked_pairs(records)

    def sort_range(items: List[Tuple[float, int, WorkoutRecord]]) -> List[Tuple[float, int, WorkoutRecord]]:
        if len(items) <= 1:
            return items
        middle = len(items) // 2
        left = sort_range(items[:middle])
        right = sort_range(items[middle:])
        merged: List[Tuple[float, int, WorkoutRecord]] = []
        left_index = right_index = 0
        while left_index < len(left) and right_index < len(right):
            if left[left_index] <= right[right_index]:
                merged.append(left[left_index])
                left_index += 1
            else:
                merged.append(right[right_index])
                right_index += 1
        merged.extend(left[left_index:])
        merged.extend(right[right_index:])
        return merged

    return [item[2] for item in sort_range(values)]


def _quick_sort(records: List[WorkoutRecord]) -> List[WorkoutRecord]:
    """In-place quick sort by descending e1RM. Average O(n log n), worst O(n^2)."""
    values = _ranked_pairs(records)
    if len(values) < 2:
        return list(records)
    pending = [(0, len(values) - 1)]
    while pending:
        low, high = pending.pop()
        while low < high:
            pivot = values[(low + high) // 2]
            left, right = low, high
            while left <= right:
                while values[left] < pivot:
                    left += 1
                while values[right] > pivot:
                    right -= 1
                if left <= right:
                    values[left], values[right] = values[right], values[left]
                    left += 1
                    right -= 1
            left_size = right - low
            right_size = high - left
            if left_size < right_size:
                if left < high:
                    pending.append((left, high))
                high = right
            else:
                if low < right:
                    pending.append((low, right))
                low = left
    return [item[2] for item in values]


def _insertion_sort(records: List[WorkoutRecord]) -> List[WorkoutRecord]:
    """Insertion sort by descending e1RM. Average/worst time: O(n^2)."""
    values = _ranked_pairs(records)
    for index in range(1, len(values)):
        current = values[index]
        position = index - 1
        while position >= 0 and values[position] > current:
            values[position + 1] = values[position]
            position -= 1
        values[position + 1] = current
    return [item[2] for item in values]


def _record_signature(records: List[WorkoutRecord]) -> List[Tuple[str, str, int, float, int]]:
    """Create comparable values for correctness checks across candidate algorithms."""
    return [
        (record.exercise.casefold(), record.date, record.set_number, record.load, record.reps)
        for record in records
    ]


def _result_row(
    task: str,
    algorithm: str,
    complexity: str,
    elapsed_ms: float,
    baseline_ms: float,
    correct: bool,
) -> dict[str, object]:
    return {
        "task": task,
        "algorithm": algorithm,
        "complexity": complexity,
        "measured_avg_ms": round(elapsed_ms, 6),
        "relative_speedup": round(baseline_ms / elapsed_ms, 3) if elapsed_ms else None,
        "baseline": algorithm in ("Linear Scan", "Merge Sort", "Linear Range Scan"),
        "correct": correct,
        "why": WHY[algorithm],
    }


def _run_lookup(records: List[WorkoutRecord], index: ExerciseHashIndex, repeats: int) -> List[dict[str, object]]:
    exercise = EXERCISES[3]
    indexed = index.get_by_exercise(exercise)
    scanned = _linear_lookup(records, exercise)
    correct = _record_signature(indexed) == _record_signature(sorted(scanned, key=lambda row: (row.date, row.set_number)))
    index_ms = _measure(lambda: index.get_by_exercise(exercise), repeats)
    scan_ms = _measure(lambda: _linear_lookup(records, exercise), repeats)
    return [
        _result_row("Lookup", "Hash Table Index", "O(1) average bucket access; O(r log r) ordered output", index_ms, scan_ms, correct),
        _result_row("Lookup", "Linear Scan", "O(n)", scan_ms, scan_ms, correct),
    ]


def _run_ranking(records: List[WorkoutRecord], repeats: int) -> List[dict[str, object]]:
    exercise_records = [
        record for record in records if record.exercise == EXERCISES[3]
    ]
    k = min(10, len(exercise_records))
    expected = _merge_sort(exercise_records)[:k]
    expected_signature = _record_signature(expected)
    identity_to_index = {
        id(record): index for index, record in enumerate(exercise_records)
    }

    def heap_top_k() -> List[WorkoutRecord]:
        return MaxHeapPR(exercise_records).top_k(k)

    heap_result = heap_top_k()
    merge_result = _merge_sort(exercise_records)[:k]
    quick_result = _quick_sort(exercise_records)[:k]
    insertion_result = _insertion_sort(exercise_records)[:k]
    heap_correct = (
        [identity_to_index[id(record)] for record in heap_result]
        == [identity_to_index[id(record)] for record in expected]
    )
    merge_correct = _record_signature(merge_result) == expected_signature
    quick_correct = _record_signature(quick_result) == expected_signature
    insertion_correct = _record_signature(insertion_result) == expected_signature

    merge_ms = _measure(lambda: _merge_sort(exercise_records)[:k], repeats)
    return [
        _result_row("Ranking / Top-K", "Binary Max-Heap (top-k)", "O(n + k log n)", _measure(heap_top_k, repeats), merge_ms, heap_correct),
        _result_row("Ranking / Top-K", "Merge Sort", "O(n log n), guaranteed and stable", merge_ms, merge_ms, merge_correct),
        _result_row("Ranking / Top-K", "Quick Sort", "O(n log n) average; O(n^2) worst", _measure(lambda: _quick_sort(exercise_records)[:k], repeats), merge_ms, quick_correct),
        _result_row("Ranking / Top-K", "Insertion Sort", "O(n^2) average/worst; O(n) best", _measure(lambda: _insertion_sort(exercise_records)[:k], repeats), merge_ms, insertion_correct),
    ]


def _run_range(records: List[WorkoutRecord], index: ExerciseHashIndex, repeats: int) -> List[dict[str, object]]:
    exercise = EXERCISES[3]
    tree = index.get_tree(exercise)
    if tree is None:
        raise AssertionError("Indexed exercise is unexpectedly missing.")
    if not tree.dates:
        start_date = end_date = BASE_DATE.isoformat()
    else:
        start_date = tree.dates[len(tree.dates) // 4]
        end_date = tree.dates[(len(tree.dates) * 3) // 4]
    tree_result = tree.query_date_range(start_date, end_date)
    scan_result = _linear_range_max(records, exercise, start_date, end_date)
    correct = tree_result == scan_result
    tree_ms = _measure(lambda: tree.query_date_range(start_date, end_date), repeats)
    scan_ms = _measure(lambda: _linear_range_max(records, exercise, start_date, end_date), repeats)
    return [
        _result_row("Date Range / Progression", "Segment Tree + Binary Search", "O(log N) query after O(N) build", tree_ms, scan_ms, correct),
        _result_row("Date Range / Progression", "Linear Range Scan", "O(n)", scan_ms, scan_ms, correct),
    ]


def run_comparison(dataset_size: object, task: object) -> dict[str, object]:
    """Run selected benchmark comparisons on synthetic data and return display-ready rows."""
    normalized_task = task.strip().lower() if isinstance(task, str) else ""
    if normalized_task not in TASKS:
        raise ValueError("Choose a valid comparison task.")

    if isinstance(dataset_size, str) and dataset_size.strip().lower() == "all":
        sizes = DATASET_SIZES
    else:
        try:
            size = int(dataset_size)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("Choose dataset size 100, 1000, 10000, or all.") from error
        if isinstance(dataset_size, float) and not dataset_size.is_integer():
            raise ValueError("Choose dataset size 100, 1000, 10000, or all.")
        if size not in DATASET_SIZES:
            raise ValueError("Choose dataset size 100, 1000, 10000, or all.")
        sizes = (size,)

    requested_tasks = ("lookup", "ranking", "range") if normalized_task == "all" else (normalized_task,)
    datasets: List[dict[str, object]] = []
    for size in sizes:
        records = _synthetic_records(size)
        index = ExerciseHashIndex()
        for record in records:
            index.insert(record)

        repeats = 20 if size <= 100 else 5 if size <= 1_000 else 1
        rows: List[dict[str, object]] = []
        if "lookup" in requested_tasks:
            rows.extend(_run_lookup(records, index, repeats))
        if "ranking" in requested_tasks:
            rows.extend(_run_ranking(records, repeats))
        if "range" in requested_tasks:
            rows.extend(_run_range(records, index, repeats))
        datasets.append({"size": size, "task": normalized_task, "rows": rows})
    return {"datasets": datasets}


def _benchmark_dataset(count: int) -> None:
    """Print verified timings for all approved operations on one dataset size."""
    result = run_comparison(count, "all")
    for dataset in result["datasets"]:
        print(f"{dataset['size']:>5} records |")
        for row in dataset["rows"]:
            badge = "verified" if row["correct"] else "MISMATCH"
            print(
                f"  {row['task']:<24} {row['algorithm']:<32} "
                f"{row['measured_avg_ms']:.4f} ms | {badge}"
            )


def run_benchmarks() -> None:
    """Verify outputs and print timings for 100, 1,000, and 10,000 synthetic records."""
    print("Gym Performance Tracker algorithm benchmark (average milliseconds)")
    for count in DATASET_SIZES:
        _benchmark_dataset(count)


if __name__ == "__main__":
    run_benchmarks()
