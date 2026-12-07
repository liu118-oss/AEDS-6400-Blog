"""Download the College Scorecard institution file and build the analysis sample.

Run from posts/week-10:  python code/01_get_data.py
The official ZIP (about 24 MB) is cached in data/raw/ and ignored by Git.
The small analysis file data/processed/colleges.csv is committed, so later
scripts also run offline.
"""
import datetime
import hashlib
import json
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

URL = ("https://ed-public-download.scorecard.network/downloads/"
       "Most-Recent-Cohorts-Institution_11022026.zip")
RAW = Path("data/raw")
PROCESSED = Path("data/processed")
ZIP_PATH = RAW / "scorecard_institution.zip"
CSV_NAME = "Most-Recent-Cohorts-Institution.csv"

# Characteristics known when a student chooses a college. Outcomes measured
# after enrollment (completion, debt, repayment, other earnings) are excluded
# so the models cannot "predict" earnings with other versions of the outcome.
NUMERIC = {
    "ADM_RATE": "admission_rate",
    "SAT_AVG": "sat_average",
    "COSTT4_A": "annual_cost",
    "INEXPFTE": "instruction_spending_per_student",
    "AVGFACSAL": "faculty_salary_monthly",
    "PCTPELL": "pell_share",
    "MD_FAMINC": "family_income_median",
    "FIRST_GEN": "first_generation_share",
    "AGE_ENTRY": "average_entry_age",
    "UGDS_WOMEN": "women_share",
    "PPTUG_EF": "part_time_share",
    "UGDS": "undergraduates",
}
# CIP 2-digit fields: computer science, engineering, engineering technology,
# biology, math/statistics, physical sciences.
STEM_FIELDS = ["PCIP11", "PCIP14", "PCIP15", "PCIP26", "PCIP27", "PCIP40"]
FIELDS = {"PCIP52": "business_share", "PCIP51": "health_share",
          "PCIP13": "education_share"}
CONTROL = {1: "Public", 2: "Private nonprofit", 3: "Private for-profit"}


def download():
    RAW.mkdir(parents=True, exist_ok=True)
    if ZIP_PATH.exists():
        print("Using cached", ZIP_PATH)
        return
    print("Downloading", URL)
    urllib.request.urlretrieve(URL, ZIP_PATH)
    digest = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
    manifest = {"url": URL, "file": ZIP_PATH.name, "sha256": digest,
                "downloaded": datetime.date.today().isoformat()}
    (RAW / "source_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def locale_group(code):
    if pd.isna(code):
        return np.nan
    return {1: "City", 2: "Suburb", 3: "Town", 4: "Rural"}[int(code) // 10]


def build_sample():
    usecols = (["UNITID", "INSTNM", "STABBR", "MD_EARN_WNE_P10", "PREDDEG",
                "CURROPER", "DISTANCEONLY", "CONTROL", "REGION", "LOCALE"]
               + list(NUMERIC) + STEM_FIELDS + list(FIELDS))
    with zipfile.ZipFile(ZIP_PATH) as z:
        raw = pd.read_csv(z.open(CSV_NAME), usecols=usecols, low_memory=False,
                          na_values=["PS", "PrivacySuppressed", "NULL"])
    steps = [("All institutions in file", len(raw))]

    df = raw[raw["PREDDEG"] == 3]
    steps.append(("Predominantly award bachelor's degrees", len(df)))
    df = df[(df["CURROPER"] == 1) & (df["DISTANCEONLY"] != 1)]
    steps.append(("Currently operating, not online-only", len(df)))
    df = df[df["MD_EARN_WNE_P10"].notna()]
    steps.append(("Earnings 10 years after entry reported", len(df)))

    out = pd.DataFrame({
        "unitid": df["UNITID"], "name": df["INSTNM"], "state": df["STABBR"],
        "earnings_10yr": df["MD_EARN_WNE_P10"].astype(float),
    })
    for src, name in NUMERIC.items():
        out[name] = df[src].astype(float)
    out["stem_share"] = df[STEM_FIELDS].sum(axis=1, min_count=1)
    for src, name in FIELDS.items():
        out[name] = df[src].astype(float)
    out["control"] = df["CONTROL"].map(CONTROL)
    out["locale"] = df["LOCALE"].map(locale_group)
    out["region"] = df["REGION"].astype("Int64").astype(str)
    out["log_earnings"] = np.log(out["earnings_10yr"])

    assert out["unitid"].is_unique
    assert (out["earnings_10yr"] > 0).all()
    PROCESSED.mkdir(parents=True, exist_ok=True)
    out.to_csv(PROCESSED / "colleges.csv", index=False)
    pd.DataFrame(steps, columns=["step", "institutions"]).to_csv(
        "results/sample_flow.csv", index=False)
    print(pd.DataFrame(steps, columns=["step", "institutions"]).to_string(index=False))


if __name__ == "__main__":
    Path("results").mkdir(exist_ok=True)
    download()
    build_sample()
