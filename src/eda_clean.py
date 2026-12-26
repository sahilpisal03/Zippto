# Stage 3 EDA on cleaned orders (Priority Groups 1, 2 & 3): full cleaned-data exploration.
# Applies: D-01..D-06, D-10, D-14, D-16, D-17, D-19, D-26, D-28..D-31, D-35..D-39.
# Inputs: data/processed/orders_clean.parquet, data/raw/customers.csv, data/raw/experiment_assignment.csv.
# Outputs: eda_clean_{band_comparison,margin_blocks,experiment_balance,experiment_balance_adjusted,
#   distributions,hourly_city,customer_behavior,anomalies,ontime_by_promise,did}.csv.
# Reviewer checks: pre/post-launch separated (D-29), exact promised_minutes mapping (D-38), byte-identical across runs.

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PARQUET_PATH = ROOT / "data" / "processed" / "orders_clean.parquet"
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "outputs"
SCRIPT_NAME = "src/eda_clean.py"
SEED = 42
N_BOOT = 5000
LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")


def normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def two_prop_z_test(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float, float]:
    """Difference (p1 - p2), two-sided z-test p-value, and Wilson 95% diff summary."""
    p1 = k1 / n1
    p2 = k2 / n2
    p_pool = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2))
    z = (p1 - p2) / se if se > 0 else 0.0
    p_val = 2.0 * (1.0 - normal_cdf(abs(z)))
    return p1 - p2, z, p_val


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return center - half, center + half


def bootstrap_diff_ci(a: np.ndarray, b: np.ndarray, rng: np.random.Generator, n_boot: int = N_BOOT) -> tuple[float, float, float]:
    """Mean difference (a - b) and percentile 95% bootstrap CI with fixed seed."""
    diff = float(a.mean() - b.mean())
    n_a, n_b = len(a), len(b)
    # Chunked vectorized bootstrap to keep memory tiny
    chunk = 500
    diffs = np.empty(n_boot, dtype=np.float64)
    for start in range(0, n_boot, chunk):
        m = min(chunk, n_boot - start)
        ia = rng.integers(0, n_a, size=(m, n_a))
        ib = rng.integers(0, n_b, size=(m, n_b))
        diffs[start : start + m] = a[ia].mean(axis=1) - b[ib].mean(axis=1)
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    return diff, float(lo), float(hi)


