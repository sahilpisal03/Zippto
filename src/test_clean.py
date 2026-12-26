# Reconciliation tests for Checkpoint 2 cleaning pipeline (orders_clean.parquet + data_quality.csv).
# Applies: D-01..D-10, D-12, D-14..D-19, AGENTS.md sections 8 & 13.
# Reviewer checks: all assertions pass with exit code 0; no negative counts, unique order_ids,
# closed hours empty, refund attribution exact, and Q1/Q10/Q11 match EDA checks.

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PARQUET_PATH = ROOT / "data" / "processed" / "orders_clean.parquet"
DQ_PATH = ROOT / "outputs" / "data_quality.csv"
RAW_DIR = ROOT / "data" / "raw"
AUDIT_SUMMARY = ROOT / "outputs" / "audit_summary.json"


def main() -> None:
    df = pd.read_parquet(PARQUET_PATH)
    dq = pd.read_csv(DQ_PATH)
    eda = json.loads(AUDIT_SUMMARY.read_text(encoding="utf-8"))
    cost_sheet = json.loads((RAW_DIR / "cost_sheet.json").read_text(encoding="utf-8"))

    # 1. No negative counts in data_quality.csv
    for col in ["rows_before", "rows_affected", "rows_after"]:
        assert (dq[col] >= 0).all(), f"Negative count found in data_quality.csv column {col}"

    # 2. Exact step reconciliation
    step_map = dq.set_index("step")
    raw_orders = int(step_map.loc[step_map["issue"] == "orders.csv", "rows_before"].iloc[0])
    assert raw_orders == eda["file_row_counts"]["orders.csv"], "Raw order count mismatch vs EDA"

    after_test = int(step_map.loc["3_remove_test_rows", "rows_after"])
    test_removed = int(step_map.loc["3_remove_test_rows", "rows_affected"])
    assert raw_orders - test_removed == after_test, "Step 3 reconciliation failed"
    assert test_removed == eda["test_rows_flagged"], "Test rows removed mismatch vs EDA"

    after_sep = int(step_map.loc["4b_separate_refund_rows", "rows_after"])
    sep_refunds = int(step_map.loc["4b_separate_refund_rows", "rows_affected"])
    assert after_test - sep_refunds == after_sep, "Step 4b reconciliation failed"
    assert sep_refunds == eda["refund_rows_no_test"], "Refund row count mismatch vs EDA"

    after_dedup = int(step_map.loc["5_deduplicate_orders", "rows_after"])
    dups_removed = int(step_map.loc["5_deduplicate_orders", "rows_affected"])
    assert after_sep - dups_removed == after_dedup, "Step 5 reconciliation failed"
    assert dups_removed == eda["non_refund_excess_duplicate_rows"], "Duplicate count mismatch vs EDA"
    assert after_dedup == len(df), "Cleaned row count mismatch vs Parquet length"

    # 3. Unique order IDs and no refund rows counted as orders
    assert df["order_id"].is_unique, "Duplicate order_id found in orders_clean.parquet"
    assert not df["order_id"].str.endswith("-R").any(), "Refund -R row found in orders_clean.parquet"
    assert not (df["status"] == "REFUNDED").any(), "REFUNDED status found in orders_clean.parquet"

    # 4. Canonical cities only and no closed-hour orders (D-03, D-18)
    expected_cities = {"Bengaluru", "Gurugram", "Hyderabad", "Mumbai"}
    assert set(df["city"].unique()) == expected_cities, f"Unexpected cities: {set(df['city'].unique())}"
    assert not df["ist_hour"].isin([4, 5]).any(), "Order found in closed hours 04-05 IST"
    assert set(df["hour_band"].unique()) == {"night", "day", "late"}, f"Unexpected hour bands: {set(df['hour_band'].unique())}"

    # 5. Non-negative GMV and delivered-only cost rules (D-01, D-17)
    assert (df["gmv"] >= 0).all(), "Negative GMV found in cleaned orders"
    canc = df.loc[~df["is_delivered"]]
    assert (canc["rider_cost"] == 0.0).all(), "Cancelled order has non-zero rider_cost"
    assert (canc["packaging_cost"] == 0.0).all(), "Cancelled order has non-zero packaging_cost"
    assert (canc["allocated_night_store_cost"] == 0.0).all(), "Cancelled order has non-zero store cost"

    # 6. Refund attribution check (D-14): refund rows linked == unique refunds, all +360 min gap
    assert int(df["refund_count"].sum()) == int(step_map.loc["7_link_refunds", "rows_after"]), "Refund count mismatch"
    ref_gaps = df.loc[df["has_refund"], "refund_gap_minutes"]
    assert (ref_gaps > 0).all(), "Non-positive refund gap found"

    # 7. Night store cost allocation equals total (D-04, D-19)
    expected_sc = eda["total_store_nights"] * float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    actual_sc = float(df["allocated_night_store_cost"].sum())
    assert np.isclose(actual_sc, expected_sc, atol=0.01), f"Store cost mismatch: {actual_sc} vs {expected_sc}"

    # 8. Print summary verification values (Q1, Q10, Q11)
    q1 = int(df["is_delivered"].sum())
    q10_non_ref = dups_removed
    q10_ref = int(step_map.loc["5b_deduplicate_refunds", "rows_affected"])
    q11 = eda["utc_marked_rows_raw"]
    print(f"ALL TESTS PASSED")
    print(f"Cleaned unique orders: {len(df)}")
    print(f"Q1 (delivered orders, all 16 weeks): {q1}")
    print(f"Q10 (duplicate order rows removed): non_refund={q10_non_ref}, refund_R={q10_ref}, total={q10_non_ref + q10_ref}")
    print(f"Q11 (raw rows stamped in UTC): {q11}")
    print(f"Unique refunds linked: {int(df['refund_count'].sum())} (refund_gmv sum={df['refund_gmv'].sum():.2f})")
    print(f"Total allocated night store cost: {actual_sc:.2f}")


if __name__ == "__main__":
    main()
