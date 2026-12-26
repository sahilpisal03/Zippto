# EDA profiler for Zippto raw files; writes deterministic checks and chart tables to outputs/.
# Applies: D-03, D-04, D-05, D-06, D-07, D-08, D-09, D-10, D-12, D-14, D-15, D-16, D-17, D-18, D-19, D-26.
# Reviewer checks: raw counts match files, no raw file modified, duplicate/UTC/refund counts reconcile,
# outputs are byte-identical across repeated runs, and closed hours (04-05 IST) have zero delivered orders.

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "outputs"
SCRIPT_NAME = "src/audit.py"
LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")


def load_csv_text(name: str) -> pd.DataFrame:
    return pd.read_csv(
        RAW_DIR / name,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8",
    )


def add_check(checks: list[dict], check_name: str, metric: str, value: object, notes: str = "") -> None:
    checks.append(
        {
            "check_name": check_name,
            "metric": metric,
            "value": str(value),
            "notes": notes,
            "script": SCRIPT_NAME,
        }
    )


def parse_to_ist_naive(created_at: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Parse raw timestamps into naive IST timestamps and return (ist_ts, is_utc_marked)."""
    is_utc = created_at.str.endswith("Z") | created_at.str.contains(r"\+00:00$", regex=True)
    ist_ts = pd.Series(pd.NaT, index=created_at.index, dtype="datetime64[ns]")
    if is_utc.any():
        utc_parsed = pd.to_datetime(created_at[is_utc], utc=True, format="ISO8601")
        ist_ts.loc[is_utc] = (utc_parsed.dt.tz_convert("Asia/Kolkata")).dt.tz_localize(None).astype("datetime64[ns]")
    if (~is_utc).any():
        ist_parsed = pd.to_datetime(created_at[~is_utc], format="ISO8601")
        ist_ts.loc[~is_utc] = ist_parsed.astype("datetime64[ns]")
    return ist_ts, is_utc


def srm_chi2_p_value(n_a: int, n_b: int) -> tuple[float, float]:
    total = n_a + n_b
    if total == 0:
        return 0.0, 1.0
    expected = total / 2.0
    chi2 = ((n_a - expected) ** 2 + (n_b - expected) ** 2) / expected
    # For df=1, p-value = erfc(sqrt(chi2 / 2))
    p_val = math.erfc(math.sqrt(chi2 / 2.0))
    return chi2, p_val


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    checks: list[dict] = []

    # 1. Load all raw files as text
    orders = load_csv_text("orders.csv")
    customers = load_csv_text("customers.csv")
    stores = load_csv_text("stores.csv")
    riders = load_csv_text("riders.csv")
    exp = load_csv_text("experiment_assignment.csv")
    rider_costs = load_csv_text("cost_rider_by_hour.csv")
    cost_sheet = json.loads((RAW_DIR / "cost_sheet.json").read_text(encoding="utf-8"))
    data_readme_text = (RAW_DIR / "DATA_README.md").read_text(encoding="utf-8")

    file_counts = {
        "orders.csv": len(orders),
        "customers.csv": len(customers),
        "stores.csv": len(stores),
        "riders.csv": len(riders),
        "experiment_assignment.csv": len(exp),
        "cost_rider_by_hour.csv": len(rider_costs),
    }
    for fname, cnt in file_counts.items():
        add_check(checks, "row_counts", fname, cnt, "raw data rows excluding header")

    add_check(checks, "docs", "DATA_README.md_exists", True, "present in data/raw/")
    add_check(checks, "docs", "DATA_README_mentions_clock_start", "start" in data_readme_text.lower(), "silent on when delivered_minutes starts")

    # Column blanks check for orders
    for col in orders.columns:
        blank_cnt = int((orders[col].str.strip() == "").sum())
        if blank_cnt > 0:
            add_check(checks, "blanks_orders", col, blank_cnt, "empty or whitespace string")

    # 2. Cost files
    for k, v in sorted(cost_sheet.items()):
        add_check(checks, "cost_sheet", k, v, "from data/raw/cost_sheet.json")

    rider_costs_num = rider_costs.copy()
    rider_costs_num["hour"] = rider_costs_num["hour"].astype(int)
    rider_costs_num["rider_cost_per_order"] = rider_costs_num["rider_cost_per_order"].astype(float)
    rider_tiers = (
        rider_costs_num.groupby("rider_cost_per_order")["hour"]
        .apply(lambda s: sorted(s.tolist()))
        .reset_index()
        .sort_values("rider_cost_per_order", ascending=False)
    )
    for _, row in rider_tiers.iterrows():
        add_check(
            checks,
            "rider_cost_tiers",
            f"rate_{row['rider_cost_per_order']:.2f}",
            ",".join(str(h) for h in row["hour"]),
            "IST hours sharing this rider_cost_per_order (INR)",
        )

    # 3. Timestamp formats & timezone offset
    created_raw = orders["created_at"]
    has_z = created_raw.str.endswith("Z")
    has_plus_offset = created_raw.str.contains(r"\+\d{2}:\d{2}$", regex=True)
    has_t_sep = created_raw.str.contains("T", regex=False)
    add_check(checks, "timestamps", "rows_ending_Z_raw", int(has_z.sum()), "raw orders.csv rows stamped in UTC (Z)")
    add_check(checks, "timestamps", "rows_with_plus_offset_raw", int(has_plus_offset.sum()), "raw orders.csv rows with +HH:MM")
    add_check(checks, "timestamps", "rows_with_T_separator_raw", int(has_t_sep.sum()), "ISO8601 T separator")
    add_check(checks, "timestamps", "rows_naive_space_raw", int((~has_z & ~has_plus_offset & ~has_t_sep).sum()), "naive YYYY-MM-DD HH:MM:SS")

    for src, grp in orders.groupby("source_system", sort=True):
        z_cnt = int(grp["created_at"].str.endswith("Z").sum())
        add_check(checks, "timestamps_by_source", src, f"total={len(grp)}, Z={z_cnt}, non_Z={len(grp)-z_cnt}")

    ist_ts, is_utc = parse_to_ist_naive(created_raw)
    orders["ist_ts"] = ist_ts
    orders["is_utc"] = is_utc
    orders["ist_hour"] = orders["ist_ts"].dt.hour
    orders["is_night"] = orders["ist_hour"].between(0, 3)

    # Compare hour distribution UTC-marked (converted vs raw) against naive IST
    naive_hours = orders.loc[~is_utc, "ist_hour"].value_counts(normalize=True).reindex(range(24), fill_value=0.0)
    utc_conv_hours = orders.loc[is_utc, "ist_hour"].value_counts(normalize=True).reindex(range(24), fill_value=0.0)
    utc_raw_hours = pd.to_datetime(orders.loc[is_utc, "created_at"], utc=True, format="ISO8601").dt.hour.value_counts(normalize=True).reindex(range(24), fill_value=0.0)
    l1_conv = float((naive_hours - utc_conv_hours).abs().sum())
    l1_raw = float((naive_hours - utc_raw_hours).abs().sum())
    add_check(checks, "timezone_offset_check", "l1_dist_converted_vs_naive_ist", f"{l1_conv:.4f}", "closer to 0 means +05:30 aligns distributions")
    add_check(checks, "timezone_offset_check", "l1_dist_raw_utc_vs_naive_ist", f"{l1_raw:.4f}", "unconverted comparison")

    # Hour distribution by source_system before (raw string hour) and after (IST hour) UTC conversion (D-08, D-26)
    orders_non_test_non_ref_raw = orders.loc[(orders["is_test"].str.strip().str.lower() != "true") & (orders["status"] != "REFUNDED")].copy()
    orders_non_test_non_ref_raw["raw_clock_hour"] = pd.to_datetime(
        orders_non_test_non_ref_raw["created_at"].str.replace("Z", "", regex=False).str.replace("T", " ", regex=False),
        format="ISO8601",
    ).dt.hour
    hour_src_rows = []
    for src in sorted(orders_non_test_non_ref_raw["source_system"].unique().tolist()):
        sub = orders_non_test_non_ref_raw.loc[orders_non_test_non_ref_raw["source_system"] == src]
        total_src = len(sub)
        raw_vc = sub["raw_clock_hour"].value_counts()
        ist_vc = sub["ist_hour"].value_counts()
        for h in range(24):
            rc = int(raw_vc.get(h, 0))
            ic = int(ist_vc.get(h, 0))
            hour_src_rows.append({"source_system": src, "stage": "before_utc_conversion", "hour": h, "row_count": rc, "share_pct": round(rc / total_src * 100.0, 4), "script": SCRIPT_NAME})
            hour_src_rows.append({"source_system": src, "stage": "after_utc_conversion_ist", "hour": h, "row_count": ic, "share_pct": round(ic / total_src * 100.0, 4), "script": SCRIPT_NAME})
    pd.DataFrame(hour_src_rows).sort_values(["source_system", "stage", "hour"]).to_csv(
        OUT_DIR / "audit_hour_by_source.csv", index=False, lineterminator="\n"
    )

    # 4. Status values (raw)
    for status, cnt in orders["status"].value_counts().sort_index().items():
        add_check(checks, "status_raw", status, int(cnt), "raw orders.csv before cleaning")

    # 5. Test rows (D-15)
    is_test_vals = orders["is_test"].value_counts().sort_index()
    for val, cnt in is_test_vals.items():
        add_check(checks, "test_rows", f"is_test={val}", int(cnt), "raw flag value counts")

    test_mask = orders["is_test"].str.strip().str.lower() == "true"
    test_cust_ids = sorted(orders.loc[test_mask, "customer_id"].unique().tolist())
    non_test_with_test_cust = int((~test_mask & orders["customer_id"].isin(test_cust_ids)).sum())
    add_check(checks, "test_rows", "unique_test_customer_ids", len(test_cust_ids), ",".join(test_cust_ids[:10]))
    add_check(checks, "test_rows", "non_flagged_rows_with_test_customer_id", non_test_with_test_cust, "matches by ID only")
    add_check(checks, "test_rows", "test_customer_ids_in_customers_csv", int(customers["customer_id"].isin(test_cust_ids).sum()))
    add_check(checks, "test_rows", "test_customer_ids_in_experiment_csv", int(exp["customer_id"].isin(test_cust_ids).sum()))

    # Working copy after removing test rows (matches cleaning order step 3 & 4)
    no_test = orders.loc[~test_mask].copy()
    no_test["created_at_ist_str"] = no_test["ist_ts"].dt.strftime("%Y-%m-%d %H:%M:%S")
    no_test["city_clean_key"] = no_test["city"].str.strip().str.lower()

    # Check Z timestamps among test rows vs non-test
    add_check(checks, "timestamps", "rows_ending_Z_after_test_removal", int(no_test["is_utc"].sum()), "non-test UTC rows")

    # 6. Duplicate order IDs (after test removal, after IST conversion)
    dup_id_mask = no_test.duplicated(subset=["order_id"], keep=False)
    dup_rows = no_test.loc[dup_id_mask].copy()
    n_dup_ids = int(dup_rows["order_id"].nunique())
    n_dup_excess = int(len(dup_rows) - n_dup_ids)

    raw_dup_excess = int(len(orders) - orders["order_id"].nunique())
    add_check(checks, "duplicates", "raw_excess_rows_by_order_id", raw_dup_excess, "before test removal")
    add_check(checks, "duplicates", "unique_duplicated_order_ids_no_test", n_dup_ids, "after test removal")
    add_check(checks, "duplicates", "excess_duplicate_rows_no_test", n_dup_excess, "rows removed by keeping 1 per order_id")

    dup_type_counts: dict[str, int] = {}
    ts_diff_minutes: dict[str, int] = {}
    cols_excl_meta = [c for c in ["customer_id", "store_id", "rider_id", "city_clean_key", "status", "gmv", "discount", "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test"]]
    raw_cols = ["customer_id", "store_id", "rider_id", "city", "created_at", "source_system", "status", "gmv", "discount", "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test"]

    for oid, grp in dup_rows.groupby("order_id", sort=True):
        if len(grp[raw_cols].drop_duplicates()) == 1:
            dtype = "exact_identical_raw"
        elif len(grp[cols_excl_meta + ["created_at_ist_str"]].drop_duplicates()) == 1:
            # Same business fields and same IST timestamp; differs only in raw string/source/city spelling
            if grp["created_at"].nunique() > 1:
                dtype = "same_ist_ts_diff_raw_tz_or_format"
            else:
                dtype = "same_ist_ts_diff_source_or_city_spelling"
        elif len(grp[cols_excl_meta].drop_duplicates()) == 1:
            dtype = "diff_ist_timestamp_only"
        else:
            dtype = "diff_other_columns"
        dup_type_counts[dtype] = dup_type_counts.get(dtype, 0) + 1

        # Raw naive timestamp difference check
        raw_naive = pd.to_datetime(grp["created_at"].str.replace("Z", "", regex=False).str.replace("T", " ", regex=False), format="ISO8601")
        diff_min = int(round((raw_naive.max() - raw_naive.min()).total_seconds() / 60.0))
        key = str(diff_min)
        ts_diff_minutes[key] = ts_diff_minutes.get(key, 0) + 1

    # Also check refund rows sharing order_id with original
    refund_in_dup = int((dup_rows["status"] == "REFUNDED").sum())
    add_check(checks, "duplicates", "refunded_rows_sharing_order_id", refund_in_dup, "REFUNDED rows inside duplicate order_id groups")

    # Separate order rows vs refund rows for accurate dedup profiling
    non_ref = no_test.loc[no_test["status"] != "REFUNDED"].copy()
    ref_rows = no_test.loc[no_test["status"] == "REFUNDED"].copy()
    add_check(checks, "duplicates", "non_refund_excess_rows_by_order_id", int(len(non_ref) - non_ref["order_id"].nunique()), "order_id duplicates excluding REFUNDED")
    add_check(checks, "duplicates", "non_refund_unique_dup_order_ids", int(non_ref.loc[non_ref.duplicated("order_id", keep=False), "order_id"].nunique()), "order IDs with >=2 non-refund rows")

    dup_records = []
    for k, v in sorted(dup_type_counts.items()):
        dup_records.append({"category": "duplicate_type_all_non_test", "label": k, "order_id_count": v, "script": SCRIPT_NAME})
    for k, v in sorted(ts_diff_minutes.items(), key=lambda x: int(x[0])):
        dup_records.append({"category": "raw_ts_diff_minutes", "label": k, "order_id_count": v, "script": SCRIPT_NAME})
    dup_df = pd.DataFrame(dup_records)
    dup_df.to_csv(OUT_DIR / "audit_duplicates.csv", index=False, lineterminator="\n")

    # Re-classify duplicates excluding REFUNDED rows for clean reporting
    non_ref_dup_types: dict[str, int] = {}
    nr_dups = non_ref.loc[non_ref.duplicated("order_id", keep=False)]
    for oid, grp in nr_dups.groupby("order_id", sort=True):
        if len(grp[raw_cols].drop_duplicates()) == 1:
            dtype = "exact_identical_raw"
        elif len(grp[cols_excl_meta + ["created_at_ist_str"]].drop_duplicates()) == 1:
            if grp["created_at"].nunique() > 1:
                dtype = "same_ist_ts_diff_raw_tz_or_format"
            else:
                dtype = "same_ist_ts_diff_source_or_city_spelling"
        elif len(grp[cols_excl_meta].drop_duplicates()) == 1:
            dtype = "diff_ist_timestamp_only"
        else:
            dtype = "diff_other_columns"
        non_ref_dup_types[dtype] = non_ref_dup_types.get(dtype, 0) + 1
    for k, v in sorted(non_ref_dup_types.items()):
        add_check(checks, "duplicates_non_refund_types", k, v, "order_id count")

    # Deduplicated non-refund orders for downstream EDA checks (keep app first, deterministic sort)
    non_ref_sorted = non_ref.sort_values(
        by=["order_id", "source_system", "created_at_ist_str", "created_at"],
        ascending=[True, True, True, True],
    )
    dedup = non_ref_sorted.drop_duplicates(subset=["order_id"], keep="first").copy()

    # 7. City values & store cross-check (D-18)
    store_city_map = stores.set_index("store_id")["city"].to_dict()
    no_test["store_city"] = no_test["store_id"].map(store_city_map)
    city_tbl = (
        no_test.groupby(["city", "store_city"], dropna=False, sort=True)
        .size()
        .reset_index(name="row_count")
    )
    city_tbl["trimmed_lower"] = city_tbl["city"].str.strip().str.lower()
    city_tbl["store_city_lower"] = city_tbl["store_city"].str.strip().str.lower()
    city_tbl["matches_store_city"] = city_tbl["trimmed_lower"] == city_tbl["store_city_lower"]
    city_tbl["script"] = SCRIPT_NAME
    city_tbl = city_tbl.sort_values(["store_city", "row_count", "city"], ascending=[True, False, True])
    city_tbl.to_csv(OUT_DIR / "audit_city_values.csv", index=False, lineterminator="\n")

    add_check(checks, "cities", "distinct_raw_city_values_no_test", int(no_test["city"].nunique()), "before trim/lower")
    add_check(checks, "cities", "distinct_store_cities", int(stores["city"].nunique()), ",".join(sorted(stores["city"].unique())))
    add_check(checks, "cities", "unmapped_store_ids", int(no_test["store_city"].isna().sum()), "orders with store_id missing from stores.csv")
    mismatch_cnt = int((no_test["city"].str.strip().str.lower() != no_test["store_city"].str.strip().str.lower()).sum())
    add_check(checks, "cities", "city_vs_store_city_mismatches_after_trim_lower", mismatch_cnt, "after simple trim/lower")

    # 8. Refund rows (D-14)
    # Link convention: REFUNDED rows append "-R" to the original order_id
    ref_rows["gmv_num"] = ref_rows["gmv"].astype(float)
    ref_rows["discount_num"] = ref_rows["discount"].astype(float)
    ref_rows["delivery_fee_num"] = ref_rows["delivery_fee"].astype(float)
    ref_rows["ends_with_dash_r"] = ref_rows["order_id"].str.endswith("-R")
    ref_rows["orig_order_id"] = ref_rows["order_id"].str.replace(r"-R$", "", regex=True)
    dedup["gmv_num"] = dedup["gmv"].astype(float)
    dedup["discount_num"] = dedup["discount"].astype(float)
    dedup["delivery_fee_num"] = dedup["delivery_fee"].astype(float)

    orig_gmv_map = dedup.set_index("order_id")["gmv_num"]
    ref_rows["orig_gmv"] = ref_rows["orig_order_id"].map(orig_gmv_map)
    ref_matched = int(ref_rows["orig_gmv"].notna().sum())
    ref_unmatched = int(ref_rows["orig_gmv"].isna().sum())
    ref_rows["abs_ref_gmv"] = ref_rows["gmv_num"].abs()
    is_full = ref_rows["orig_gmv"].notna() & (np.isclose(ref_rows["abs_ref_gmv"], ref_rows["orig_gmv"], atol=0.02))
    is_partial = ref_rows["orig_gmv"].notna() & (~is_full)

    # Also check duplicates among refund rows specifically
    ref_dup_excess = int(len(ref_rows) - ref_rows["order_id"].nunique())

    # Refund timestamp vs original order timestamp gap (D-14, D-26)
    orig_ts_map = dedup.set_index("order_id")["ist_ts"]
    ref_unique = (
        ref_rows.sort_values(["order_id", "ist_ts", "created_at"], ascending=[True, True, True])
        .drop_duplicates(subset=["order_id"], keep="first")
        .copy()
    )
    ref_unique["orig_ist_ts"] = ref_unique["orig_order_id"].map(orig_ts_map)
    ref_unique["gap_minutes"] = (ref_unique["ist_ts"] - ref_unique["orig_ist_ts"]).dt.total_seconds() / 60.0
    gap = ref_unique["gap_minutes"].dropna()

    # Classify full vs partial on unique matched refunds for clean charting
    ref_unique["orig_gmv"] = ref_unique["orig_order_id"].map(orig_gmv_map)
    ref_unique["abs_ref_gmv"] = ref_unique["gmv_num"].abs()
    ref_unique["refund_type"] = np.where(
        np.isclose(ref_unique["abs_ref_gmv"], ref_unique["orig_gmv"], atol=0.02),
        "full",
        "partial",
    )

    bucket_bins = [-np.inf, 0, 15, 60, 240, 1440, 4320, np.inf]
    bucket_labels = ["<=0 min", "0-15 min", "15-60 min", "1-4 hr", "4-24 hr", "1-3 days", ">3 days"]
    ref_unique["gap_bucket"] = pd.cut(ref_unique["gap_minutes"], bins=bucket_bins, labels=bucket_labels, right=True)
    timing_rows = []
    for label in bucket_labels:
        sub = ref_unique.loc[ref_unique["gap_bucket"] == label]
        timing_rows.append(
            {
                "section": "gap_bucket",
                "label": label,
                "count_total": int(len(sub)),
                "count_full": int((sub["refund_type"] == "full").sum()),
                "count_partial": int((sub["refund_type"] == "partial").sum()),
                "value_minutes": "",
                "script": SCRIPT_NAME,
            }
        )
    for stat_name, val in [
        ("min_minutes", float(gap.min())),
        ("p10_minutes", float(gap.quantile(0.10))),
        ("median_minutes", float(gap.median())),
        ("mean_minutes", float(gap.mean())),
        ("p90_minutes", float(gap.quantile(0.90))),
        ("max_minutes", float(gap.max())),
        ("negative_gap_count", int((gap < 0).sum())),
    ]:
        timing_rows.append(
            {
                "section": "summary_stat",
                "label": stat_name,
                "count_total": int(len(gap)) if stat_name != "negative_gap_count" else int(val),
                "count_full": "",
                "count_partial": "",
                "value_minutes": round(val, 2),
                "script": SCRIPT_NAME,
            }
        )
    pd.DataFrame(timing_rows).to_csv(OUT_DIR / "audit_refund_timing.csv", index=False, lineterminator="\n")

    add_check(checks, "refunds", "gap_min_median_p90_max_minutes", f"{gap.min():.1f} / {gap.median():.1f} / {gap.quantile(0.90):.1f} / {gap.max():.1f}", "unique refund rows minus original order IST timestamp")
    add_check(checks, "refunds", "gap_negative_rows", int((gap < 0).sum()), "refund timestamp before original order timestamp")

    add_check(checks, "refunds", "total_refund_rows_no_test", len(ref_rows), "status == REFUNDED")
    add_check(checks, "refunds", "unique_refund_order_ids", int(ref_rows["order_id"].nunique()), "link convention: original order_id + '-R'")
    add_check(checks, "refunds", "refund_excess_duplicate_rows", ref_dup_excess, "duplicate rows sharing the same -R order_id")
    add_check(checks, "refunds", "refund_rows_ending_dash_R", int(ref_rows["ends_with_dash_r"].sum()), "order_id ends with '-R'")
    add_check(checks, "refunds", "matched_to_original_order", ref_matched, "linked after stripping '-R'")
    add_check(checks, "refunds", "unmatched_refund_rows", ref_unmatched, "orig_order_id not found in non-refund orders")
    add_check(checks, "refunds", "full_refund_rows", int(is_full.sum()), "|refund gmv| == original gmv")
    add_check(checks, "refunds", "partial_refund_rows", int(is_partial.sum()), "|refund gmv| != original gmv")
    add_check(checks, "refunds", "refund_gmv_positive_rows", int((ref_rows["gmv_num"] > 0).sum()))
    add_check(checks, "refunds", "refund_gmv_negative_rows", int((ref_rows["gmv_num"] < 0).sum()))
    add_check(checks, "refunds", "refund_nonzero_delivery_fee_rows", int((ref_rows["delivery_fee_num"] != 0).sum()), "delivery_fee value on refund rows")
    add_check(checks, "refunds", "refund_nonzero_discount_rows", int((ref_rows["discount_num"] != 0).sum()))
    add_check(checks, "refunds", "refund_delivery_fee_min_max", f"{ref_rows['delivery_fee_num'].min():.2f} to {ref_rows['delivery_fee_num'].max():.2f}")

    # 9. Date bounds & final night (D-10)
    min_ist = dedup["ist_ts"].min()
    max_ist = dedup["ist_ts"].max()
    last_date = max_ist.normalize()
    final_night_mask = (dedup["ist_ts"] >= last_date) & (dedup["ist_ts"] < last_date + pd.Timedelta(hours=4))
    add_check(checks, "date_bounds", "min_ist_order_ts", str(min_ist), "earliest non-test non-refund order")
    add_check(checks, "date_bounds", "max_ist_order_ts", str(max_ist), "latest non-test non-refund order")
    add_check(checks, "date_bounds", "total_days_since_launch", int((last_date - LAUNCH_IST).days) + 1, f"{LAUNCH_IST.date()} to {last_date.date()} inclusive")
    add_check(checks, "date_bounds", "final_date_night_orders_00_04", int(final_night_mask.sum()), f"orders on {last_date.date()} 00:00-04:00 IST")

    # 10. Delivered & on-time checks (D-06, D-17)
    dedup["promised_num"] = pd.to_numeric(dedup["promised_minutes"], errors="coerce")
    dedup["delivered_num"] = pd.to_numeric(dedup["delivered_minutes"], errors="coerce")
    deliv = dedup.loc[dedup["status"] == "DELIVERED"].copy()
    non_deliv = dedup.loc[dedup["status"] != "DELIVERED"].copy()

    add_check(checks, "status_dedup_non_refund", "DELIVERED", len(deliv))
    for st, cnt in non_deliv["status"].value_counts().sort_index().items():
        add_check(checks, "status_dedup_non_refund", st, int(cnt))
    add_check(checks, "on_time", "delivered_missing_delivered_minutes", int(deliv["delivered_num"].isna().sum()))
    add_check(checks, "on_time", "delivered_missing_promised_minutes", int(deliv["promised_num"].isna().sum()))
    add_check(checks, "on_time", "delivered_minutes_min_max", f"{deliv['delivered_num'].min():.1f} to {deliv['delivered_num'].max():.1f}")
    add_check(checks, "on_time", "promised_minutes_unique", ",".join(str(x) for x in sorted(deliv["promised_num"].dropna().unique().tolist())))
    add_check(checks, "on_time", "non_delivered_with_delivered_minutes", int(non_deliv["delivered_num"].notna().sum()))
    add_check(checks, "gmv_check", "non_refund_negative_gmv_rows", int((dedup["gmv_num"] < 0).sum()), "confirm GMV non-negative on order rows")

    # 11. Experiment SRM & delivery fee by group / hour band / period (D-16)
    exp_groups = exp["experiment_group"].value_counts().sort_index()
    for g, cnt in exp_groups.items():
        add_check(checks, "experiment_srm", f"group_{g}", int(cnt), "assigned customers")
    add_check(checks, "experiment_srm", "duplicate_customer_ids_in_exp", int(exp.duplicated("customer_id").sum()))
    g_names = sorted(exp_groups.index.tolist())
    if len(g_names) == 2:
        chi2, pval = srm_chi2_p_value(int(exp_groups[g_names[0]]), int(exp_groups[g_names[1]]))
        add_check(checks, "experiment_srm", "chi2_stat_50_50", f"{chi2:.6f}", f"{g_names[0]} vs {g_names[1]}")
        add_check(checks, "experiment_srm", "srm_p_value", f"{pval:.6f}", "two-sided chi-square df=1")

    # Derive hour bands from rider cost tiers: 0-3 (58), 4-5 (42), 6-21 (34), 22-23 (42)
    def hour_band(h: int) -> str:
        if 0 <= h <= 3:
            return "night_00_04"
        if 4 <= h <= 5:
            return "early_morning_04_06"
        if 22 <= h <= 23:
            return "late_evening_22_24"
        return "day_06_22"

    deliv["hour_band"] = deliv["ist_hour"].map(hour_band)
    deliv["period"] = np.where(deliv["ist_ts"] >= LAUNCH_IST, "post_launch", "pre_launch")
    deliv_exp = deliv.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="left")
    deliv_exp["experiment_group"] = deliv_exp["experiment_group"].fillna("unassigned")

    fee_tbl = (
        deliv_exp.groupby(["period", "hour_band", "experiment_group"], sort=True)["delivery_fee_num"]
        .agg(
            orders="count",
            mean_fee="mean",
            min_fee="min",
            max_fee="max",
            pct_zero_fee=lambda s: float((s == 0).mean() * 100.0),
        )
        .reset_index()
    )
    fee_tbl["mean_fee"] = fee_tbl["mean_fee"].round(4)
    fee_tbl["pct_zero_fee"] = fee_tbl["pct_zero_fee"].round(2)
    fee_tbl["script"] = SCRIPT_NAME
    fee_tbl.to_csv(OUT_DIR / "audit_experiment_fees.csv", index=False, lineterminator="\n")

    # 12. Stores & night store-nights (D-04, D-19)
    night_stores = stores.loc[stores["night_enabled"].str.lower() == "true"].sort_values(["city", "store_id"])
    add_check(checks, "stores", "total_stores", len(stores))
    add_check(checks, "stores", "night_enabled_stores", len(night_stores), ",".join(night_stores["store_id"].tolist()))

    post_deliv = deliv.loc[deliv["ist_ts"] >= LAUNCH_IST].copy()
    post_night = post_deliv.loc[post_deliv["is_night"]].copy()
    post_night["ist_date"] = post_night["ist_ts"].dt.normalize()
    all_nights = pd.date_range(LAUNCH_IST, last_date, freq="D")

    store_night_counts = post_night.groupby(["store_id", "ist_date"]).size()
    store_night_records = []
    for _, srow in night_stores.iterrows():
        sid = srow["store_id"]
        city = srow["city"]
        active_nights = 0
        empty_nights = 0
        total_night_orders = 0
        for nd in all_nights:
            cnt = int(store_night_counts.get((sid, nd), 0))
            total_night_orders += cnt
            if cnt > 0:
                active_nights += 1
            else:
                empty_nights += 1
        store_night_records.append(
            {
                "store_id": sid,
                "city": city,
                "night_enabled": True,
                "total_calendar_nights": len(all_nights),
                "active_nights_with_orders": active_nights,
                "empty_nights_zero_orders": empty_nights,
                "delivered_night_orders": total_night_orders,
                "script": SCRIPT_NAME,
            }
        )
    sn_df = pd.DataFrame(store_night_records)
    sn_df.to_csv(OUT_DIR / "audit_store_nights.csv", index=False, lineterminator="\n")

    total_store_nights_all = int(sn_df["total_calendar_nights"].sum())
    total_active_store_nights = int(sn_df["active_nights_with_orders"].sum())
    total_empty_store_nights = int(sn_df["empty_nights_zero_orders"].sum())
    cost_per_sn = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    n_post_night_orders = int(len(post_night))

    add_check(checks, "store_nights", "total_night_enabled_store_nights", total_store_nights_all)
    add_check(checks, "store_nights", "active_store_nights_with_orders", total_active_store_nights)
    add_check(checks, "store_nights", "empty_store_nights_zero_orders", total_empty_store_nights)
    add_check(checks, "store_nights", "night_orders_from_non_night_enabled_stores", int((~post_night["store_id"].isin(night_stores["store_id"])).sum()))

    brief_sc = total_store_nights_all * cost_per_sn
    costfile_sc = total_active_store_nights * cost_per_sn
    add_check(checks, "d04_sensitivity_preview", "brief_rule_total_inr", f"{brief_sc:.2f}", "all night-enabled store-nights incl. empty")
    add_check(checks, "d04_sensitivity_preview", "costfile_rule_total_inr", f"{costfile_sc:.2f}", "active store-nights only")
    add_check(checks, "d04_sensitivity_preview", "difference_inr", f"{brief_sc - costfile_sc:.2f}", "brief minus cost-file")
    add_check(checks, "d04_sensitivity_preview", "brief_per_night_order_inr", f"{brief_sc / n_post_night_orders:.2f}")
    add_check(checks, "d04_sensitivity_preview", "costfile_per_night_order_inr", f"{costfile_sc / n_post_night_orders:.2f}")

    # Check city-week coverage for D-19
    post_night["week_num"] = ((post_night["ist_ts"] - LAUNCH_IST).dt.days // 7) + 1
    post_night["store_city"] = post_night["store_id"].map(store_city_map)
    cw_counts = post_night.groupby(["store_city", "week_num"]).size()
    weeks = sorted(set(((all_nights - LAUNCH_IST).days // 7) + 1))
    empty_cw = sum(1 for c in sorted(night_stores["city"].unique()) for w in weeks if cw_counts.get((c, w), 0) == 0)
    add_check(checks, "d19_city_week_check", "total_city_weeks", len(weeks) * 4)
    add_check(checks, "d19_city_week_check", "city_weeks_with_zero_night_orders", empty_cw, "0 means every city-week can allocate store cost")

    # 12b. Weekly night and day volume across all 16 weeks (D-03, D-10, D-26)
    first_monday = pd.Timestamp("2026-08-03 00:00:00")
    deliv["cal_week"] = ((deliv["ist_ts"] - first_monday).dt.days // 7) + 1
    deliv["hour_band"] = deliv["ist_hour"].map(hour_band)
    weekly_rows = []
    for cw in sorted(deliv["cal_week"].unique().tolist()):
        sub = deliv.loc[deliv["cal_week"] == cw]
        ws = (first_monday + pd.Timedelta(days=int(cw - 1) * 7)).date()
        we = (first_monday + pd.Timedelta(days=int(cw - 1) * 7 + 6)).date()
        n_night = int((sub["hour_band"] == "night_00_04").sum())
        n_day = int((sub["hour_band"] == "day_06_22").sum())
        n_late = int((sub["hour_band"] == "late_evening_22_24").sum())
        n_total = int(len(sub))
        post_w = int(cw - 8) if cw >= 9 else 0
        weekly_rows.append(
            {
                "calendar_week": int(cw),
                "post_launch_week": post_w,
                "week_start_ist": str(ws),
                "week_end_ist": str(we),
                "night_orders": n_night,
                "day_orders": n_day,
                "late_evening_orders": n_late,
                "all_non_night_orders": n_day + n_late,
                "total_orders": n_total,
                "night_share_pct": round(n_night / n_total * 100.0, 2) if n_total else 0.0,
                "script": SCRIPT_NAME,
            }
        )
    pd.DataFrame(weekly_rows).to_csv(OUT_DIR / "audit_weekly_volume.csv", index=False, lineterminator="\n")

    # 13. Repeat rate — all 3 versions (D-05) & conversion (D-09)
    night_custs = set(post_night["customer_id"].unique())
    n_night_custs = len(night_custs)

    # Headline (D-05): >= 2 delivered NIGHT orders since launch
    cust_night_orders = post_night.groupby("customer_id").size()
    n_rep_night = int((cust_night_orders >= 2).sum())
    rep_night_pct = float(n_rep_night / n_night_custs * 100.0)

    # Comparison (a): >= 2 delivered orders of ANY kind since launch
    cust_post_orders = post_deliv.loc[post_deliv["customer_id"].isin(night_custs)].groupby("customer_id").size()
    n_rep_any = int((cust_post_orders >= 2).sum())
    rep_any_pct = float(n_rep_any / n_night_custs * 100.0)

    # Comparison (b): >= 2 delivered orders on/after first night order (includes first night order)
    first_night_ts = post_night.groupby("customer_id")["ist_ts"].min()
    after_first_night = post_deliv.loc[post_deliv["customer_id"].isin(night_custs)].copy()
    after_first_night["first_night_ts"] = after_first_night["customer_id"].map(first_night_ts)
    after_first_cnt = after_first_night.loc[after_first_night["ist_ts"] >= after_first_night["first_night_ts"]].groupby("customer_id").size()
    n_rep_after = int((after_first_cnt >= 2).sum())
    rep_after_pct = float(n_rep_after / n_night_custs * 100.0)

    repeat_rows = [
        {
            "metric_id": "headline_night_2plus",
            "label": "2+ delivered night orders since launch",
            "is_headline": True,
            "numerator_customers": n_rep_night,
            "denominator_customers": n_night_custs,
            "repeat_rate_pct": round(rep_night_pct, 2),
            "definition": "Among customers with >=1 delivered night order since 2026-09-28 IST, share with >=2 delivered night orders (00:00-03:59 IST) since launch.",
            "script": SCRIPT_NAME,
        },
        {
            "metric_id": "comparison_any_2plus",
            "label": "2+ delivered orders of any kind since launch",
            "is_headline": False,
            "numerator_customers": n_rep_any,
            "denominator_customers": n_night_custs,
            "repeat_rate_pct": round(rep_any_pct, 2),
            "definition": "Among customers with >=1 delivered night order since 2026-09-28 IST, share with >=2 delivered orders at any IST hour since launch.",
            "script": SCRIPT_NAME,
        },
        {
            "metric_id": "comparison_after_first_night_2plus",
            "label": "2+ delivered orders from/after first night order",
            "is_headline": False,
            "numerator_customers": n_rep_after,
            "denominator_customers": n_night_custs,
            "repeat_rate_pct": round(rep_after_pct, 2),
            "definition": "Among customers with >=1 delivered night order since 2026-09-28 IST, share with >=2 delivered orders at or after their first night order timestamp.",
            "script": SCRIPT_NAME,
        },
    ]
    pd.DataFrame(repeat_rows).to_csv(OUT_DIR / "audit_repeat_rates.csv", index=False, lineterminator="\n")

    add_check(checks, "d05_repeat_preview", "night_customers_since_launch", n_night_custs)
    add_check(checks, "d05_repeat_preview", "repeat_2plus_night_orders_pct", f"{rep_night_pct:.2f}", "headline D-05")
    add_check(checks, "d05_repeat_preview", "repeat_2plus_any_delivered_pct", f"{rep_any_pct:.2f}", "comparison (a) D-05")
    add_check(checks, "d05_repeat_preview", "repeat_2plus_after_first_night_pct", f"{rep_after_pct:.2f}", "comparison (b) D-05")

    assigned_cnt = len(exp)
    conv_any = len(set(post_deliv["customer_id"].unique()) & set(exp["customer_id"].unique())) / assigned_cnt * 100.0
    conv_night = len(night_custs & set(exp["customer_id"].unique())) / assigned_cnt * 100.0
    add_check(checks, "d09_conversion_preview", "conv_any_delivered_pct", f"{conv_any:.2f}", "headline D-09")
    add_check(checks, "d09_conversion_preview", "conv_night_delivered_pct", f"{conv_night:.2f}", "night-only D-09")

    # Write data_checks.csv
    checks_df = pd.DataFrame(checks)
    checks_df.to_csv(OUT_DIR / "data_checks.csv", index=False, lineterminator="\n")

    # Write compact audit_summary.json
    summary = {
        "script": SCRIPT_NAME,
        "file_row_counts": file_counts,
        "utc_marked_rows_raw": int(has_z.sum()),
        "test_rows_flagged": int(test_mask.sum()),
        "non_refund_excess_duplicate_rows": int(len(non_ref) - non_ref["order_id"].nunique()),
        "refund_rows_no_test": len(ref_rows),
        "refund_matched": ref_matched,
        "refund_unmatched": ref_unmatched,
        "refund_full": int(is_full.sum()),
        "refund_partial": int(is_partial.sum()),
        "distinct_raw_cities_no_test": int(no_test["city"].nunique()),
        "city_store_mismatches_after_trim_lower": mismatch_cnt,
        "date_min_ist": str(min_ist),
        "date_max_ist": str(max_ist),
        "final_date_night_orders": int(final_night_mask.sum()),
        "night_enabled_stores": len(night_stores),
        "total_store_nights": total_store_nights_all,
        "empty_store_nights": total_empty_store_nights,
        "post_launch_delivered_night_orders": n_post_night_orders,
        "cost_sheet": cost_sheet,
        "srm_p_value": round(pval, 6) if len(g_names) == 2 else None,
    }
    (OUT_DIR / "audit_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
