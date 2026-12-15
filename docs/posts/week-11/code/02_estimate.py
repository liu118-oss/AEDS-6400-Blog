"""Estimate two Bayesian VARs by Gibbs sampling and save impulse responses.

Run from posts/week-11:  python code/02_estimate.py   (about 5 minutes)

Main model ("surprise first"): the Fed's policy surprise is ordered first, so
its shock is the part of the surprise not predicted by past data. Everything
else may react to it in the same month.
Comparison model ("standard"): the 2-year yield is ordered last, the common
textbook choice, so a policy shock is any yield move not explained by this
month's output and prices or by the past.

Each model runs 4 chains from different starting points. Outputs in results/:
  irf_surprise.csv, irf_standard.csv   posterior quantiles of every response
  diagnostics.csv                       split R-hat and effective sample size
  traces.csv                            draws of a few headline numbers, by chain
"""
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from bvar import (effective_sample_size, gibbs, impulse_response, minnesota_prior,
                  split_rhat)

P = 12                      # lags: one year of monthly data
H = 48                      # response horizon in months
N_BURN, N_KEEP = 1000, 3000
START_SCALES = [0.5, 1.0, 2.0, 4.0]   # each chain starts from a different covariance
SEED = 20261214
RESULTS = Path("results")

MODELS = {
    # name: (variables in order, shock variable, scale variable, scale size)
    "surprise": (["surprise", "ip", "core_cpi", "cpi", "commodities", "yield_2y"],
                 "surprise", "surprise", 0.10),     # a 10 basis point surprise
    "standard": (["ip", "core_cpi", "cpi", "commodities", "yield_2y"],
                 "yield_2y", "yield_2y", 0.25),     # a 25 basis point yield shock
}
TRACKED = {"cpi_h12": ("cpi", 12), "core_cpi_h24": ("core_cpi", 24),
           "ip_h9": ("ip", 9), "yield_2y_h0": ("yield_2y", 0)}


def run_model(name, data):
    names, shock, scale_var, size = MODELS[name]
    Y = data[names].to_numpy()
    prior = minnesota_prior(Y, P, random_walk=[v != "surprise" for v in names])
    chains = Parallel(n_jobs=4)(
        delayed(gibbs)(Y, P, prior, N_KEEP, N_BURN, SEED + 100 * c, start_scale=s)
        for c, s in enumerate(START_SCALES))
    irf = np.array([[impulse_response(B, S, P, names.index(shock),
                                      names.index(scale_var), size, H)
                     for B, S in zip(B_draws, S_draws)]
                    for B_draws, S_draws in chains])        # (chain, draw, h, var)
    return names, irf


def summarize(names, irf, model):
    pooled = irf.reshape(-1, H + 1, len(names))
    q = np.quantile(pooled, [0.05, 0.16, 0.5, 0.84, 0.95], axis=0)
    rows = []
    for j, v in enumerate(names):
        for h in range(H + 1):
            rows.append({"model": model, "variable": v, "horizon": h,
                         "q05": q[0, h, j], "q16": q[1, h, j], "median": q[2, h, j],
                         "q84": q[3, h, j], "q95": q[4, h, j],
                         "prob_below_zero": float((pooled[:, h, j] < 0).mean())})
    return pd.DataFrame(rows)


def diagnostics(names, irf, model):
    """R-hat and ESS for the response of every variable at every horizon."""
    rows = []
    for j, v in enumerate(names):
        for h in range(H + 1):
            x = irf[:, :, h, j]
            if np.ptp(x) < 1e-10:       # fixed by construction on impact (no uncertainty)
                continue
            rows.append({"model": model, "variable": v, "horizon": h,
                         "rhat": split_rhat(x), "ess": effective_sample_size(x)})
    return pd.DataFrame(rows)


def main():
    RESULTS.mkdir(exist_ok=True)
    data = pd.read_csv("data/processed/var_data.csv", index_col=0, parse_dates=True)
    diag = []
    for model in MODELS:
        names, irf = run_model(model, data)
        summarize(names, irf, model).to_csv(RESULTS / f"irf_{model}.csv", index=False)
        diag.append(diagnostics(names, irf, model))
        if model == "surprise":
            traces = pd.DataFrame({
                "chain": np.repeat(np.arange(1, 5), N_KEEP),
                "draw": np.tile(np.arange(1, N_KEEP + 1), 4),
                **{k: irf[:, :, h, names.index(v)].ravel() for k, (v, h) in TRACKED.items()}})
            traces.to_csv(RESULTS / "traces.csv", index=False)
        print(model, "done")
    diag = pd.concat(diag)
    diag.to_csv(RESULTS / "diagnostics.csv", index=False)
    print(diag.groupby("model").agg(max_rhat=("rhat", "max"), min_ess=("ess", "min")))


if __name__ == "__main__":
    main()
