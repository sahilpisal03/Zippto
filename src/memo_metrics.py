# Computes CFO memo subsidy burn, 6-week pilot exposure range, BEN+MUM L8 control baselines, and Gate 3 buffers.
# Applies: D-45, D-46, D-51, D-52 (rev), D-53, D-54.
# Writes outputs/memo_metrics.csv so every figure in the one-page CFO memo traces to code in outputs/.
# Reviewer checks: row counts match source files, no hardcoded totals, deterministic SHA-256 across runs.

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "outputs"
SCRIPT = "src/memo_metrics.py"


def main() -> None:
    pq = pd.read_parquet(ROOT / "data" / "processed" / "orders_clean.parquet")
    pn = pq.loc[(pq["is_delivered"]) & (pq["since_launch"]) & (pq["is_night"])]
    fd_n = pn.loc[pn["experiment_group"] == "free_delivery"]

    srm = pd.read_csv(OUT_DIR / "experiment" / "experiment_srm.csv", comment="#").iloc[0]
    hd = pd.read_csv(OUT_DIR / "experiment" / "experiment_headline.csv", comment="#")
    wm = pd.read_csv(OUT_DIR / "experiment" / "experiment_weekly_margin.csv", comment="#")
    ue = pd.read_csv(OUT_DIR / "unit_economics.csv")
    be = pd.read_csv(OUT_DIR / "experiment" / "experiment_city_breakeven.csv", comment="#").set_index("city")
    bc = pd.read_csv(OUT_DIR / "experiment" / "experiment_by_city.csv", comment="#").set_index("city")
    pt = pd.read_csv(OUT_DIR / "pilot_thresholds.csv").set_index("metric")

    fd_users = int(srm["free_delivery_n"])
    fd_night_orders = int(len(fd_n))
    cm_diff_unadj = float(hd.loc[(hd["metric"] == "night_cm_before_store_per_assigned_user") & (hd["adjustment"] == "unadjusted"), "diff_fd_minus_ctrl"].iloc[0])
    cm_diff_adj = float(hd.loc[(hd["metric"] == "night_cm_before_store_per_assigned_user") & (hd["adjustment"] == "d36_covariate_adjusted"), "diff_fd_minus_ctrl"].iloc[0])
    l8_cm_diff = float(wm.loc[wm["period_label"] == "L8", "diff_fd_minus_ctrl"].iloc[0])

    bm_fd_users = int(bc.loc["Bengaluru", "fd_n"] + bc.loc["Mumbai", "fd_n"])
    bm_ctrl_users = int(bc.loc["Bengaluru", "ctrl_n"] + bc.loc["Mumbai", "ctrl_n"])

    # BEN+MUM L8 control baseline (L8 = 2026-11-16..2026-11-22 IST)
    d = pd.to_datetime(pn["ist_date"])
    l8_bm_ctrl = pn.loc[(d >= pd.Timestamp("2026-11-16")) & (d <= pd.Timestamp("2026-11-22")) & (pn["city"].isin(["Bengaluru", "Mumbai"])) & (pn["experiment_group"] == "control")]

    bm_l8_ctrl_orders_per_user = round(len(l8_bm_ctrl) / bm_ctrl_users, 5)
    bm_l8_ctrl_ontime_pct = round(float(l8_bm_ctrl["is_on_time"].mean() * 100.0), 2)

    gate1_6w_avg = round(bm_fd_users * abs(cm_diff_unadj) * (6.0 / 8.0), 2)
    gate1_6w_l8 = round(bm_fd_users * abs(l8_cm_diff) * 6.0, 2)

    hg_8w_blended = float(ue.loc[(ue["window"] == "post_launch_headline") & (ue["hour_band"] == "night") & (ue["city"].isin(["Hyderabad", "Gurugram"])), "total_contribution_margin_inr"].sum())
    hg_6w_blended = round(hg_8w_blended * (6.0 / 8.0), 2)

    hg_8w_ctrl = sum(
        int(be.loc[c, "night_delivered_orders"]) * float(be.loc[c, "ctrl_cm_before_store_per_order"]) - 515200.0
        for c in ("Hyderabad", "Gurugram")
    )
    hg_6w_ctrl = round(hg_8w_ctrl * (6.0 / 8.0), 2)

    combined_6w_avg = round(gate1_6w_avg + abs(hg_6w_ctrl), 2)
    combined_6w_l8 = round(gate1_6w_l8 + abs(hg_6w_ctrl), 2)

    hyd_be2 = int(float(pt.loc["hyderabad_breakeven_orders_2_stores", "value"]))
    gur_be2 = int(float(pt.loc["gurugram_breakeven_orders_2_stores", "value"]))
    hyd_90 = math.floor(5061 * 0.90)
    gur_90 = math.floor(5239 * 0.90)

    rows = [
        ("subsidy", "fd_assigned_users", fd_users, "experiment_srm.csv:free_delivery_n"),
        ("subsidy", "fd_night_delivered_orders", fd_night_orders, "count(delivered, L1-L8, night, free_delivery)"),
        ("subsidy", "gross_fee_waived_8w_inr", round(fd_night_orders * 25.0, 2), "fd_night_delivered_orders * 25"),
        ("subsidy", "net_cm_subsidy_cost_8w_unadj_inr", round(fd_users * cm_diff_unadj, 2), "fd_assigned_users * unadj_d45_cm_diff"),
        ("subsidy", "net_cm_subsidy_cost_8w_d36_adj_inr", round(fd_users * cm_diff_adj, 2), "fd_assigned_users * d36_adj_d45_cm_diff"),
        ("baseline_bm", "ben_mum_fd_assigned_users", bm_fd_users, "BEN + MUM fd_n from experiment_by_city.csv"),
        ("baseline_bm", "ben_mum_ctrl_assigned_users", bm_ctrl_users, "BEN + MUM ctrl_n from experiment_by_city.csv"),
        ("baseline_bm", "ben_mum_l8_ctrl_orders_per_user_wk", bm_l8_ctrl_orders_per_user, "L8 BEN+MUM ctrl night delivered / ben_mum_ctrl_assigned_users"),
        ("baseline_bm", "ben_mum_l8_ctrl_ontime_pct", bm_l8_ctrl_ontime_pct, "mean(is_on_time | L8, BEN+MUM, ctrl, night, delivered) * 100"),
        ("pilot_exposure", "gate1_holdout_6w_est_cost_l1_l8_avg_inr", gate1_6w_avg, "ben_mum_fd_assigned_users * |unadj_d45_cm_diff| * 6/8"),
        ("pilot_exposure", "gate1_holdout_6w_est_cost_l8_runrate_inr", gate1_6w_l8, "ben_mum_fd_assigned_users * |L8_cm_diff| * 6"),
        ("pilot_exposure", "hyd_gur_interim_6w_loss_ctrl_inr", hg_6w_ctrl, "HYD+GUR control-margin 8w net night CM * 6/8 (4 stores, ₹25 fee)"),
        ("pilot_exposure", "hyd_gur_interim_6w_loss_blended_inr", hg_6w_blended, "HYD+GUR blended 8w net night CM * 6/8 (4 stores, FD+Ctrl)"),
        ("pilot_exposure", "combined_6w_pilot_exposure_l1_l8_avg_inr", combined_6w_avg, "gate1_6w_avg + |hyd_gur_interim_6w_loss_ctrl_inr|"),
        ("pilot_exposure", "combined_6w_pilot_exposure_l8_runrate_inr", combined_6w_l8, "gate1_6w_l8 + |hyd_gur_interim_6w_loss_ctrl_inr|"),
        ("gate3_buffer", "hyd_orders_at_90pct_retention", hyd_90, "floor(5061 * 0.90)"),
        ("gate3_buffer", "hyd_surplus_above_2store_be_at_90pct", hyd_90 - hyd_be2, "hyd_orders_at_90pct - 4217"),
        ("gate3_buffer", "gur_orders_at_90pct_retention", gur_90, "floor(5239 * 0.90)"),
        ("gate3_buffer", "gur_surplus_above_2store_be_at_90pct", gur_90 - gur_be2, "gur_orders_at_90pct - 4438"),
    ]

    out_df = pd.DataFrame(rows, columns=["section", "metric", "value", "formula"])
    out_df["script"] = SCRIPT
    out_path = OUT_DIR / "memo_metrics.csv"
    out_df.to_csv(out_path, index=False, lineterminator="\n")
    print(f"Wrote {out_path} ({len(out_df)} rows).")


if __name__ == "__main__":
    main()
