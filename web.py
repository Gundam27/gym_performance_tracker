"""Local web interface for the Gym Performance Tracker."""

from __future__ import annotations

import argparse
import json
import os
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional, cast
from urllib.parse import parse_qs, urlsplit

from storage import DuplicateUsernameError
from tracker import InvalidCredentialsError, LocalTrackerApplication, ProgressionSummary, WorkoutRecord

MAX_REQUEST_BYTES = 64 * 1024
WEB_PAGE = Path(__file__).parent / "web" / "index.html"
SESSION_COOKIE = "gym_tracker_session"


def _record_data(record: WorkoutRecord) -> dict[str, object]:
    """Convert a workout record to its JSON representation."""
    return {
        "date": record.date,
        "exercise": record.exercise,
        "set_number": record.set_number,
        "load": record.load,
        "reps": record.reps,
        "e1rm": record.e1rm,
    }


def _progression_data(summary: Optional[ProgressionSummary]) -> Optional[dict[str, object]]:
    """Convert a progression summary to JSON-safe values."""
    if summary is None:
        return None
    return {
        "session_count": summary.session_count,
        "first_date": summary.first_date,
        "latest_date": summary.latest_date,
        "first_e1rm": summary.first_e1rm,
        "latest_e1rm": summary.latest_e1rm,
        "change": summary.change,
        "percentage_change": summary.percentage_change,
    }


class TrackerHTTPServer(ThreadingHTTPServer):
    """HTTP server that shares the local authentication/controller gateway."""

    daemon_threads = True

    def __init__(self, address: tuple[str, int], application: LocalTrackerApplication) -> None:
        super().__init__(address, TrackerRequestHandler)
        self.application = application


