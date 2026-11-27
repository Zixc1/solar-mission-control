# Missing, Stale, and Invalid Data Policy

Non-negotiable rule: **missing, stale, or invalid data must never be coerced to `0`, `0%`, or green quiet badges.**
- Missing GOES channels are stored as `float('nan')` in Python and `NULL` in SQLite.
- Unavailable or stale required inputs set component scores and `overall_risk` to `None` (`level = "UNAVAILABLE"`).
- Missing external forecast products yield `available = False`, `level = "UNAVAILABLE"`, `peak_kp = None`, and render `N/A` across text/HTML/PDF/alert outputs.
