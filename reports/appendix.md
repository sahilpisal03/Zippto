# Zippto Night Owl — Report Appendix (Supporting the One-Page CFO Memo)

*This appendix holds all file paths, decision IDs, formulas, multi-city tables, sensitivity matrices, and risk diagnostics kept out of the one-page CFO memo.*

---

## Table A1. Four-City Night Break-Even Summary (`L1–L8`, 4 Stores = ₹5,15,200/city)

Convention (`D-53`): `break-even orders = ceil(cost / margin)`; `gap = break-even − actual` (negative = surplus above break-even). Source: `outputs/experiment/experiment_city_breakeven.csv`, `outputs/unit_economics.csv`.

| City | Night Orders (`L1–L8`) | CM / Order (Blended) | Net Night CM (Blended) | Control Base (`₹25` — keep fee?) | Blended Base (current mix profitable?) | Status (`D-48`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Bengaluru | 10,070 | −₹4.69 | −₹47,252.86 | −1,310 (1,310 surplus) | +1,017 (1,017 short) | Robust |
| Mumbai | 8,973 | −₹12.34 | −₹1,10,717.87 | −234 (234 surplus) | +2,457 (2,457 short) | Conditional (`D-53`) |
| Hyderabad | 5,061 | −₹54.67 | −₹2,76,700.42 | +3,372 (3,372 short) | +5,872 (5,872 short) | Below BE |
| Gurugram | 5,239 | −₹53.49 | −₹2,80,221.90 | +3,636 (3,636 short) | +6,248 (6,248 short) | Below BE |

All-cities minimum break-even fee (at 16 stores, constant demand, store cost spread over all night orders, fee where contribution = 0): Control **₹36.10**, Blended **₹35.94** (`dashboard/simulator.py`).

---

## Table A2. Sensitivity Matrix (`L1–L8`, `outputs/sensitivity.csv`)

| Decision ID | Scenario | Night CM / Order | Night Total CM | `D-45` Margin Diff / User (95% CI) | BEN Ctrl Gap | MUM Ctrl Gap | HYD Ctrl Gap | GUR Ctrl Gap |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| HEADLINE | Approved rules (`D-04`, `D-14`, `D-17`, `D-35`) | −₹24.36 | −₹7,14,893.05 | −₹12.73 [−₹14.33, −₹11.14] | −1,310 | −234 | +3,372 | +3,636 |
| `D-04` | Active store-nights only (0 empty nights) | −₹24.36 | −₹7,14,893.05 | −₹12.73 [−₹14.37, −₹11.12] | −1,310 | −234 | +3,372 | +3,636 |
| `D-14a` | Exclude refunds (₹0 reversal) | −₹21.52 | −₹6,31,513.43 | −₹12.48 [−₹14.16, −₹10.77] | −1,737 | −654 | +3,081 | +3,197 |
| `D-14b` | Attribute refunds by refund timestamp (+360 min) | −₹25.31 | −₹7,42,804.66 | −₹12.48 [−₹14.19, −₹10.78] | −1,110 | −100 | +3,648 | +3,770 |
| `D-14c` | Full fee reversal on any refunded order | −₹24.89 | −₹7,30,368.05 | −₹11.99 [−₹13.62, −₹10.34] | −1,135 | −40 | +3,494 | +3,814 |
| `D-17a` | ₹65 rider + packaging on all 1,253 cancelled orders | −₹27.14 | −₹7,96,338.05 | −₹13.15 [−₹14.70, −₹11.60] | −857 | **+193** | +3,734 | +4,094 |

---

## Table A3. Pilot Gate Formulas & Exposure Scaling (`D-51`–`D-54`)

| Gate | Metric / Threshold | Formula & Basis | Source |
| :--- | :--- | :--- | :--- |
| **Gate 1 (`D-52`)** | 6-week ₹0 holdout vs ₹25 (Bengaluru & Mumbai, 42 nights) | **Recomputed from underlying inputs (15% holdout):** `bm_total_users = 27,015` (`13,642` FD + `13,373` Ctrl); `n_15 = round(27,015 × 0.15) = 4,052`. L1–L8 unadjusted avg: `4,052 × 12.734112 × 6/8 = ₹38,698.97` (**₹0.39 lakh**; D-36 adj: `₹38,745.85`). L8 run-rate: `4,052 × 2.148949 × 6 = ₹52,245.25` (**₹0.52 lakh**). *Incremental vs ₹25.* (Note: `outputs/memo_metrics.csv` retains the 50.5% split baseline `₹1,30,289.07`–`₹1,75,895.77`.) | `outputs/experiment/experiment_by_city.csv`, `experiment_headline.csv`, `experiment_weekly_margin.csv` |
| **Gate 2 (`D-53`)** | Mumbai cancellation threshold: **₹36.51** | `₹13,836.76 / 379 cancelled orders` (159 ctrl + 220 FD). Conservative mixed control-surplus / all-cancelled denominator. `rider_payout_ledger_exists = False`. At ₹65/cancelled order, gap flips from `−234` to **`+193`**. | `outputs/pilot_thresholds.csv` |
| **Gate 3 (`D-54`)** | 2-store break-even (8 wks = 56 nights; 6 wks = 42 nights) | Hyderabad: `ceil(257600 / 61.099417) = 4,217` (8 wks), **`ceil(4,217 × 6/8) = 3,163` (6 wks)**. Gurugram: `ceil(257600 / 58.056871) = 4,438` (8 wks), **`ceil(4,438 × 6/8) = 3,329` (6 wks)**. Rule (one line): consolidate only if **both** 6-week orders ≥ `3,163` (HYD) / `3,329` (GUR) **and** BEN+MUM retain ≥90% of L8 control pace (`0.08756` orders/user/wk). Week 12 on-time floor: **`74.59%`** = BEN+MUM L8 control (`79.59%`) − 5 pp. Current `L1–L8` night on-time baseline: HYD **`80.08%`**, GUR **`79.92%`** (HYD+GUR L8 control: `79.66%`). | `outputs/pilot_thresholds.csv`, `outputs/memo_metrics.csv`, `outputs/unit_economics.csv` |
| **Interim HYD+GUR** | 6-week operating loss at 4 stores on ₹25 | `((5061 × 61.10 − 515200) + (5239 × 58.06 − 515200)) × 6/8 = −₹3,12,747.42` (*total vs shutdown*, constant demand). | `outputs/memo_metrics.csv` |

---

## Table A4. Memo Figure Provenance (Source File for Every Number)

| Memo Figure | Exact Value | Source File |
| :--- | :---: | :--- |
| Night CM/order (after store cost) | −₹24.36 (95% CI [−₹24.96, −₹23.77]) | `outputs/unit_economics.csv` (+ `orders_clean.parquet` SE) |
| Night CM/order (before store cost) | +₹45.87 (95% CI [+₹45.27, +₹46.46]) | `outputs/unit_economics.csv` (+ `orders_clean.parquet` SE) |
| 8-week free-delivery subsidy cost (adjusted) | −₹2,68,989.75 / ₹2.69 lakh (95% CI [−₹3,01,516.83, −₹2,34,335.82]) | `outputs/memo_metrics.csv`, `outputs/experiment/experiment_headline.csv` |
| L8 order lift | −0.000024 orders/user (95% CI [−0.0064, +0.0064], `p = 0.9941`) | `outputs/experiment/experiment_novelty.csv` |
| Night repeat rate (2+ delivered night orders) | 85.72% (7,687/8,968; Wilson 95% CI [84.98%, 86.42%]) | `outputs/sensitivity.csv` (`D-05`) |
| Mumbai cancellation threshold / stress gap | ₹36.51 / +193 orders | `outputs/pilot_thresholds.csv` (`D-53`) |
| 2-store break-even (8 weeks, HYD / GUR) | 4,217 / 4,438 orders | `outputs/pilot_thresholds.csv` (`D-54`) |
| BEN+MUM L8 control pace / on-time % | 0.08756 orders/user/wk / 79.59% | `outputs/memo_metrics.csv` |
| 6-week combined pilot exposure (15% holdout) | ₹3.51 lakh – ₹3.65 lakh (`₹3,51,446.39` – `₹3,64,992.67`) | Recomputed from raw inputs (`4,052` users) + `outputs/memo_metrics.csv` HYD/GUR loss |
| Current HYD / GUR night on-time baseline (`L1–L8`) | 80.08% / 79.92% (HYD+GUR L8 ctrl: 79.66%) | `outputs/unit_economics.csv` (`orders_clean.parquet`) |

---

## Full Risk & Method Diagnostics

- **Randomisation & balance (`D-36`, `D-39`):** No SRM (`p = 0.3389`, `21,098` FD vs `20,902` Ctrl, `outputs/experiment/experiment_srm.csv`). Pre-launch adjusted GMV was ₹35.26 lower in FD (`p = 0.0292`, `outputs/eda_clean_experiment_balance_adjusted.csv`).
- **Pre-trends & DiD (`D-43`):** `P1–P8` slopes show detectable pre-trends in orders (`p = 0.0311`) and GMV (`p = 0.0190`, `outputs/experiment/experiment_pretrends.csv`). DiD (+0.1358 orders/user, +₹85.10 GMV/user, `outputs/experiment/experiment_did.csv`) is sensitivity-only.
- **Weekly margin decomposition (`D-47`):** Exact 3-term identity `ΔCM = −25×ctrl_ord + Δord×CM_ctrl + fd_ord×(CM_fd − CM_ctrl)` passes 8/8 weeks (max residual `₹0.000001`, `outputs/validation.csv`).
- **On-time clock start (`D-06`, `D-38`):** `data/raw/DATA_README.md` does not document when `delivered_minutes` starts. Night orders carry a 15-min promise vs 10-min Day/Late.
- **On-time floor basis (`D-54`):** The Week 12 on-time floor (`74.59%`) is derived from the **Bengaluru and Mumbai** `L8` control night on-time baseline (`79.59% − 5 pp`), not from Hyderabad (`80.08%` `L1–L8`) or Gurugram (`79.92%` `L1–L8`).
- **Repeat rate definitions (`D-05`):** 85.72% (2+ night orders, descriptive headline), 97.97% (2+ any order), 94.77% (2+ from/after first night order, incl. first).
- **Forecast (`D-22`, `D-33`, `D-50`):** `seasonal_naive` MAE `19.14`/night (`outputs/forecast/forecast_backtest.csv`); empirical intervals for `hw1`/`hw2` only (`n = 14`, `71.4%`/`85.7%` coverage), `hw3`/`hw4` `not_estimated`. Window 23 Nov – 20 Dec 2026 is beyond the dataset with no actuals after 22 Nov 2026.
