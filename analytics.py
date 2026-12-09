"""Analytics Module: e1RM, progression summaries, and PR rankings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from dsa_structures import MaxHeapPR, SessionSegmentTree, WorkoutRecord


@dataclass(frozen=True)
class ProgressionSummary:
    """Strength change between an exercise's earliest and latest recorded sessions."""

    session_count: int
    first_date: str
    latest_date: str
    first_e1rm: float
    latest_e1rm: float
    change: float
    percentage_change: Optional[float]


class StrengthAnalytics:
    """Computes strength metrics from records and DSA query results."""

    def calculate_e1rm(self, load: float, reps: int) -> float:
        """Calculate estimated 1RM using Epley: load * (1 + reps / 30). Time: O(1)."""
        return load * (1.0 + reps / 30.0)

    def get_range_best_e1rm(
        self, tree: SessionSegmentTree, start_date: str, end_date: str
    ) -> Optional[float]:
        """Return peak session e1RM within [start_date, end_date]. Time: O(log N)."""
        return tree.query_date_range(start_date, end_date)

    def get_top_prs(
        self, records: List[WorkoutRecord], k: int = 5, metric: str = "e1rm"
    ) -> List[WorkoutRecord]:
        """Rank top-k sets using a max-heap. Time: O(n + k log n)."""
        return MaxHeapPR(records, metric=metric).top_k(k)

    def get_daily_best_e1rm(
        self, records: List[WorkoutRecord]
    ) -> List[dict[str, str | float]]:
        """Return each date's peak Epley e1RM in chronological order. Time: O(n log n)."""
        best_by_date: Dict[str, float] = {}
        for record in records:
            best_by_date[record.date] = max(
                record.e1rm,
                best_by_date.get(record.date, float("-inf")),
            )
        return [
            {"date": session_date, "best_e1rm": best_e1rm}
            for session_date, best_e1rm in sorted(best_by_date.items())
        ]

    def analyze_progression(self, records: List[WorkoutRecord]) -> Optional[ProgressionSummary]:
        """Summarize best session e1RM from earliest to latest. Time: O(n log n)."""
        sessions = self.get_daily_best_e1rm(records)
        if not sessions:
            return None

        first_date = str(sessions[0]["date"])
        first_e1rm = float(sessions[0]["best_e1rm"])
        latest_date = str(sessions[-1]["date"])
        latest_e1rm = float(sessions[-1]["best_e1rm"])
        change = latest_e1rm - first_e1rm
        percentage_change = None if first_e1rm == 0 else change / first_e1rm * 100.0
        return ProgressionSummary(
            session_count=len(sessions),
            first_date=first_date,
            latest_date=latest_date,
            first_e1rm=first_e1rm,
            latest_e1rm=latest_e1rm,
            change=change,
            percentage_change=percentage_change,
        )
