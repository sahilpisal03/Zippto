# Workflow

The project follows a standard analytics lifecycle. Stages run in order. A stage starts only after the project owner approves the previous stage's gate. Stage numbers match checkpoint numbers: each stage ends with a checkpoint, a review, and a commit.

| Stage | Name                                | Checkpoint    |
| ----- | ----------------------------------- | ------------- |
| 0     | Business understanding              | Project start |
| 1     | Data audit (raw files)              | 1             |
| 2     | Data preparation                    | 2             |
| 3     | Exploratory analysis (cleaned data) | 3             |
| 4     | Analysis                            | 4             |
| 5     | Validation                          | 5             |
| 6     | Forecast, simulator, and dashboard  | 6             |
| 7     | Chatbot, report, and delivery       | 7             |

---

## Stage 0. Business understanding

- **Purpose:** Fix the question, definitions, scope, and success criteria before touching data.
- **Outputs:** `AGENTS.md`, `docs/DECISIONS.md`, `docs/questions.md`.
- **Gate:** The project owner approves the question, definitions, and deliverables.

## Stage 1. Data audit (raw files)

- **Purpose:** Find out what is in the source files and what is wrong with them, before changing anything. This stage asks "what is wrong with the data?" It does not ask "what does the data say about the business?"
- **Activities:** Run the checks in `AGENTS.md` section 6 on every raw file.
- **Outputs:** `src/audit.py`, `outputs/data_checks.csv`, `outputs/audit_*.csv`, `notebooks/01_data_audit.ipynb`, charts in `outputs/figures/`.
- **Gate:** Outputs are reproducible (identical hashes on two runs). Every rule in `DECISIONS.md` that depends on a data property is verified or flagged.

## Stage 2. Data preparation

- **Purpose:** Turn the raw files into one trusted, cleaned dataset.
- **Activities:** Follow the cleaning order in `AGENTS.md` section 8. Record before and after counts for each step.
- **Outputs:** `src/clean.py`, `src/test_clean.py`, `data/processed/orders_clean.parquet`, `outputs/data_quality.csv`.
- **Gate:** Tests pass. Counts reconcile across steps. Two runs give identical hashes. Raw files are untouched.

## Stage 3. Exploratory analysis (cleaned data)

- **Purpose:** Understand how the business behaves in the cleaned data, so the analysis in Stage 4 asks the right questions and the experiment design is checked.
- **Activities:**
  - Distributions of order value, discount, delivery minutes, and fees, by band, city, and week. Document outliers. Do not remove them silently.
  - Night versus day comparison: volume by hour, week, and city; order value; on-time; refunds; promo use.
  - Customer behaviour: orders per customer, how night customers also order in the day, first-order timing.
  - Experiment balance before treatment: compare the two groups on city, customer attributes in `customers.csv`, and pre-launch ordering.
  - Margin building blocks by band and city, to see which components drive differences.
  - New anomalies in the cleaned data. If one affects a rule, go back to Stage 2.
- **Outputs:** `src/eda_clean.py`, `outputs/eda_clean_*.csv`, `notebooks/02_eda_clean.ipynb`, charts in `outputs/figures/`. The notebook only reads `outputs/` (D-26).
- **Deliverable to the project owner:** A short analysis plan for Stage 4. It lists each question, the metric or test planned, and any decision that needs approval. Approved choices are recorded in `DECISIONS.md`.
- **Gate:** The project owner approves the analysis plan.

## Stage 4. Analysis

- **Purpose:** Produce the answers.
- **Activities:** Answer the 12 business questions in DuckDB SQL (`docs/questions.md`). Build unit economics by band and city (post-launch headline per D-29, incl. refund reversal per D-35). Run the experiment readout: randomisation check, conversion (D-09), frequency, conditional order value (AOV), ITT margin before fixed store cost (D-28), **both covariate-adjusted (headline) and unadjusted (sensitivity) estimates for pre-launch order share and signup days (D-36)**, confidence intervals/tests (D-30), novelty (Week 1 vs. Weeks 2–8 interaction, D-31), and separate day/late spillover (D-31).
- **Outputs:** `src/metrics.py`, `sql/` (one file per question), `outputs/answers.md`, `outputs/unit_economics.csv`, `outputs/experiment/`.
- **Gate:** Every number traces to a query or script. Q1, Q10, and Q11 follow D-27.

## Stage 5. Validation

- **Purpose:** Check that the results are right before anything is built on them.
- **Activities:**
  - Recompute each headline number a second way (SQL against pandas, or the reverse) and compare.
  - Reconcile totals: city figures sum to the total, margin components sum to margin.
  - Run a sensitivity table for each decision that has an alternative: `D-04` (cost-file active store-nights vs. brief all store-nights), `D-05` (any-order and post-first-night repeat rates vs. night-only), `D-14` (excluding refunds, attributing by refund date, or reversing delivery fee), `D-17` (charging rider/packaging on cancelled orders).
  - Check the statistics: interval method, multiple comparisons, sample ratio mismatch, novelty.
  - Run an EGM (Elephant-Goldfish Model) review on the analysis plan, `DECISIONS.md`, and the claims the one-page CFO memo will make.
  - Check the brief: all 12 questions answered, requirements M1 to M7 covered. (M1–M7 are the project brief's seven required experiment/analysis metrics: M1 randomisation/SRM, M2 night orders & frequency, M3 AOV, M4 conversion per D-09, M5 contribution margin, M6 repeat/retention, M7 novelty & spillover; verify exact numbering against the original brief before Stage 5 sign-off.)
- **Outputs:** `outputs/validation.csv`, `outputs/sensitivity.csv`, an entry in `docs/ai_log.md`.
- **Gate:** All checks pass or each difference is explained and recorded.

## Stage 6. Forecast, simulator, and dashboard

- **Purpose:** Turn the validated analysis into interactive decision tools and a 4-week demand forecast, deployed publicly for review.
- **Activities:** Build the 4-week night forecast (`src/forecast.py`, D-22, D-33), the break-even simulator (D-23), and the Streamlit dashboard. Run the UI review using `ui-ux-pro-max` guidelines (contrast, layout, responsiveness, clear labels). Deploy and test the public link in an incognito window.
- **Outputs:** `src/forecast.py`, `outputs/forecast/`, `dashboard/`, public dashboard link.
- **Gate:** Dashboard numbers match `outputs/`. Every filter works. Forecast backtest and prediction intervals verified; break-even simulator checked against `src/metrics.py`.

## Stage 7. Chatbot, report, and delivery

- **Purpose:** Package the analysis, guardrailed assistant, and one-page CFO memo into the final submission deliverables.
- **Activities:** Build the chatbot module in `dashboard/` with its limits, fallbacks, and kill switch (D-21, D-25). Write the report, including the one-page CFO memo. Complete the submission checklist in `AGENTS.md` section 12.
- **Outputs:** `dashboard/` chatbot module, chatbot test results log (on-topic, off-topic, rule-breaking), final `docs/ai_log.md`, `reports/report.pdf`, final `README.md`.
- **Gate:** The submission checklist is complete.

---

## Going back

If a later stage finds a problem in an earlier one:

1. Stop. Log data/code errors and bugs in `docs/ai_log.md`, and log rule or definition changes in `docs/DECISIONS.md`.
2. Fix it in the earlier stage.
3. Re-run every stage after it, and confirm hashes and tests again.
4. Tell the project owner which numbers changed.

## Evidence rule

Every claim in the report, memo, dashboard, and chatbot traces to a file in `outputs/`.
