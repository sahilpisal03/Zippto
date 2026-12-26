# 4-week night demand forecast (L1-L8 history -> 2026-11-23..2026-12-20 beyond dataset, no actuals).
# Applies: D-22, D-33, D-40.
# Models: seasonal_naive (baseline, lag 7) vs trend_adjusted_seasonal_naive (challenger).
# Backtest: rolling origin Fold 1 (train L1-L4 -> test L5-L6), Fold 2 (train L1-L6 -> test L7-L8); MAE primary, RMSE secondary.
# Prediction intervals: empirical 80% and 95% quantiles per horizon week (hw1, hw2 only; hw3-hw4 marked not_estimated).
# Reviewer checks: no negative forecasts, no leakage across folds, exact 28-night horizon, identical SHA-256 on 2 runs.

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from metrics import CITY_ORDER, LAUNCH_IST, OUT_DIR, load_clean_orders

SCRIPT_NAME = "src/forecast.py"
FC_DIR = OUT_DIR / "forecast"
HORIZON_DAYS = 28  # 4 weeks beyond dataset: 2026-11-23..2026-12-20 IST


def predict_seasonal_naive(train: np.ndarray, horizon: int) -> np.ndarray:
    """Repeat the last observed 7-day cycle (same weekday, lag 7)."""
    last_week = train[-7:]
    idx = np.arange(horizon) % 7
    return last_week[idx].astype(np.float64)


def predict_trend_seasonal_naive(train: np.ndarray, horizon: int) -> np.ndarray:
    """Seasonal-naive plus linear daily trend fitted over the training window."""
    base = predict_seasonal_naive(train, horizon)
    n = len(train)
    t = np.arange(n, dtype=np.float64)
    t_c = t - t.mean()
    slope = float((t_c * (train - train.mean())).sum() / (t_c ** 2).sum())
    # Offset relative to the midpoint of the last observed 7-day cycle
    last_mid = n - 4.0
    h_t = np.arange(n, n + horizon, dtype=np.float64)
    return np.maximum(0.0, base + slope * (h_t - last_mid))


def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.mean(np.abs(y_true - y_pred)))


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(math.sqrt(np.mean((y_true - y_pred) ** 2)))


