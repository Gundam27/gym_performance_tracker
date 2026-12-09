"""Unit tests for local web routes and controller-backed validation."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

from web import TrackerHTTPServer, create_server


class TestTrackerWebServer(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.server: TrackerHTTPServer = create_server(0, self.temporary_directory.name)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.opener = build_opener(HTTPCookieProcessor())
        status, _ = self._post_json(
            {"username": "web_user", "password": "test-password"},
            "/api/register",
        )
        self.assertEqual(status, 201)

    def _get_json(self, path: str, opener=None) -> dict[str, object]:
        with (opener or self.opener).open(self.base_url + path) as response:
            return json.loads(response.read())

    def _post_json(
        self, payload: object, path: str = "/api/workouts", opener=None
    ) -> tuple[int, dict[str, object]]:
        request = Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with (opener or self.opener).open(request) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    def test_page_and_all_core_routes(self) -> None:
        with urlopen(self.base_url + "/") as response:
            self.assertEqual(response.status, 200)
            page = response.read()
            self.assertIn(b"Gym Performance Tracker", page)
            self.assertIn(b"Log in", page)
            self.assertIn(b"Target Rep Range", page)
            self.assertIn(b"8-12 (default)", page)
            self.assertIn(b"Algorithm Comparison", page)

        with urlopen(self.base_url + "/benchmarks") as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"Run Comparison", response.read())

        status, saved = self._post_json(
            {
                "date": "2026-11-26",
                "exercise": "Bench Press",
                "set_number": "1",
                "load": "100",
                "reps": "8",
            }
        )
        self.assertEqual(status, 201)
        record = saved["record"]
        self.assertEqual(record["e1rm"], 100 * (1 + 8 / 30))

        history = self._get_json("/api/history?exercise=Bench%20Press")
        self.assertEqual(len(history["records"]), 1)
        self.assertEqual(
            history["trend"][0]["date"],
            "2026-11-26",
        )
        self.assertAlmostEqual(
            history["trend"][0]["best_e1rm"],
            100 * (1 + 8 / 30),
        )

        analytics = self._get_json(
            "/api/analytics?exercise=Bench%20Press&start_date=2025-01-01&end_date=2025-12-31"
        )
        self.assertEqual(analytics["progression"]["session_count"], 1)
        self.assertIsNone(analytics["range_best_e1rm"])
        partial_range = self._get_json(
            "/api/analytics?exercise=Bench%20Press&start_date=2025-01-01"
        )
        self.assertIsNone(partial_range["range_best_e1rm"])

        ranking = self._get_json("/api/prs?exercise=Bench%20Press")
        self.assertEqual(ranking["records"], history["records"])

        recommendation = self._get_json("/api/recommendation?exercise=Bench%20Press")
        self.assertEqual(
            (recommendation["load"], recommendation["sets"], recommendation["reps"]),
            (100.0, 1, 9),
        )
        self.assertEqual(
            set(record),
            {"date", "exercise", "set_number", "load", "reps", "e1rm"},
        )

    def test_api_requires_login(self) -> None:
        unauthenticated = build_opener()
        with self.assertRaises(HTTPError) as context:
            self._get_json("/api/history?exercise=Squat", unauthenticated)
        self.assertEqual(context.exception.code, 401)
        status, response = self._post_json(
            {
                "date": "2026-12-03",
                "exercise": "Squat",
                "set_number": 1,
                "load": 80,
                "reps": 8,
            },
            opener=unauthenticated,
        )
        self.assertEqual(status, 401)
        self.assertIn("log in", response["error"].lower())

    def test_history_trend_respects_the_requested_date_range(self) -> None:
        for date, set_number, load in [
            ("2026-01-01", 1, 50),
            ("2026-02-01", 1, 60),
            ("2026-02-01", 2, 65),
        ]:
            status, _ = self._post_json(
                {
                    "date": date,
                    "exercise": "Bench Press",
                    "set_number": set_number,
                    "load": load,
                    "reps": 8,
                }
            )
            self.assertEqual(status, 201)

        history = self._get_json(
            "/api/history?exercise=Bench%20Press"
            "&start_date=2026-02-01&end_date=2026-02-01"
        )
        self.assertEqual(len(history["records"]), 2)
        self.assertEqual(len(history["trend"]), 1)
        self.assertEqual(history["trend"][0]["date"], "2026-02-01")
        self.assertAlmostEqual(
            history["trend"][0]["best_e1rm"],
            65 * (1 + 8 / 30),
        )

    def test_benchmark_api_requires_login_and_returns_verified_results(self) -> None:
        unauthenticated = build_opener()
        status, response = self._post_json(
            {"dataset_size": 100, "task": "lookup"},
            "/api/benchmarks",
            opener=unauthenticated,
        )
        self.assertEqual(status, 401)
        self.assertIn("log in", response["error"].lower())

        status, result = self._post_json(
            {"dataset_size": 100, "task": "all"},
            "/api/benchmarks",
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(result["datasets"]), 1)
        rows = result["datasets"][0]["rows"]
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(row["correct"] for row in rows))

        status, error = self._post_json(
            {"dataset_size": 500, "task": "lookup"},
            "/api/benchmarks",
        )
        self.assertEqual(status, 400)
        self.assertIn("dataset size", error["error"].lower())

    def test_registration_login_and_logout_routes(self) -> None:
        duplicate_status, duplicate = self._post_json(
            {"username": "WEB_USER", "password": "another-password"},
            "/api/register",
        )
        self.assertEqual(duplicate_status, 409)
        self.assertIn("already registered", duplicate["error"])

        logout_status, _ = self._post_json({}, "/api/logout")
        self.assertEqual(logout_status, 200)
        with self.assertRaises(HTTPError) as context:
            self._get_json("/api/history?exercise=Squat")
        self.assertEqual(context.exception.code, 401)

        wrong_status, wrong = self._post_json(
            {"username": "web_user", "password": "wrong-password"},
            "/api/login",
        )
        self.assertEqual(wrong_status, 401)
        self.assertIn("Invalid username or password", wrong["error"])

        login_status, login = self._post_json(
            {"username": "web_user", "password": "test-password"},
            "/api/login",
        )
        self.assertEqual(login_status, 200)
        self.assertEqual(login["username"], "web_user")
        self.assertEqual(self._get_json("/api/me")["username"], "web_user")

    def test_recommendation_uses_latest_session_set_count_and_adjusted_load(self) -> None:
        workout_date = "2026-12-03"
        for set_number in range(1, 4):
            status, _ = self._post_json(
                {
                    "date": workout_date,
                    "exercise": "Bench Press",
                    "set_number": set_number,
                    "load": 40,
                    "reps": 6,
                }
            )
            self.assertEqual(status, 201)

        recommendation = self._get_json(
            "/api/recommendation?exercise=Bench%20Press"
        )

        self.assertEqual(
            (recommendation["sets"], recommendation["reps"], recommendation["load"]),
            (3, 8, 37.5),
        )

        short_range = self._get_json(
            "/api/recommendation?exercise=Bench%20Press&rep_range=5-8"
        )
        self.assertEqual(
            (short_range["sets"], short_range["reps"], short_range["load"]),
            (3, 7, 40.0),
        )
        wide_range = self._get_json(
            "/api/recommendation?exercise=Bench%20Press&rep_range=10-15"
        )
        self.assertEqual(
            (wide_range["sets"], wide_range["reps"], wide_range["load"]),
            (3, 10, 35.0),
        )

    def test_invalid_or_missing_fields_are_rejected_by_controller(self) -> None:
        base = {
            "date": "2026-11-26",
            "exercise": "Bench Press",
            "set_number": 1,
            "load": 100,
            "reps": 5,
        }
        invalid_payloads = [
            {},
            {**base, "date": ""},
            {**base, "exercise": ""},
            {**base, "load": "heavy"},
            {**base, "load": 0},
            {**base, "load": -1},
            {**base, "reps": 0},
            {**base, "reps": -1},
            {**base, "rep_range": "12-8"},
            {**base, "rep_range": "0-5"},
            {**base, "rep_range": "not-a-range"},
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                status, response = self._post_json(payload)
                self.assertEqual(status, 400)
                self.assertTrue(response["error"])
        self.assertFalse(
            (Path(self.temporary_directory.name) / "web_user_workouts.json").exists()
        )
        with self.assertRaises(HTTPError) as context:
            self.opener.open(
                self.base_url
                + "/api/recommendation?exercise=Bench%20Press&rep_range=12-8"
            )
        self.assertEqual(context.exception.code, 400)

    def test_empty_history_and_recommendation_error(self) -> None:
        empty_history = self._get_json("/api/history?exercise=Squat")
        self.assertEqual(empty_history["records"], [])
        self.assertEqual(empty_history["trend"], [])
        self.assertIsNone(
            self._get_json("/api/analytics?exercise=Squat")["progression"]
        )
        with self.assertRaises(HTTPError) as context:
            self.opener.open(self.base_url + "/api/recommendation?exercise=Squat")
        self.assertEqual(context.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
