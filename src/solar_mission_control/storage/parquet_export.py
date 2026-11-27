"""Optional Parquet export for telemetry tables (graceful fallback if pandas/pyarrow absent)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

from solar_mission_control.storage.database import Database


def export_tables_to_parquet(db: Database, output_dir: str | Path) -> Dict[str, str]:
    """Export core telemetry tables to Parquet if pandas + pyarrow are installed."""
    try:
        import pandas as pd  # type: ignore[import-not-found]
    except ImportError:
        return {"status": "skipped_pandas_unavailable"}

    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    exported: Dict[str, str] = {}
    with db.connect(readonly=True) as conn:
        for table in ("ts_xray", "ts_protons", "ts_solar_wind", "ts_kp", "ts_dst", "ts_forecast_issuance"):
            df = pd.read_sql_query(f"SELECT * FROM {table}", conn)
            target = out_root / f"{table}.parquet"
            try:
                df.to_parquet(target, index=False)
                exported[table] = str(target)
            except Exception:
                csv_target = out_root / f"{table}.csv"
                df.to_csv(csv_target, index=False)
                exported[table] = str(csv_target)
    return exported
