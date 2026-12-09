"""Data Storage Layer: Local JSON and CSV persistence for workout records."""

from __future__ import annotations

import csv
import hashlib
import hmac
import json
import re
import secrets
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List

from dsa_structures import WorkoutRecord

_USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,32}\Z")
_PASSWORD_HASH_ITERATIONS = 600_000
_PASSWORD_SALT_BYTES = 16


class DuplicateUsernameError(ValueError):
    """Raised when a local username is already registered."""


class WorkoutStorage:
    """Reads and writes workout records in a local JSON or CSV file."""

    _FIELDS = ("date", "exercise", "set_number", "load", "reps")

    @staticmethod
    def user_workout_path(data_directory: str | Path, username: str) -> Path:
        """Return a path-safe per-user workout filename."""
        if not isinstance(username, str) or not _USERNAME_PATTERN.fullmatch(username):
            raise ValueError("Username may contain only letters, numbers, underscores, and hyphens.")
        return Path(data_directory) / f"{username.lower()}_workouts.json"

    def __init__(self, filepath: str = "data/workouts.json") -> None:
        self.filepath = Path(filepath)
        if self.filepath.suffix.lower() not in (".json", ".csv"):
            raise ValueError("Workout storage file must use a .json or .csv extension.")

    def load_records(self) -> List[WorkoutRecord]:
        """Load persisted records, returning an empty list when no file exists."""
        if not self.filepath.exists():
            return []

        try:
            if self.filepath.suffix.lower() == ".json":
                with self.filepath.open("r", encoding="utf-8") as file:
                    rows = json.load(file)
                if not isinstance(rows, list):
                    raise ValueError("JSON workout data must be a list of records.")
            else:
                with self.filepath.open("r", encoding="utf-8", newline="") as file:
                    rows = list(csv.DictReader(file))
            return [self._record_from_row(row, line_number) for line_number, row in enumerate(rows, 1)]
        except (OSError, json.JSONDecodeError, TypeError, KeyError, ValueError) as error:
            raise ValueError(f"Could not load workout data from {self.filepath}: {error}") from error

    def save_records(self, records: List[WorkoutRecord]) -> None:
        """Atomically persist all records to the configured local file."""
        self.filepath.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.filepath.with_name(self.filepath.name + ".tmp")
        try:
            if self.filepath.suffix.lower() == ".json":
                with temporary_path.open("w", encoding="utf-8") as file:
                    json.dump([asdict(record) for record in records], file, indent=2, allow_nan=False)
                    file.write("\n")
            else:
                with temporary_path.open("w", encoding="utf-8", newline="") as file:
                    writer = csv.DictWriter(file, fieldnames=self._FIELDS)
                    writer.writeheader()
                    writer.writerows(asdict(record) for record in records)
            temporary_path.replace(self.filepath)
        except (OSError, TypeError, ValueError) as error:
            if temporary_path.exists():
                temporary_path.unlink()
            raise OSError(f"Could not save workout data to {self.filepath}: {error}") from error

    @staticmethod
    def _record_from_row(row: Dict[str, Any], line_number: int) -> WorkoutRecord:
        """Convert one decoded row into the shared workout record model."""
        if not isinstance(row, dict):
            raise ValueError(f"Invalid workout record at row {line_number}: expected an object.")
        try:
            date = row["date"]
            exercise = row["exercise"]
            if not isinstance(date, str) or not isinstance(exercise, str):
                raise TypeError("date and exercise must be strings")
            return WorkoutRecord(
                date=date,
                exercise=exercise,
                set_number=int(row["set_number"]),
                load=float(row["load"]),
                reps=int(row["reps"]),
            )
        except (TypeError, ValueError, KeyError) as error:
            raise ValueError(f"Invalid workout record at row {line_number}: {error}") from error


class UserCredentialStorage:
    """Stores salted password hashes in a local users.json file."""

    def __init__(self, data_directory: str | Path = "data") -> None:
        self.filepath = Path(data_directory) / "users.json"
        self._lock = threading.RLock()

    def create_user(self, username: str, password: str) -> None:
        """Create a user using a random salt and PBKDF2-HMAC-SHA256."""
        if not isinstance(username, str) or not _USERNAME_PATTERN.fullmatch(username):
            raise ValueError("Username may contain only letters, numbers, underscores, and hyphens.")
        normalized_username = username.lower()
        salt = secrets.token_bytes(_PASSWORD_SALT_BYTES)
        password_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            _PASSWORD_HASH_ITERATIONS,
        )
        with self._lock:
            users = self._load_users()
            if normalized_username in users:
                raise DuplicateUsernameError("That username is already registered.")
            users[normalized_username] = {
                "salt": salt.hex(),
                "password_hash": password_hash.hex(),
                "iterations": _PASSWORD_HASH_ITERATIONS,
            }
            self._save_users(users)

    def verify_password(self, username: str, password: str) -> bool:
        """Verify a password using its persisted per-user salt."""
        with self._lock:
            user = self._load_users().get(username.lower())
        if user is None:
            return False
        try:
            salt = bytes.fromhex(user["salt"])
            expected_hash = bytes.fromhex(user["password_hash"])
            iterations = user["iterations"]
            if not isinstance(iterations, int) or iterations <= 0:
                raise ValueError("Invalid password-hash iteration count.")
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Invalid credentials stored for {username}.") from error
        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            iterations,
        )
        return hmac.compare_digest(actual_hash, expected_hash)

    def _load_users(self) -> Dict[str, Dict[str, Any]]:
        if not self.filepath.exists():
            return {}
        try:
            with self.filepath.open("r", encoding="utf-8") as file:
                users = json.load(file)
            if not isinstance(users, dict) or not isinstance(users.get("users"), dict):
                raise ValueError("User data must contain a users object.")
            return users["users"]
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as error:
            raise ValueError(f"Could not load local user credentials: {error}") from error

    def _save_users(self, users: Dict[str, Dict[str, Any]]) -> None:
        self.filepath.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.filepath.with_name(self.filepath.name + ".tmp")
        try:
            with temporary_path.open("w", encoding="utf-8") as file:
                json.dump({"users": users}, file, indent=2)
                file.write("\n")
            temporary_path.replace(self.filepath)
        except (OSError, TypeError, ValueError) as error:
            if temporary_path.exists():
                temporary_path.unlink()
            raise OSError(f"Could not save local user credentials: {error}") from error
