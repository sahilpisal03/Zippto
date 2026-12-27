# Decisions log

Each entry states the rule and, where it applies, what must be verified. Approval is recorded by the project owner in the decision's status and the checkpoint commit.

**Status values**

- **DECIDED:** settled by the brief or a source file. Changes require a logged revision.
- **PROPOSED:** default rule. The project owner confirms before headline numbers are produced.
- **OPEN:** the project owner must choose before analysis.

**Currency:** INR (₹), as stated in the cost file.

---

## Summary

| ID   | Topic                                       | Status  |
| ---- | ------------------------------------------- | ------- |
| D-01 | GMV                                         | DECIDED |
| D-02 | Net revenue and delivery fee                | DECIDED |
| D-03 | Hour bands                                  | DECIDED |
| D-04 | Night store cost: which store-nights        | DECIDED |
| D-05 | Repeat rate (Q8)                            | DECIDED |
| D-06 | On-time (Q5)                                | DECIDED |
| D-07 | Duplicate rule                              | DECIDED |
| D-08 | Timezone conversion                         | DECIDED |
| D-09 | Conversion (M4)                             | DECIDED |
| D-10 | Week 1 and analysis end date                | DECIDED |
| D-11 | Dataset in public repository                | DECIDED |
| D-12 | Row count reporting                         | DECIDED |
| D-13 | Dashboard tool and hosting                  | DECIDED |
| D-14 | Refunds in margin                           | DECIDED |
| D-15 | Test rows                                   | DECIDED |
| D-16 | Experiment treatment                        | DECIDED |
| D-17 | Cost per order                              | DECIDED |
| D-18 | City standardisation                        | DECIDED |
| D-19 | Night store cost under filters              | DECIDED |
| D-20 | Dashboard computation                       | DECIDED |
| D-21 | Chatbot design (rule-based, revised)        | DECIDED |
| D-22 | Night demand forecast                       | DECIDED |
| D-23 | Break-even simulator                        | DECIDED |
| D-24 | Query format                                | DECIDED |
| D-25 | Chatbot fallback (rule-based)               | DECIDED |
| D-26 | Notebooks and scripts                       | DECIDED |
| D-27 | Reporting Q1, Q10, and Q11                  | DECIDED |
| D-28 | Experiment margin and store cost            | DECIDED |
| D-29 | Comparison window for Night vs Day          | DECIDED |
| D-30 | Statistical tests and multiple comparisons  | DECIDED |
| D-31 | Novelty and spillover checks                | DECIDED |
| D-32 | Deduplication keys                          | DECIDED |
| D-33 | Forecast evaluation                         | DECIDED |
| D-34 | Test rows matched only by customer ID       | DECIDED |
| D-35 | Refund reversal in contribution margin      | DECIDED |
| D-36 | Experiment balance and covariate adjustment | DECIDED |
| D-37 | Refund basis check                          | DECIDED |
| D-38 | On-time comparison across bands             | DECIDED |
| D-39 | Pre-treatment GMV difference                | DECIDED |
| D-40 | Period labels                               | DECIDED |
| D-41 | Explaining DiD results                      | DECIDED |
| D-42 | Stage 4 estimation and inference            | DECIDED |
| D-43 | DiD status                                  | DECIDED |
| D-44 | Novelty and headline                        | DECIDED |
| D-45 | Decision metric                             | DECIDED |
| D-46 | Break-even base                             | DECIDED |
| D-47 | Margin decomposition check                  | DECIDED |
| D-48 | City robustness                             | DECIDED |
| D-49 | Dashboard design system                     | DECIDED |
| D-50 | Forecast prediction intervals               | DECIDED |
| D-51 | Pilot recommendation                        | DECIDED |
| D-52 | Pilot gate 1: randomised holdout            | DECIDED |
| D-53 | Pilot gate 2: Mumbai cancellation cost      | DECIDED |
| D-54 | Pilot gate 3: store consolidation           | DECIDED |

