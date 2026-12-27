<p align="center">
  <img src="dashboard/img/Zippto%20logo.png" width="140" alt="Zippto logo">
</p>

<h1 align="center">Zippto Night Owl</h1>

<p align="center">
  Should Zippto keep midnight-to-4 AM grocery delivery?<br>
  Margin analysis, a free-delivery experiment, a 4-week forecast, a break-even simulator and a rule-based chatbot.
</p>

<p align="center">
  <a href="https://zippto-dashboard-live.streamlit.app/">Live dashboard</a> ·
  <a href="reports/cfo_memo.pdf">CFO memo (1 page)</a> ·
  <a href="reports/report.pdf">Full report</a>
</p>

Submitted to **India AI Open** (run by AccioJob), Round 2, **Data Analyst (Gen AI)** domain.

![Dashboard](docs/screenshots/image.png)

---

## The answer

- **Night orders lose ₹24.36 each after store costs.** Before store costs, they earn ₹45.87.
- **Free night delivery reduced margin by ₹12.75 per assigned customer** over eight weeks, and cost ₹2.69 lakh in total. Its order lift had faded to zero by week 8.
- **Recommendation: pilot.** Charge ₹25 at night in Bengaluru and Mumbai, tested against a 15% free-delivery holdout for six weeks. Consolidate Hyderabad and Gurugram to two stores only if the retention gate passes. Otherwise pause night delivery there.

The full reasoning, risks and gates are on page 1 of the memo.

## The question

Zippto launched delivery between 00:00 and 04:00 IST in four Indian cities on 28 September 2026. Half of customers were randomly given free delivery at night. The CFO believes night orders lose money. Growth believes they build habits. This project tests both claims with the data.

## What is in the repository

| Stage              | What it does                                                                            | Where                                       |
| ------------------ | --------------------------------------------------------------------------------------- | ------------------------------------------- |
| Data audit         | Checks every raw file for timestamps, duplicates, test rows, city spellings and refunds | `src/audit.py`, `outputs/audit_*.csv`       |
| Cleaning           | A fixed sequence of cleaning steps, with tests                                          | `src/clean.py`, `src/test_clean.py`         |
| Exploration        | Distributions, night versus day, customer behaviour, experiment balance                 | `src/eda_clean.py`, `notebooks/`            |
| Business questions | The 12 questions, one SQL file each                                                     | `sql/`, `outputs/answers.md`                |
| Unit economics     | Margin per order by band and city, with break-even                                      | `src/unit_economics.py`                     |
| Experiment         | Intention-to-treat readout, weekly trends, pre-trend checks                             | `src/experiment.py`, `outputs/experiment/`  |
| Validation         | SQL and Python reconciliation, sensitivity tests, exact margin decomposition            | `src/validate.py`, `outputs/validation.csv` |
| Forecast           | 4-week night demand, seasonal-naive baseline, backtested                                | `src/forecast.py`, `outputs/forecast/`      |
| Dashboard          | Streamlit app with eight pages                                                          | `dashboard/app.py`                          |
| Chatbot            | Rule-based. Answers ten approved questions from the project's own outputs               | `dashboard/chat_rules.py`                   |
| Memo and report    | One-page recommendation, then the full analysis                                         | `reports/`                                  |

Decisions and their status are in `docs/DECISIONS.md`. AI use, and the errors found, is in `docs/ai_log.md`.

## The dashboard

Eight pages, with filters for date, city and hour band:

1. **Answer:** the three findings, with the night and day KPIs side by side.
2. **Economics:** margin per order by band and city, with its components.
3. **Experiment:** the free-delivery readout, with confidence intervals and the weekly trend.
4. **Compare:** two windows side by side, with the change in each KPI.
5. **Forecast:** the next four weeks of night demand, with intervals where they can be estimated.
6. **Simulator:** break-even for any fee, rider cost, store cost and store count.
7. **Ask Data:** ten questions, answered from the project's outputs.
8. **Method:** definitions, data sources and limits.

## Method

- **Time.** All times are converted to IST before any hour logic. Some rows are recorded in UTC. The conversion is checked against the hourly pattern.
- **Experiment.** Intention-to-treat. Bootstrap confidence intervals with 5,000 resamples and a fixed seed. The headline is adjusted for pre-launch behaviour, and the unadjusted figure is shown beside it. Holm correction within each family of tests.
- **Validation.** Headline figures are recomputed in SQL and compared with Python. The weekly margin change is split into its parts exactly, within ₹0.01 per customer.
- **Limits.** Pre-launch trends differed between the groups, so the difference-in-differences is shown as a sensitivity check only. Eight weeks is short for a decision of this size. There is no rider payout record, so the cancellation cost is unknown. The on-time clock start is undocumented.

## Tech stack

- **Language:** Python 3.12
- **Data:** pandas, NumPy, PyArrow (Parquet), DuckDB (SQL)
- **Statistics:** bootstrap intervals, OLS with robust standard errors, Wilson intervals, Holm correction
- **Dashboard:** Streamlit, Altair
- **Charts:** Matplotlib, Altair
- **Hosting:** Streamlit Community Cloud
- **Tests:** plain-Python test scripts, and Streamlit's headless test runner

## Run it locally

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Pipeline, in order
python src/audit.py
python src/clean.py
python src/eda_clean.py
python src/metrics.py
python src/run_queries.py
python src/unit_economics.py
python src/experiment.py
python src/validate.py
python src/pilot_thresholds.py
python src/forecast.py

# Tests
python src/test_clean.py
python src/test_dashboard.py
python src/test_chatbot.py

# Dashboard
streamlit run dashboard/app.py
```

Each script writes its results to `outputs/`. Running a script twice gives identical files.

## Repository layout

```
AGENTS.md              instructions for the analysis agent
docs/DECISIONS.md      every rule and decision, with its status
docs/ai_log.md         how AI was used, and the errors it made
data/raw/              source files, not modified
data/processed/        cleaned data
sql/                   one query per business question
src/                   analysis, validation and test scripts
outputs/               every number used in the report and dashboard
dashboard/             Streamlit app, chatbot rules, logo
reports/               CFO memo and full report
```

## Limitations

- The cancellation cost per order is not in the data. The Mumbai result depends on it, so a two-week audit is recommended before any Mumbai decision.
- The 4-week forecast covers a period after the dataset ends. Only the first two weeks have prediction intervals.
- The chatbot answers ten questions and no others. It uses no AI model.

## Data

The dataset is the Zippto Night Owl dataset (v1.1), provided for the India AI Open challenge. Its documentation is in `data/raw/DATA_README.md`, and its terms apply to the data.

## Licence

The code is released under the [MIT Licence](LICENSE). The dataset is not covered by this licence. See `data/raw/DATA_README.md` for its terms.
