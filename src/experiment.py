# Stage 4 experiment readout: writes all 12 files in outputs/experiment/.
# Applies: D-09, D-28, D-30, D-31, D-36, D-39, D-40, D-41, D-42.
# Period labels (D-40): pre-launch P1-P8 (2026-08-03..2026-09-27), post-launch L1-L8 (2026-09-28..2026-11-22).
# Inference (D-42): bootstrap 95% CIs (5,000 resamples, seed=42); OLS HC0 cross-check for D-36 adjusted only;
# Holm-Bonferroni within separate families: headline_metrics, city_level_tests, spillover_metrics.
# Reviewer checks: every CSV header names periods/inference/Holm family, and Q12 matches experiment_headline.csv.

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from metrics import CITY_ORDER, LAUNCH_IST, OUT_DIR, ROOT, load_clean_orders

SCRIPT_NAME = "src/experiment.py"
RAW_DIR = ROOT / "data" / "raw"
EXP_DIR = OUT_DIR / "experiment"
SEED = 42
N_BOOT = 5000


def normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def holm_adjust(pvals: list[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * pvals[idx])
        running_max = max(running_max, val)
        adj[idx] = running_max
    return adj


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return center - half, center + half


def two_prop_z(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float, float, float]:
    p1 = k1 / n1
    p2 = k2 / n2
    diff = p1 - p2
    se_wald = math.sqrt(p1 * (1.0 - p1) / n1 + p2 * (1.0 - p2) / n2)
    p_pool = (k1 + k2) / (n1 + n2)
    se_pool = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2))
    z = diff / se_pool if se_pool > 0 else 0.0
    pval = 2.0 * (1.0 - normal_cdf(abs(z)))
    return diff, diff - 1.959964 * se_wald, diff + 1.959964 * se_wald, pval


def bootstrap_diff(a: np.ndarray, b: np.ndarray, rng: np.random.Generator, n_boot: int = N_BOOT) -> tuple[float, float, float, float]:
    """Difference (a - b), bootstrap 95% CI, and two-sided bootstrap p-value."""
    diff = float(a.mean() - b.mean())
    na, nb = len(a), len(b)
    chunk = 500
    diffs = np.empty(n_boot, dtype=np.float64)
    for s in range(0, n_boot, chunk):
        m = min(chunk, n_boot - s)
        ia = rng.integers(0, na, size=(m, na))
        ib = rng.integers(0, nb, size=(m, nb))
        diffs[s : s + m] = a[ia].mean(axis=1) - b[ib].mean(axis=1)
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    se = float(diffs.std(ddof=1))
    pval = 2.0 * (1.0 - normal_cdf(abs(diff / se))) if se > 0 else 1.0
    return diff, float(lo), float(hi), pval


def ols_hc0(X: np.ndarray, y: np.ndarray, coef_idx: int = 1) -> tuple[float, float, float]:
    """OLS estimate, HC0 robust SE, and normal-approx p-value for column coef_idx."""
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    resid = y - X @ beta
    bread = np.linalg.inv(X.T @ X)
    hc = bread @ (X.T * (resid ** 2)) @ X @ bread
    est = float(beta[coef_idx])
    se = float(math.sqrt(max(hc[coef_idx, coef_idx], 0.0)))
    pval = 2.0 * (1.0 - normal_cdf(abs(est / se))) if se > 0 else 1.0
    return est, se, pval


def bootstrap_ols_coef(X: np.ndarray, y: np.ndarray, rng: np.random.Generator, coef_idx: int = 1, n_boot: int = N_BOOT) -> tuple[float, float, float, float]:
    """Vectorized-ish residual/paired bootstrap 95% CI for OLS coefficient (D-36, D-42)."""
    est = float(np.linalg.lstsq(X, y, rcond=None)[0][coef_idx])
    # Use normal-equation solver on fixed resamples for speed on n=42,000
    n = len(y)
    # Fast paired bootstrap using sufficient statistics approximation via exact resampling in chunks
    # Keep n_boot=5000 exact with leverage-weighted HC0? No: run true paired bootstrap!
    XtX_base = X.T @ X
    coefs = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        w = np.bincount(rng.integers(0, n, size=n), minlength=n).astype(np.float64)
        Xw = X * w[:, None]
        beta = np.linalg.solve(Xw.T @ X, Xw.T @ y)
        coefs[b] = beta[coef_idx]
    lo, hi = np.quantile(coefs, [0.025, 0.975])
    se = float(coefs.std(ddof=1))
    pval = 2.0 * (1.0 - normal_cdf(abs(est / se))) if se > 0 else 1.0
    return est, float(lo), float(hi), pval


def write_csv_with_header(path: Path, header_lines: list[str], df: pd.DataFrame) -> None:
    text = "\n".join(f"# {line}" for line in header_lines) + "\n" + df.to_csv(index=False, lineterminator="\n")
    path.write_text(text, encoding="utf-8")


