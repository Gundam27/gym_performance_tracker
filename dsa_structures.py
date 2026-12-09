"""DSA Core Engine: WorkoutRecord model, Hash Table Index, Segment Tree, and Max-Heap.

Dependency rule: This module must NOT import any other project module, and must
contain no UI, file I/O, or recommendation logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from bisect import bisect_left, bisect_right
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class WorkoutRecord:
    """Represents a single logged resistance-training set."""

    date: str  # ISO format: YYYY-MM-DD
    exercise: str
    set_number: int
    load: float  # kg
    reps: int

    @property
    def e1rm(self) -> float:
        """Estimated one-rep max using the Epley formula."""
        return self.load * (1.0 + self.reps / 30.0)


class ExerciseHashIndex:
    """Custom hash-table index mapping exercise names and dates to workout records."""

    def __init__(self) -> None:
        self._by_exercise: Dict[str, List[WorkoutRecord]] = {}
        self._by_exercise_date: Dict[Tuple[str, str], List[WorkoutRecord]] = {}
        self._session_best_e1rm: Dict[Tuple[str, str], float] = {}
        self._trees: Dict[str, SessionSegmentTree] = {}

    @staticmethod
    def _key(exercise: str) -> str:
        return exercise.strip().casefold()

    def insert(self, record: WorkoutRecord) -> None:
        """Insert into hash buckets in O(1) average, then update or rebuild its tree."""
        key = self._key(record.exercise)
        self._by_exercise.setdefault(key, []).append(record)
        date_key = (key, record.date)
        self._by_exercise_date.setdefault(date_key, []).append(record)

        best_e1rm = max(record.e1rm, self._session_best_e1rm.get(date_key, float("-inf")))
        self._session_best_e1rm[date_key] = best_e1rm
        tree = self._trees.get(key)
        if tree is None:
            self._trees[key] = SessionSegmentTree([(record.date, best_e1rm)])
            return

        position = bisect_left(tree.dates, record.date)
        if position < len(tree.dates) and tree.dates[position] == record.date:
            if best_e1rm > tree.values[position]:
                tree.update(position, best_e1rm)
        else:
            sessions = list(zip(tree.dates, tree.values))
            sessions.insert(position, (record.date, best_e1rm))
            tree.build(sessions)

    def get_by_exercise(self, exercise: str) -> List[WorkoutRecord]:
        """Locate the exercise bucket in O(1) average; ordered output costs O(r log r)."""
        records = self._by_exercise.get(self._key(exercise), [])
        return sorted(records, key=lambda record: (record.date, record.set_number))

    def get_by_exercise_and_date(self, exercise: str, date: str) -> List[WorkoutRecord]:
        """Locate an exact exercise/date bucket in O(1) average, plus O(r) output copying."""
        return sorted(
            self._by_exercise_date.get((self._key(exercise), date), []),
            key=lambda record: record.set_number,
        )

    def get_by_exercise_date_range(
        self,
        exercise: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> List[WorkoutRecord]:
        """Return sets in an inclusive session-date range using binary search."""
        key = self._key(exercise)
        tree = self._trees.get(key)
        if tree is None or (
            start_date is not None and end_date is not None and start_date > end_date
        ):
            return []
        left = 0 if start_date is None else bisect_left(tree.dates, start_date)
        right = len(tree.dates) if end_date is None else bisect_right(tree.dates, end_date)
        matching: List[WorkoutRecord] = []
        for date in tree.dates[left:right]:
            matching.extend(self._by_exercise_date[(key, date)])
        return sorted(matching, key=lambda record: (record.date, record.set_number))

    def get_tree(self, exercise: str) -> Optional["SessionSegmentTree"]:
        """Return the exercise's session-best tree, if it has indexed records. Time: O(1)."""
        return self._trees.get(self._key(exercise))

    def get_session_best_records(self, exercise: str) -> List[WorkoutRecord]:
        """Return each session's highest-e1RM set in date order. Time: O(n)."""
        result: List[WorkoutRecord] = []
        key = self._key(exercise)
        tree = self._trees.get(key)
        if tree is None:
            return result
        for date in tree.dates:
            records = self._by_exercise_date[(key, date)]
            result.append(max(records, key=lambda record: record.e1rm))
        return result

    def get_recent_records(self, exercise: str, window: int) -> List[WorkoutRecord]:
        """Return sets from the latest ``window`` sessions. Time: O(n + r log r)."""
        if window <= 0:
            raise ValueError("Recent-session window must be positive.")
        key = self._key(exercise)
        tree = self._trees.get(key)
        if tree is None:
            return []
        dates = set(tree.dates[-window:])
        return sorted(
            (record for record in self._by_exercise.get(key, []) if record.date in dates),
            key=lambda record: (record.date, record.set_number),
        )


