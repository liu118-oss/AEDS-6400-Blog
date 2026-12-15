"""Download the data and build the monthly file used by the VAR.

Run from posts/week-11:  python code/01_get_data.py
Sources (no account or API key needed):
  - FRED: industrial production, CPI, core CPI, commodity prices, 2-year Treasury yield,
    federal funds rate (used only to date the 2022 hikes).
  - San Francisco Fed: Bauer-Swanson monetary policy surprises.
Downloaded files are saved in data/raw/ and reused on later runs.
"""
import datetime
import hashlib
import json
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path("data/raw")
PROCESSED = Path("data/processed")
FRED = {"INDPRO": "Industrial production index",
        "CPIAUCSL": "Consumer price index, all items",
        "CPILFESL": "Core CPI (excluding food and energy)",
        "PPIACO": "Producer price index, all commodities",
        "GS2": "2-year Treasury yield (%)",
        "FEDFUNDS": "Effective federal funds rate (%)"}
SURPRISE_URL = ("https://www.frbsf.org/wp-content/uploads/"
                "monetary-policy-surprises-data.xlsx")
START, END = "1988-02-01", "2019-12-01"   # surprises start in 1988; stop before COVID


def fetch(url, path):
    if path.exists():
        return
    # FRED serves Python's default client; the SF Fed site expects a browser-style one.
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh)"} if "frbsf" in url else {}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        path.write_bytes(r.read())


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    files = {f"{s}.csv": f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}"
             for s in FRED}
    files["monetary_policy_surprises.xlsx"] = SURPRISE_URL
    manifest_path = RAW / "source_manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for name, url in files.items():
        path = RAW / name
        if not path.exists():
            fetch(url, path)
            manifest[name] = {"url": url, "downloaded": datetime.date.today().isoformat(),
                              "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    def fred(series):
        return pd.read_csv(RAW / f"{series}.csv", parse_dates=[0], index_col=0).iloc[:, 0]

    s = pd.read_excel(RAW / "monetary_policy_surprises.xlsx", "Monthly (update 2023)")
    s.index = pd.to_datetime(dict(year=s["Year"], month=s["Month"], day=1))

    # Logs are multiplied by 100, so a change of 1 means about 1 percent.
    # Each model in 02_estimate.py picks its variables (and order) from this file.
    data = pd.DataFrame({
        "surprise": s["MPS_ORTH"],                 # orthogonalized surprise, percentage points
        "ip": 100 * np.log(fred("INDPRO")),
        "cpi": 100 * np.log(fred("CPIAUCSL")),
        "core_cpi": 100 * np.log(fred("CPILFESL")),
        "commodities": 100 * np.log(fred("PPIACO")),
        "yield_2y": fred("GS2"),
    }).loc[START:END]
    assert data.notna().all().all(), "missing values in the estimation sample"
    assert len(data) == 383
    data.index.name = "date"
    data.to_csv(PROCESSED / "var_data.csv")

    # Monthly series after 2019 for the 2022 comparison (not used in estimation).
    recent = pd.DataFrame({"cpi_inflation_12m": 100 * fred("CPIAUCSL").pct_change(12, fill_method=None),
                           "core_inflation_12m": 100 * fred("CPILFESL").pct_change(12, fill_method=None),
                           "fed_funds": fred("FEDFUNDS"),
                           "yield_2y": fred("GS2")}).loc["2021-01-01":"2024-12-01"]
    recent.index.name = "date"
    recent.to_csv(PROCESSED / "recent_2021_2024.csv")
    print(data.describe().round(2).to_string())


if __name__ == "__main__":
    main()