def main() -> None:
    FC_DIR.mkdir(parents=True, exist_ok=True)
    df = load_clean_orders()
    post_night = df.loc[df["is_delivered"] & df["since_launch"] & df["is_night"]].copy()
    max_date = post_night["ist_date"].max()
    all_dates = pd.date_range(LAUNCH_IST, max_date, freq="D")
    assert len(all_dates) == 56, f"Expected 56 nights (L1-L8), got {len(all_dates)}"

    future_dates = pd.date_range(max_date + pd.Timedelta(days=1), periods=HORIZON_DAYS, freq="D")
    bt_rows: list[dict] = []
    res_rows: list[dict] = []
    cov_rows: list[dict] = []
    fc_rows: list[dict] = []

    scopes = ["ALL_CITIES"] + CITY_ORDER
    for scope in scopes:
        sub = post_night if scope == "ALL_CITIES" else post_night.loc[post_night["city"] == scope]
        daily = sub.groupby("ist_date").size().reindex(all_dates, fill_value=0).to_numpy(dtype=np.float64)

        folds = [
            ("Fold_1", "L1-L4", "L5-L6", 28, 42),
            ("Fold_2", "L1-L6", "L7-L8", 42, 56),
        ]
        model_preds: dict[str, list[dict]] = {"seasonal_naive": [], "trend_adjusted_seasonal_naive": []}
        fold_metrics: dict[str, list[tuple[float, float]]] = {"seasonal_naive": [], "trend_adjusted_seasonal_naive": []}

        for fold_name, train_lbl, test_lbl, tr_end, te_end in folds:
            tr = daily[:tr_end]
            te = daily[tr_end:te_end]
            te_dates = all_dates[tr_end:te_end]
            h = len(te)
            for m_name, fn in [
                ("seasonal_naive", predict_seasonal_naive),
                ("trend_adjusted_seasonal_naive", predict_trend_seasonal_naive),
            ]:
                pred = fn(tr, h)
                f_mae = mae(te, pred)
                f_rmse = rmse(te, pred)
                fold_metrics[m_name].append((f_mae, f_rmse))
                bt_rows.append(
                    {
                        "scope": scope,
                        "model": m_name,
                        "fold": fold_name,
                        "train_periods": train_lbl,
                        "test_periods": test_lbl,
                        "mae_orders_per_night": round(f_mae, 2),
                        "rmse_orders_per_night": round(f_rmse, 2),
                        "selected_for_forecast": False,
                        "script": SCRIPT_NAME,
                    }
                )
                for step_i in range(h):
                    h_week = (step_i // 7) + 1
                    residual = float(te[step_i] - pred[step_i])
                    model_preds[m_name].append(
                        {
                            "scope": scope,
                            "model": m_name,
                            "fold": fold_name,
                            "date_ist": str(te_dates[step_i].date()),
                            "horizon_day": step_i + 1,
                            "horizon_week": h_week,
                            "actual_orders": float(te[step_i]),
                            "predicted_orders": round(float(pred[step_i]), 2),
                            "residual": round(residual, 2),
                            "script": SCRIPT_NAME,
                        }
                    )

        # Mean across 2 folds & selection rule (D-22: challenger must strictly beat baseline MAE)
        mean_mae = {m: float(np.mean([x[0] for x in v])) for m, v in fold_metrics.items()}
        mean_rmse = {m: float(np.mean([x[1] for x in v])) for m, v in fold_metrics.items()}
        selected = "trend_adjusted_seasonal_naive" if mean_mae["trend_adjusted_seasonal_naive"] < mean_mae["seasonal_naive"] else "seasonal_naive"

        for r in bt_rows:
            if r["scope"] == scope and r["model"] == selected:
                r["selected_for_forecast"] = True
        for m_name in ["seasonal_naive", "trend_adjusted_seasonal_naive"]:
            bt_rows.append(
                {
                    "scope": scope,
                    "model": m_name,
                    "fold": "MEAN_2_FOLDS",
                    "train_periods": "L1-L4 / L1-L6",
                    "test_periods": "L5-L6 / L7-L8",
                    "mae_orders_per_night": round(mean_mae[m_name], 2),
                    "rmse_orders_per_night": round(mean_rmse[m_name], 2),
                    "selected_for_forecast": (m_name == selected),
                    "script": SCRIPT_NAME,
                }
            )
            res_rows.extend(model_preds[m_name])

        # Empirical 80% and 95% quantiles per horizon week from SELECTED model's backtest residuals (hw1 & hw2 only)
        sel_res_df = pd.DataFrame(model_preds[selected])
        q_by_hw: dict[int, tuple[float, float, float, float]] = {}
        for hw in [1, 2]:
            r_vals = sel_res_df.loc[sel_res_df["horizon_week"] == hw, "residual"].to_numpy(dtype=np.float64)
            q025, q10, q90, q975 = np.quantile(r_vals, [0.025, 0.10, 0.90, 0.975])
            q_by_hw[hw] = (float(q025), float(q10), float(q90), float(q975))
            cov80 = float(((r_vals >= q10) & (r_vals <= q90)).mean() * 100.0)
            cov95 = float(((r_vals >= q025) & (r_vals <= q975)).mean() * 100.0)
            cov_rows.append(
                {
                    "scope": scope,
                    "selected_model": selected,
                    "horizon_week": hw,
                    "n_residuals": int(len(r_vals)),
                    "nominal_80_pct": 80.0,
                    "empirical_80_pct": round(cov80, 1),
                    "width_80": round(float(q90 - q10), 2),
                    "nominal_95_pct": 95.0,
                    "empirical_95_pct": round(cov95, 1),
                    "width_95": round(float(q975 - q025), 2),
                    "interval_status": f"empirical_backtest_hw{hw}",
                    "script": SCRIPT_NAME,
                }
            )
        for hw in [3, 4]:
            cov_rows.append(
                {
                    "scope": scope,
                    "selected_model": selected,
                    "horizon_week": hw,
                    "n_residuals": 0,
                    "nominal_80_pct": 80.0,
                    "empirical_80_pct": "",
                    "width_80": "",
                    "nominal_95_pct": 95.0,
                    "empirical_95_pct": "",
                    "width_95": "",
                    "interval_status": "not_estimated",
                    "script": SCRIPT_NAME,
                }
            )

        # Produce 4-week (28-night) forecast beyond dataset
        pt_base = predict_seasonal_naive(daily, HORIZON_DAYS)
        pt_chall = predict_trend_seasonal_naive(daily, HORIZON_DAYS)
        pt_sel = pt_chall if selected == "trend_adjusted_seasonal_naive" else pt_base

        for i, fdate in enumerate(future_dates):
            h_day = i + 1
            h_week = (i // 7) + 1
            p = float(pt_sel[i])
            if h_week in (1, 2):
                q025, q10, q90, q975 = q_by_hw[h_week]
                pi80_lo = round(max(0.0, p + q10), 2)
                pi80_hi = round(max(0.0, p + q90), 2)
                pi95_lo = round(max(0.0, p + q025), 2)
                pi95_hi = round(max(0.0, p + q975), 2)
                int_src = f"empirical_backtest_hw{h_week}"
            else:
                pi80_lo = ""
                pi80_hi = ""
                pi95_lo = ""
                pi95_hi = ""
                int_src = "not_estimated"
            fc_rows.append(
                {
                    "scope": scope,
                    "forecast_date_ist": str(fdate.date()),
                    "weekday": fdate.strftime("%a"),
                    "horizon_day": h_day,
                    "horizon_week": h_week,
                    "data_window_status": "beyond_dataset_no_actuals",
                    "selected_model": selected,
                    "forecast_orders": round(max(0.0, p), 2),
                    "baseline_seasonal_naive": round(max(0.0, float(pt_base[i])), 2),
                    "challenger_trend_adjusted": round(max(0.0, float(pt_chall[i])), 2),
                    "pi80_lo": pi80_lo,
                    "pi80_hi": pi80_hi,
                    "pi95_lo": pi95_lo,
                    "pi95_hi": pi95_hi,
                    "interval_source": int_src,
                    "caveat": "Short history (8 weeks L1-L8) relative to 4-week horizon (D-22, D-33)",
                    "script": SCRIPT_NAME,
                }
            )

    pd.DataFrame(bt_rows).to_csv(FC_DIR / "forecast_backtest.csv", index=False, lineterminator="\n")
    pd.DataFrame(res_rows).to_csv(FC_DIR / "forecast_residuals.csv", index=False, lineterminator="\n")
    pd.DataFrame(cov_rows).to_csv(FC_DIR / "forecast_coverage.csv", index=False, lineterminator="\n")

    ac_hw1 = next(r for r in cov_rows if r["scope"] == "ALL_CITIES" and r["horizon_week"] == 1)
    ac_hw2 = next(r for r in cov_rows if r["scope"] == "ALL_CITIES" and r["horizon_week"] == 2)
    fc_header = (
        "# NOTE: Forecast window 2026-11-23 to 2026-12-20 IST (28 nights) is BEYOND THE DATASET (no actuals exist).\n"
        f"# Empirical intervals (hw1, hw2 only; n=14 each): ALL_CITIES hw1 cov80={ac_hw1['empirical_80_pct']}% cov95={ac_hw1['empirical_95_pct']}%, hw2 cov80={ac_hw2['empirical_80_pct']}% cov95={ac_hw2['empirical_95_pct']}% (indicative only).\n"
        "# hw3 and hw4 interval columns are intentionally blank (interval_source=not_estimated); not covered by 2-week backtest folds.\n"
        "# Short history caveat (D-22, D-33): 8 weeks (L1-L8) of night history relative to a 4-week forecast horizon.\n"
    )
    (FC_DIR / "forecast_4week.csv").write_text(
        fc_header + pd.DataFrame(fc_rows).to_csv(index=False, lineterminator="\n"),
        encoding="utf-8",
    )
    print(f"Wrote 4 forecast CSVs to {FC_DIR}")


if __name__ == "__main__":
    main()
