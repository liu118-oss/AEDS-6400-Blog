"""Interpret the tuned models and write the article's figures and numbers.

Run from posts/week-10 after 02_train_models.py:  python code/03_interpret_and_plot.py
"""
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

from common import FEATURES, LABELS, SEED, TARGET, load_data, split

RESULTS = Path("results")
plt.rcParams.update({"font.size": 11, "axes.spines.top": False,
                     "axes.spines.right": False})
BLUE, GREY, RED = "#2b5c8a", "#a7b4c2", "#b24a3b"

df = load_data()
train, test = split(df)
comparison = pd.read_csv(RESULTS / "model_comparison.csv").set_index("model")
gaps = pd.read_csv(RESULTS / "test_rmse_gaps.csv")
models = {"Lasso": joblib.load(RESULTS / "models/lasso.joblib"),
          "Gradient boosting": joblib.load(RESULTS / "models/gradient.joblib")}

# The final model is chosen by cross-validated error on the training data,
# never by test error, so the test set stays an honest final check.
chosen = comparison.drop("Benchmark (average)")["cv_rmse_log"].idxmin()

# ---- Figure 1: out-of-sample error by model -------------------------------
order = ["Benchmark (average)", "Lasso", "Random forest", "Gradient boosting"]
fig, ax = plt.subplots(figsize=(8, 3.8))
test_err = 100 * comparison.loc[order, "test_rmse_log"]
cv_err = 100 * comparison.loc[order, "cv_rmse_log"]
colors = [GREY, BLUE, BLUE, RED if chosen == "Gradient boosting" else BLUE]
ax.barh(order, test_err, color=colors, height=0.6)
ax.add_artist(plt.Rectangle((0, 0), 0, 0, color=BLUE, label=f"Test set ({len(test)} colleges)"))
ax.scatter(cv_err, order, color="black", zorder=3, s=25,
           label="Cross-validation on training set")
for y, (v, cv_v) in enumerate(zip(test_err, cv_err)):
    ax.text(max(v, cv_v) + 0.6, y, f"{v:.1f}", va="center")
ax.invert_yaxis()
ax.set_xlabel("Typical prediction error (RMSE in log points, roughly %)")
ax.set_title("Every model beats the average, and trees beat Lasso",
             loc="left", fontweight="bold")
ax.legend(frameon=False, loc="lower right", fontsize=9)
fig.text(0.01, 0.01, "Source: College Scorecard (Nov. 2026 release); author's models.",
         fontsize=8, color="#555")
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(RESULTS / "01_model_errors.png", dpi=200)
plt.close(fig)

# ---- Figure 2: permutation importance on the test set ---------------------
imp_rows = []
for name, model in models.items():
    r = permutation_importance(model, test[FEATURES], test[TARGET], n_repeats=30,
                               random_state=SEED, scoring="neg_root_mean_squared_error",
                               n_jobs=-1)
    for f, m, s in zip(FEATURES, r.importances_mean, r.importances_std):
        imp_rows.append({"model": name, "feature": f, "label": LABELS[f],
                         "rmse_increase": m, "sd": s})
imp = pd.DataFrame(imp_rows)
imp.to_csv(RESULTS / "permutation_importance.csv", index=False)

gb_imp = imp[imp.model == "Gradient boosting"].set_index("feature")["rmse_increase"]
top = gb_imp.sort_values(ascending=False).index[:8]
fig, ax = plt.subplots(figsize=(8, 4.6))
y = np.arange(len(top))
for offset, (name, color) in zip([-0.2, 0.2], [("Gradient boosting", RED), ("Lasso", BLUE)]):
    vals = imp[imp.model == name].set_index("feature").loc[top, "rmse_increase"]
    ax.barh(y + offset, 100 * vals, height=0.38, color=color, label=name)
ax.set_yticks(y, [LABELS[f] for f in top])
ax.invert_yaxis()
ax.set_xlabel("Increase in test error when the feature is shuffled (log points)")
ax.set_title("What the models rely on most",
             loc="left", fontweight="bold")
ax.legend(frameon=False, loc="lower right")
fig.text(0.01, 0.01, "Permutation importance, 30 shuffles of the test set. "
         "Correlated features share credit.", fontsize=8, color="#555")
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(RESULTS / "02_permutation_importance.png", dpi=200)
plt.close(fig)

# ---- Figure 3: partial dependence of the chosen model ---------------------
# Average prediction over the training colleges while one feature is set to
# each grid value; shown in dollars.
gb = models["Gradient boosting"]
numeric_top = [f for f in top if f in ("log_family_income", "stem_share", "pell_share",
                                       "sat_average", "admission_rate", "annual_cost",
                                       "faculty_salary_monthly", "log_instruction_spending",
                                       "health_share", "business_share")][:3]
