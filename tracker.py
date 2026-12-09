"""Application Controller: validation and coordination for workout operations."""

from __future__ import annotations

from datetime import date as calendar_date, datetime
from math import isfinite
from pathlib import Path
import re
import secrets
import threading
from typing import Dict, List, Optional

from analytics import ProgressionSummary, StrengthAnalytics
from benchmark import run_comparison
from dsa_structures import ExerciseHashIndex, WorkoutRecord
from recommendation import GreedyRecommender, ProgressionConfig
from storage import DuplicateUsernameError, UserCredentialStorage, WorkoutStorage

__all__ = [
    "GymTrackerController",
    "InvalidCredentialsError",
    "LocalTrackerApplication",
    "ProgressionSummary",
    "WorkoutRecord",
]

_USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,32}\Z")
_REP_RANGE_PATTERN = re.compile(r"([0-9]+)-([0-9]+)\Z")


class GymTrackerController:
    """Single gateway for validated records, persistence, indexes, and analysis."""

    def __init__(
        self,
        storage_path: str = "data/workouts.json",
        recommendation_config: Optional[ProgressionConfig] = None,
    ) -> None:
        self.storage = WorkoutStorage(storage_path)
        stored_records = self.storage.load_records()
        self.records: List[WorkoutRecord] = []
        for position, record in enumerate(stored_records, 1):
            try:
                self.records.append(
                    WorkoutRecord(
                        date=self._validate_date(record.date, "date"),
                        exercise=self._validate_exercise(record.exercise),
                        set_number=self._positive_integer(record.set_number, "Set number"),
                        load=self._positive_load(record.load),
                        reps=self._positive_integer(record.reps, "Repetitions"),
                    )
                )
            except ValueError as error:
                raise ValueError(f"Invalid stored workout record {position}: {error}") from error
        self.index = ExerciseHashIndex()
        for record in self.records:
            self.index.insert(record)
        self.analytics = StrengthAnalytics()
        self.recommender = GreedyRecommender(recommendation_config)

    def log_set(
        self,
        date: object,
        exercise: object,
        set_number: object,
        load: object,
        reps: object,
        rep_range: object = None,
    ) -> WorkoutRecord:
        """Validate, persist, and index a new workout set; invalid input is never saved."""
        self._rep_range_config(rep_range)
        validated_date = self._validate_date(date, "date")
        if validated_date > calendar_date.today().isoformat():
            raise ValueError("Workout date cannot be in the future.")
        validated_exercise = self._validate_exercise(exercise)
        validated_set_number = self._positive_integer(set_number, "Set number")
        validated_load = self._positive_load(load)
        validated_reps = self._positive_integer(reps, "Repetitions")

        record = WorkoutRecord(
            date=validated_date,
            exercise=validated_exercise,
            set_number=validated_set_number,
            load=validated_load,
            reps=validated_reps,
        )
        updated_records = self.records + [record]
        self.storage.save_records(updated_records)
        self.index.insert(record)
        self.records.append(record)
        return record

    def search_history(
        self,
        exercise: object,
        start_date: Optional[object] = None,
        end_date: Optional[object] = None,
    ) -> List[WorkoutRecord]:
        """Retrieve an exercise's sets in date order, optionally within an inclusive range."""
        validated_exercise = self._validate_exercise(exercise)
        start = self._validate_date(start_date, "start date") if start_date is not None else None
        end = self._validate_date(end_date, "end date") if end_date is not None else None
        if start is not None and end is not None and start > end:
            raise ValueError("Start date must not be later than end date.")
        return self.index.get_by_exercise_date_range(validated_exercise, start, end)

    def search_history_with_trend(
        self,
        exercise: object,
        start_date: Optional[object] = None,
        end_date: Optional[object] = None,
    ) -> tuple[List[WorkoutRecord], List[dict[str, str | float]]]:
        """Return validated matching records and their daily best-e1RM trend."""
        records = self.search_history(exercise, start_date, end_date)
        return records, self.analytics.get_daily_best_e1rm(records)

    def get_range_best_e1rm(
        self, exercise: object, start_date: object, end_date: object
    ) -> Optional[float]:
        """Return the best session e1RM in an inclusive date range using the segment tree."""
        validated_exercise = self._validate_exercise(exercise)
        start = self._validate_date(start_date, "start date")
        end = self._validate_date(end_date, "end date")
        if start > end:
            raise ValueError("Start date must not be later than end date.")
        tree = self.index.get_tree(validated_exercise)
        if tree is None:
            return None
        return self.analytics.get_range_best_e1rm(tree, start, end)

    def get_progression(self, exercise: object) -> Optional[ProgressionSummary]:
        """Return the exercise's earliest-to-latest best-session e1RM summary."""
        records = self.search_history(exercise)
        return self.analytics.analyze_progression(records)

    def get_top_prs(
        self,         exercise: object, k: int = 5, metric: str = "e1rm"
    ) -> List[WorkoutRecord]:
        """Return non-destructive top-k performance records for one exercise."""
        records = self.search_history(exercise)
        return self.analytics.get_top_prs(records, k, metric)

    def recommend_next_session(
        self, exercise: object, rep_range: object = None
    ) -> tuple[float, int, int, str]:
        """Calculate targets from the latest session dated today or earlier."""
        validated_exercise = self._validate_exercise(exercise)
        config = self._rep_range_config(rep_range)
        eligible_records = self.index.get_by_exercise_date_range(
            validated_exercise, end_date=calendar_date.today().isoformat()
        )
        latest_date = max((record.date for record in eligible_records), default=None)
        latest_session = [
            record for record in eligible_records if record.date == latest_date
        ]
        return self.recommender.recommend(latest_session, config)

    def _rep_range_config(self, value: object) -> ProgressionConfig:
        """Validate an optional ``min-max`` rep range and apply configured defaults."""
        default_config = self.recommender.config
        if value is None or (isinstance(value, str) and not value.strip()):
            return default_config
        if not isinstance(value, str):
            raise ValueError("Target rep range must use min-max format, such as 8-12.")

        match = _REP_RANGE_PATTERN.fullmatch(value.strip())
        if match is None:
            raise ValueError("Target rep range must use min-max format, such as 8-12.")
        try:
            min_reps, max_reps = (int(part) for part in match.groups())
        except (ValueError, OverflowError) as error:
            raise ValueError(
                "Target rep range must use finite whole numbers, such as 8-12."
            ) from error
        if min_reps <= 0 or max_reps <= 0:
            raise ValueError("Target rep range values must be greater than zero.")
        if min_reps > max_reps:
            raise ValueError("Minimum reps must not exceed maximum reps in the target range.")
        try:
            if not isfinite(float(min_reps)) or not isfinite(float(max_reps)):
                raise ValueError("Target rep range values must be finite positive whole numbers.")
        except OverflowError as error:
            raise ValueError(
                "Target rep range values must be finite positive whole numbers."
            ) from error
        return ProgressionConfig(
            min_reps=min_reps,
            max_reps=max_reps,
            weight_increment=default_config.weight_increment,
        )

    @staticmethod
    def _validate_exercise(exercise: object) -> str:
        if not isinstance(exercise, str) or not exercise.strip():
            raise ValueError("Exercise name is required.")
        return exercise.strip()

    @staticmethod
    def _validate_date(value: object, label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{label.capitalize()} is required (YYYY-MM-DD).")
        try:
            parsed = datetime.strptime(value, "%Y-%m-%d")
        except ValueError as error:
            raise ValueError(f"{label.capitalize()} must be a valid date in YYYY-MM-DD format.") from error
        if parsed.strftime("%Y-%m-%d") != value:
            raise ValueError(f"{label.capitalize()} must be a valid date in YYYY-MM-DD format.")
        return value

    @staticmethod
    def _positive_integer(value: object, label: str) -> int:
        if isinstance(value, bool):
            raise ValueError(f"{label} must be a positive whole number.")
        try:
            parsed = int(value)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"{label} must be a positive whole number.") from error
        if isinstance(value, float) and not value.is_integer():
            raise ValueError(f"{label} must be a positive whole number.")
        if parsed <= 0:
            raise ValueError(f"{label} must be greater than zero.")
        return parsed

    @staticmethod
    def _positive_load(value: object) -> float:
        if isinstance(value, bool):
            raise ValueError("Load must be a positive finite number in kg.")
        try:
            parsed = float(value)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("Load must be a positive finite number in kg.") from error
        if not isfinite(parsed) or parsed <= 0:
            raise ValueError("Load must be a positive finite number in kg.")
        return parsed


