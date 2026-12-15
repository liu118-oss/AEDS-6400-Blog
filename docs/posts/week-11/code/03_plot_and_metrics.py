"""Figures and every number quoted in the article.

Run from posts/week-11 after 02_estimate.py:  python code/03_plot_and_metrics.py
Outputs: results/01_price_puzzle.png, 02_convergence.png, 03_responses.png,
results/metrics.csv
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from bvar import effective_sample_size, split_rhat

RESULTS = Path("results")
BLUE, RED, GREY = "#2b5c8a", "#b24a3b", "#555555"
CHAIN_COLORS = ["#2b5c8a", "#b24a3b", "#d6a21e", "#3f8f5a"]
LABELS = {"yield_2y": "2-year Treasury yield (percentage points)",
          "ip": "Industrial production (%)",
          "cpi": "Headline CPI (%)",
          "core_cpi": "Core CPI, without food and energy (%)",
          "commodities": "Commodity prices (%)"}
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})


def band_plot(ax, d, color, title):
    ax.fill_between(d.horizon, d.q05, d.q95, color=color, alpha=0.15, lw=0, label="90% interval")
    ax.fill_between(d.horizon, d.q16, d.q84, color=color, alpha=0.30, lw=0, label="68% interval")
    ax.plot(d.horizon, d["median"], color=color, lw=2, label="Median")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_title(title, fontsize=10, loc="left")
    ax.set_xticks(range(0, 49, 12))
    ax.set_xlim(0, 48)


def main():
    irf = pd.read_csv(RESULTS / "irf_surprise.csv")
    std = pd.read_csv(RESULTS / "irf_standard.csv")
    traces = pd.read_csv(RESULTS / "traces.csv")
    diag = pd.read_csv(RESULTS / "diagnostics.csv")
    data = pd.read_csv("data/processed/var_data.csv", index_col=0, parse_dates=True)
    recent = pd.read_csv("data/processed/recent_2021_2024.csv", index_col=0, parse_dates=True)
    get = lambda df, v: df[df.variable == v].set_index("horizon", drop=False)

    # Figure 1: the same question, two identification choices.
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), sharey=False)
    band_plot(axes[0], get(std, "cpi"), GREY,
              "Textbook approach: shock = 25 bp jump\nin the 2-year yield")
    band_plot(axes[1], get(irf, "cpi"), BLUE,
              "Surprise first: shock = 10 bp surprise\nat a Fed announcement")
    for ax in axes:
        ax.set_xlabel("Months after the shock")
    axes[0].set_ylabel("Headline CPI (%)")
    axes[1].legend(frameon=False, fontsize=8, loc="lower right")
    fig.suptitle("Response of consumer prices to a rate shock", x=0.02, ha="left",
                 fontweight="bold")
    fig.tight_layout()
    fig.savefig(RESULTS / "01_price_puzzle.png", dpi=200)
    plt.close(fig)

    # Figure 3: main responses.
    fig, axes = plt.subplots(2, 3, figsize=(10, 6))
    for ax, v in zip(axes.flat, ["yield_2y", "commodities", "cpi", "ip", "core_cpi"]):
        band_plot(ax, get(irf, v), RED if v in ("cpi", "core_cpi") else BLUE, LABELS[v])
    for ax in axes[1]:
        ax.set_xlabel("Months after the surprise")
    axes[0, 0].legend(frameon=False, fontsize=8, loc="upper right")
    axes[1, 2].axis("off")
    axes[1, 2].text(0, 0.5, "Shock: a 10 basis point rate surprise\n"
                    "at a Fed announcement.\n\nLines: middle estimate (median).\n"
                    "Shaded: 68% and 90% credible intervals.\n\n"
                    "Sample: monthly, 1988-2019.", fontsize=9, color=GREY, va="center")
    fig.suptitle("How the economy responds to a surprise rate increase", x=0.02,
                 ha="left", fontweight="bold")
    fig.tight_layout()
    fig.savefig(RESULTS / "03_responses.png", dpi=200)
    plt.close(fig)

    # Figure 2: trace plots of two headline numbers, one line per chain.
    tracked = {"cpi_h12": "Headline CPI response after 12 months (%)",
               "core_cpi_h24": "Core CPI response after 24 months (%)"}
    fig, axes = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
    for ax, (col, title) in zip(axes, tracked.items()):
        x = np.vstack([g[col].to_numpy() for _, g in traces.groupby("chain")])
        for c in range(x.shape[0]):
            ax.plot(np.arange(1, x.shape[1] + 1), x[c], color=CHAIN_COLORS[c], lw=0.4,
                    alpha=0.7, label=f"Chain {c + 1}")
        ax.set_title(f"{title}   split R-hat = {split_rhat(x):.3f}, "
                     f"effective draws = {effective_sample_size(x):,.0f}", fontsize=9, loc="left")
        ax.axhline(0, color="black", lw=0.8)
    axes[1].set_xlabel("Draw (after burn-in)")
    axes[0].legend(frameon=False, fontsize=8, ncol=4, loc="lower right")
    fig.suptitle("Four Markov chains from different starting points agree", x=0.02,
                 ha="left", fontweight="bold")
    fig.tight_layout()
    fig.savefig(RESULTS / "02_convergence.png", dpi=200)
    plt.close(fig)

    # Numbers for the article.
    m = {}
    m["n_months"] = len(data)
    m["n_draws"] = len(traces)
    m["n_chains"] = traces.chain.nunique()
    m["surprise_sd_bp"] = 100 * data.surprise.std()
    m["n_coef"] = 1 + 6 * 12                       # per equation: intercept + 6 variables x 12 lags
    m["n_fit_months"] = len(data) - 12
    m["yield_h0_prob_above_zero"] = 1 - get(irf, "yield_2y").loc[0, "prob_below_zero"]
    m["yield_h0"] = 100 * get(irf, "yield_2y").loc[0, "median"]           # basis points

    def trough(df, v, name):
        d = get(df, v)
        h = int(d["median"].idxmin())
        m[f"{name}_trough_month"] = h
        for col in ["median", "q05", "q95", "prob_below_zero"]:
            m[f"{name}_trough_{col}"] = d.loc[h, col]

    trough(irf, "cpi", "cpi")
    trough(irf, "ip", "ip")
    trough(irf, "commodities", "comm")
    for v, name in [("cpi", "cpi"), ("core_cpi", "core")]:
        for h in (12, 24):
            for col in ["median", "q05", "q95", "prob_below_zero"]:
                m[f"{name}_h{h}_{col}"] = get(irf, v).loc[h, col]
            m[f"std_{name}_h{h}_median"] = get(std, v).loc[h, "median"]
            m[f"std_{name}_h{h}_prob_above_zero"] = 1 - get(std, v).loc[h, "prob_below_zero"]
    m["core_to_headline_h12"] = m["core_h12_median"] / m["cpi_h12_median"]
    ip = get(irf, "ip")["median"]
    m["ip_recover_month"] = int(ip[(ip.index > m["ip_trough_month"]) & (ip >= 0)].index[0])
    m["max_rhat"] = diag.rhat.max()
    m["min_ess"] = diag.ess.min()
    m["n_diag"] = len(diag)

    # 2022: first hike and the peaks of 12-month inflation.
    hike = recent.fed_funds.diff()
    first_hike = hike[hike >= 0.10].index[0]
    m["first_hike"] = first_hike.strftime("%B %Y")
    for col, name in [("cpi_inflation_12m", "headline"), ("core_inflation_12m", "core")]:
        s = recent[col].loc["2022":"2023"]
        peak = s.idxmax()
        m[f"{name}_peak_month"] = peak.strftime("%B %Y")
        m[f"{name}_peak"] = s.max()
        m[f"{name}_peak_lag"] = (peak.year - first_hike.year) * 12 + peak.month - first_hike.month
        m[f"{name}_dec2023"] = s.loc["2023-12-01"]
        m[f"{name}_fall_to_dec2023"] = s.max() - s.loc["2023-12-01"]
    m["fall_ratio"] = m["headline_fall_to_dec2023"] / m["core_fall_to_dec2023"]

    out = pd.DataFrame({"metric": list(m), "value": list(m.values())})
    out.to_csv(RESULTS / "metrics.csv", index=False)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