pd_rows, rugs = [], []
fig, axes = plt.subplots(1, 3, figsize=(10, 3.6), sharey=True)
for ax, f in zip(axes, numeric_top):
    values = train[f].dropna()
    grid = np.linspace(values.quantile(0.05), values.quantile(0.95), 25)
    X = train[FEATURES].copy()
    avg = []
    for g in grid:
        X[f] = g
        avg.append(np.exp(gb.predict(X)).mean())
    x_plot = np.exp(grid) if f.startswith("log_") else grid
    if f.endswith("share"):
        x_plot = 100 * x_plot
    ax.plot(x_plot, np.array(avg) / 1000, color=RED, lw=2.2)
    deciles = values.quantile(np.linspace(0.1, 0.9, 9))
    deciles = np.exp(deciles) if f.startswith("log_") else deciles
    deciles = 100 * deciles if f.endswith("share") else deciles
    rugs.append((ax, deciles))
    xlabel = {"log_family_income": "Students' family income ($000)",
              "stem_share": "STEM share of degrees (%)",
              "pell_share": "Share receiving Pell grants (%)",
              "health_share": "Health share of degrees (%)",
              "faculty_salary_monthly": "Faculty salary ($000/month)"}.get(f, LABELS[f])
    if f in ("log_family_income", "faculty_salary_monthly"):
        ax.xaxis.set_major_formatter(lambda v, _: f"{v / 1000:.0f}")
    ax.set_xlabel(xlabel)
    pd_rows += [{"feature": f, "x": xv, "predicted_earnings": a}
                for xv, a in zip(x_plot, avg)]
axes[0].set_ylabel("Predicted earnings ($000)")
bottom = axes[0].get_ylim()[0]
for ax, deciles in rugs:
    ax.plot(deciles, np.full(len(deciles), bottom), "|", color="#555", ms=10)
fig.suptitle("Predicted earnings rise with each of the three strongest signals",
             x=0.01, ha="left", fontweight="bold")
fig.text(0.01, 0.01, "Partial dependence from the gradient-boosting model, 5th–95th "
         "percentile range. Ticks mark training-data deciles.", fontsize=8, color="#555")
fig.tight_layout(rect=(0, 0.05, 1, 0.95))
fig.savefig(RESULTS / "03_partial_dependence.png", dpi=200)
plt.close(fig)
pdp = pd.DataFrame(pd_rows)
pdp.to_csv(RESULTS / "partial_dependence.csv", index=False)

# ---- Numbers quoted in the article ---------------------------------------
c = comparison
gap = gaps.set_index(["model_a", "model_b"])
pdp_range = pdp.groupby("feature")["predicted_earnings"].agg(["first", "last"])
flow = pd.read_csv(RESULTS / "sample_flow.csv")
metrics = {
    "n_colleges": len(df), "n_train": len(train), "n_test": len(test),
    "n_without_earnings": flow["institutions"].iloc[-2] - flow["institutions"].iloc[-1],
    "median_earnings": df["earnings_10yr"].median(),
    "p10_earnings": df["earnings_10yr"].quantile(0.1),
    "p90_earnings": df["earnings_10yr"].quantile(0.9),
    "sat_missing_share": df["sat_average"].isna().mean(),
    "chosen_model": chosen,
}
for key, name in [("bench", "Benchmark (average)"), ("lasso", "Lasso"),
                  ("rf", "Random forest"), ("gb", "Gradient boosting")]:
    metrics[f"{key}_cv_rmse"] = c.loc[name, "cv_rmse_log"]
    metrics[f"{key}_test_rmse"] = c.loc[name, "test_rmse_log"]
    metrics[f"{key}_test_mae"] = c.loc[name, "test_mae_dollars"]
    metrics[f"{key}_test_r2"] = c.loc[name, "test_r2"]
    metrics[f"{key}_train_rmse"] = c.loc[name, "train_rmse_log"]
for (a, b), key in [(("Gradient boosting", "Lasso"), "gb_lasso"),
                    (("Gradient boosting", "Random forest"), "gb_rf")]:
    metrics[f"{key}_gap"] = gap.loc[(a, b), "rmse_gap"]
    metrics[f"{key}_lo"] = gap.loc[(a, b), "lower95"]
    metrics[f"{key}_hi"] = gap.loc[(a, b), "upper95"]
for f in numeric_top:
    metrics[f"pdp_{f}_low"] = pdp_range.loc[f, "first"]
    metrics[f"pdp_{f}_high"] = pdp_range.loc[f, "last"]
for rank, f in enumerate(top[:4], 1):
    metrics[f"top{rank}_feature"] = LABELS[f]
    metrics[f"top{rank}_gb"] = gb_imp[f]
pd.Series(metrics, name="value").rename_axis("metric").to_csv(RESULTS / "metrics.csv")
print(pd.Series(metrics).to_string())