class InvalidCredentialsError(PermissionError):
    """Raised when a username and password do not match a local account."""


class LocalTrackerApplication:
    """Coordinates local authentication, sessions, and isolated user controllers."""

    def __init__(
        self,
        data_directory: str | Path = "data",
        recommendation_config: Optional[ProgressionConfig] = None,
    ) -> None:
        self.data_directory = Path(data_directory)
        self.credentials = UserCredentialStorage(self.data_directory)
        self.recommendation_config = recommendation_config
        self._sessions: Dict[str, str] = {}
        self._controllers: Dict[str, GymTrackerController] = {}
        self._lock = threading.RLock()

    def register(self, username: object, password: object) -> tuple[str, str]:
        """Register a local account and start its authenticated session."""
        normalized_username = self._validate_username(username)
        validated_password = self._validate_password(password)
        self.credentials.create_user(normalized_username, validated_password)
        return self._start_session(normalized_username)

    def login(self, username: object, password: object) -> tuple[str, str]:
        """Authenticate a local account and start its session."""
        normalized_username = self._validate_username(username)
        validated_password = self._validate_password(password)
        if not self.credentials.verify_password(normalized_username, validated_password):
            raise InvalidCredentialsError("Invalid username or password.")
        return self._start_session(normalized_username)

    def logout(self, session_token: Optional[str]) -> None:
        """Invalidate a session and discard its controller when no sessions remain."""
        if not session_token:
            return
        with self._lock:
            username = self._sessions.pop(session_token, None)
            if username is not None and username not in self._sessions.values():
                self._controllers.pop(username, None)

    def get_username(self, session_token: Optional[str]) -> str:
        """Return the authenticated username or reject an absent/expired session."""
        if not session_token:
            raise PermissionError("Please log in to access your tracker.")
        with self._lock:
            username = self._sessions.get(session_token)
        if username is None:
            raise PermissionError("Your session has expired. Please log in again.")
        return username

    def get_controller(self, session_token: Optional[str]) -> GymTrackerController:
        """Return only the controller belonging to the authenticated session."""
        if not session_token:
            raise PermissionError("Please log in to access your tracker.")
        with self._lock:
            username = self._sessions.get(session_token)
            if username is None:
                raise PermissionError("Your session has expired. Please log in again.")
            return self._controllers[username]

    def run_algorithm_comparison(
        self, session_token: Optional[str], dataset_size: object, task: object
    ) -> dict[str, object]:
        """Run synthetic algorithm comparisons for an authenticated local session."""
        self.get_controller(session_token)
        return run_comparison(dataset_size, task)

    def _start_session(self, username: str) -> tuple[str, str]:
        with self._lock:
            if username not in self._controllers:
                workout_path = WorkoutStorage.user_workout_path(
                    self.data_directory, username
                )
                self._controllers[username] = GymTrackerController(
                    str(workout_path), self.recommendation_config
                )
            token = secrets.token_urlsafe(32)
            self._sessions[token] = username
            return token, username

    @staticmethod
    def _validate_username(username: object) -> str:
        if not isinstance(username, str) or not username.strip():
            raise ValueError("Username is required.")
        normalized = username.strip().lower()
        if not _USERNAME_PATTERN.fullmatch(normalized):
            raise ValueError(
                "Username must be 1-32 characters using letters, numbers, underscores, or hyphens."
            )
        return normalized

    @staticmethod
    def _validate_password(password: object) -> str:
        if not isinstance(password, str) or not password.strip():
            raise ValueError("Password is required.")
        if len(password.encode("utf-8")) > 1024:
            raise ValueError("Password must be 1024 UTF-8 bytes or fewer.")
        return password
