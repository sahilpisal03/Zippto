# Cleaning pipeline: reads data/raw/, writes data/processed/orders_clean.parquet and outputs/data_quality.csv.
# Applies: D-01..D-10, D-12, D-14..D-19. Follow exact cleaning order in AGENTS.md section 8.
# Dedup keep rule: sort by [order_id, source_system, created_at_ist_str, created_at, city, status], keep first (app over legacy_pos).
# Reviewer checks: step counts reconcile with zero negatives, 0 orders in closed hours 04-05 IST,
# all refunds linked via -R and attributed to original orders, allocated store cost equals total store cost,
# and outputs are byte-identical across repeated runs.

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
OUT_DIR = ROOT / "outputs"
SCRIPT_NAME = "src/clean.py"

FIRST_MONDAY_IST = pd.Timestamp("2026-08-03 00:00:00")
LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")
CLOSED_HOURS_IST = {4, 5}

# Single city standardisation mapping table (D-18)
CITY_MAP: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
}


def load_csv_text(name: str) -> pd.DataFrame:
    return pd.read_csv(
        RAW_DIR / name,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8",
    )


def log_step(
    records: list[dict],
    step: str,
    issue: str,
    rows_before: int,
    rows_after: int,
    fix: str,
    notes: str = "",
) -> None:
    if rows_before < 0 or rows_after < 0:
        raise ValueError(f"Negative row count at step {step}: before={rows_before}, after={rows_after}")
    records.append(
        {
            "step": step,
            "issue": issue,
            "rows_before": rows_before,
            "rows_affected": rows_before - rows_after,
            "rows_after": rows_after,
            "fix": fix,
            "notes": notes,
            "script": SCRIPT_NAME,
        }
    )


