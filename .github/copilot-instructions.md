# Gym Performance Tracker — Architecture & DSA Rules

## Module & Dependency Boundaries
- `web.py` and `web/index.html`: Web UI and lightweight HTTP/API backend. The backend routes requests through `tracker.py` and contains no storage or analytics logic.
- `tracker.py`: Single gateway between the web backend and all other modules. Validates inputs, manages local authentication/session state, and coordinates per-user controllers.
- `storage.py`: Local credential and JSON/CSV persistence only.
- `dsa_structures.py`: Custom Hash Index, Segment Tree, and Max-Heap only. MUST NOT import any other project file, and contains NO UI, file I/O, or recommendation logic.
- `analytics.py`: e1RM (Epley: load * (1 + reps / 30)), progression analysis, and PR identification using `dsa_structures.py`.
- `recommendation.py`: Double progression with Epley-based load adjustment for out-of-range reps, using a configurable rep range and weight increment and recommending the latest session's set count.
- `benchmark.py`: Synthetic-only algorithm comparison helpers used by the authenticated demo view and a standalone developer runner; compare approved structures/algorithms at 100, 1,000, and 10,000 records using `time.perf_counter()`, never user workout data.

## Coding Standards
- Python 3 standard library only (`unittest`, `time`, `json`/`csv`, `dataclasses`, `typing`).
- Include type hints, docstrings, and time-complexity notes on DSA methods.
- Do not add out-of-scope features (no ML, external APIs, cloud accounts, diet planning, or workout scheduling).
