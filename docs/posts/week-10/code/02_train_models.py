"""Tune each model with 5-fold CV on the training set, then evaluate once on the test set.

Run from posts/week-10:  python code/02_train_models.py
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import GridSearchCV, KFold

from common import FEATURES, SEED, TARGET, load_data, make_models, split

RESULTS = Path("results")
MODELS = RESULTS / "models"
MODELS.mkdir(parents=True, exist_ok=True)

df = load_data()
train, test = split(df)
X_train, y_train = train[FEATURES], train[TARGET]
X_test, y_test = test[FEATURES], test[TARGET]
cv = KFold(n_splits=5, shuffle=True, random_state=SEED)


def scores(y_log, pred_log):
    """Out-of-sample errors. RMSE is in log points (about percent);
    MAE converts both sides back to dollars."""
    err = pred_log - y_log
    return {
        "rmse_log": np.sqrt(np.mean(err ** 2)),
        "mae_dollars": np.mean(np.abs(np.exp(pred_log) - np.exp(y_log))),
        "r2": 1 - np.sum(err ** 2) / np.sum((y_log - y_log.mean()) ** 2),
    }


rows, cv_tables, preds = [], [], {"unitid": test["unitid"].values,
                                  "name": test["name"].values,
                                  "actual_log": y_test.values}
for name, (pipe, grid) in make_models().items():
    search = GridSearchCV(pipe, grid or {"model__strategy": ["mean"]}, cv=cv,
                          scoring="neg_root_mean_squared_error", n_jobs=-1,
                          return_train_score=True)
    search.fit(X_train, y_train)  # only training data enter tuning
    best = search.best_index_
    res = pd.DataFrame(search.cv_results_)
    res.insert(0, "model", name)
    cv_tables.append(res[["model", "params", "mean_test_score", "std_test_score",
                          "mean_train_score", "rank_test_score"]])
    pred = search.best_estimator_.predict(X_test)
    preds[name] = pred
    rows.append({"model": name,
                 "best_params": {k.replace("model__", ""): v
                                 for k, v in search.best_params_.items()},
                 "cv_rmse_log": -res.loc[best, "mean_test_score"],
                 "cv_rmse_sd": res.loc[best, "std_test_score"],
                 "train_rmse_log": -res.loc[best, "mean_train_score"],
                 **{f"test_{k}": v for k, v in scores(y_test.values, pred).items()}})
    joblib.dump(search.best_estimator_, MODELS / f"{name.split()[0].lower()}.joblib")
    print(f"{name:20s} CV RMSE {rows[-1]['cv_rmse_log']:.4f}  test RMSE {rows[-1]['test_rmse_log']:.4f}")

comparison = pd.DataFrame(rows)
comparison.to_csv(RESULTS / "model_comparison.csv", index=False)
pd.concat(cv_tables).to_csv(RESULTS / "cv_results.csv", index=False)
pred_df = pd.DataFrame(preds)
pred_df.to_csv(RESULTS / "test_predictions.csv", index=False)

# Paired bootstrap of the test set: is the gap between two models larger than
# what resampling the same 354 colleges would produce?
rng = np.random.default_rng(SEED)
y = pred_df["actual_log"].to_numpy()
draws = rng.integers(0, len(y), size=(2000, len(y)))


def rmse_gap_interval(a, b):
    ea, eb = (pred_df[a].to_numpy() - y) ** 2, (pred_df[b].to_numpy() - y) ** 2
    gaps = np.sqrt(ea[draws].mean(1)) - np.sqrt(eb[draws].mean(1))
    return np.percentile(gaps, [2.5, 97.5])


pairs = [("Gradient boosting", "Lasso"), ("Gradient boosting", "Random forest"),
         ("Random forest", "Lasso"), ("Lasso", "Benchmark (average)")]
gap_rows = []
for a, b in pairs:
    lo, hi = rmse_gap_interval(a, b)
    point = (comparison.set_index("model").loc[a, "test_rmse_log"]
             - comparison.set_index("model").loc[b, "test_rmse_log"])
    gap_rows.append({"model_a": a, "model_b": b, "rmse_gap": point,
                     "lower95": lo, "upper95": hi})
pd.DataFrame(gap_rows).to_csv(RESULTS / "test_rmse_gaps.csv", index=False)
pd.DataFrame({"set": ["train", "test"], "colleges": [len(train), len(test)]}).to_csv(
    RESULTS / "split_sizes.csv", index=False)
print(pd.DataFrame(gap_rows).round(4).to_string(index=False))
