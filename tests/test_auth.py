"""Unit tests for local accounts, sessions, and per-user tracker isolation."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from storage import DuplicateUsernameError
from tracker import InvalidCredentialsError, LocalTrackerApplication


class TestLocalTrackerAuthentication(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.data_directory = Path(self.temporary_directory.name)
        self.application = LocalTrackerApplication(self.data_directory)

    def test_registration_persists_salted_hash_not_plain_password(self) -> None:
        token, username = self.application.register("Alice_1", "correct horse battery")

        self.assertTrue(token)
        self.assertEqual(username, "alice_1")
        credential_file = self.data_directory / "users.json"
        stored_text = credential_file.read_text(encoding="utf-8")
        self.assertNotIn("correct horse battery", stored_text)
        account = json.loads(stored_text)["users"]["alice_1"]
        self.assertEqual(len(bytes.fromhex(account["salt"])), 16)
        self.assertNotEqual(account["password_hash"], "correct horse battery")
        self.assertEqual(account["iterations"], 600_000)

    def test_duplicate_usernames_are_case_insensitive(self) -> None:
        self.application.register("Alice", "password")

        with self.assertRaises(DuplicateUsernameError):
            self.application.register("ALICE", "another password")

    def test_login_success_and_invalid_credentials(self) -> None:
        self.application.register("alice", "password")
        token, username = self.application.login("ALICE", "password")

        self.assertEqual(username, "alice")
        self.assertEqual(self.application.get_username(token), "alice")
        with self.assertRaises(InvalidCredentialsError):
            self.application.login("alice", "wrong password")
        with self.assertRaises(InvalidCredentialsError):
            self.application.login("unknown", "password")

    def test_blank_and_unsafe_credentials_are_rejected(self) -> None:
        for username, password in [
            ("", "password"),
            ("   ", "password"),
            ("../alice", "password"),
            ("alice", ""),
            ("alice", "   "),
        ]:
            with self.subTest(username=username, password=password):
                with self.assertRaises(ValueError):
                    self.application.register(username, password)

        with self.assertRaises(ValueError):
            self.application.login("", "password")
        with self.assertRaises(ValueError):
            self.application.login("alice", "")

        self.assertFalse((self.data_directory / "users.json").exists())

    def test_user_data_is_isolated_across_logout_and_switch(self) -> None:
        alice_token, _ = self.application.register("alice", "alice password")
        alice_controller = self.application.get_controller(alice_token)
        saved = alice_controller.log_set(
            date.today().isoformat(), "Bench Press", 1, 50, 8
        )

        bob_token, _ = self.application.register("bob", "bob password")
        bob_controller = self.application.get_controller(bob_token)
        self.assertEqual(bob_controller.search_history("Bench Press"), [])
        accounts = json.loads(
            (self.data_directory / "users.json").read_text(encoding="utf-8")
        )["users"]
        self.assertNotEqual(accounts["alice"]["salt"], accounts["bob"]["salt"])
        bob_controller.log_set(date.today().isoformat(), "Squat", 1, 80, 8)
        self.assertEqual(alice_controller.search_history("Bench Press"), [saved])

        self.application.logout(alice_token)
        with self.assertRaises(PermissionError):
            self.application.get_controller(alice_token)

        next_alice_token, _ = self.application.login("alice", "alice password")
        reloaded_alice = self.application.get_controller(next_alice_token)
        self.assertEqual(reloaded_alice.search_history("Bench Press"), [saved])
        self.assertEqual(reloaded_alice.search_history("Squat"), [])

        self.assertTrue((self.data_directory / "alice_workouts.json").exists())
        self.assertTrue((self.data_directory / "bob_workouts.json").exists())


if __name__ == "__main__":
    unittest.main()