def parse_to_ist_naive(created_at: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Convert UTC-marked timestamps to naive IST (+05:30) and parse all timestamps."""
    is_utc = created_at.str.endswith("Z") | created_at.str.contains(r"\+00:00$", regex=True)
    ist_ts = pd.Series(pd.NaT, index=created_at.index, dtype="datetime64[ns]")
    if is_utc.any():
        utc_parsed = pd.to_datetime(created_at[is_utc], utc=True, format="ISO8601")
        ist_ts.loc[is_utc] = utc_parsed.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None).astype("datetime64[ns]")
    if (~is_utc).any():
        ist_ts.loc[~is_utc] = pd.to_datetime(created_at[~is_utc], format="ISO8601").astype("datetime64[ns]")
    if ist_ts.isna().any():
        raise ValueError(f"Failed to parse {int(ist_ts.isna().sum())} timestamps")
    return ist_ts, is_utc


def hour_to_band(hour: int) -> str:
    """Map IST hour to approved bands (D-03): night (00-03), day (06-21), late (22-23)."""
    if 0 <= hour <= 3:
        return "night"
    if 6 <= hour <= 21:
        return "day"
    if 22 <= hour <= 23:
        return "late"
    raise ValueError(f"Unexpected IST hour {hour} in closed band {sorted(CLOSED_HOURS_IST)}")


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dq: list[dict] = []

    # Step 1: Load every file with all columns as text
    orders_raw = load_csv_text("orders.csv")
    customers_raw = load_csv_text("customers.csv")
    stores_raw = load_csv_text("stores.csv")
    riders_raw = load_csv_text("riders.csv")
    exp_raw = load_csv_text("experiment_assignment.csv")
    rider_cost_raw = load_csv_text("cost_rider_by_hour.csv")
    cost_sheet = json.loads((RAW_DIR / "cost_sheet.json").read_text(encoding="utf-8"))

    # Step 2: Record raw row counts per file
    for fname, frame in [
        ("orders.csv", orders_raw),
        ("customers.csv", customers_raw),
        ("stores.csv", stores_raw),
        ("riders.csv", riders_raw),
        ("experiment_assignment.csv", exp_raw),
        ("cost_rider_by_hour.csv", rider_cost_raw),
    ]:
        log_step(dq, "2_raw_count", fname, len(frame), len(frame), "Loaded all columns as text")

    # Step 3: Remove test rows (D-15)
    before = len(orders_raw)
    is_test_flag = orders_raw["is_test"].str.strip().str.lower() == "true"
    test_cust_ids = set(orders_raw.loc[is_test_flag, "customer_id"].unique().tolist())
    id_only_matches = int((~is_test_flag & orders_raw["customer_id"].isin(test_cust_ids)).sum())
    orders = orders_raw.loc[~is_test_flag].copy()
    log_step(
        dq,
        "3_remove_test_rows",
        "is_test=True rows",
        before,
        len(orders),
        "Drop rows flagged is_test=True",
        f"test_customer_ids={','.join(sorted(test_cust_ids))}; id_only_matches={id_only_matches}",
    )

    # Step 4: Convert non-IST timestamps to IST before deduplication (D-08)
    raw_utc_all = int((orders_raw["created_at"].str.endswith("Z") | orders_raw["created_at"].str.contains(r"\+00:00$", regex=True)).sum())
    ist_ts, is_utc = parse_to_ist_naive(orders["created_at"])
    orders["created_at_ist"] = ist_ts
    orders["created_at_ist_str"] = ist_ts.dt.strftime("%Y-%m-%d %H:%M:%S")
    orders["is_utc_raw"] = is_utc
    log_step(
        dq,
        "4_convert_timestamps_ist",
        "UTC-marked rows converted (+05:30)",
        len(orders),
        len(orders),
        "Convert Z/+00:00 to naive IST before deduplication",
        f"raw_utc_rows_incl_test={raw_utc_all}; non_test_utc_rows={int(is_utc.sum())}",
    )

    # Separate order rows vs refund rows (status == REFUNDED)
    is_refund = orders["status"] == "REFUNDED"
    order_rows = orders.loc[~is_refund].copy()
    refund_rows = orders.loc[is_refund].copy()
    log_step(
        dq,
        "4b_separate_refund_rows",
        "REFUNDED rows separated from order rows",
        len(orders),
        len(order_rows),
        "Hold REFUNDED rows separately for Step 7 linking (never counted as orders)",
        f"refund_rows_raw_non_test={len(refund_rows)}",
    )

    # Guard: check closed hours 04-05 IST after conversion (D-03)
    closed_cnt = int(order_rows["created_at_ist"].dt.hour.isin(CLOSED_HOURS_IST).sum())
    if closed_cnt > 0:
        raise ValueError(f"Closed-hour guard failed (D-03): found {closed_cnt} non-refund orders in hours {sorted(CLOSED_HOURS_IST)} IST")
    log_step(
        dq,
        "4c_closed_hour_guard",
        "Non-refund orders in IST hours 04-05",
        len(order_rows),
        len(order_rows),
        "Verify zero orders in closed hours per D-03",
        f"closed_hour_orders={closed_cnt}",
    )

    # Step 5: Remove duplicate order rows, keeping one per order_id (D-07)
    sort_cols = ["order_id", "source_system", "created_at_ist_str", "created_at", "city", "status"]
    before_ord = len(order_rows)
    order_rows = order_rows.sort_values(sort_cols, ascending=True, kind="mergesort")
    order_rows = order_rows.drop_duplicates(subset=["order_id"], keep="first").copy()
    log_step(
        dq,
        "5_deduplicate_orders",
        "Duplicate non-refund order rows",
        before_ord,
        len(order_rows),
        "Keep first row sorted by order_id, source_system, created_at_ist, created_at, city, status",
        f"removed_non_refund_dups={before_ord - len(order_rows)}",
    )

    before_ref = len(refund_rows)
    refund_rows = refund_rows.sort_values(sort_cols, ascending=True, kind="mergesort")
    refund_rows = refund_rows.drop_duplicates(subset=["order_id"], keep="first").copy()
    log_step(
        dq,
        "5b_deduplicate_refunds",
        "Duplicate REFUNDED (-R) rows",
        before_ref,
        len(refund_rows),
        "Keep first row per unique -R refund ID under same sort order",
        f"removed_refund_dups={before_ref - len(refund_rows)}; total_dups_removed={(before_ord - len(order_rows)) + (before_ref - len(refund_rows))}",
    )

    # Step 6: Standardise city names through CITY_MAP and cross-check stores.csv (D-18)
    raw_city_key = order_rows["city"].str.strip().str.lower()
    unmapped = sorted(set(raw_city_key.unique()) - set(CITY_MAP.keys()))
    if unmapped:
        raise ValueError(f"Unmapped city values found (D-18): {unmapped}")
    order_rows["city_clean"] = raw_city_key.map(CITY_MAP)

    store_city_map = stores_raw.set_index("store_id")["city"].to_dict()
    order_rows["store_city"] = order_rows["store_id"].map(store_city_map)
    if order_rows["store_city"].isna().any():
        raise ValueError("Unmapped store_id values found when cross-checking stores.csv")
    city_mismatch = int((order_rows["city_clean"] != order_rows["store_city"]).sum())
    if city_mismatch > 0:
        raise ValueError(f"City mismatch vs stores.csv after mapping: {city_mismatch} rows")
    raw_spellings_fixed = int((order_rows["city"] != order_rows["city_clean"]).sum())
    log_step(
        dq,
        "6_standardise_cities",
        "Non-canonical city spellings mapped",
        len(order_rows),
        len(order_rows),
        "Map trimmed lowercased city via CITY_MAP; cross-check stores.csv",
        f"rows_spelling_changed={raw_spellings_fixed}; mismatches_after_map={city_mismatch}",
    )

    # Step 7: Link refunds (-R) to originals and attribute to original order (D-14)
    if not refund_rows["order_id"].str.endswith("-R").all():
        raise ValueError("Unexpected refund order_id format: not all end with '-R'")
    refund_rows["orig_order_id"] = refund_rows["order_id"].str.replace(r"-R$", "", regex=True)
    refund_rows["refund_gmv_abs"] = refund_rows["gmv"].astype(float).abs()
    refund_rows["refund_delivery_fee_num"] = refund_rows["delivery_fee"].astype(float)
    refund_rows["refund_ts_ist"] = refund_rows["created_at_ist"]

    valid_ids = set(order_rows["order_id"].tolist())
    matched_mask = refund_rows["orig_order_id"].isin(valid_ids)
    n_matched = int(matched_mask.sum())
    n_unmatched = int((~matched_mask).sum())
    if n_unmatched > 0:
        raise ValueError(f"Unmatched refund rows found: {n_unmatched}")

    # Aggregate to original order_id (handles any rare multiple refunds per order)
    ref_agg = (
        refund_rows.groupby("orig_order_id", sort=True)
        .agg(
            refund_gmv=("refund_gmv_abs", "sum"),
            refund_count=("order_id", "count"),
            refund_ts_ist=("refund_ts_ist", "min"),
        )
        .reset_index()
        .rename(columns={"orig_order_id": "order_id"})
    )
    order_rows = order_rows.merge(ref_agg, on="order_id", how="left")
    order_rows["refund_gmv"] = order_rows["refund_gmv"].fillna(0.0).astype(float)
    order_rows["refund_count"] = order_rows["refund_count"].fillna(0).astype(int)
    order_rows["has_refund"] = order_rows["refund_count"] > 0

    log_step(
        dq,
        "7_link_refunds",
        "Unique refund rows linked to original orders",
        len(refund_rows),
        n_matched,
        "Strip '-R' suffix and attribute refund GMV to original order row (D-14)",
        f"matched={n_matched}; unmatched={n_unmatched}",
    )

    # Parse numeric columns and compute derived analytical fields
    order_rows["gmv"] = order_rows["gmv"].astype(float)
    order_rows["discount"] = order_rows["discount"].astype(float)
    order_rows["delivery_fee"] = order_rows["delivery_fee"].astype(float)
    order_rows["promised_minutes"] = pd.to_numeric(order_rows["promised_minutes"], errors="coerce").astype("Int64")
    order_rows["delivered_minutes"] = pd.to_numeric(order_rows["delivered_minutes"], errors="coerce").astype(float)

    if (order_rows["gmv"] < 0).any():
        raise ValueError("Negative GMV found on non-refund order rows (D-01)")

    # Refund classification and gap minutes
    is_full_ref = order_rows["has_refund"] & np.isclose(order_rows["refund_gmv"], order_rows["gmv"], atol=0.02)
    order_rows["refund_type"] = np.where(
        ~order_rows["has_refund"],
        "none",
        np.where(is_full_ref, "full", "partial"),
    )
    order_rows["refund_gap_minutes"] = np.where(
        order_rows["has_refund"],
        (order_rows["refund_ts_ist"] - order_rows["created_at_ist"]).dt.total_seconds() / 60.0,
        np.nan,
    )

    # IST date/hour/band/week fields (D-03, D-10)
    order_rows["ist_hour"] = order_rows["created_at_ist"].dt.hour.astype(int)
    order_rows["ist_date"] = order_rows["created_at_ist"].dt.normalize()
    order_rows["hour_band"] = order_rows["ist_hour"].map(hour_to_band)
    order_rows["is_night"] = order_rows["hour_band"] == "night"
    order_rows["since_launch"] = order_rows["created_at_ist"] >= LAUNCH_IST
    order_rows["calendar_week"] = (((order_rows["ist_ts"] if "ist_ts" in order_rows else order_rows["created_at_ist"]) - FIRST_MONDAY_IST).dt.days // 7 + 1).astype(int)
    order_rows["post_launch_week"] = np.where(order_rows["since_launch"], order_rows["calendar_week"] - 8, 0).astype(int)
    order_rows["is_delivered"] = order_rows["status"] == "DELIVERED"

    # On-time flag (D-06): delivered orders only
    order_rows["is_on_time"] = pd.Series(pd.NA, index=order_rows.index, dtype="boolean")
    deliv_mask = order_rows["is_delivered"]
    order_rows.loc[deliv_mask, "is_on_time"] = (
        order_rows.loc[deliv_mask, "delivered_minutes"] <= order_rows.loc[deliv_mask, "promised_minutes"].astype(float)
    )

    # Join experiment assignment and night_enabled flag
    order_rows = order_rows.merge(
        exp_raw[["customer_id", "experiment_group"]],
        on="customer_id",
        how="left",
    )
    if order_rows["experiment_group"].isna().any():
        raise ValueError("Unassigned customer_id found in experiment_assignment.csv")

    stores_clean = stores_raw[["store_id", "night_enabled"]].copy()
    stores_clean["night_enabled"] = stores_clean["night_enabled"].str.strip().str.lower() == "true"
    order_rows = order_rows.merge(stores_clean, on="store_id", how="left")

    # Verify D-16 delivery fee pattern on delivered orders
    fee_check = (
        order_rows.loc[deliv_mask]
        .groupby(["since_launch", "hour_band", "experiment_group"])["delivery_fee"]
        .agg(["min", "max"])
    )
    for (sl, band, grp), row in fee_check.iterrows():
        if sl and band == "night" and grp == "free_delivery":
            expected = 0.0
        elif sl and band == "night" and grp == "control":
            expected = 25.0
        else:
            expected = 15.0
        if not (np.isclose(row["min"], expected) and np.isclose(row["max"], expected)):
            raise ValueError(f"D-16 fee check failed for {(sl, band, grp)}: min={row['min']}, max={row['max']}, expected={expected}")

    # Unit costs & revenue (D-02, D-04, D-14, D-17, D-19)
    margin_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    store_night_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    rider_cost_map = {int(r["hour"]): float(r["rider_cost_per_order"]) for _, r in rider_cost_raw.iterrows()}

    order_rows["rider_cost"] = np.where(deliv_mask, order_rows["ist_hour"].map(rider_cost_map).astype(float), 0.0)
    order_rows["packaging_cost"] = np.where(deliv_mask, pkg_cost, 0.0)

    # Night store cost allocation per city-week (D-19)
    max_date = order_rows["ist_date"].max()
    total_post_nights = int((max_date - LAUNCH_IST).days) + 1
    night_stores_per_city = stores_clean.merge(stores_raw[["store_id", "city"]], on="store_id").loc[
        lambda d: d["night_enabled"]
    ].groupby("city")["store_id"].count().to_dict()
    total_store_nights = sum(night_stores_per_city.values()) * total_post_nights
    expected_total_store_cost = total_store_nights * store_night_cost

    # Nights per post-launch week (7 days each; assert complete weeks or exact count)
    post_night_mask = deliv_mask & order_rows["since_launch"] & order_rows["is_night"]
    cw_orders = (
        order_rows.loc[post_night_mask]
        .groupby(["city_clean", "post_launch_week"])
        .size()
        .to_dict()
    )
    post_weeks = sorted(order_rows.loc[order_rows["post_launch_week"] > 0, "post_launch_week"].unique().tolist())
    alloc_rate_map: dict[tuple[str, int], float] = {}
    for city, n_stores in sorted(night_stores_per_city.items()):
        for pw in post_weeks:
            w_start = LAUNCH_IST + pd.Timedelta(days=(pw - 1) * 7)
            w_end = min(w_start + pd.Timedelta(days=6), max_date)
            days_in_week = int((w_end - w_start).days) + 1
            week_cost = store_night_cost * n_stores * days_in_week
            n_ord = cw_orders.get((city, pw), 0)
            if n_ord == 0:
                raise ValueError(f"D-19 check failed: zero night orders in city={city}, post_launch_week={pw} with cost={week_cost}")
            alloc_rate_map[(city, pw)] = week_cost / n_ord

    order_rows["allocated_night_store_cost"] = 0.0
    if post_night_mask.any():
        keys = list(zip(order_rows.loc[post_night_mask, "city_clean"], order_rows.loc[post_night_mask, "post_launch_week"]))
        order_rows.loc[post_night_mask, "allocated_night_store_cost"] = [alloc_rate_map[k] for k in keys]

    alloc_sum = float(order_rows["allocated_night_store_cost"].sum())
    if not np.isclose(alloc_sum, expected_total_store_cost, atol=0.01):
        raise ValueError(f"D-19 allocation sum mismatch: allocated={alloc_sum:.2f}, expected={expected_total_store_cost:.2f}")

    # Net revenue and contribution margin
    order_rows["net_revenue_before_refund"] = np.where(
        deliv_mask,
        margin_rate * (order_rows["gmv"] - order_rows["discount"]) + order_rows["delivery_fee"],
        0.0,
    )
    order_rows["refund_net_revenue_reversal"] = margin_rate * order_rows["refund_gmv"]
    order_rows["net_revenue"] = np.where(
        deliv_mask,
        order_rows["net_revenue_before_refund"] - order_rows["refund_net_revenue_reversal"],
        0.0,
    )
    order_rows["contribution_margin"] = np.where(
        deliv_mask,
        order_rows["net_revenue"]
        - order_rows["rider_cost"]
        - order_rows["packaging_cost"]
        - order_rows["allocated_night_store_cost"],
        0.0,
    )

    # Step 8: Record final counts
    n_delivered = int(deliv_mask.sum())
    n_cancelled = int((~deliv_mask).sum())
    log_step(
        dq,
        "8_final_cleaned",
        "Final cleaned unique order rows",
        len(order_rows),
        len(order_rows),
        "Write data/processed/orders_clean.parquet",
        f"delivered={n_delivered}; cancelled={n_cancelled}; total_allocated_night_store_cost={alloc_sum:.2f}",
    )

    # Select clean, ordered columns and sort deterministically
    out_cols = [
        "order_id",
        "customer_id",
        "store_id",
        "rider_id",
        "city_clean",
        "source_system",
        "status",
        "is_delivered",
        "created_at_ist",
        "ist_date",
        "ist_hour",
        "hour_band",
        "is_night",
        "since_launch",
        "calendar_week",
        "post_launch_week",
        "is_utc_raw",
        "experiment_group",
        "night_enabled",
        "gmv",
        "discount",
        "delivery_fee",
        "promo_code",
        "promised_minutes",
        "delivered_minutes",
        "is_on_time",
        "has_refund",
        "refund_count",
        "refund_type",
        "refund_gmv",
        "refund_gap_minutes",
        "net_revenue_before_refund",
        "refund_net_revenue_reversal",
        "net_revenue",
        "rider_cost",
        "packaging_cost",
        "allocated_night_store_cost",
        "contribution_margin",
    ]
    clean_df = order_rows[out_cols].rename(columns={"city_clean": "city"}).sort_values("order_id", kind="mergesort").reset_index(drop=True)

    clean_df.to_parquet(
        PROCESSED_DIR / "orders_clean.parquet",
        index=False,
        engine="pyarrow",
        compression="snappy",
    )
    pd.DataFrame(dq).to_csv(OUT_DIR / "data_quality.csv", index=False, lineterminator="\n")


if __name__ == "__main__":
    main()