class SessionSegmentTree:
    """Segment tree supporting O(log N) range-maximum e1RM queries over sorted sessions."""

    def __init__(self, sessions: Optional[List[Tuple[str, float]]] = None) -> None:
        # sessions: date-ordered list of (date, best_session_e1rm)
        self.dates: List[str] = []
        self.values: List[float] = []
        self.tree: List[float] = []
        if sessions is not None:
            self.build(sessions)

    def build(self, sessions: List[Tuple[str, float]]) -> None:
        """Build segment tree from date-sorted (date, e1rm) pairs. Time: O(N)."""
        best_by_date: Dict[str, float] = {}
        previous_date: Optional[str] = None
        for date, value in sessions:
            if previous_date is not None and date < previous_date:
                raise ValueError("Sessions must be supplied in date order.")
            best_by_date[date] = max(value, best_by_date.get(date, float("-inf")))
            previous_date = date
        self.dates = list(best_by_date)
        self.values = list(best_by_date.values())
        size = len(self.values)
        self.tree = [float("-inf")] * (2 * size)
        for index, value in enumerate(self.values):
            self.tree[size + index] = value
        for index in range(size - 1, 0, -1):
            self.tree[index] = max(self.tree[2 * index], self.tree[2 * index + 1])

    def query_date_range(self, start_date: str, end_date: str) -> Optional[float]:
        """Query maximum session e1RM in [start_date, end_date] via binary search + segment tree. Time: O(log N)."""
        if start_date > end_date or not self.values:
            return None
        left = bisect_left(self.dates, start_date) + len(self.values)
        right = bisect_right(self.dates, end_date) + len(self.values)
        result = float("-inf")
        while left < right:
            if left & 1:
                result = max(result, self.tree[left])
                left += 1
            if right & 1:
                right -= 1
                result = max(result, self.tree[right])
            left //= 2
            right //= 2
        return None if result == float("-inf") else result

    def update(self, index: int, value: float) -> None:
        """Update one session value. Time: O(log N)."""
        if index < 0 or index >= len(self.values):
            raise IndexError("Session index is outside the segment tree.")
        self.values[index] = value
        position = len(self.values) + index
        self.tree[position] = value
        position //= 2
        while position:
            self.tree[position] = max(self.tree[2 * position], self.tree[2 * position + 1])
            position //= 2

    def update_by_date(self, date: str, value: float) -> None:
        """Update an existing date's session value. Time: O(log N)."""
        index = bisect_left(self.dates, date)
        if index >= len(self.dates) or self.dates[index] != date:
            raise KeyError("Date is not present in the segment tree.")
        self.update(index, value)


class MaxHeapPR:
    """Custom binary max-heap for ranking high-performing sets by e1RM or load."""

    def __init__(self, records: Optional[List[WorkoutRecord]] = None, metric: str = "e1rm") -> None:
        self._validate_metric(metric)
        self.metric = metric
        self._heap: List[Tuple[float, int, WorkoutRecord]] = []
        self._counter: int = 0
        if records:
            self._heap = [
                (-self._score(record), index, record)
                for index, record in enumerate(records)
            ]
            self._counter = len(self._heap)
            for index in range(len(self._heap) // 2 - 1, -1, -1):
                self._sift_down(index)

    @staticmethod
    def _validate_metric(metric: str) -> None:
        if metric not in ("e1rm", "load"):
            raise ValueError("Heap metric must be 'e1rm' or 'load'.")

    def _score(self, record: WorkoutRecord) -> float:
        return record.e1rm if self.metric == "e1rm" else record.load

    def _sift_down(self, position: int) -> None:
        size = len(self._heap)
        while True:
            largest = position
            left = 2 * position + 1
            right = left + 1
            if left < size and self._heap[left] < self._heap[largest]:
                largest = left
            if right < size and self._heap[right] < self._heap[largest]:
                largest = right
            if largest == position:
                return
            self._heap[position], self._heap[largest] = self._heap[largest], self._heap[position]
            position = largest

    def push(self, record: WorkoutRecord, metric: Optional[str] = None) -> None:
        """Insert a record into the max-heap. Time: O(log n)."""
        if metric is not None:
            self._validate_metric(metric)
            if not self._heap:
                self.metric = metric
            elif metric != self.metric:
                raise ValueError("All records in a heap must use the same metric.")
        item = (-self._score(record), self._counter, record)
        self._counter += 1
        self._heap.append(item)
        position = len(self._heap) - 1
        while position:
            parent = (position - 1) // 2
            if self._heap[parent] <= self._heap[position]:
                break
            self._heap[parent], self._heap[position] = self._heap[position], self._heap[parent]
            position = parent

    def peek(self) -> Optional[WorkoutRecord]:
        """Return the top record without removing it. Time: O(1)."""
        return self._heap[0][2] if self._heap else None

    def pop(self) -> Optional[WorkoutRecord]:
        """Remove and return the top record. Time: O(log n)."""
        if not self._heap:
            return None
        top = self._heap[0][2]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        return top

    def top_k(self, k: int) -> List[WorkoutRecord]:
        """Return top-k records non-destructively. Time: O(n + k log n)."""
        if k <= 0:
            return []
        copied_heap = MaxHeapPR(metric=self.metric)
        copied_heap._heap = self._heap.copy()
        copied_heap._counter = self._counter
        result: List[WorkoutRecord] = []
        for _ in range(min(k, len(copied_heap._heap))):
            record = copied_heap.pop()
            if record is not None:
                result.append(record)
        return result
