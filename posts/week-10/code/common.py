"""Shared settings: features, sample split and model pipelines."""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Lasso
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEED = 20261206
TARGET = "log_earnings"
NUMERIC = [
    "admission_rate", "sat_average", "annual_cost", "log_instruction_spending",
    "faculty_salary_monthly", "pell_share", "log_family_income",
    "first_generation_share", "average_entry_age", "women_share",
    "part_time_share", "log_undergraduates", "stem_share", "business_share",
    "health_share", "education_share",
]
CATEGORICAL = ["control", "locale", "region"]
FEATURES = NUMERIC + CATEGORICAL

LABELS = {
    "admission_rate": "Admission rate", "sat_average": "Average SAT",
    "annual_cost": "Annual cost of attendance",
    "log_instruction_spending": "Instruction spending per student",
    "faculty_salary_monthly": "Faculty salary",
    "pell_share": "Share receiving Pell grants",
    "log_family_income": "Students' median family income",
    "first_generation_share": "First-generation share",
    "average_entry_age": "Average age at entry", "women_share": "Share women",
    "part_time_share": "Part-time share", "log_undergraduates": "Undergraduate enrollment",
    "stem_share": "STEM degree share", "business_share": "Business degree share",
    "health_share": "Health degree share", "education_share": "Education degree share",
    "control": "Public / private", "locale": "City, suburb, town or rural",
    "region": "Census region",
}


def load_data(path="data/processed/colleges.csv"):
    df = pd.read_csv(path, dtype={"region": str})
    # Log scales for skewed dollar and size variables. A handful of colleges
    # report zero, which is not a usable value; treat it as missing.
    def safe_log(x):
        return np.log(x.where(x > 0))
    df["log_instruction_spending"] = safe_log(df["instruction_spending_per_student"])
    df["log_family_income"] = safe_log(df["family_income_median"])
    df["log_undergraduates"] = safe_log(df["undergraduates"])
    return df


def split(df):
    """One fixed 80/20 split. The test set is used once, after tuning."""
    return train_test_split(df, test_size=0.2, random_state=SEED)


def _onehot():
    return OneHotEncoder(handle_unknown="ignore", sparse_output=False)


def make_models():
    """Pipelines and their hyperparameter grids, tuned by 5-fold CV on training data."""
    # Lasso and random forest need complete inputs: median imputation plus
    # indicators that record which values were missing (e.g. test-optional SAT).
    impute = ColumnTransformer([
        ("num", SimpleImputer(strategy="median", add_indicator=True), NUMERIC),
        ("cat", _onehot(), CATEGORICAL),
    ])
    # Gradient boosting handles missing numeric values natively.
    native = ColumnTransformer([
        ("num", "passthrough", NUMERIC),
        ("cat", _onehot(), CATEGORICAL),
    ])
    return {
        "Benchmark (average)": (
            Pipeline([("prep", native), ("model", DummyRegressor(strategy="mean"))]),
            {},
        ),
        "Lasso": (
            Pipeline([("prep", impute), ("scale", StandardScaler()),
                      ("model", Lasso(max_iter=50_000))]),
            {"model__alpha": np.logspace(-4, -0.5, 15)},
        ),
        "Random forest": (
            Pipeline([("prep", impute),
                      ("model", RandomForestRegressor(n_estimators=500, random_state=SEED,
                                                      n_jobs=-1))]),
            {"model__max_features": [0.33, 0.5, 1.0],
             "model__min_samples_leaf": [1, 5, 10]},
        ),
        "Gradient boosting": (
            Pipeline([("prep", native),
                      ("model", HistGradientBoostingRegressor(random_state=SEED))]),
            {"model__learning_rate": [0.01, 0.03, 0.1],
             "model__max_iter": [300, 600, 1200],
             "model__max_leaf_nodes": [4, 7, 15],
             "model__min_samples_leaf": [10, 30]},
        ),
    }
