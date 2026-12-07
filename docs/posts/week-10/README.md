# Blog 10: Can a College's Profile Predict What Its Graduates Earn?

An applied machine-learning workflow on U.S. College Scorecard data. A simple benchmark (the training average), Lasso, a random forest and gradient boosting predict each four-year college's median earnings ten years after entry. Hyperparameters are tuned by 5-fold cross-validation on the training set only; the 20% test set is used once at the end. Permutation importance and partial dependence show what the models learned.

Repository: https://github.com/liu118-oss/AEDS-6400-Blog/tree/main/posts/week-10

## Main result

All three machine-learning models beat the benchmark by a wide margin. The two tree models tie on the test set and both beat Lasso; gradient boosting is chosen because it has the lowest cross-validated error. Faculty salary, students' median family income and the health share of degrees are the strongest predictors. These are predictive associations, not causal effects. Exact numbers are in `results/model_comparison.csv` and `results/metrics.csv`.

## Reproduce

Tested with Python 3.12.4 on macOS. No account or API key is needed. From this folder (`posts/week-10`):

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python code/01_get_data.py          # download (about 24 MB) and build data/processed/colleges.csv
python code/02_train_models.py      # cross-validated tuning, one test evaluation (about 1 minute)
python code/03_interpret_and_plot.py
```

`01_get_data.py` skips the download if `data/raw/scorecard_institution.zip` exists. Because the processed file `data/processed/colleges.csv` is committed, you can skip step 1 and run steps 2–3 offline. Fitted models are saved to `results/models/` by step 2 and are not committed (the random forest is about 60 MB).

Then render the article from the repository root (needs Quarto, R and the `knitr`/`rmarkdown` packages, because `index.qmd` reads `results/metrics.csv` in an R chunk):

```sh
quarto render posts/week-10/index.qmd
```

## Files

```text
code/common.py               Features, the fixed train/test split, model pipelines and tuning grids
code/01_get_data.py          Download, sample restrictions, feature construction
code/02_train_models.py      GridSearchCV with 5-fold CV, test-set metrics, paired bootstrap of test RMSE gaps
code/03_interpret_and_plot.py  Permutation importance, partial dependence, figures, article numbers
data/raw/source_manifest.json  Download URL, date and SHA-256 of the official ZIP
data/processed/colleges.csv  1,768 colleges used in the analysis
results/sample_flow.csv      Institutions remaining after each sample restriction
results/split_sizes.csv      Training and test set sizes
results/cv_results.csv       Every hyperparameter combination and its cross-validated RMSE
results/model_comparison.csv Chosen settings, CV, training and test errors for each model
results/test_rmse_gaps.csv   95% bootstrap intervals for differences in test RMSE
results/test_predictions.csv Test-set predictions from every model
results/permutation_importance.csv  Importance for Lasso and gradient boosting
results/partial_dependence.csv      Values plotted in Figure 3
results/metrics.csv          Every number quoted in the article
results/0*.png               The three figures
```

## Data and definitions

Source: U.S. Department of Education, [College Scorecard](https://collegescorecard.ed.gov/data/), institution-level "Most Recent Cohorts" file, release dated 2026-11-02 ([direct link](https://ed-public-download.scorecard.network/downloads/Most-Recent-Cohorts-Institution_11022026.zip)). Variable definitions are in the Scorecard data dictionary on the same page.

Sample: institutions with `PREDDEG = 3` (predominantly bachelor's-degree granting), currently operating (`CURROPER = 1`), not online-only, with reported `MD_EARN_WNE_P10`. Privacy-suppressed values (`PS`) are treated as missing.

Outcome: log of `MD_EARN_WNE_P10`, median earnings of federally aided students ten years after entry.

Predictors (19): admission rate, average SAT, cost of attendance, log instructional spending per student, average monthly faculty salary, Pell share, log median family income of students, first-generation share, average entry age, share women, part-time share, log undergraduate enrollment, degree shares in STEM (CIP 11, 14, 15, 26, 27, 40), business (52), health (51) and education (13), control (public, private nonprofit, for-profit), locale (city, suburb, town, rural) and Census region. Zero values of the three logged variables are treated as missing. Outcomes measured after enrollment (completion, debt, repayment, other earnings) are deliberately excluded.

## Method

- One random 80/20 split (`random_state = 20261206`): 1,414 training and 354 test colleges.
- Tuning: `GridSearchCV` with shuffled 5-fold CV on the training set, scored by RMSE. Grids: Lasso `alpha` (15 values, 1e-4 to 0.32); random forest (500 trees) `max_features` and `min_samples_leaf`; gradient boosting (`HistGradientBoostingRegressor`) learning rate, iterations, leaf nodes and minimum leaf size (54 combinations). The selected boosting settings are interior to the grid.
- Missing values: Lasso and random forest use median imputation plus missing-value indicators, fitted inside each CV fold; gradient boosting uses its native missing-value handling. Categorical variables are one-hot encoded.
- Model choice: lowest cross-validated RMSE among the three ML models, decided before the test evaluation.
- Test metrics: RMSE in log points (roughly percentage error), MAE in dollars after converting predictions back from logs, and R² on the log scale.
- Uncertainty: 2,000 paired bootstrap resamples of the 354 test colleges for differences in RMSE.
- Interpretation: permutation importance (30 shuffles, test set) for Lasso and gradient boosting; partial dependence of the gradient-boosting model, averaged over training colleges, over the 5th–95th percentile of each feature. Correlated features share importance, so a low score does not mean a feature is unrelated to earnings.

## Limitations

Earnings cover federally aided students who entered about a decade before measurement, while predictors describe colleges in the current file. Institution-level medians hide variation within colleges, earnings are not adjusted for local prices, and all relationships are predictive rather than causal.
