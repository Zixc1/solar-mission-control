"""Module execution entrypoint (`python -m solar_mission_control`)."""

from __future__ import annotations

import sys

from solar_mission_control.cli.main import main

if __name__ == "__main__":
    sys.exit(main())
