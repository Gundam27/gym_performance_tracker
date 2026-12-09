# Gym Performance Tracker

COMP50065 Data Structures & Algorithms Project.

## Project Structure
- `web.py` — dependency-free local HTTP server and API; routes requests through the controller.
- `web/index.html` — responsive tracker UI and a separate Algorithm Comparison view.
- `tracker.py` — validates inputs and coordinates local authentication, sessions, per-user controllers, indexes, analytics, recommendations, and authenticated benchmark requests.
- `storage.py` — stores salted password hashes and loads/atomically saves workout records in local JSON or CSV files.
- `dsa_structures.py` — Exercise/date hash indexes, per-exercise session-best segment trees, and a max-heap.
- `analytics.py` — Epley e1RM, progression summaries, date-range bests, and top-k PR rankings.
- `recommendation.py` — Configurable conservative greedy rep/load progression rule.
- `benchmark.py` — Synthetic-data comparisons for the demo view and standalone benchmark runner; it never reads user workout data.
- `tests/` — Unit tests (`unittest`)
- `data/` — Local workout log storage

Per-user workout files are stored as `data/<username>_workouts.json`. Dates use `YYYY-MM-DD` and cannot be in the future; load is in kg, and reps and set numbers must be positive.
The target rep range defaults to 8-12 and can be overridden per exercise in the workout or recommendation form using `min-max` format (for example, `5-8`). Recommendations use only the latest workout dated today or earlier and suggest the same number of sets logged in that session. They add 2.5 kg when every set reaches the range maximum, otherwise progress reps while keeping the session's highest load. A set at least two reps below the minimum or above the maximum triggers an Epley-based load adjustment, rounded down to the configured weight increment. Future-dated records are ignored.

## Local accounts

The website shows login and registration before the tracker. Registering signs you in automatically. Usernames are case-insensitive, 1-32 characters, and may contain letters, numbers, underscores, and hyphens; passwords must not be blank. Credentials are stored in `data/users.json` as random-salt PBKDF2-HMAC-SHA256 hashes, never as plain text. Each account's workout data is stored separately in `data/<username>_workouts.json`; logging out invalidates the local session and removes that user's in-memory controller when no other session uses it.

Existing records in `data/workouts.json` are left untouched and are not automatically assigned to a new account. The application stores account and session data locally and does not use external services.

## Install and start locally

1. Install Python 3.10 or later if it is not already available.
2. From the project folder, optionally create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. No third-party packages are required; the backend and tests use the Python standard library.
4. Start the website with `.\start.bat` (or `python web.py`).
5. Open [http://127.0.0.1:8000](http://127.0.0.1:8000), register or log in, then choose **Algorithm Comparison** in the top navigation. Stop the server with `Ctrl+C`.

The server binds to `0.0.0.0` (all network interfaces). Use `127.0.0.1` on this computer, or this computer's network IP address from another device on a trusted network. Do not expose this local application to untrusted or public networks.

The default port is read from the `PORT` environment variable, falling back to `8000`; an explicit `--port` argument takes precedence. To select a different port or local data directory, run:

```powershell
python web.py --port 8080 --data-dir data
```

## Website API routes

- `GET /` — serves the workout tracker page.
- `POST /api/register`, `POST /api/login`, and `POST /api/logout` — create an account, authenticate, and end the local session.
- `GET /api/me` — returns the signed-in username.
- `POST /api/workouts` — validates and saves a set.
- `GET /api/history?exercise=...&start_date=...&end_date=...` — searches by exercise and optional inclusive dates.
- `GET /api/analytics?exercise=...&start_date=...&end_date=...` — progression summary and optional range-best e1RM.
- `GET /api/prs?exercise=...` — top five e1RM personal records.
- `GET /api/recommendation?exercise=...&rep_range=...` — next-session load, sets, and reps target; `rep_range` is optional and defaults to `8-12`.
- `POST /api/benchmarks` — authenticated synthetic algorithm comparison; JSON body accepts `dataset_size` (`100`, `1000`, `10000`, or `"all"`) and `task` (`lookup`, `ranking`, `range`, or `all`).

All workout APIs require a valid login session. Workout operations call `tracker.py`; invalid input returns HTTP 400 with a JSON `error` message. Range-best e1RM is returned when both `start_date` and `end_date` are provided.

## Run tests

```powershell
python -m unittest discover -s tests
```

## Run the benchmark

```powershell
python benchmark.py
```

The benchmark verifies matching outputs before reporting average timings for 100, 1,000, and 10,000 synthetic records across twelve exercises. It compares the exercise hash index with a linear scan; a binary max-heap, Merge Sort, Quick Sort, and Insertion Sort for ranking; and the segment tree with a linear range scan. The comparison endpoint uses the same helpers as `python benchmark.py`; neither path accesses saved workout data.
"# gym_performance_tracker" 
