"""Recommendation Module: Conservative Greedy Progression Rule."""

from __future__ import annotations

from dataclasses import dataclass
from math import floor, isfinite
from typing import List, Tuple

from dsa_structures import WorkoutRecord


@dataclass(frozen=True)
class ProgressionConfig:
    """Configurable rep targets and load increment."""

    min_reps: int = 8
    max_reps: int = 12
    weight_increment: float = 2.5

    def __post_init__(self) -> None:
        if (
            isinstance(self.min_reps, bool)
            or not isinstance(self.min_reps, int)
            or isinstance(self.max_reps, bool)
            or not isinstance(self.max_reps, int)
            or self.min_reps <= 0
            or self.max_reps < self.min_reps
        ):
            raise ValueError("Rep range must satisfy 1 <= min_reps <= max_reps.")
        if (
            isinstance(self.weight_increment, bool)
            or not isinstance(self.weight_increment, (int, float))
            or not isfinite(self.weight_increment)
            or self.weight_increment <= 0
        ):
            raise ValueError("Weight increment must be a positive finite number.")


class GreedyRecommender:
    """Suggests next-session load, set, and rep targets from the latest session."""

    def __init__(self, config: ProgressionConfig | None = None) -> None:
        self.config = config or ProgressionConfig()

    def recommend(
        self,
        session_records: List[WorkoutRecord],
        config: ProgressionConfig | None = None,
    ) -> Tuple[float, int, int, str]:
        """Return (suggested_load, target_sets, suggested_reps, explanation). Time: O(s)."""
        if not session_records:
            raise ValueError("No workout history is available for this exercise.")

        active_config = config or self.config
        latest_date = max(record.date for record in session_records)
        latest_session = [record for record in session_records if record.date == latest_date]
        target_sets = len(latest_session)
        out_of_range_sets = [
            record
            for record in latest_session
            if record.reps < active_config.min_reps - 1
            or record.reps > active_config.max_reps
        ]

        if out_of_range_sets:
            record = max(out_of_range_sets, key=lambda item: item.e1rm)
            e1rm = record.e1rm
            unrounded_load = e1rm / (1.0 + active_config.min_reps / 30.0)
            target_load = round(
                floor(unrounded_load / active_config.weight_increment + 1e-12)
                * active_config.weight_increment,
                2,
            )
            rep_label = "rep" if record.reps == 1 else "reps"
            return (
                target_load,
                target_sets,
                active_config.min_reps,
                f"Set {record.set_number} at {record.load:g} kg for {record.reps} {rep_label} is "
                f"outside the target range. Epley estimates {e1rm:.2f} kg e1RM; "
                f"adjusting to {active_config.min_reps} reps gives {target_load:.2f} kg, "
                f"rounded down to {active_config.weight_increment:g} kg increments. "
                f"Target {target_sets} sets of {active_config.min_reps} reps.",
            )

        latest_load = max(record.load for record in latest_session)
        lowest_reps = min(record.reps for record in latest_session)

        if all(record.reps >= active_config.max_reps for record in latest_session):
            target_load = latest_load + active_config.weight_increment
            target_reps = active_config.min_reps
            reason = (
                f"Every set reached {active_config.max_reps} reps, so load increases by "
                f"{active_config.weight_increment:g} kg."
            )
        elif lowest_reps < active_config.min_reps:
            target_load = latest_load
            target_reps = active_config.min_reps
            reason = (
                f"The session narrowly missed the {active_config.min_reps}-rep minimum, "
                "so keep the load and target the minimum."
            )
        else:
            target_load = latest_load
            target_reps = min(active_config.max_reps, lowest_reps + 1)
            reason = (
                f"Sets are within the target range but not all reached "
                f"{active_config.max_reps} reps, so keep the load and add one rep."
            )

        return (
            target_load,
            target_sets,
            target_reps,
            f"{reason} Target {target_sets} sets of {target_reps} reps "
            f"at {target_load:g} kg.",
        )
