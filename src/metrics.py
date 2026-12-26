# Shared metric functions for pipeline, DuckDB validation, dashboard (D-20), simulator (D-23), and chatbot (D-21).
# Applies: D-01..D-06, D-10, D-14, D-17, D-19, D-20, D-29, D-35, D-40.
# Period labels (D-40): pre-launch weeks P1-P8 (2026-08-03..2026-09-27), post-launch weeks L1-L8 (2026-09-28..2026-11-22).
# Running directly writes outputs/metrics_summary.csv for reproducibility verification.
# Reviewer checks: formula matches D-02/D-35, pre/post never pooled (D-29), and two runs yield identical SHA-256.

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PARQUET_PATH = ROOT / "data" / "processed" / "orders_clean.parquet"
COST_SHEET_PATH = ROOT / "data" / "raw" / "cost_sheet.json"
OUT_DIR = ROOT / "outputs"
SCRIPT_NAME = "src/metrics.py"
LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")
BAND_ORDER = ["night", "day", "late"]
CITY_ORDER = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]


def load_cost_sheet() -> dict:
    return json.loads(COST_SHEET_PATH.read_text(encoding="utf-8"))


def add_period_labels(df: pd.DataFrame) -> pd.DataFrame:
    """Attach D-40 period labels: P1..P8 (pre-launch) and L1..L8 (post-launch)."""
    out = df.copy()
    cal_w = out["calendar_week"].astype(int)
    out["period_label"] = [f"L{w - 8}" if w >= 9 else f"P{w}" for w in cal_w]
    out["period_group"] = ["L1-L8" if w >= 9 else "P1-P8" for w in cal_w]
    return out


def load_clean_orders() -> pd.DataFrame:
    df = pd.read_parquet(PARQUET_PATH)
    return add_period_labels(df)


def filter_orders(
    df: pd.DataFrame,
    cities: Iterable[str] | None = None,
    hour_bands: Iterable[str] | None = None,
    period_labels: Iterable[str] | None = None,
    experiment_groups: Iterable[str] | None = None,
    since_launch_only: bool = False,
) -> pd.DataFrame:
    out = df
    if since_launch_only:
        out = out.loc[out["since_launch"]]
    if cities is not None:
        out = out.loc[out["city"].isin(list(cities))]
    if hour_bands is not None:
        out = out.loc[out["hour_band"].isin(list(hour_bands))]
    if period_labels is not None:
        out = out.loc[out["period_label"].isin(list(period_labels))]
    if experiment_groups is not None:
        out = out.loc[out["experiment_group"].isin(list(experiment_groups))]
    return out