class TrackerRequestHandler(BaseHTTPRequestHandler):
    """Serve the login page and route authenticated requests through the application."""

    @property
    def application(self) -> LocalTrackerApplication:
        return cast(TrackerHTTPServer, self.server).application

    def do_GET(self) -> None:
        """Handle page and read-only API requests."""
        request = urlsplit(self.path)
        query = parse_qs(request.query, keep_blank_values=True)
        if request.path in ("/", "/benchmarks"):
            self._send_page()
            return
        if request.path not in {
            "/api/me",
            "/api/history",
            "/api/analytics",
            "/api/prs",
            "/api/recommendation",
        }:
            self._send_json(404, {"error": "Page or API route not found."})
            return
        try:
            token = self._session_token()
            if request.path == "/api/me":
                self._send_json(200, {"username": self.application.get_username(token)})
                return
            controller = self.application.get_controller(token)
            if request.path == "/api/history":
                records, trend = controller.search_history_with_trend(
                    self._query_value(query, "exercise"),
                    self._query_value(query, "start_date"),
                    self._query_value(query, "end_date"),
                )
                self._send_json(
                    200,
                    {
                        "records": [_record_data(record) for record in (records or [])],
                        "trend": list(trend or []),
                    },
                )
            elif request.path == "/api/analytics":
                exercise = self._query_value(query, "exercise")
                summary = controller.get_progression(exercise)
                response: dict[str, object] = {
                    "progression": _progression_data(summary),
                    "range_best_e1rm": None,
                }
                start_date = self._query_value(query, "start_date")
                end_date = self._query_value(query, "end_date")
                if start_date is not None and end_date is not None:
                    response["range_best_e1rm"] = controller.get_range_best_e1rm(
                        exercise, start_date, end_date
                    )
                self._send_json(200, response)
            elif request.path == "/api/prs":
                records = controller.get_top_prs(
                    self._query_value(query, "exercise")
                )
                self._send_json(200, {"records": [_record_data(record) for record in records]})
            elif request.path == "/api/recommendation":
                load, sets, reps, explanation = controller.recommend_next_session(
                    self._query_value(query, "exercise"),
                    self._query_value(query, "rep_range"),
                )
                self._send_json(
                    200,
                    {"load": load, "sets": sets, "reps": reps, "explanation": explanation},
                )
        except PermissionError as error:
            self._send_json(401, {"error": str(error)})
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
        except OSError as error:
            self._send_json(500, {"error": str(error)})

    def do_POST(self) -> None:
        """Handle authentication and validated workout logging requests."""
        path = urlsplit(self.path).path
        if path in ("/api/register", "/api/login"):
            self._handle_authentication(path)
            return
        if path == "/api/logout":
            self.application.logout(self._session_token())
            self._send_json(
                200,
                {"message": "Logged out."},
                {
                    "Set-Cookie": (
                        f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
                    )
                },
            )
            return
        if path == "/api/benchmarks":
            try:
                payload = self._read_json()
                result = self.application.run_algorithm_comparison(
                    self._session_token(),
                    payload.get("dataset_size"),
                    payload.get("task"),
                )
                self._send_json(200, result)
            except PermissionError as error:
                self._send_json(401, {"error": str(error)})
            except ValueError as error:
                self._send_json(400, {"error": str(error)})
            except OSError as error:
                self._send_json(500, {"error": str(error)})
            return
        if path != "/api/workouts":
            self._send_json(404, {"error": "Page or API route not found."})
            return
        try:
            controller = self.application.get_controller(self._session_token())
            payload = self._read_json()
            record = controller.log_set(
                payload.get("date"),
                payload.get("exercise"),
                payload.get("set_number"),
                payload.get("load"),
                payload.get("reps"),
                payload.get("rep_range"),
            )
            self._send_json(201, {"record": _record_data(record)})
        except PermissionError as error:
            self._send_json(401, {"error": str(error)})
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
        except OSError as error:
            self._send_json(500, {"error": str(error)})

    def _handle_authentication(self, path: str) -> None:
        try:
            payload = self._read_json()
            if path == "/api/register":
                token, username = self.application.register(
                    payload.get("username"), payload.get("password")
                )
                status = 201
            else:
                token, username = self.application.login(
                    payload.get("username"), payload.get("password")
                )
                status = 200
            self._send_json(
                status,
                {"username": username},
                {
                    "Set-Cookie": (
                        f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict"
                    )
                },
            )
        except DuplicateUsernameError as error:
            self._send_json(409, {"error": str(error)})
        except InvalidCredentialsError as error:
            self._send_json(401, {"error": str(error)})
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
        except OSError as error:
            self._send_json(500, {"error": str(error)})

    def _session_token(self) -> Optional[str]:
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        cookie = cookies.get(SESSION_COOKIE)
        return None if cookie is None else cookie.value

    @staticmethod
    def _query_value(query: dict[str, list[str]], name: str) -> Optional[str]:
        values = query.get(name)
        return None if values is None else values[0]

    def _read_json(self) -> dict[str, object]:
        """Read a bounded JSON object from the request body."""
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Content-Length must be a valid integer.") from error
        if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
            raise ValueError(f"Request body must be between 1 and {MAX_REQUEST_BYTES} bytes.")
        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValueError("Request body must contain valid JSON.") from error
        if not isinstance(payload, dict):
            raise ValueError("Request body must be a JSON object.")
        return payload

    def _send_page(self) -> None:
        """Serve the bundled HTML interface."""
        try:
            content = WEB_PAGE.read_bytes()
        except OSError as error:
            self._send_json(500, {"error": f"Could not load web interface: {error}"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_json(
        self, status: int, data: object, extra_headers: Optional[dict[str, str]] = None
    ) -> None:
        """Write a JSON response with an explicit HTTP status."""
        content = json.dumps(data, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        """Keep normal request logging concise and visible in the server terminal."""
        super().log_message(format, *args)


def create_server(
    port: int = 8000, data_directory: str = "data"
) -> TrackerHTTPServer:
    """Create the all-interface server and its local account/session gateway."""
    return TrackerHTTPServer(
        ("0.0.0.0", port),
        LocalTrackerApplication(data_directory),
    )


def main() -> None:
    """Start the local website on all network interfaces."""
    parser = argparse.ArgumentParser(description="Run the local Gym Performance Tracker website.")
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", 8000)),
        help="HTTP port (default: PORT environment variable or 8000)",
    )
    parser.add_argument("--data-dir", default="data", help="Local account/workout directory")
    arguments = parser.parse_args()
    server = create_server(arguments.port, arguments.data_dir)
    print(
        f"Gym Performance Tracker listening on 0.0.0.0:{server.server_port} "
        "(all network interfaces)."
    )
    print(f"Open http://127.0.0.1:{server.server_port} on this computer.")
    print("For other devices, use this computer's network IP address and the same port.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Gym Performance Tracker.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