---

## D-01. GMV: DECIDED

- **Rule:** Gross order value column, before discount and before delivery fee.
- **Verify:** The column exists, and its values are non-negative on order rows.

## D-02. Net revenue and delivery fee: DECIDED

- **Rule:** Net revenue = goods margin rate (from the cost file) × (GMV − discount), plus delivery fee.
- **Verify:** The rate and formula match the cost file exactly.
- **Note:** Q2's "net GMV" (GMV minus refunds) is a separate measure and is reported under its own name.

## D-03. Hour bands: DECIDED

- **Rule:** Three bands from the rider-cost tiers, in IST hours: Night 00-03, Day 06-21, Late 22-23.
- **Closed hours:** Hours with rider-cost rows but no orders (04-05) are not shown as a band. The pipeline checks orders per hour after timezone conversion on every run and stops if orders appear in a closed hour.
- **Use:** Night versus all other hours for the headline. All bands in unit economics and the dashboard. An hourly view is also available.
- **Verify:** Tier values and hour ranges from the cost file.

## D-04. Night store cost: DECIDED

- **Rule (brief):** Total = cost per store per night x count of night-enabled store-nights in the analysis window, including empty ones. Divide by night orders.
- **Check:** Every run also computes the cost-file rule (spread over each store-night's orders) and reports the difference. The headline always uses the brief's rule.
- **Note:** The two sources conflict in principle for empty store-nights, so the rule above holds whatever the data shows.
- **Verify:** The night-enabled flag, the cost per store per night, and live nights per store.

## D-05. Repeat rate (Q8): DECIDED

- **Headline:** Of customers with at least one delivered night order since launch, the share with two or more delivered night orders since launch.
- **Also report, clearly labelled:** (a) two or more delivered orders of any kind since launch; (b) at least one further delivered order after the first night order.
- **Reason:** The metric is the night repeat rate. The any-order version mostly measures day ordering. The Q8 answer table shows all three with their definitions.

## D-06. On-time (Q5): DECIDED

- **Rule:** Delivered minutes <= promised minutes, delivered orders only.
- **Caveat:** The dataset documentation does not say when the delivery clock starts. State this in the report next to the on-time figures.

## D-07. Duplicate rule: DECIDED

- **Rule:** After timezone conversion (D-08), keep one row per order ID.
- **Verify:** Duplicate counts by type: identical, differing in some columns, differing only in timestamp. Confirm any timestamp difference equals a timezone offset. Record counts before and after.
- **Keep rule:** Keep the first row under a fixed sort order, stated in the script header.

## D-08. Timezone conversion: DECIDED

- **Rule:** Non-IST rows are converted using the offset derived from the data. Conversion happens before parsing, deduplication, and any hour logic.
- **Verify:** How non-IST rows are marked, and whether their hour distribution matches IST after the offset is applied. Record the count of converted rows.

## D-09. Conversion (M4): DECIDED

- **Headline:** Share of assigned customers with at least one delivered night order since launch. This matches the treatment, which applies to night orders.
- **Secondary:** Share with at least one delivered order at any hour since launch, as a spillover check.

## D-10. Week 1 and end date: DECIDED

- **Week 1:** 28 Sep to 4 Oct 2026, IST. Later weeks are 7-day blocks (Monday to Sunday).
- **End date:** Derived from the last order timestamp in IST. Include complete nights only. If the last night is incomplete, exclude it and report that.

## D-11. Dataset in public repository: DECIDED

- **Rule:** The project owner confirms the dataset is open source. Raw files and the cleaned Parquet file are committed. Note the dataset source in the README.

## D-12. Row count reporting: DECIDED

- **Rule:** Report the raw row count from the file, then the count after each cleaning step. Explain any difference from a figure stated elsewhere.

## D-13. Dashboard tool and hosting: DECIDED

- **Rule:** Streamlit, hosted on Streamlit Community Cloud (free). GitHub Pages serves static files only and cannot run a Streamlit server.
- **Netlify:** not used. It serves static sites and short functions, not a running Streamlit server.
- **Note:** Inactive apps sleep and need a manual wake-up. Open the app before it is reviewed.

## D-14. Refunds in margin: DECIDED

- **Rule:** Refund rows link to originals through the ID convention in the data. Refunded GMV is the absolute value of the refund row's GMV. Net revenue reversal = goods margin rate x refunded GMV. The delivery fee is not reversed.
- **Attribution:** Assign every refund to its original order's timestamp, hour band, city, store, customer, and week. Never group by the refund row's own timestamp. Q9 and the margin depend on this.
- **Verify:** The link convention, the split between full and partial refunds, and the time gap between each refund and its original order. Report the gap.

## D-15. Test rows: DECIDED

- **Rule:** Remove rows flagged as test before any other step. Also check for test customer IDs, and report any rows matched only by ID.

## D-16. Experiment treatment: DECIDED

- **Wording:** On post-launch orders in the night band, free_delivery customers pay a delivery fee of INR 0 and control customers pay INR 25. All other orders pay the same fee in both groups. The memo states that the control night fee is higher than the day fee.
- **Verify:** Delivery fee by group, band, and launch period in every run. If the pattern differs from this wording, stop and ask.

## D-17. Cost per order: DECIDED

- **Rule:** Rider cost and packaging apply to delivered orders only. Cancelled orders and refund rows carry no rider or packaging cost.
- **Verify:** The units in the cost files and what "per order" refers to.

## D-18. City standardisation: DECIDED

- **Rule:** Every spelling variant maps to its true city through one mapping table in `src/`. Trim whitespace and ignore case before mapping.
- **Verify:** Every distinct value is covered. Any unmapped value stops the run.

## D-19. Night store cost under filters: DECIDED

- **Rule:** Allocate to each night order: (cost per store-night x store-nights in its city and week) / night orders in that city and week. Margin stays correct under city, week, band, and group filters, and empty store-nights are included.
- **Verify:** The allocated total equals the total night store cost. If any city-week with cost has no night orders, stop and ask.

## D-20. Dashboard computation: DECIDED

- **Rule:** The app computes from the cleaned row-level file. No FastAPI or separate API service. Metric functions are shared with the pipeline.
- **Depends on:** D-11, because the cleaned file must be in the public repository.

## D-21. Chatbot design: DECIDED (revised; supersedes the Gemini design)

- **Rule:** A rule-based chatbot. No language model, no API key, no network call, and no data sent to any third party.
- **Mechanism:** Keyword and phrase rules map each question to one approved question type in `dashboard/chat_rules.py`. Each type calls the same function the dashboard uses, or reads a file in `outputs/`. The bot never generates a number.
- **Scope:** Data analysis and the night demand forecast for this dataset only. Everything else is declined, with two example questions the bot can answer.
- **Limits:** 300 characters per input. Inputs are never executed, never passed to a shell, and never used to build file paths. Nothing is stored beyond the browser session.
- **Withdrawn:** The Gemini models, free-tier quotas and limits, the `CHATBOT_ENABLED` kill switch, the API key handling, and the data-sharing disclosure. None of these apply.
- **Verify:** Each approved question returns the dashboard's value at default filters. Off-topic and rule-breaking inputs are declined, and each result is recorded.

## D-22. Night demand forecast: DECIDED

- **Rule:** A 4-week forecast of night orders. Baseline: seasonal-naive (same weekday, previous week). Also test a trend-adjusted variant, since the history is short and may include a ramp-up.
- **Evaluation:** Backtest on held-out recent weeks and show prediction intervals. If no model beats the baseline in the backtest, ship the baseline.
- **State:** The night history is short relative to the 4-week horizon.

## D-23. Break-even simulator: DECIDED

- **Rule:** Adjustable night fee, rider cost, store cost, and night store count, using the shared metric functions. Demand stays constant unless changed by the user.

## D-24. Query format: DECIDED

- **Rule:** The 12 questions are answered with one SQL file per question in `sql/`, run by DuckDB over the cleaned Parquet file. The pipeline and dashboard must return the same numbers.

## D-25. Chatbot fallback: DECIDED (revised)

- **Rule:** The chatbot is rule-based from the start, so there is no model to fall back from. If no rule matches, the bot lists the questions it can answer and never guesses. The dashboard works fully without the chatbot.

## D-26. Notebooks and scripts: DECIDED

- **Rule:** Scripts in `src/` (`audit.py`, `eda_clean.py`) produce every number and write it to `outputs/`. Notebooks only read `outputs/`, compute nothing, and save charts to `outputs/figures/`. Notebooks keep their saved outputs so the charts display on GitHub.
- **Audit charts:** Hour distribution by source before and after timezone conversion, weekly night and day volume, refund split and timing, city spellings, duplicate types, experiment fees, and store-night activity.
- **Packages:** One `requirements.txt` holds all packages (owner decision). If the deployment build becomes slow or fails, split notebook tools into a separate file.

## D-27. Reporting Q1, Q10, and Q11: DECIDED

- **Q1:** Delivered orders after cleaning, all 16 weeks, from the cleaned file.
- **Q10:** The headline is every duplicate row removed in the deduplication step, covering order rows and refund rows. Show the breakdown by row type. Duplicate rows removed earlier together with test rows are listed separately, so a reader can reconcile to any other count.
- **Q11:** The headline is raw rows stamped in UTC in the unmodified raw file. Show the count after test removal beside it.

## D-28. Experiment margin and store cost: DECIDED

- **Rule:** The night store cost is the same for both groups, because the same stores serve both. Treat it as a fixed cost in the experiment. The headline experiment margin is the difference in contribution per assigned customer, before the store cost. Report the store cost separately as a city-week break-even view.
- **Reason:** Allocating store cost per order makes it vary with each group's order count, which distorts the comparison (D-19).

## D-29. Comparison window for Night vs Day: DECIDED

- **Headline:** Post-launch Night against post-launch Day and Late, so both sides cover the same weeks.
- **Context:** Pre-launch Day and Late, shown in a separate labelled table, never mixed into the headline.

## D-30. Statistical tests and multiple comparisons: DECIDED

- **Continuous outcomes (order value, margin, order count):** bootstrap confidence intervals, 5,000 resamples, seed fixed. Welch t-test as a cross-check. Bootstrap is the headline because order value is skewed.
- **Conversion (share of customers ordering):** two-proportion z-test with a Wilson confidence interval.
- **City-level tests:** Holm-Bonferroni correction across the four cities.
- **Every table states the test used.**

## D-31. Novelty and spillover checks: DECIDED

- **Novelty:** Compare the treatment effect in Week 1 with Weeks 2 to 8, using an interaction test. Report both.
- **Spillover:** Check day orders (06:00 to 21:59) and late orders (22:00 to 23:59) separately. They have different rider-cost tiers and must not be pooled.

## D-32. Deduplication keys: DECIDED

- **Rule:** Order rows and refund rows are deduplicated separately, each on its own key: `order_id` for orders, and the `-R` ID for refunds. A refund row is never compared with an order row.
- **Differing duplicates:** Where duplicates differ in a column other than timestamp or city spelling, stop and report them. Do not choose a row silently.

## D-33. Forecast evaluation: DECIDED

- **Primary error metric:** MAE in orders per night. Also report RMSE.
- **Backtest:** Rolling origin. Train on Weeks 1 to 4 of night history, forecast Weeks 5 to 6; then train on Weeks 1 to 6, forecast Weeks 7 to 8. Report the mean of the two folds.
- **Prediction interval:** Empirical 80% and 95% quantiles of the backtest residuals.
- **Caveat:** Eight weeks of history is short. The report states this beside the forecast.

## D-34. Test rows matched only by customer ID: DECIDED

- **Rule:** Remove any row using a test customer ID, even when the test flag is missing. Record those rows separately in `data_quality.csv`.

## D-35. Refund reversal in contribution margin: DECIDED

- **Rule:** Contribution margin per order = goods margin, plus delivery fee, minus refund reversal, minus rider cost, minus packaging, minus allocated night store cost. Refund reversal is attributed to the original order (D-14).
- **Correction:** AGENTS.md section 7 omitted this term. Add it.

## D-36. Experiment balance and covariate adjustment: DECIDED

- **Finding (Stage 3):** Two pre-treatment measures differ between groups beyond chance: pre-launch order share and signup timing.
- **Rule:** The headline experiment estimate is covariate-adjusted for pre-launch order share and signup days (regression or CUPED-style adjustment). The unadjusted estimate is reported beside it as sensitivity.
- **Reporting:** The memo states the imbalance and the adjustment in one sentence.

## D-37. Refund basis check: DECIDED

- **Rule:** Stage 1 verifies whether refund GMV is before or after discount. Net revenue reversal uses the basis that matches D-02. If the basis is unclear, stop and ask.

## D-38. On-time comparison across bands: DECIDED

- **Finding (Stage 3):** Night orders carry a 15-minute promise and Day and Late orders carry 10 minutes. On-time % therefore compares different targets, not just delivery speed.
- **Rule:** Report on-time % by band with the promised minutes shown beside it. Also report on-time % within each promised-minutes group, so the band comparison is not driven by the target. Report delivered-minutes distributions separately, since they show night is slower.
- **Verify:** Before reporting, cross-tabulate promised minutes by band in the cleaned data. If the mapping is not exact, stop and ask.

## D-39. Pre-treatment GMV difference: DECIDED

- **Finding (Stage 3):** After adjustment, free-delivery customers had lower pre-launch GMV per customer (about ₹35, p ≈ 0.03).
- **Rule:** Surface this as a pre-treatment difference in the memo's risks. Add a pre-period sensitivity: compare the change from pre-launch to post-launch between groups (difference-in-differences). Report it beside the D-36 estimates.
- **Reason:** A pre-existing gap of this size can bias a simple post-launch comparison even after covariate adjustment.

## D-40. Period labels: DECIDED

- **Rule:** Two separate labels, never mixed. Pre-launch weeks: P1 to P8 (3 Aug to 27 Sep 2026). Post-launch weeks: L1 to L8 (28 Sep to 22 Nov 2026), where L1 is the launch week defined in D-10. "Week 1" alone is not used.
- **Applies to:** Pre-trend tests use P1 to P8. Novelty tests use L1 against L2 to L8. The DiD compares P-period to L-period.
- **Verify:** Every output file names its period labels in its header.

## D-41. Explaining a difference-in-differences result: DECIDED

- **Rule:** An explanation of a DiD sign or size is a hypothesis until it is tested. Stage 4 tests the cause before stating it. For any_order_share, the candidate cause is the pre-period gap (+1.05 pp favouring free delivery), and the test is the pre-trend and covariate-adjusted analysis.
- **Prohibited:** Explaining a result with "regression to the mean" or "ceiling effects" without a test that shows it.
- **Reporting:** Report the DiD, the pre-period gap, and the adjusted estimate together. Say explicitly that the sign flip is not evidence for or against an effect on ordering until the pre-trend check is done.

## D-42. Estimation and inference for Stage 4: DECIDED

- **Headline inference:** Bootstrap 95% CIs (5,000 resamples, seed 42), as per D-30.
- **Cross-check:** OLS with HC0 robust SEs, for D-36 adjusted estimates only.
- **Pre-trend test:** A linear slope of the treatment-by-period interaction over P1 to P8, with its CI. Non-rejection is reported as "no detectable pre-trend", not as proof of parallel trends. With eight weeks, power is limited, so the report says so.
- **Multiple testing:** Holm correction within each family: headline metrics, city-level tests, and spillover metrics are separate families.

## D-43. Difference-in-differences status: DECIDED

- **Finding (Stage 4):** Orders and GMV per customer show detectable pre-trends (P1 to P8, p = 0.033 and 0.020).
- **Rule:** The DiD is reported as sensitivity only. The headline post-period estimate is the D-36 covariate-adjusted ITT estimate. The memo states that the parallel-trends assumption is not supported.

## D-44. Novelty and the headline: DECIDED

- **Finding (Stage 4):** The weekly lift decays from +0.029 (L1) to zero (L8).
- **Rule:** The memo reports the L8 weekly effect beside the eight-week average. The average is not presented alone. Stage 5 tests whether the decay continues, stabilises, or reverses, and reports what the eight weeks can and cannot show.
- **Stage 5 result:** The weekly lift trend is declining (L1 to L8: −0.003375 per week, p < 0.0001; L2 to L8: −0.002640 per week). The convergence reflects both a fall in free-delivery orders and a small rise in control orders. Eight weeks cannot show whether the effect settles at zero or reverses.

## D-45. Decision metric: DECIDED

- **Rule:** The decision is based on incremental contribution per assigned customer, before the fixed store cost (D-28), since free delivery changes the margin per order as well as the order count. Order lift is reported as a driver, not as the outcome.

## D-46. Break-even base: DECIDED

- **Rule:** Break-even on the control base answers "should the INR 25 night fee stay?" Break-even on the blended base answers "is the current free-delivery arrangement profitable?" The memo reports both, each labelled with the question it answers.

## D-47. Margin decomposition check: DECIDED

- **Rule:** The weekly margin gap approximately equals −₹25 × control night orders per assigned customer. The residual is the margin earned on incremental orders plus small mix differences. The exact identity is `ΔCM_per_user = -25*ctrl_ord + Δord*CM_ex_fee_ctrl + fd_ord*(CM_ex_fee_fd - CM_ex_fee_ctrl)`, which must hold within ±₹0.01 per user. Stage 5 result: all eight weeks pass, with a maximum residual of 1e-06. The residual falls to zero by L8, when the incremental orders disappear.
- **Wording for the memo:** "Approximately equals, with the residual being margin earned on incremental orders."

## D-48. City robustness and the pilot recommendation: DECIDED

- **Finding (Stage 5):** Bengaluru stays above break-even under every sensitivity. Mumbai flips below break-even under D-17a (cancelled night orders cost INR 65) and sits 40 orders above it under strict fee reversal.
- **Rule:** The memo classifies Bengaluru as robust and Mumbai as conditional. Hyderabad and Gurugram remain below break-even under every scenario. No recommendation claims Mumbai breaks even unless the D-17 question is resolved.
- **Basis note:** The D-17a shortfall is +159 orders on the agent's calculation and +160 on an independent calculation with a ceiling convention. Both are below break-even. The exact integer must come from one code path, with its convention stated (see D-53).

## D-49. Dashboard design system: DECIDED (revised from Zippto logo)

- **Revision note:** Updated from initial teal/slate palette to a brand-derived palette extracted from `dashboard/img/Zippto logo.png` (2000×2000, dominant saturated color `#F81068` — 298,563 pixels, ~59% of chromatic pixels; secondary gold `#F8C010`).
- **Theme:** Light mode, dense analytics layout applied via `.streamlit/config.toml` and minimal targeted CSS.
- **Palette & WCAG AA contrast (computed programmatically):**
  - Canvas `#FDF8FA` / Card surface `#FFFFFF`
  - Brand primary `#B8004C` (accessible darkened `#F81068`): `6.68:1` on card, `6.36:1` on canvas, `6.68:1` white-on-brand (AA PASS)
  - Navy body text `#1E293B`: `14.63:1` on card, `13.92:1` on canvas (AA PASS)
  - Slate secondary text `#475569`: `7.58:1` on card (AA PASS)
  - Positive / gain `#0F766E` (teal): `5.47:1` on card (AA PASS)
  - Negative / loss `#9F1239` (crimson): `8.02:1` on card (AA PASS)
  - Caution `#92400E` (amber): `7.09:1` on card (AA PASS)
- **Chart accents (paired with signed value labels, never color alone):** Positive `#0F766E`, Negative `#9F1239`, Brand `#B8004C`, Neutral `#64748B`, Amber `#D97706`.
- **Note:** `ui-ux-pro-max` priority rules from `SKILL.md` were applied manually because `scripts/search.py` returned Permission Denied inside the sandbox.
- **Brand asset:** `dashboard/img/Zippto logo.png` (resolved from script path), displayed at `140px` width in sidebar and header.

## D-50. Forecast prediction intervals: DECIDED

- **Rule:** Report indicative empirical prediction intervals (80% and 95%) for horizon weeks 1 and 2 (`hw1`, `hw2`) only, with empirical backtest coverage (`n=14` per week) shown beside the chart. Horizon weeks 3 and 4 (`hw3`, `hw4`) are reported as **point forecasts only** (`not_estimated`, no extrapolated intervals).
- **Window:** Label the forecast window (`2026-11-23` to `2026-12-20 IST`, 28 nights) explicitly as **beyond dataset, no actuals** in both `forecast_4week.csv` and the dashboard.

## D-51. Pilot recommendation: DECIDED

- **Recommendation:** Pilot. End the free night fee and charge ₹25 at night in Bengaluru and Mumbai, under the randomised holdout in D-52. Bengaluru is robust (D-48). Mumbai is conditional on D-53. Hyderabad and Gurugram are consolidated from four stores to two only if the holdout confirms the ₹25 fee holds demand (D-54).
- **Reason:** Free night delivery costs about ₹12.73 per assigned customer before store cost, and the cost grows each week. Both control-base and blended-base results support ending the free fee. Hyderabad and Gurugram are below break-even in every scenario. The order lift fades to zero by L8, so it cannot justify the subsidy.
- **Alternatives considered:** Keep (not supported by the evidence). Kill all midnight to 04:00 delivery (too blunt, since Bengaluru clears its store cost at ₹25).
- **Owner approval:** Approved by the project owner.

## D-52. Pilot gate 1: randomised holdout: DECIDED (revised)

- **Revision reason:** The control arm's eight weeks at ₹25 are the observed ₹25 response. Gate 1 therefore does **not** re-test whether ₹0 lift "persists past week 8" — it confirms the ₹25 steady-state response and tests whether post-novelty retention/churn diverges between ₹0 and ₹25.
- **Design:** Bengaluru and Mumbai only, for six complete weeks (42 nights, Monday to Sunday). Half of assigned customers keep the ₹0 night fee and half pay ₹25. Evaluated on incremental contribution per assigned customer before fixed store cost (`D-45`).
- **Kill criteria & outcome rules:** End the ₹0 arm if the incremental margin before store cost stays negative, with the 95% bootstrap CI upper bound below zero; if the 95% CI straddles zero at Week 6, default to ₹25 (no uncompensated subsidy). Pause a city's night shift if the **₹25 arm** (scaled to full city volume, not blended CM) posts negative 6-week net night contribution after ₹2,300/store-night.
- **Estimated 6-week exposure:** Running the 50% ₹0 arm in Bengaluru and Mumbai (13,642 FD users) costs an estimated **₹1,30,289.07** (L1–L8 avg) to **₹1,75,895.77** (L8 run-rate) in foregone margin before store cost (`outputs/memo_metrics.csv`). Combined with Hyderabad & Gurugram interim 4-store ₹25 loss (₹3,12,747.42), total 6-week pilot exposure is **₹4,43,036.49 to ₹4,88,643.19**.
- **What it can prove:** The causal difference in margin, order frequency and repeat ordering between ₹0 and ₹25 over six weeks, and whether the ₹0 lift persists past the novelty period.
- **What it cannot prove:** Retention beyond week six, the exact saving from store exits, or demand in Hyderabad and Gurugram, which are not in the test.
- **Owner approval:** Approved by the project owner.

## D-53. Pilot gate 2: Mumbai cancellation cost: DECIDED

- **Finding:** Mumbai's delivered-only margin is 234 orders above break-even at ₹25. Break-even on a cancellation cost is ₹36.51 per cancelled night order if the full surplus is spread over all 379 cancelled Mumbai night orders. That is the conservative basis and the one used. A control-rate basis gives about ₹39.38. The agent reported ₹39.44 for this basis, which does not match the arithmetic and must be corrected in code.
- **Data gap:** The project files contain no rider payout ledger, so the cancellation cost cannot be measured from existing data.
- **Rule & timing:** Replace the gate with a two-week prospective audit by Operations and Finance, logging the actual rider payout and packaging write-off per cancelled night order in Mumbai (completing at Week 3). Note the conservative mixed basis: control-arm surplus (234 orders) spread across all 379 cancelled orders (159 ctrl + 220 FD). If the actual cost is at or above ₹36.51, freeze Mumbai's expansion and consolidate/pause Mumbai's night stores **after** the Week 6 Gate 1 readout (or isolate Bengaluru alone if Mumbai is paused early) so Gate 1 is not compromised mid-run.
- **Convention:** Integer break-even figures use `ceil(cost / margin)`, the first whole order count that covers the cost. Gaps are break-even minus actual orders, so negative means above break-even. Use this throughout.
- **Owner approval:** Approved by the project owner.

## D-54. Pilot gate 3: store consolidation: DECIDED

- **Basis:** Two night-enabled stores per city cost ₹2,57,600 per city over eight weeks (2 stores × 56 nights × ₹2,300). Break-even at two stores: Hyderabad 4,217 orders, Gurugram 4,438 orders (ceiling convention, control margin). Current actual orders are 5,061 and 5,239, so both would be above break-even if demand held.
- **Interim status (Weeks 1–6):** End free night delivery in Hyderabad and Gurugram immediately (₹25 fee), holding 4 stores open during the 6-week Gate 1 holdout (estimated 6-week net loss ₹3,12,747.42 at ₹25 control margin vs ₹4,17,691.74 at blended mix, `outputs/memo_metrics.csv`).
- **Rule & fallback:** Consolidate to two stores only if the Gate 1 ₹25 arm in Bengaluru and Mumbai retains at least 90% of the **Bengaluru + Mumbai L8 control order pace** (`0.08756` night orders/user/week, `outputs/memo_metrics.csv`), paired with direct Hyderabad/Gurugram Weeks 1–6 ₹25 demand review. **Fallback if <90%:** pause night delivery in Hyderabad and Gurugram rather than consolidating blindly. At **Week 12** (after six weeks at two stores), pause night delivery in a city fully if its cumulative net night contribution is below zero, or its on-time rate falls more than 5 percentage points below the Bengaluru + Mumbai L8 control rate (`79.59%`, subject to `D-06` clock-start caveat).
- **Memo length:** Keep the CFO memo strictly to **one page**; move full sensitivity tables, decomposition details, and city breakdowns to the report appendix.
- **Assumption:** Break-even at two stores assumes demand holds after consolidation. The holdout must test this before any store change.
- **Owner approval:** Approved by the project owner.

## Approval record

- D-51 to D-54 approved by the project owner: pilot recommendation; six-week randomised holdout in Bengaluru and Mumbai; Mumbai cancellation threshold of ₹36.51 with a two-week Operations and Finance audit; two-store consolidation in Hyderabad and Gurugram, conditional on the holdout.
- The memo is drafted on these decisions. Every figure in the memo must trace to a file in `outputs/`.