def main() -> None:
    EXP_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    df = load_clean_orders()
    customers = pd.read_csv(RAW_DIR / "customers.csv", dtype=str, keep_default_na=False)
    exp = pd.read_csv(RAW_DIR / "experiment_assignment.csv", dtype=str, keep_default_na=False)

    # Customer-level base table (42,000 assigned customers, ITT)
    cust = exp[["customer_id", "experiment_group"]].merge(
        customers[["customer_id", "city", "signup_date"]],
        on="customer_id",
        how="left",
    )
    cust["treat"] = (cust["experiment_group"] == "free_delivery").astype(np.float64)
    cust["signup_days_before_launch"] = (LAUNCH_IST - pd.to_datetime(cust["signup_date"])).dt.days.astype(np.float64)
    cust["signup_centered"] = cust["signup_days_before_launch"] - cust["signup_days_before_launch"].mean()

    deliv = df.loc[df["is_delivered"]].copy()
    deliv["cm_before_store"] = deliv["contribution_margin"] + deliv["allocated_night_store_cost"]

    pre_del = deliv.loc[~deliv["since_launch"]]
    post_del = deliv.loc[deliv["since_launch"]]
    post_night = post_del.loc[post_del["is_night"]]
    post_day = post_del.loc[post_del["hour_band"] == "day"]
    post_late = post_del.loc[post_del["hour_band"] == "late"]

    # Aggregations per customer
    def agg_cust(frame: pd.DataFrame, prefix: str) -> pd.DataFrame:
        return (
            frame.groupby("customer_id")
            .agg(
                **{
                    f"{prefix}_orders": ("order_id", "count"),
                    f"{prefix}_gmv": ("gmv", "sum"),
                    f"{prefix}_cm_before_store": ("cm_before_store", "sum"),
                }
            )
            .reset_index()
        )

    cust = (
        cust.merge(agg_cust(pre_del, "pre"), on="customer_id", how="left")
        .merge(agg_cust(pre_del.loc[pre_del["hour_band"] == "day"], "pre_day"), on="customer_id", how="left")
        .merge(agg_cust(pre_del.loc[pre_del["hour_band"] == "late"], "pre_late"), on="customer_id", how="left")
        .merge(agg_cust(post_del, "post"), on="customer_id", how="left")
        .merge(agg_cust(post_night, "night"), on="customer_id", how="left")
        .merge(agg_cust(post_day, "day"), on="customer_id", how="left")
        .merge(agg_cust(post_late, "late"), on="customer_id", how="left")
    )
    num_cols = [c for c in cust.columns if c.endswith(("_orders", "_gmv", "_cm_before_store"))]
    for c in num_cols:
        cust[c] = cust[c].fillna(0.0)
    cust["pre_ordered_any"] = (cust["pre_orders"] > 0).astype(np.float64)
    cust["post_ordered_any"] = (cust["post_orders"] > 0).astype(np.float64)
    cust["ordered_night"] = (cust["night_orders"] > 0).astype(np.float64)

    fd = cust.loc[cust["experiment_group"] == "free_delivery"]
    ct = cust.loc[cust["experiment_group"] == "control"]
    treat_vec = cust["treat"].to_numpy(dtype=np.float64)
    X_adj = np.column_stack(
        [
            np.ones(len(cust), dtype=np.float64),
            treat_vec,
            cust["pre_ordered_any"].to_numpy(dtype=np.float64),
            cust["signup_centered"].to_numpy(dtype=np.float64),
        ]
    )

    # ------------------------------------------------------------------
    # 1. experiment_headline.csv (FIRST, per plan order; D-28, D-30, D-36, D-40, D-42)
    # ------------------------------------------------------------------
    headline_specs = [
        ("night_orders_per_assigned_user", "night_orders"),
        ("night_gmv_per_assigned_user", "night_gmv"),
        ("night_cm_before_store_per_assigned_user", "night_cm_before_store"),
    ]
    headline_rows: list[dict] = []
    adj_pvals_for_holm: list[float] = []
    unadj_pvals_for_holm: list[float] = []

    for metric_name, col in headline_specs:
        a = fd[col].to_numpy(dtype=np.float64)
        b = ct[col].to_numpy(dtype=np.float64)
        y = cust[col].to_numpy(dtype=np.float64)

        # Unadjusted (sensitivity; Q12 reference)
        diff_u, lo_u, hi_u, p_u = bootstrap_diff(a, b, rng, N_BOOT)
        headline_rows.append(
            {
                "metric": metric_name,
                "label": "ITT",
                "adjustment": "unadjusted",
                "is_headline": False,
                "period_labels": "L1-L8",
                "free_delivery_mean": round(float(a.mean()), 6),
                "control_mean": round(float(b.mean()), 6),
                "diff_fd_minus_ctrl": round(diff_u, 6),
                "pct_lift": round(diff_u / float(b.mean()) * 100.0, 4) if b.mean() != 0 else 0.0,
                "ci_lo": round(lo_u, 6),
                "ci_hi": round(hi_u, 6),
                "p_value": round(p_u, 6),
                "ols_hc0_est": "",
                "ols_hc0_se": "",
                "ols_hc0_p_value": "",
                "holm_family": "headline_metrics",
                "p_value_holm": None,
                "test_used": "bootstrap_5000_seed42",
                "script": SCRIPT_NAME,
            }
        )
        unadj_pvals_for_holm.append(p_u)

        # D-36 Covariate-adjusted (headline) with OLS HC0 cross-check (D-42)
        est_a, lo_a, hi_a, p_a = bootstrap_ols_coef(X_adj, y, rng, coef_idx=1, n_boot=N_BOOT)
        ols_est, ols_se, ols_p = ols_hc0(X_adj, y, coef_idx=1)
        headline_rows.append(
            {
                "metric": metric_name,
                "label": "ITT",
                "adjustment": "d36_covariate_adjusted",
                "is_headline": True,
                "period_labels": "L1-L8 (covs: P1-P8)",
                "free_delivery_mean": round(float(a.mean()), 6),
                "control_mean": round(float(b.mean()), 6),
                "diff_fd_minus_ctrl": round(est_a, 6),
                "pct_lift": round(est_a / float(b.mean()) * 100.0, 4) if b.mean() != 0 else 0.0,
                "ci_lo": round(lo_a, 6),
                "ci_hi": round(hi_a, 6),
                "p_value": round(p_a, 6),
                "ols_hc0_est": round(ols_est, 6),
                "ols_hc0_se": round(ols_se, 6),
                "ols_hc0_p_value": round(ols_p, 6),
                "holm_family": "headline_metrics",
                "p_value_holm": None,
                "test_used": "bootstrap_5000_seed42_ols_d36 + ols_hc0_crosscheck",
                "script": SCRIPT_NAME,
            }
        )
        adj_pvals_for_holm.append(p_a)

    # Also compute night conversion (needed for Holm family headline_metrics!)
    k1_n, n1 = int(fd["ordered_night"].sum()), len(fd)
    k2_n, n2 = int(ct["ordered_night"].sum()), len(ct)
    diff_cn, lo_cn, hi_cn, p_cn = two_prop_z(k1_n, n1, k2_n, n2)
    holm_adj_headline = holm_adjust(adj_pvals_for_holm + [p_cn])
    holm_unadj_headline = holm_adjust(unadj_pvals_for_holm + [p_cn])
    for i in range(3):
        headline_rows[2 * i]["p_value_holm"] = round(holm_unadj_headline[i], 6)
        headline_rows[2 * i + 1]["p_value_holm"] = round(holm_adj_headline[i], 6)

    write_csv_with_header(
        EXP_DIR / "experiment_headline.csv",
        [
            "Period labels (D-40): L1-L8 post-launch (2026-09-28..2026-11-22 IST); D-36 covariates from P1-P8 (2026-08-03..2026-09-27 IST).",
            "Inference (D-42): Bootstrap 95% CIs (5,000 resamples, seed=42); OLS HC0 robust SE cross-check for D-36 adjusted estimates only.",
            "Holm family: headline_metrics (3 headline ITT continuous metrics + primary night conversion in experiment_conversion.csv).",
            "Store cost (D-28): Excluded from ITT margin (treated as fixed across groups).",
        ],
        pd.DataFrame(headline_rows),
    )

    # ------------------------------------------------------------------
    # 2. experiment_srm.csv (diagnostic)
    # ------------------------------------------------------------------
    expected = (n1 + n2) / 2.0
    chi2 = ((n1 - expected) ** 2 + (n2 - expected) ** 2) / expected
    srm_p = math.erfc(math.sqrt(chi2 / 2.0))
    srm_df = pd.DataFrame(
        [
            {
                "free_delivery_n": n1,
                "control_n": n2,
                "total_n": n1 + n2,
                "fd_share_pct": round(n1 / (n1 + n2) * 100.0, 4),
                "expected_pct": 50.0,
                "chi2_stat": round(chi2, 6),
                "p_value": round(srm_p, 6),
                "srm_flag_p_lt_001": bool(srm_p < 0.01),
                "test_used": "chi_square_goodness_of_fit_df1",
                "script": SCRIPT_NAME,
            }
        ]
    )
    write_csv_with_header(
        EXP_DIR / "experiment_srm.csv",
        [
            "Period labels (D-40): Assignment date 2026-09-28 (prior to L1-L8).",
            "Inference (D-42): Chi-square goodness-of-fit test (df=1) against 50/50 split.",
            "Holm family: none (single diagnostic check).",
        ],
        srm_df,
    )

    # ------------------------------------------------------------------
    # 3. experiment_conversion.csv (D-09, D-30, D-42)
    # ------------------------------------------------------------------
    k1_a = int(fd["post_ordered_any"].sum())
    k2_a = int(ct["post_ordered_any"].sum())
    diff_ca, lo_ca, hi_ca, p_ca = two_prop_z(k1_a, n1, k2_a, n2)
    w1n_lo, w1n_hi = wilson_ci(k1_n, n1)
    w2n_lo, w2n_hi = wilson_ci(k2_n, n2)
    w1a_lo, w1a_hi = wilson_ci(k1_a, n1)
    w2a_lo, w2a_hi = wilson_ci(k2_a, n2)
    conv_df = pd.DataFrame(
        [
            {
                "metric": "night_conversion_share_L1_L8",
                "is_primary": True,
                "label": "ITT",
                "free_delivery_rate": round(k1_n / n1, 6),
                "fd_wilson_lo": round(w1n_lo, 6),
                "fd_wilson_hi": round(w1n_hi, 6),
                "control_rate": round(k2_n / n2, 6),
                "ctrl_wilson_lo": round(w2n_lo, 6),
                "ctrl_wilson_hi": round(w2n_hi, 6),
                "diff_fd_minus_ctrl": round(diff_cn, 6),
                "ci_lo": round(lo_cn, 6),
                "ci_hi": round(hi_cn, 6),
                "p_value": round(p_cn, 6),
                "holm_family": "headline_metrics",
                "p_value_holm": round(holm_adj_headline[3], 6),
                "test_used": "two_proportion_z_test + wilson_95ci",
                "script": SCRIPT_NAME,
            },
            {
                "metric": "any_order_conversion_share_L1_L8",
                "is_primary": False,
                "label": "ITT (secondary spillover check)",
                "free_delivery_rate": round(k1_a / n1, 6),
                "fd_wilson_lo": round(w1a_lo, 6),
                "fd_wilson_hi": round(w1a_hi, 6),
                "control_rate": round(k2_a / n2, 6),
                "ctrl_wilson_lo": round(w2a_lo, 6),
                "ctrl_wilson_hi": round(w2a_hi, 6),
                "diff_fd_minus_ctrl": round(diff_ca, 6),
                "ci_lo": round(lo_ca, 6),
                "ci_hi": round(hi_ca, 6),
                "p_value": round(p_ca, 6),
                "holm_family": "secondary_check_not_in_headline",
                "p_value_holm": None,
                "test_used": "two_proportion_z_test + wilson_95ci",
                "script": SCRIPT_NAME,
            },
        ]
    )
    write_csv_with_header(
        EXP_DIR / "experiment_conversion.csv",
        [
            "Period labels (D-40): L1-L8 post-launch (2026-09-28..2026-11-22 IST).",
            "Inference (D-42): Two-proportion z-test with Wilson 95% CIs per group.",
            "Holm family: headline_metrics (night_conversion_share_L1_L8 only; any_order_conversion_share_L1_L8 is secondary spillover check).",
        ],
        conv_df,
    )

    # ------------------------------------------------------------------
    # 4. experiment_conditional.csv (explicit selection-bias header!)
    # ------------------------------------------------------------------
    pn_fd = post_night.loc[post_night["experiment_group"] == "free_delivery"]
    pn_ct = post_night.loc[post_night["experiment_group"] == "control"]
    cond_rows: list[dict] = []
    for metric_name, col in [
        ("night_aov_gmv_conditional", "gmv"),
        ("night_cm_before_store_per_order_conditional", "cm_before_store"),
        ("night_refund_gmv_per_order_conditional", "refund_gmv"),
        ("night_on_time_rate_conditional", "is_on_time"),
    ]:
        a = pn_fd[col].astype(np.float64).to_numpy()
        b = pn_ct[col].astype(np.float64).to_numpy()
        diff, lo, hi, pval = bootstrap_diff(a, b, rng, N_BOOT)
        cond_rows.append(
            {
                "metric": metric_name,
                "label": "conditional_on_delivered_night_order",
                "free_delivery_orders": len(a),
                "control_orders": len(b),
                "free_delivery_mean": round(float(a.mean()), 4),
                "control_mean": round(float(b.mean()), 4),
                "diff_fd_minus_ctrl": round(diff, 4),
                "ci_lo": round(lo, 4),
                "ci_hi": round(hi, 4),
                "p_value": round(pval, 6),
                "test_used": "bootstrap_5000_seed42",
                "script": SCRIPT_NAME,
            }
        )
    write_csv_with_header(
        EXP_DIR / "experiment_conditional.csv",
        [
            "NOTE: Conditional on placing a delivered night order; subject to selection bias (not an ITT causal estimate).",
            "Period labels (D-40): L1-L8 post-launch (2026-09-28..2026-11-22 IST).",
            "Inference (D-42): Bootstrap 95% CIs (5,000 resamples, seed=42).",
            "Holm family: none (descriptive conditional comparison, not headline causal claim).",
        ],
        pd.DataFrame(cond_rows),
    )

    # ------------------------------------------------------------------
    # 5. experiment_city_breakeven.csv (D-28 fixed store cost vs CM before store cost; control & blended bases)
    # ------------------------------------------------------------------
    be_rows: list[dict] = []
    for city in CITY_ORDER:
        sub = post_night.loc[post_night["city"] == city]
        sub_ct = sub.loc[sub["experiment_group"] == "control"]
        cm_before_blended = float(sub["cm_before_store"].sum())
        store_c = float(sub["allocated_night_store_cost"].sum())
        n_ord = len(sub)
        m_blended = cm_before_blended / n_ord
        m_ctrl = float(sub_ct["cm_before_store"].mean())
        be_ctrl = int(math.ceil(store_c / m_ctrl))
        be_blended = int(math.ceil(store_c / m_blended))
        be_rows.append(
            {
                "city": city,
                "period_labels": "L1-L8",
                "night_delivered_orders": n_ord,
                "fixed_night_store_cost_inr": round(store_c, 2),
                "net_night_cm_blended_inr": round(cm_before_blended - store_c, 2),
                "ctrl_cm_before_store_per_order": round(m_ctrl, 2),
                "breakeven_orders_ctrl_base": be_ctrl,
                "orders_gap_to_breakeven_ctrl_base": be_ctrl - n_ord,
                "blended_cm_before_store_per_order": round(m_blended, 2),
                "breakeven_orders_blended_base": be_blended,
                "orders_gap_to_breakeven_blended_base": be_blended - n_ord,
                "script": SCRIPT_NAME,
            }
        )
    write_csv_with_header(
        EXP_DIR / "experiment_city_breakeven.csv",
        [
            "Period labels (D-40): L1-L8 post-launch (2026-09-28..2026-11-22 IST).",
            "Inference (D-42): Descriptive reconciliation (no hypothesis test).",
            "Holm family: none. Fixed night store cost evaluated at city aggregate level per D-28.",
            "Margin base: Headline breakeven & orders-gap use CONTROL margin before store cost (₹25 fee, no free-delivery subsidy). Blended (FD+Ctrl) shown beside it for reference.",
        ],
        pd.DataFrame(be_rows),
    )

    # ------------------------------------------------------------------
    # 6. experiment_by_city.csv (Holm family: city_level_tests)
    # ------------------------------------------------------------------
    city_rows: list[dict] = []
    city_pvals: list[float] = []
    for city in CITY_ORDER:
        c_sub = cust.loc[cust["city"] == city]
        a = c_sub.loc[c_sub["experiment_group"] == "free_delivery", "night_orders"].to_numpy(dtype=np.float64)
        b = c_sub.loc[c_sub["experiment_group"] == "control", "night_orders"].to_numpy(dtype=np.float64)
        diff, lo, hi, pval = bootstrap_diff(a, b, rng, N_BOOT)
        city_pvals.append(pval)
        city_rows.append(
            {
                "city": city,
                "label": "ITT",
                "period_labels": "L1-L8",
                "fd_n": len(a),
                "ctrl_n": len(b),
                "free_delivery_mean": round(float(a.mean()), 6),
                "control_mean": round(float(b.mean()), 6),
                "diff_fd_minus_ctrl": round(diff, 6),
                "pct_lift": round(diff / float(b.mean()) * 100.0, 4) if b.mean() != 0 else 0.0,
                "ci_lo": round(lo, 6),
                "ci_hi": round(hi, 6),
                "p_value": round(pval, 6),
                "holm_family": "city_level_tests",
                "p_value_holm": None,
                "test_used": "bootstrap_5000_seed42",
                "script": SCRIPT_NAME,
            }
        )
    city_holm = holm_adjust(city_pvals)
    for i, hp in enumerate(city_holm):
        city_rows[i]["p_value_holm"] = round(hp, 6)
    write_csv_with_header(
        EXP_DIR / "experiment_by_city.csv",
        [
            "Period labels (D-40): L1-L8 post-launch (2026-09-28..2026-11-22 IST).",
            "Inference (D-42): Bootstrap 95% CIs (5,000 resamples, seed=42) on night orders per assigned user (ITT).",
            "Holm family: city_level_tests (4 cities).",
        ],
        pd.DataFrame(city_rows),
    )

    # ------------------------------------------------------------------
    # 7. experiment_novelty.csv (L1 vs L2-L8 interaction + L1..L8 weekly series)
    # ------------------------------------------------------------------
    nov_rows: list[dict] = []
    # Weekly L1..L8 night orders per assigned user
    wk_counts = post_night.groupby(["period_label", "customer_id"]).size().unstack(fill_value=0)
    fd_ids = set(fd["customer_id"])
    ct_ids = set(ct["customer_id"])
    for p_lbl in [f"L{i}" for i in range(1, 9)]:
        s = wk_counts.loc[p_lbl].reindex(cust["customer_id"], fill_value=0) if p_lbl in wk_counts.index else pd.Series(0, index=cust["customer_id"])
        a = s.loc[cust["customer_id"].isin(fd_ids).to_numpy()].to_numpy(dtype=np.float64)
        b = s.loc[cust["customer_id"].isin(ct_ids).to_numpy()].to_numpy(dtype=np.float64)
        diff, lo, hi, pval = bootstrap_diff(a, b, rng, N_BOOT)
        nov_rows.append(
            {
                "row_type": "weekly_lift",
                "period_label": p_lbl,
                "label": "ITT",
                "free_delivery_mean": round(float(a.mean()), 6),
                "control_mean": round(float(b.mean()), 6),
                "diff_fd_minus_ctrl": round(diff, 6),
                "ci_lo": round(lo, 6),
                "ci_hi": round(hi, 6),
                "p_value": round(pval, 6),
                "test_used": "bootstrap_5000_seed42",
                "script": SCRIPT_NAME,
            }
        )
    # Interaction test: L1 effect minus L2-L8 weekly-average effect per customer
    l1_vec = (wk_counts.loc["L1"].reindex(cust["customer_id"], fill_value=0)).to_numpy(dtype=np.float64)
    l2_8_vec = (wk_counts.loc[[f"L{i}" for i in range(2, 9)]].sum(axis=0).reindex(cust["customer_id"], fill_value=0) / 7.0).to_numpy(dtype=np.float64)
    delta_l1_vs_later = l1_vec - l2_8_vec
    fd_mask = treat_vec == 1.0
    d_int, lo_int, hi_int, p_int = bootstrap_diff(delta_l1_vs_later[fd_mask], delta_l1_vs_later[~fd_mask], rng, N_BOOT)
    nov_rows.append(
        {
            "row_type": "interaction_L1_minus_L2_L8_avg",
            "period_label": "L1 vs L2-L8",
            "label": "ITT",
            "free_delivery_mean": round(float(delta_l1_vs_later[fd_mask].mean()), 6),
            "control_mean": round(float(delta_l1_vs_later[~fd_mask].mean()), 6),
            "diff_fd_minus_ctrl": round(d_int, 6),
            "ci_lo": round(lo_int, 6),
            "ci_hi": round(hi_int, 6),
            "p_value": round(p_int, 6),
            "test_used": "bootstrap_5000_seed42_interaction",
            "script": SCRIPT_NAME,
        }
    )
    write_csv_with_header(
        EXP_DIR / "experiment_novelty.csv",
        [
            "Period labels (D-40): L1 (launch week 2026-09-28..2026-10-04) vs L2-L8 (2026-10-05..2026-11-22 IST).",
            "Inference (D-42): Bootstrap 95% CIs (5,000 resamples, seed=42) on weekly night orders/user and L1 vs L2-L8 interaction.",
            "Holm family: none (novelty diagnostic, D-31).",
        ],
        pd.DataFrame(nov_rows),
    )

    # ------------------------------------------------------------------
    # 7b. experiment_weekly_margin.csv & experiment_novelty_margin.csv (CM before store cost / assigned user, D-28)
    # ------------------------------------------------------------------
    wk_margin = post_night.groupby(["period_label", "customer_id"])["cm_before_store"].sum().unstack(fill_value=0.0)
    wm_rows: list[dict] = []
    for p_lbl in [f"L{i}" for i in range(1, 9)]:
        s = wk_margin.loc[p_lbl].reindex(cust["customer_id"], fill_value=0.0) if p_lbl in wk_margin.index else pd.Series(0.0, index=cust["customer_id"])
        vals = s.to_numpy(dtype=np.float64)
        diff, lo, hi, pval = bootstrap_diff(vals[fd_mask], vals[~fd_mask], rng, N_BOOT)
        wm_rows.append(
            {
                "period_label": p_lbl,
                "label": "ITT",
                "metric": "night_cm_before_store_per_assigned_user",
                "free_delivery_mean": round(float(vals[fd_mask].mean()), 6),
                "control_mean": round(float(vals[~fd_mask].mean()), 6),
                "diff_fd_minus_ctrl": round(diff, 6),
                "ci_lo": round(lo, 6),
                "ci_hi": round(hi, 6),
                "p_value": round(pval, 6),
                "test_used": "bootstrap_5000_seed42",
                "script": SCRIPT_NAME,
            }
        )
    write_csv_with_header(
        EXP_DIR / "experiment_weekly_margin.csv",
        [
            "Period labels (D-40): L1-L8 post-launch (2026-09-28..2026-11-22 IST).",
            "Inference (D-42): Bootstrap 95% CIs (5,000 resamples, seed=42) on weekly contribution margin before fixed store cost per assigned customer (ITT, D-28).",
            "Holm family: none (weekly novelty diagnostic, D-31).",
        ],
        pd.DataFrame(wm_rows),
    )

    l1_m = wk_margin.loc["L1"].reindex(cust["customer_id"], fill_value=0.0).to_numpy(dtype=np.float64)
    l2_8_m = wk_margin.loc[[f"L{i}" for i in range(2, 9)]].sum(axis=0).reindex(cust["customer_id"], fill_value=0.0).to_numpy(dtype=np.float64) / 7.0
    delta_m = l1_m - l2_8_m
    dm_int, lom_int, him_int, pm_int = bootstrap_diff(delta_m[fd_mask], delta_m[~fd_mask], rng, N_BOOT)
    nm_df = pd.DataFrame(
        [
            {
                "row_type": "interaction_L1_minus_L2_L8_avg",
                "period_label": "L1 vs L2-L8",
                "label": "ITT",
                "metric": "night_cm_before_store_per_assigned_user",
                "free_delivery_mean": round(float(delta_m[fd_mask].mean()), 6),
                "control_mean": round(float(delta_m[~fd_mask].mean()), 6),
                "diff_fd_minus_ctrl": round(dm_int, 6),
                "ci_lo": round(lom_int, 6),
                "ci_hi": round(him_int, 6),
                "p_value": round(pm_int, 6),
                "test_used": "bootstrap_5000_seed42_interaction",
                "script": SCRIPT_NAME,
            }
        ]
    )
    write_csv_with_header(
        EXP_DIR / "experiment_novelty_margin.csv",
        [
            "Period labels (D-40): L1 (launch week 2026-09-28..2026-10-04) vs L2-L8 (2026-10-05..2026-11-22 IST).",
            "Inference (D-42): Bootstrap 95% CIs (5,000 resamples, seed=42) on L1 minus L2-L8 weekly-average CM before store cost per assigned customer (same method as experiment_novelty.csv).",
            "Holm family: none (novelty diagnostic, D-31).",
        ],
        nm_df,
    )

    # ------------------------------------------------------------------
    # 8. experiment_spillover.csv (day & late SEPARATELY; Holm family: spillover_metrics)
    # ------------------------------------------------------------------
    spill_specs = [
        ("day_orders_per_assigned_user", "day_orders", "day_06_21"),
        ("day_gmv_per_assigned_user", "day_gmv", "day_06_21"),
        ("late_orders_per_assigned_user", "late_orders", "late_22_23"),
        ("late_gmv_per_assigned_user", "late_gmv", "late_22_23"),
    ]
    spill_rows: list[dict] = []
    spill_pvals: list[float] = []
    for metric_name, col, band_lbl in spill_specs:
        a = fd[col].to_numpy(dtype=np.float64)
        b = ct[col].to_numpy(dtype=np.float64)
        diff, lo, hi, pval = bootstrap_diff(a, b, rng, N_BOOT)
        spill_pvals.append(pval)
        spill_rows.append(
            {
                "metric": metric_name,
                "hour_band": band_lbl,
                "label": "ITT",
                "period_labels": "L1-L8",
                "free_delivery_mean": round(float(a.mean()), 6),
                "control_mean": round(float(b.mean()), 6),
                "diff_fd_minus_ctrl": round(diff, 6),
                "ci_lo": round(lo, 6),
                "ci_hi": round(hi, 6),
                "p_value": round(pval, 6),
                "holm_family": "spillover_metrics",
                "p_value_holm": None,
                "test_used": "bootstrap_5000_seed42",
                "script": SCRIPT_NAME,
            }
        )
    spill_holm = holm_adjust(spill_pvals)
    for i, hp in enumerate(spill_holm):
        spill_rows[i]["p_value_holm"] = round(hp, 6)
    write_csv_with_header(
        EXP_DIR / "experiment_spillover.csv",
        [
            "Period labels (D-40): L1-L8 post-launch (2026-09-28..2026-11-22 IST).",
            "Inference (D-42): Bootstrap 95% CIs (5,000 resamples, seed=42). Day (06-21) and Late (22-23) tested separately, never pooled (D-31).",
            "Holm family: spillover_metrics (4 tests: day/late orders and GMV per assigned user).",
        ],
        pd.DataFrame(spill_rows),
    )

    # ------------------------------------------------------------------
    # 9. experiment_did.csv (P1-P8 vs L1-L8; D-39, D-41)
    # ------------------------------------------------------------------
    did_specs = [
        ("gmv_per_customer", "pre_gmv", "post_gmv"),
        ("total_orders_per_customer", "pre_orders", "post_orders"),
        ("day_orders_per_customer", "pre_day_orders", "day_orders"),
        ("late_orders_per_customer", "pre_late_orders", "late_orders"),
        ("any_order_share", "pre_ordered_any", "post_ordered_any"),
    ]
    did_rows: list[dict] = []
    for metric_name, pre_col, post_col in did_specs:
        pre_v = cust[pre_col].to_numpy(dtype=np.float64)
        post_v = cust[post_col].to_numpy(dtype=np.float64)
        delta_v = post_v - pre_v
        pre_gap, _, _, _ = bootstrap_diff(pre_v[fd_mask], pre_v[~fd_mask], rng, N_BOOT)
        did_est, lo_d, hi_d, p_d = bootstrap_diff(delta_v[fd_mask], delta_v[~fd_mask], rng, N_BOOT)
        # D-36 adjusted post-launch estimate alongside DiD (D-41)
        if pre_col == "pre_ordered_any":
            X_d = np.column_stack([np.ones(len(cust)), treat_vec, cust["signup_centered"].to_numpy()])
            adj_est, adj_se, adj_p = ols_hc0(X_d, post_v, coef_idx=1)
        else:
            adj_est, adj_se, adj_p = ols_hc0(X_adj, post_v, coef_idx=1)
        did_rows.append(
            {
                "metric": metric_name,
                "label": "ITT",
                "period_comparison": "P1-P8 vs L1-L8",
                "pre_gap_fd_minus_ctrl": round(pre_gap, 6),
                "fd_delta": round(float(delta_v[fd_mask].mean()), 6),
                "ctrl_delta": round(float(delta_v[~fd_mask].mean()), 6),
                "did_fd_minus_ctrl": round(did_est, 6),
                "ci_lo": round(lo_d, 6),
                "ci_hi": round(hi_d, 6),
                "p_value": round(p_d, 6),
                "d36_post_adj_est": round(adj_est, 6),
                "d36_post_adj_p_hc0": round(adj_p, 6),
                "test_used": "bootstrap_5000_seed42 (DiD) + ols_hc0 (D-36 post adj)",
                "script": SCRIPT_NAME,
            }
        )
    write_csv_with_header(
        EXP_DIR / "experiment_did.csv",
        [
            "Period labels (D-40): P1-P8 (2026-08-03..2026-09-27) vs L1-L8 (2026-09-28..2026-11-22 IST).",
            "Inference (D-42): Bootstrap 95% CIs (5,000 resamples, seed=42) for DiD; OLS HC0 for D-36 post-launch adjusted cross-check.",
            "d36_post_adj_est formula: adjusts the POST-LAUNCH (L1-L8) LEVEL (not the DiD delta) via OLS y_post ~ 1 + treat + pre_ordered_any + signup_days_centered (any_order_share omits pre_ordered_any: post_ordered_any ~ 1 + treat + signup_days_centered).",
            "Holm family: none (D-39/D-41 pre-period sensitivity). Note (D-41): any_order_share sign flip is not evidence for or against an effect without P1-P8 pre-trend check.",
        ],
        pd.DataFrame(did_rows),
    )

    # ------------------------------------------------------------------
    # 10. experiment_pretrends.csv (P1-P8 linear slope test, D-40, D-42)
    # ------------------------------------------------------------------
    pre_wk_ord = pre_del.groupby(["period_label", "customer_id"]).size().unstack(fill_value=0)
    pre_wk_gmv = pre_del.groupby(["period_label", "customer_id"])["gmv"].sum().unstack(fill_value=0.0)
    pt_rows: list[dict] = []

    for metric_name, mat in [("orders_per_customer", pre_wk_ord), ("gmv_per_customer", pre_wk_gmv)]:
        slope_diffs = []
        for idx, p_lbl in enumerate([f"P{i}" for i in range(1, 9)], start=1):
            s = mat.loc[p_lbl].reindex(cust["customer_id"], fill_value=0.0) if p_lbl in mat.index else pd.Series(0.0, index=cust["customer_id"])
            vals = s.to_numpy(dtype=np.float64)
            diff, lo, hi, pval = bootstrap_diff(vals[fd_mask], vals[~fd_mask], rng, N_BOOT)
            pt_rows.append(
                {
                    "row_type": "weekly_gap",
                    "metric": metric_name,
                    "period_label": p_lbl,
                    "diff_fd_minus_ctrl": round(diff, 6),
                    "ci_lo": round(lo, 6),
                    "ci_hi": round(hi, 6),
                    "p_value": round(pval, 6),
                    "interpretation": "",
                    "test_used": "bootstrap_5000_seed42",
                    "script": SCRIPT_NAME,
                }
            )
            slope_diffs.append(vals)
        # Customer-level OLS slope over P1..P8 (equivalent to treat x week interaction with balanced panel)
        t_idx = np.arange(1, 9, dtype=np.float64)
        t_c = t_idx - t_idx.mean()
        Y = np.vstack(slope_diffs)  # (8, n_cust)
        slopes = (t_c[:, None] * Y).sum(axis=0) / (t_c ** 2).sum()
        s_diff, s_lo, s_hi, s_p = bootstrap_diff(slopes[fd_mask], slopes[~fd_mask], rng, N_BOOT)
        interp = "no detectable pre-trend (limited power with 8 weeks)" if s_p >= 0.05 else "detectable pre-trend (p < 0.05)"
        pt_rows.append(
            {
                "row_type": "linear_slope_interaction",
                "metric": metric_name,
                "period_label": "P1-P8 slope",
                "diff_fd_minus_ctrl": round(s_diff, 6),
                "ci_lo": round(s_lo, 6),
                "ci_hi": round(s_hi, 6),
                "p_value": round(s_p, 6),
                "interpretation": interp,
                "test_used": "bootstrap_5000_seed42_linear_slope",
                "script": SCRIPT_NAME,
            }
        )

    write_csv_with_header(
        EXP_DIR / "experiment_pretrends.csv",
        [
            "Period labels (D-40): P1-P8 pre-launch (2026-08-03..2026-09-27 IST).",
            "Inference (D-42): Bootstrap 95% CIs (5,000 resamples, seed=42) on weekly FD-Ctrl gaps and linear treat x period slope.",
            "Holm family: none (pre-trend diagnostic). Non-rejection means 'no detectable pre-trend', not proof of parallel trends (8-week power limit).",
        ],
        pd.DataFrame(pt_rows),
    )
    print(f"Wrote 12 experiment files to {EXP_DIR}")


if __name__ == "__main__":
    main()
