"""One call: raw files -> hourly_clean.csv + model_table.csv (+ merged_hourly_utc.csv).

    python -m data_pipeline.pipeline SITE_5MIN.csv OPEN_METEO.csv [OUT_DIR]

CSV files are written to data/processed/ by default (gitignored - never commit them).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from . import clean as cl
from . import config as C
from . import ingest as ig


def write_csv(df: pd.DataFrame, path: Path) -> None:
    """Write with ts_utc as ISO-8601 'Z' strings (``2023-01-01T01:00:00Z``)."""
    out = df.copy()
    out.index = out.index.strftime("%Y-%m-%dT%H:%M:%SZ")
    out.to_csv(path, index_label=C.INDEX_NAME)


def run(site_csv, weather_csv, out_dir: str | Path = "data/processed") -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    merged = ig.ingest(site_csv, weather_csv)
    hourly = cl.clean(merged)
    model = cl.build_model_table(hourly)
    paths = {name: out / f"{name}.csv" for name in ("merged_hourly_utc", "hourly_clean", "model_table")}
    write_csv(merged, paths["merged_hourly_utc"])
    write_csv(hourly, paths["hourly_clean"])
    write_csv(model, paths["model_table"])
    return {"merged": merged, "hourly": hourly, "model": model, "paths": paths}


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    res = run(*sys.argv[1:4])
    print({k: len(v) for k, v in res.items() if k != "paths"})