def compute_kpis(df: pd.DataFrame) -> dict[str, float | int]:
    """Compute core KPIs from a row-level cleaned orders DataFrame (D-02, D-14, D-17, D-19, D-35)."""
    n_all = int(len(df))
    deliv = df.loc[df["is_delivered"]]
    n_del = int(len(deliv))
    n_canc = n_all - n_del
    if n_del == 0:
        return {
            "orders_all": n_all,
            "orders_delivered": 0,
            "orders_cancelled": n_canc,
            "cancellation_rate_pct": round(n_canc / n_all * 100.0, 2) if n_all else 0.0,
            "gmv_inr": 0.0,
            "refund_gmv_inr": 0.0,
            "net_gmv_inr": 0.0,
            "aov_inr": 0.0,
            "discount_inr": 0.0,
            "delivery_fee_inr": 0.0,
            "goods_margin_inr": 0.0,
            "refund_reversal_inr": 0.0,
            "net_revenue_inr": 0.0,
            "rider_cost_inr": 0.0,
            "packaging_cost_inr": 0.0,
            "night_store_cost_inr": 0.0,
            "cm_before_store_cost_inr": 0.0,
            "contribution_margin_inr": 0.0,
            "margin_per_order_inr": 0.0,
            "on_time_pct": 0.0,
            "refund_rate_pct": 0.0,
        }

    margin_rate = float(load_cost_sheet()["gross_margin_on_goods"])
    gmv = float(deliv["gmv"].sum())
    refund_gmv = float(deliv["refund_gmv"].sum())
    discount = float(deliv["discount"].sum())
    fee = float(deliv["delivery_fee"].sum())
    goods_margin = margin_rate * (gmv - discount)
    refund_rev = float(deliv["refund_net_revenue_reversal"].sum())
    net_rev = float(deliv["net_revenue"].sum())
    rider = float(deliv["rider_cost"].sum())
    pkg = float(deliv["packaging_cost"].sum())
    store = float(deliv["allocated_night_store_cost"].sum())
    cm = float(deliv["contribution_margin"].sum())
    cm_before_store = cm + store
    on_time_cnt = int(deliv["is_on_time"].sum())

    return {
        "orders_all": n_all,
        "orders_delivered": n_del,
        "orders_cancelled": n_canc,
        "cancellation_rate_pct": round(n_canc / n_all * 100.0, 2) if n_all else 0.0,
        "gmv_inr": round(gmv, 2),
        "refund_gmv_inr": round(refund_gmv, 2),
        "net_gmv_inr": round(gmv - refund_gmv, 2),
        "aov_inr": round(gmv / n_del, 2),
        "discount_inr": round(discount, 2),
        "delivery_fee_inr": round(fee, 2),
        "goods_margin_inr": round(goods_margin, 2),
        "refund_reversal_inr": round(refund_rev, 2),
        "net_revenue_inr": round(net_rev, 2),
        "rider_cost_inr": round(rider, 2),
        "packaging_cost_inr": round(pkg, 2),
        "night_store_cost_inr": round(store, 2),
        "cm_before_store_cost_inr": round(cm_before_store, 2),
        "contribution_margin_inr": round(cm, 2),
        "margin_per_order_inr": round(cm / n_del, 2),
        "on_time_pct": round(on_time_cnt / n_del * 100.0, 2),
        "refund_rate_pct": round(refund_gmv / gmv * 100.0, 2) if gmv else 0.0,
    }


def compute_repeat_rates(df: pd.DataFrame) -> pd.DataFrame:
    """Compute all three D-05 night repeat-rate definitions on post-launch (L1-L8) delivered orders."""
    post_del = df.loc[df["is_delivered"] & df["since_launch"]]
    post_night = post_del.loc[post_del["is_night"]]
    night_custs = set(post_night["customer_id"].unique())
    denom = len(night_custs)

    n_night2 = int((post_night.groupby("customer_id").size() >= 2).sum())
    n_any2 = int((post_del.loc[post_del["customer_id"].isin(night_custs)].groupby("customer_id").size() >= 2).sum())

    first_night_ts = post_night.groupby("customer_id")["created_at_ist"].min()
    after_df = post_del.loc[post_del["customer_id"].isin(night_custs)].copy()
    after_df["first_night_ts"] = after_df["customer_id"].map(first_night_ts)
    n_after2 = int((after_df.loc[after_df["created_at_ist"] >= after_df["first_night_ts"]].groupby("customer_id").size() >= 2).sum())

    rows = [
        ("headline_night_2plus", "2+ delivered night orders (L1-L8)", True, n_night2, denom, round(n_night2 / denom * 100.0, 2)),
        ("comparison_any_2plus", "2+ delivered orders of any kind (L1-L8)", False, n_any2, denom, round(n_any2 / denom * 100.0, 2)),
        ("comparison_after_first_night_2plus", "2+ delivered orders from/after first night order (L1-L8)", False, n_after2, denom, round(n_after2 / denom * 100.0, 2)),
    ]
    return pd.DataFrame(rows, columns=["metric_id", "label", "is_headline", "numerator_customers", "denominator_customers", "repeat_rate_pct"])