def welch_t_p_normal_approx(a: np.ndarray, b: np.ndarray) -> float:
    """Welch t-statistic cross-check p-value (normal approximation valid for n > 20,000)."""
    v1 = float(a.var(ddof=1))
    v2 = float(b.var(ddof=1))
    se = math.sqrt(v1 / len(a) + v2 / len(b))
    if se == 0:
        return 1.0
    t_stat = (float(a.mean()) - float(b.mean())) / se
    return 2.0 * (1.0 - normal_cdf(abs(t_stat)))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(PARQUET_PATH)
    customers = pd.read_csv(RAW_DIR / "customers.csv", dtype=str, keep_default_na=False)
    exp = pd.read_csv(RAW_DIR / "experiment_assignment.csv", dtype=str, keep_default_na=False)

    # ------------------------------------------------------------------
    # 1. Night vs Day vs Late comparison (D-29: separate post-launch headline & pre-launch context)
    # ------------------------------------------------------------------
    band_rows: list[dict] = []
    for window_label, period_flag in [("post_launch_headline", True), ("pre_launch_context", False)]:
        w_df = df.loc[df["since_launch"] == period_flag]
        total_deliv_window = int(w_df["is_delivered"].sum())
        for band in ["night", "day", "late"]:
            b_all = w_df.loc[w_df["hour_band"] == band]
            if len(b_all) == 0:
                continue
            b_del = b_all.loc[b_all["is_delivered"]]
            n_all = len(b_all)
            n_del = len(b_del)
            n_canc = n_all - n_del
            gmv_sum = float(b_del["gmv"].sum())
            ref_gmv_sum = float(b_del["refund_gmv"].sum())
            disc_sum = float(b_del["discount"].sum())
            promo_cnt = int((b_del["promo_code"].str.strip() != "").sum())
            on_time_cnt = int(b_del["is_on_time"].sum())
            band_rows.append(
                {
                    "window": window_label,
                    "hour_band": band,
                    "delivered_orders": n_del,
                    "cancelled_orders": n_canc,
                    "cancellation_rate_pct": round(n_canc / n_all * 100.0, 2),
                    "share_of_window_delivered_pct": round(n_del / total_deliv_window * 100.0, 2),
                    "gmv_inr": round(gmv_sum, 2),
                    "refund_gmv_inr": round(ref_gmv_sum, 2),
                    "net_gmv_inr": round(gmv_sum - ref_gmv_sum, 2),
                    "aov_inr": round(gmv_sum / n_del, 2),
                    "avg_discount_inr": round(disc_sum / n_del, 2),
                    "discount_rate_pct": round(disc_sum / gmv_sum * 100.0, 2) if gmv_sum else 0.0,
                    "promo_usage_pct": round(promo_cnt / n_del * 100.0, 2),
                    "on_time_pct": round(on_time_cnt / n_del * 100.0, 2),
                    "refund_rate_pct": round(ref_gmv_sum / gmv_sum * 100.0, 2) if gmv_sum else 0.0,
                    "avg_delivery_fee_inr": round(float(b_del["delivery_fee"].mean()), 2),
                    "avg_delivered_minutes": round(float(b_del["delivered_minutes"].mean()), 2),
                    "script": SCRIPT_NAME,
                }
            )
    pd.DataFrame(band_rows).to_csv(OUT_DIR / "eda_clean_band_comparison.csv", index=False, lineterminator="\n")

    # ------------------------------------------------------------------
    # 2. Margin building blocks by band and city (post-launch headline per D-29, incl. refund reversal D-35)
    # ------------------------------------------------------------------
    del_post = df.loc[df["is_delivered"] & df["since_launch"]].copy()
    del_post["goods_margin"] = 0.22 * (del_post["gmv"] - del_post["discount"])

    margin_rows: list[dict] = []
    for scope_city in ["ALL_CITIES"] + sorted(del_post["city"].unique().tolist()):
        c_df = del_post if scope_city == "ALL_CITIES" else del_post.loc[del_post["city"] == scope_city]
        for band in ["night", "day", "late"]:
            sub = c_df.loc[c_df["hour_band"] == band]
            n = len(sub)
            if n == 0:
                continue
            goods_m = float(sub["goods_margin"].sum())
            fee = float(sub["delivery_fee"].sum())
            ref_rev = float(sub["refund_net_revenue_reversal"].sum())
            net_rev = float(sub["net_revenue"].sum())
            rider = float(sub["rider_cost"].sum())
            pkg = float(sub["packaging_cost"].sum())
            store_c = float(sub["allocated_night_store_cost"].sum())
            cm = float(sub["contribution_margin"].sum())
            cm_before_store = cm + store_c
            margin_rows.append(
                {
                    "window": "post_launch_headline",
                    "city": scope_city,
                    "hour_band": band,
                    "delivered_orders": n,
                    "goods_margin_per_order": round(goods_m / n, 2),
                    "delivery_fee_per_order": round(fee / n, 2),
                    "refund_reversal_per_order": round(-ref_rev / n, 2),
                    "net_revenue_per_order": round(net_rev / n, 2),
                    "rider_cost_per_order": round(-rider / n, 2),
                    "packaging_cost_per_order": round(-pkg / n, 2),
                    "cm_before_store_cost_per_order": round(cm_before_store / n, 2),
                    "night_store_cost_per_order": round(-store_c / n, 2),
                    "contribution_margin_per_order": round(cm / n, 2),
                    "total_contribution_margin_inr": round(cm, 2),
                    "script": SCRIPT_NAME,
                }
            )
    pd.DataFrame(margin_rows).to_csv(OUT_DIR / "eda_clean_margin_blocks.csv", index=False, lineterminator="\n")

    # ------------------------------------------------------------------
    # 3. Experiment pre-treatment balance check (D-30: bootstrap 5k seed=42 + Welch; Wilson + 2-prop z)
    # ------------------------------------------------------------------
    rng = np.random.default_rng(SEED)
    cust_base = exp[["customer_id", "experiment_group"]].merge(
        customers[["customer_id", "city", "signup_date"]],
        on="customer_id",
        how="left",
    )
    cust_base["signup_days_before_launch"] = (LAUNCH_IST - pd.to_datetime(cust_base["signup_date"])).dt.days.astype(float)

    pre_del = df.loc[df["is_delivered"] & (~df["since_launch"])].copy()
    pre_agg = (
        pre_del.groupby("customer_id")
        .agg(
            pre_orders=("order_id", "count"),
            pre_gmv=("gmv", "sum"),
            pre_discount=("discount", "sum"),
            pre_refund_gmv=("refund_gmv", "sum"),
            pre_on_time_cnt=("is_on_time", "sum"),
            pre_late_orders=("hour_band", lambda s: int((s == "late").sum())),
        )
        .reset_index()
    )
    cust_base = cust_base.merge(pre_agg, on="customer_id", how="left")
    for col in ["pre_orders", "pre_gmv", "pre_discount", "pre_refund_gmv", "pre_on_time_cnt", "pre_late_orders"]:
        cust_base[col] = cust_base[col].fillna(0.0)
    cust_base["pre_ordered_any"] = (cust_base["pre_orders"] > 0).astype(int)

    fd = cust_base.loc[cust_base["experiment_group"] == "free_delivery"]
    ct = cust_base.loc[cust_base["experiment_group"] == "control"]

    bal_rows: list[dict] = []

    # City shares (two-proportion z-test + Wilson CI per group)
    for city in sorted(cust_base["city"].unique().tolist()):
        k1 = int((fd["city"] == city).sum())
        k2 = int((ct["city"] == city).sum())
        diff, z, pval = two_prop_z_test(k1, len(fd), k2, len(ct))
        lo1, hi1 = wilson_ci(k1, len(fd))
        lo2, hi2 = wilson_ci(k2, len(ct))
        bal_rows.append(
            {
                "metric": f"city_share_{city}",
                "metric_type": "proportion",
                "test_used": "two_proportion_z_test + wilson_95ci",
                "free_delivery_mean": round(k1 / len(fd), 4),
                "free_delivery_ci_lo": round(lo1, 4),
                "free_delivery_ci_hi": round(hi1, 4),
                "control_mean": round(k2 / len(ct), 4),
                "control_ci_lo": round(lo2, 4),
                "control_ci_hi": round(hi2, 4),
                "diff_fd_minus_ctrl": round(diff, 4),
                "diff_boot_ci_lo": "",
                "diff_boot_ci_hi": "",
                "p_value": round(pval, 4),
                "script": SCRIPT_NAME,
            }
        )

    # Pre-launch conversion (proportion)
    k1 = int(fd["pre_ordered_any"].sum())
    k2 = int(ct["pre_ordered_any"].sum())
    diff, z, pval = two_prop_z_test(k1, len(fd), k2, len(ct))
    lo1, hi1 = wilson_ci(k1, len(fd))
    lo2, hi2 = wilson_ci(k2, len(ct))
    bal_rows.append(
        {
            "metric": "pre_launch_any_order_share",
            "metric_type": "proportion",
            "test_used": "two_proportion_z_test + wilson_95ci",
            "free_delivery_mean": round(k1 / len(fd), 4),
            "free_delivery_ci_lo": round(lo1, 4),
            "free_delivery_ci_hi": round(hi1, 4),
            "control_mean": round(k2 / len(ct), 4),
            "control_ci_lo": round(lo2, 4),
            "control_ci_hi": round(hi2, 4),
            "diff_fd_minus_ctrl": round(diff, 4),
            "diff_boot_ci_lo": "",
            "diff_boot_ci_hi": "",
            "p_value": round(pval, 4),
            "script": SCRIPT_NAME,
        }
    )

    # Continuous customer-level pre-treatment metrics (bootstrap 5k seed=42 + Welch t-test cross-check)
    for col, label in [
        ("signup_days_before_launch", "signup_days_before_launch"),
        ("pre_orders", "pre_launch_orders_per_customer"),
        ("pre_gmv", "pre_launch_gmv_per_customer"),
        ("pre_late_orders", "pre_launch_late_orders_per_customer"),
    ]:
        a = fd[col].to_numpy(dtype=np.float64)
        b = ct[col].to_numpy(dtype=np.float64)
        diff, lo, hi = bootstrap_diff_ci(a, b, rng, N_BOOT)
        pval = welch_t_p_normal_approx(a, b)
        bal_rows.append(
            {
                "metric": label,
                "metric_type": "continuous",
                "test_used": "bootstrap_5000_seed42 + welch_t_crosscheck",
                "free_delivery_mean": round(float(a.mean()), 4),
                "free_delivery_ci_lo": "",
                "free_delivery_ci_hi": "",
                "control_mean": round(float(b.mean()), 4),
                "control_ci_lo": "",
                "control_ci_hi": "",
                "diff_fd_minus_ctrl": round(diff, 4),
                "diff_boot_ci_lo": round(lo, 4),
                "diff_boot_ci_hi": round(hi, 4),
                "p_value": round(pval, 4),
                "script": SCRIPT_NAME,
            }
        )

    # Order-level pre-launch AOV check (conditional on ordering, labelled explicitly)
    pre_fd_gmv = pre_del.loc[pre_del["experiment_group"] == "free_delivery", "gmv"].to_numpy(dtype=np.float64)
    pre_ct_gmv = pre_del.loc[pre_del["experiment_group"] == "control", "gmv"].to_numpy(dtype=np.float64)
    diff, lo, hi = bootstrap_diff_ci(pre_fd_gmv, pre_ct_gmv, rng, N_BOOT)
    pval = welch_t_p_normal_approx(pre_fd_gmv, pre_ct_gmv)
    bal_rows.append(
        {
            "metric": "pre_launch_aov_per_order_conditional",
            "metric_type": "continuous_conditional",
            "test_used": "bootstrap_5000_seed42 + welch_t_crosscheck",
            "free_delivery_mean": round(float(pre_fd_gmv.mean()), 4),
            "free_delivery_ci_lo": "",
            "free_delivery_ci_hi": "",
            "control_mean": round(float(pre_ct_gmv.mean()), 4),
            "control_ci_lo": "",
            "control_ci_hi": "",
            "diff_fd_minus_ctrl": round(diff, 4),
            "diff_boot_ci_lo": round(lo, 4),
            "diff_boot_ci_hi": round(hi, 4),
            "p_value": round(pval, 4),
            "script": SCRIPT_NAME,
        }
    )

    pd.DataFrame(bal_rows).to_csv(OUT_DIR / "eda_clean_experiment_balance.csv", index=False, lineterminator="\n")

    # D-36: Covariate-adjusted check (OLS residualization on pre_ordered_any + signup_days_before_launch)
    # Shows whether pre-launch differences remain after adjusting for the two flagged imbalances.
    X = np.column_stack(
        [
            np.ones(len(cust_base), dtype=np.float64),
            (cust_base["experiment_group"] == "free_delivery").astype(np.float64).to_numpy(),
            cust_base["pre_ordered_any"].astype(np.float64).to_numpy(),
            (cust_base["signup_days_before_launch"] - cust_base["signup_days_before_launch"].mean()).to_numpy(),
        ]
    )
    adj_rows: list[dict] = []
    for col, label in [
        ("pre_orders", "pre_launch_orders_per_customer"),
        ("pre_gmv", "pre_launch_gmv_per_customer"),
        ("pre_late_orders", "pre_launch_late_orders_per_customer"),
    ]:
        y = cust_base[col].to_numpy(dtype=np.float64)
        # Unadjusted difference (from OLS y ~ 1 + treat)
        X_u = X[:, :2]
        beta_u = np.linalg.lstsq(X_u, y, rcond=None)[0]
        resid_u = y - X_u @ beta_u
        bread_u = np.linalg.inv(X_u.T @ X_u)
        hc_u = bread_u @ (X_u.T * (resid_u ** 2)) @ X_u @ bread_u
        se_u = float(math.sqrt(hc_u[1, 1]))
        diff_u = float(beta_u[1])
        p_u = 2.0 * (1.0 - normal_cdf(abs(diff_u / se_u))) if se_u > 0 else 1.0

        # Adjusted difference (OLS y ~ 1 + treat + pre_ordered_any + signup_days_centered, HC0 SE)
        beta_a = np.linalg.lstsq(X, y, rcond=None)[0]
        resid_a = y - X @ beta_a
        bread_a = np.linalg.inv(X.T @ X)
        hc_a = bread_a @ (X.T * (resid_a ** 2)) @ X @ bread_a
        se_a = float(math.sqrt(hc_a[1, 1]))
        diff_a = float(beta_a[1])
        p_a = 2.0 * (1.0 - normal_cdf(abs(diff_a / se_a))) if se_a > 0 else 1.0

        adj_rows.append(
            {
                "metric": label,
                "unadjusted_diff": round(diff_u, 4),
                "unadjusted_se": round(se_u, 4),
                "unadjusted_p_value": round(p_u, 4),
                "adjusted_diff": round(diff_a, 4),
                "adjusted_se": round(se_a, 4),
                "adjusted_ci_lo": round(diff_a - 1.959964 * se_a, 4),
                "adjusted_ci_hi": round(diff_a + 1.959964 * se_a, 4),
                "adjusted_p_value": round(p_a, 4),
                "covariates": "pre_ordered_any + signup_days_before_launch",
                "script": SCRIPT_NAME,
            }
        )
    pd.DataFrame(adj_rows).to_csv(OUT_DIR / "eda_clean_experiment_balance_adjusted.csv", index=False, lineterminator="\n")

    # ------------------------------------------------------------------
    # 4. Priority Group 2a: Distributions & IQR outlier counts (post-launch delivered, documented not removed)
    # ------------------------------------------------------------------
    dist_metrics = ["gmv", "discount", "delivery_fee", "delivered_minutes", "promised_minutes", "refund_gmv"]
    dist_rows: list[dict] = []
    for scope_type, grp_col in [("by_band", "hour_band"), ("by_city_night", "city")]:
        src_df = del_post if scope_type == "by_band" else del_post.loc[del_post["hour_band"] == "night"]
        for grp_val in sorted(src_df[grp_col].unique().tolist()):
            sub = src_df.loc[src_df[grp_col] == grp_val]
            for col in dist_metrics:
                vals = sub[col].astype(float).dropna().to_numpy()
                q10, q25, q50, q75, q90, q99 = np.quantile(vals, [0.10, 0.25, 0.50, 0.75, 0.90, 0.99])
                iqr = q75 - q25
                lo_fence = q25 - 1.5 * iqr
                hi_fence = q75 + 1.5 * iqr
                n_out = int(((vals < lo_fence) | (vals > hi_fence)).sum())
                dist_rows.append(
                    {
                        "scope": scope_type,
                        "group": grp_val,
                        "metric": col,
                        "count": int(len(vals)),
                        "min": round(float(vals.min()), 2),
                        "p10": round(float(q10), 2),
                        "p25": round(float(q25), 2),
                        "median": round(float(q50), 2),
                        "mean": round(float(vals.mean()), 2),
                        "p75": round(float(q75), 2),
                        "p90": round(float(q90), 2),
                        "p99": round(float(q99), 2),
                        "max": round(float(vals.max()), 2),
                        "iqr_outlier_count": n_out,
                        "iqr_outlier_pct": round(n_out / len(vals) * 100.0, 2) if len(vals) else 0.0,
                        "script": SCRIPT_NAME,
                    }
                )
    pd.DataFrame(dist_rows).to_csv(OUT_DIR / "eda_clean_distributions.csv", index=False, lineterminator="\n")

    # ------------------------------------------------------------------
    # 5. Priority Group 2b: Hourly & city profile (post-launch delivered, D-29)
    # ------------------------------------------------------------------
    hourly_rows: list[dict] = []
    for (city, hr, band), sub in del_post.groupby(["city", "ist_hour", "hour_band"], sort=True):
        n = len(sub)
        gmv_sum = float(sub["gmv"].sum())
        ref_sum = float(sub["refund_gmv"].sum())
        hourly_rows.append(
            {
                "window": "post_launch_headline",
                "city": city,
                "ist_hour": int(hr),
                "hour_band": band,
                "delivered_orders": int(n),
                "aov_inr": round(gmv_sum / n, 2),
                "on_time_pct": round(float(sub["is_on_time"].mean() * 100.0), 2),
                "avg_delivered_minutes": round(float(sub["delivered_minutes"].mean()), 2),
                "refund_rate_pct": round(ref_sum / gmv_sum * 100.0, 2) if gmv_sum else 0.0,
                "avg_delivery_fee_inr": round(float(sub["delivery_fee"].mean()), 2),
                "script": SCRIPT_NAME,
            }
        )
    pd.DataFrame(hourly_rows).sort_values(["city", "ist_hour"]).to_csv(
        OUT_DIR / "eda_clean_hourly_city.csv", index=False, lineterminator="\n"
    )

    # ------------------------------------------------------------------
    # 6. Priority Group 3a: Customer behavior & cross-band ordering (post-launch)
    # ------------------------------------------------------------------
    post_cust = (
        del_post.groupby("customer_id")
        .agg(
            post_total_orders=("order_id", "count"),
            post_night_orders=("is_night", "sum"),
            post_non_night_orders=("is_night", lambda s: int((~s).sum())),
            first_post_ts=("created_at_ist", "min"),
        )
        .reset_index()
    )
    post_cust["had_pre_launch_order"] = post_cust["customer_id"].isin(pre_agg["customer_id"])
    post_cust["segment"] = np.where(
        (post_cust["post_night_orders"] > 0) & (post_cust["post_non_night_orders"] > 0),
        "dual_night_and_day",
        np.where(post_cust["post_night_orders"] > 0, "night_only", "day_or_late_only"),
    )
    seg_rows: list[dict] = []
    for seg in ["dual_night_and_day", "night_only", "day_or_late_only"]:
        sub = post_cust.loc[post_cust["segment"] == seg]
        seg_rows.append(
            {
                "segment": seg,
                "customers": int(len(sub)),
                "share_of_active_customers_pct": round(len(sub) / len(post_cust) * 100.0, 2),
                "had_pre_launch_order_pct": round(float(sub["had_pre_launch_order"].mean() * 100.0), 2),
                "mean_post_total_orders": round(float(sub["post_total_orders"].mean()), 2),
                "median_post_total_orders": round(float(sub["post_total_orders"].median()), 2),
                "mean_post_night_orders": round(float(sub["post_night_orders"].mean()), 2),
                "mean_post_non_night_orders": round(float(sub["post_non_night_orders"].mean()), 2),
                "script": SCRIPT_NAME,
            }
        )
    pd.DataFrame(seg_rows).to_csv(OUT_DIR / "eda_clean_customer_behavior.csv", index=False, lineterminator="\n")

    # ------------------------------------------------------------------
    # 7. Priority Group 3b: Cleaned-data anomaly scan (all 16 weeks)
    # ------------------------------------------------------------------
    del_all = df.loc[df["is_delivered"]].copy()
    anom_checks = [
        ("zero_or_negative_gmv", int((df["gmv"] <= 0).sum()), "all cleaned orders"),
        ("discount_gt_gmv", int((df["discount"] > df["gmv"]).sum()), "all cleaned orders"),
        ("discount_at_75_cap", int((del_all["discount"] >= 74.99).sum()), "delivered orders hitting INR 75 cap"),
        ("negative_net_revenue_delivered", int((del_all["net_revenue"] < 0).sum()), "delivered orders with net_revenue < 0"),
        ("negative_contribution_margin_delivered", int((del_all["contribution_margin"] < 0).sum()), "delivered orders with CM < 0"),
        ("refund_gmv_gt_original_gmv", int((del_all["refund_gmv"] > del_all["gmv"] + 0.02).sum()), "delivered orders"),
        ("delivered_minutes_gt_20", int((del_all["delivered_minutes"] > 20).sum()), "delivered orders"),
        ("delivered_minutes_lt_5", int((del_all["delivered_minutes"] < 5).sum()), "delivered orders"),
        ("gmv_gt_2500", int((del_all["gmv"] > 2500).sum()), "delivered orders"),
    ]
    anom_rows = [
        {"check": name, "count": cnt, "scope": scope, "script": SCRIPT_NAME}
        for name, cnt, scope in anom_checks
    ]
    pd.DataFrame(anom_rows).to_csv(OUT_DIR / "eda_clean_anomalies.csv", index=False, lineterminator="\n")

    # ------------------------------------------------------------------
    # 8. Priority Group 3c: On-time table within each promised_minutes group (D-38)
    # ------------------------------------------------------------------
    exact_map = bool((del_all.groupby("hour_band")["promised_minutes"].nunique() == 1).all())
    if not exact_map:
        raise ValueError("D-38 guard failed: promised_minutes does not map 1-to-1 to hour_band")
    ot_rows: list[dict] = []
    # Crosstab counts (all 16 weeks delivered)
    for band in ["night", "day", "late"]:
        sub_all = del_all.loc[del_all["hour_band"] == band]
        sub_post = del_post.loc[del_post["hour_band"] == band]
        for pm in [10, 15]:
            cnt_all = int((sub_all["promised_minutes"] == pm).sum())
            if cnt_all == 0:
                continue
            sp = sub_post.loc[sub_post["promised_minutes"] == pm]
            ot_rows.append(
                {
                    "promised_minutes": pm,
                    "hour_band": band,
                    "delivered_orders_all_16w": cnt_all,
                    "delivered_orders_post_launch": int(len(sp)),
                    "on_time_pct_post_launch": round(float(sp["is_on_time"].mean() * 100.0), 2),
                    "delivered_min_median_post": round(float(sp["delivered_minutes"].median()), 2),
                    "delivered_min_mean_post": round(float(sp["delivered_minutes"].mean()), 2),
                    "delivered_min_p90_post": round(float(sp["delivered_minutes"].quantile(0.90)), 2),
                    "delivered_min_max_post": round(float(sp["delivered_minutes"].max()), 2),
                    "exact_1to1_band_mapping": exact_map,
                    "script": SCRIPT_NAME,
                }
            )
    pd.DataFrame(ot_rows).sort_values(["promised_minutes", "hour_band"]).to_csv(
        OUT_DIR / "eda_clean_ontime_by_promise.csv", index=False, lineterminator="\n"
    )

    # ------------------------------------------------------------------
    # 9. Priority Group 3d: Pre-to-post Difference-in-Differences (D-39, ITT per assigned customer)
    # ------------------------------------------------------------------
    post_agg = (
        del_post.groupby("customer_id")
        .agg(
            post_orders=("order_id", "count"),
            post_gmv=("gmv", "sum"),
            post_day_orders=("hour_band", lambda s: int((s == "day").sum())),
            post_late_orders=("hour_band", lambda s: int((s == "late").sum())),
            post_night_orders=("is_night", "sum"),
        )
        .reset_index()
    )
    pre_day = (
        pre_del.loc[pre_del["hour_band"] == "day"]
        .groupby("customer_id")["order_id"]
        .count()
        .rename("pre_day_orders")
        .reset_index()
    )
    did_base = cust_base.merge(post_agg, on="customer_id", how="left").merge(pre_day, on="customer_id", how="left")
    for col in ["post_orders", "post_gmv", "post_day_orders", "post_late_orders", "post_night_orders", "pre_day_orders"]:
        did_base[col] = did_base[col].fillna(0.0)
    did_base["post_ordered_any"] = (did_base["post_orders"] > 0).astype(float)
    did_base["pre_ordered_any"] = did_base["pre_ordered_any"].astype(float)

    treat = (did_base["experiment_group"] == "free_delivery").to_numpy(dtype=np.float64)
    did_specs = [
        ("gmv_per_customer", "pre_gmv", "post_gmv"),
        ("total_orders_per_customer", "pre_orders", "post_orders"),
        ("day_orders_per_customer", "pre_day_orders", "post_day_orders"),
        ("late_orders_per_customer", "pre_late_orders", "post_late_orders"),
        ("any_order_share", "pre_ordered_any", "post_ordered_any"),
    ]
    did_rows: list[dict] = []
    for metric_name, pre_col, post_col in did_specs:
        pre_v = did_base[pre_col].to_numpy(dtype=np.float64)
        post_v = did_base[post_col].to_numpy(dtype=np.float64)
        delta_v = post_v - pre_v
        fd_m = treat == 1.0
        ct_m = ~fd_m
        did_est = float(delta_v[fd_m].mean() - delta_v[ct_m].mean())
        se = math.sqrt(float(delta_v[fd_m].var(ddof=1)) / int(fd_m.sum()) + float(delta_v[ct_m].var(ddof=1)) / int(ct_m.sum()))
        p_val = 2.0 * (1.0 - normal_cdf(abs(did_est / se))) if se > 0 else 1.0
        did_rows.append(
            {
                "metric": metric_name,
                "fd_pre_mean": round(float(pre_v[fd_m].mean()), 4),
                "fd_post_mean": round(float(post_v[fd_m].mean()), 4),
                "fd_delta": round(float(delta_v[fd_m].mean()), 4),
                "ctrl_pre_mean": round(float(pre_v[ct_m].mean()), 4),
                "ctrl_post_mean": round(float(post_v[ct_m].mean()), 4),
                "ctrl_delta": round(float(delta_v[ct_m].mean()), 4),
                "did_fd_minus_ctrl": round(did_est, 4),
                "did_se": round(se, 4),
                "did_ci_lo": round(did_est - 1.959964 * se, 4),
                "did_ci_hi": round(did_est + 1.959964 * se, 4),
                "did_p_value": round(p_val, 4),
                "note": "ITT customer-level (post minus pre, Weeks 9-16 minus Weeks 1-8)",
                "script": SCRIPT_NAME,
            }
        )
    pd.DataFrame(did_rows).to_csv(OUT_DIR / "eda_clean_did.csv", index=False, lineterminator="\n")


if __name__ == "__main__":
    main()
