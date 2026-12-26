# Unit economics table by window, city, and hour band using shared functions in src/metrics.py.
# Applies: D-01..D-04, D-06, D-10, D-14, D-17, D-19, D-20, D-29, D-35, D-38, D-40.
# Period labels (D-40): post_launch_headline = L1-L8; pre_launch_context = P1-P8 (never pooled).
# Includes is_margin_positive flag and D-04 cost-file rule difference (brief all store-nights vs active-only).
# Reviewer checks: post-launch ALL_CITIES rows match Q4/Q5/Q6 & metrics_summary.csv; two runs yield identical SHA-256.

from __future__ import annotations

from pathlib import Path

import pandas as pd

from metrics import LAUNCH_IST, OUT_DIR, ROOT, compute_unit_economics, load_clean_orders, load_cost_sheet

SCRIPT_NAME = "src/unit_economics.py"
RAW_DIR = ROOT / "data" / "raw"


def compute_d04_diff_by_city(df: pd.DataFrame) -> dict[str, float]:
    """Compute brief rule (all night-enabled store-nights) minus cost-file rule (active store-nights only) per D-04."""
    stores = pd.read_csv(RAW_DIR / "stores.csv", dtype=str, keep_default_na=False)
    stores["night_enabled"] = stores["night_enabled"].str.strip().str.lower() == "true"
    night_stores = stores.loc[stores["night_enabled"]]
    cost_per_sn = float(load_cost_sheet()["night_store_cost_per_store_per_night_inr"])

    post_night = df.loc[df["is_delivered"] & df["since_launch"] & df["is_night"]]
    max_date = df["ist_date"].max()
    total_nights = int((max_date - LAUNCH_IST).days) + 1
    active_sn_by_city = post_night.groupby(["city", "store_id", "ist_date"]).size().reset_index().groupby("city").size().to_dict()
    total_stores_by_city = night_stores.groupby("city")["store_id"].count().to_dict()

    diffs: dict[str, float] = {}
    total_diff = 0.0
    for city, n_stores in sorted(total_stores_by_city.items()):
        brief_total = n_stores * total_nights * cost_per_sn
        active_total = active_sn_by_city.get(city, 0) * cost_per_sn
        d = round(brief_total - active_total, 2)
        diffs[city] = d
        total_diff += d
    diffs["ALL_CITIES"] = round(total_diff, 2)
    return diffs


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = load_clean_orders()
    ue = compute_unit_economics(df)
    d04_diffs = compute_d04_diff_by_city(df)

    ue["cost_file_rule_diff_inr"] = [
        d04_diffs.get(city, 0.0) if (win == "post_launch_headline" and band == "night") else 0.0
        for win, city, band in zip(ue["window"], ue["city"], ue["hour_band"])
    ]
    ue["script"] = SCRIPT_NAME
    ue.to_csv(OUT_DIR / "unit_economics.csv", index=False, lineterminator="\n")


if __name__ == "__main__":
    main()