def compute_unit_economics(df: pd.DataFrame) -> pd.DataFrame:
    """Compute post-launch (L1-L8) unit economics by city & band plus separate P1-P8 context (D-29, D-35, D-40)."""
    rows: list[dict] = []
    for window_label, period_group, flag in [
        ("post_launch_headline", "L1-L8", True),
        ("pre_launch_context", "P1-P8", False),
    ]:
        w_df = df.loc[df["since_launch"] == flag]
        cities = ["ALL_CITIES"] + sorted(w_df["city"].unique().tolist())
        for city in cities:
            c_df = w_df if city == "ALL_CITIES" else w_df.loc[w_df["city"] == city]
            for band in BAND_ORDER + ["ALL_NON_NIGHT"]:
                if band == "ALL_NON_NIGHT":
                    sub = c_df.loc[c_df["hour_band"].isin(["day", "late"])]
                else:
                    sub = c_df.loc[c_df["hour_band"] == band]
                k = compute_kpis(sub)
                n = int(k["orders_delivered"])
                if n == 0:
                    continue
                rows.append(
                    {
                        "window": window_label,
                        "period_labels": period_group,
                        "city": city,
                        "hour_band": band,
                        "delivered_orders": n,
                        "gmv_inr": k["gmv_inr"],
                        "aov_inr": k["aov_inr"],
                        "goods_margin_per_order": round(k["goods_margin_inr"] / n, 2),
                        "delivery_fee_per_order": round(k["delivery_fee_inr"] / n, 2),
                        "refund_reversal_per_order": round(-k["refund_reversal_inr"] / n, 2),
                        "net_revenue_per_order": round(k["net_revenue_inr"] / n, 2),
                        "rider_cost_per_order": round(-k["rider_cost_inr"] / n, 2),
                        "packaging_cost_per_order": round(-k["packaging_cost_inr"] / n, 2),
                        "cm_before_store_cost_per_order": round(k["cm_before_store_cost_inr"] / n, 2),
                        "night_store_cost_per_order": round(-k["night_store_cost_inr"] / n, 2),
                        "contribution_margin_per_order": k["margin_per_order_inr"],
                        "total_contribution_margin_inr": k["contribution_margin_inr"],
                        "is_margin_positive": bool(k["margin_per_order_inr"] > 0),
                        "on_time_pct": k["on_time_pct"],
                        "refund_rate_pct": k["refund_rate_pct"],
                        "script": SCRIPT_NAME,
                    }
                )
    return pd.DataFrame(rows)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = load_clean_orders()
    summary_rows: list[dict] = []
    for scope_name, period_labels, note, sub in [
        ("all_16_weeks", "P1-P8,L1-L8", "WARNING: pools P1-P8 and L1-L8; do not use as a launch comparison (D-29, D-40).", df),
        ("post_launch_all", "L1-L8", "Post-launch weeks L1-L8 (2026-09-28..2026-11-22 IST).", df.loc[df["since_launch"]]),
        ("post_launch_night", "L1-L8", "Post-launch night 00:00-03:59 IST.", df.loc[df["since_launch"] & (df["hour_band"] == "night")]),
        ("post_launch_day", "L1-L8", "Post-launch day 06:00-21:59 IST.", df.loc[df["since_launch"] & (df["hour_band"] == "day")]),
        ("post_launch_late", "L1-L8", "Post-launch late 22:00-23:59 IST.", df.loc[df["since_launch"] & (df["hour_band"] == "late")]),
        ("pre_launch_all", "P1-P8", "Pre-launch context P1-P8 (2026-08-03..2026-09-27 IST); never mix into headline.", df.loc[~df["since_launch"]]),
    ]:
        k = compute_kpis(sub)
        summary_rows.append({"scope": scope_name, "period_labels": period_labels, "note": note, **k, "script": SCRIPT_NAME})

    out_path = OUT_DIR / "metrics_summary.csv"
    pd.DataFrame(summary_rows).to_csv(out_path, index=False, lineterminator="\n")


if __name__ == "__main__":
    main()
