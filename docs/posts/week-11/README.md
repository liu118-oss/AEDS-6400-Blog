# Blog 11: How Long Does It Take for Rate Hikes to Cool Inflation?

A Bayesian structural VAR, estimated by Markov chain Monte Carlo (Gibbs sampling), traces how industrial production, headline CPI, core CPI, commodity prices and the two-year Treasury yield respond to a surprise Fed rate increase. The policy shock is identified by ordering the Bauer–Swanson (2023) high-frequency monetary policy surprise first in a recursive (Cholesky) ordering. A textbook ordering with the two-year yield last is estimated for comparison.

Repository: https://github.com/liu118-oss/AEDS-6400-Blog/tree/main/posts/week-11

## Main result

A 10 basis point surprise lowers headline CPI within two months, mainly through commodity prices, and lowers industrial production with a trough after about six months. Core CPI falls by about a fifth as much as headline CPI after a year, and its decline is still uncertain after two years. The textbook ordering produces the "price puzzle" (prices rise after a rate increase). All chains converge (largest split R-hat about 1.001). Exact numbers are in `results/metrics.csv`.

## Reproduce

Tested with Python 3.12.4 on macOS. No account or API key is needed. From this folder (`posts/week-11`):

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python code/01_get_data.py          # download (under 1 MB) and build data/processed/
python code/02_estimate.py          # 2 models x 4 chains x 4,000 Gibbs draws (about 2 minutes on 4+ cores)
python code/03_plot_and_metrics.py  # figures and every number in the article
```

`01_get_data.py` skips any file already in `data/raw/`. The raw files are committed, so the steps run offline and reproduce the article exactly even after FRED revises its data. Delete `data/raw/` to download fresh copies. Seeds are fixed, so `02_estimate.py` gives identical draws on the same machine.

Then render the article from the repository root (needs Quarto, R and the `knitr`/`rmarkdown` packages, because `index.qmd` reads `results/metrics.csv` in an R chunk):

```sh
quarto render posts/week-11/index.qmd
```

## Files

```text
code/01_get_data.py          Download, transformations, estimation sample
code/bvar.py                 Minnesota prior, Gibbs sampler, impulse responses, R-hat and ESS
code/02_estimate.py          Runs both models (4 chains each), saves responses and diagnostics
code/03_plot_and_metrics.py  Figures and results/metrics.csv
data/raw/                    Downloaded files and source_manifest.json (URL, date, SHA-256)
data/processed/var_data.csv  383 months used in the VAR (Feb 1988 - Dec 2019)
data/processed/recent_2021_2024.csv  12-month inflation and rates for the 2022 comparison (not used in estimation)
results/irf_surprise.csv     Posterior quantiles of every response, main model
results/irf_standard.csv     Same for the comparison model
results/diagnostics.csv      Split R-hat and effective sample size for every response and horizon
results/traces.csv           Kept draws of four key numbers, by chain (Figure 2)
results/metrics.csv          Every number quoted in the article
results/0*.png               The three figures
```

## Data

| Variable | Source | Transformation |
|---|---|---|
| Policy surprise | SF Fed, [Monetary Policy Surprises](https://www.frbsf.org/research-and-insights/data-and-indicators/monetary-policy-surprises/), sheet "Monthly (update 2023)", column `MPS_ORTH` | percentage points, as published |
| Industrial production | FRED `INDPRO` | 100 × log |
| Headline CPI | FRED `CPIAUCSL` | 100 × log |
| Core CPI | FRED `CPILFESL` | 100 × log |
| Commodity prices | FRED `PPIACO` (PPI, all commodities) | 100 × log |
| 2-year yield | FRED `GS2` | percent |
| Fed funds rate | FRED `FEDFUNDS` | percent; only dates the first 2022 hike |

`MPS_ORTH` is the Bauer–Swanson surprise (first principal component of interest-rate futures changes in a 30-minute window around FOMC announcements), with the part predictable from macroeconomic and financial data available before the announcement removed. Reference: Bauer, M. D., and E. T. Swanson (2023), "A Reassessment of Monetary Policy Surprises and High-Frequency Identification," *NBER Macroeconomics Annual* 37. The sample ends in December 2019 to keep the COVID-era swings out of the estimates. Industrial production and both CPI series are seasonally adjusted; the PPI and the interest rates are not (the 12 monthly lags absorb any remaining seasonal pattern).

## Method

- **Model.** VAR with an intercept and 12 lags in levels, monthly, 383 observations (371 after lags).
- **Identification.** Cholesky ordering. Main model: surprise, industrial production, core CPI, headline CPI, commodity prices, 2-year yield; the shock is the first one. Only the surprise's position matters for its responses. Comparison model: the same variables without the surprise, with the shock to the 2-year yield (ordered last).
- **Prior.** Independent Normal–inverse-Wishart. Minnesota-style coefficient prior: mean 1 on each variable's own first lag (random walk), 0 for the surprise and all other coefficients; standard deviation 0.2/lag on own lags and 0.5 × 0.2/lag × σᵢ/σⱼ on other variables' lags, with σ from AR(4) residuals; a loose intercept (standard deviation 100σᵢ). Error covariance: inverse-Wishart with ν₀ = n + 2 and scale diag(σ²).
- **Posterior sampling.** Gibbs sampler alternating (1) coefficients | Σ ~ Normal and (2) Σ | coefficients ~ inverse-Wishart. Coefficient draws whose companion matrix has a root of modulus ≥ 1 are redrawn, which imposes stability through the prior.
- **Chains.** 4 chains per model, starting from 0.5, 1, 2 and 4 times the OLS error covariance, each with 1,000 burn-in and 3,000 kept draws (12,000 in total).
- **Convergence.** Split R-hat and effective sample size (Geyer's initial positive sequence) for every variable × horizon of the impulse responses (533 quantities across both models); trace plots in Figure 2.
- **Shock size.** Main model: a 10 basis point surprise (about twice the monthly standard deviation of 4.9 basis points). Comparison model: a 25 basis point jump in the 2-year yield. Responses are linear in shock size.
- **Reporting.** Posterior medians with 68% and 90% equal-tailed credible intervals; posterior probabilities that a response is below (or above) zero.

## Limitations

Results depend on the recursive ordering and on the 1988–2019 relationships holding today. The surprise moves the two-year yield only modestly, so the bands are wide. The model is linear and assumes constant parameters. The 2022 comparison is descriptive: that period also had large supply and energy shocks.
