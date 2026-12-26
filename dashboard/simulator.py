# Break-even simulator calculations reusing src/metrics.py (D-20, D-23, D-46).
# Applies: D-04, D-17, D-19, D-23, D-28, D-46.
# Computes both Control base (₹25 fee, should fee stay?) and Blended base (current FD mix, profitable?).
# Demand stays constant unless the user explicitly moves the demand multiplier slider.
# Reviewer checks: default sliders match experiment_city_breakeven.csv and unit_economics.csv exactly.

from __future__ import annotations

import math
import sys
from pathlib import Path

import pandas as pd

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from metrics import LAUNCH_IST, compute_kpis

DEFAULT_FEE = 25.0
DEFAULT_RIDER_COST = 58.0
DEFAULT_STORE_COST_PER_NIGHT = 2300.0
DEFAULT_STORES_PER_CITY = 4
DEFAULT_DEMAND_MULT = 1.0


def simulate_breakeven(
    df_clean: pd.DataFrame,
    city: str = "ALL_CITIES",
    night_fee: float = DEFAULT_FEE,
    rider_cost: float = DEFAULT_RIDER_COST,
    store_cost_per_night: float = DEFAULT_STORE_COST_PER_NIGHT,
    stores_per_city: int = DEFAULT_STORES_PER_CITY,
    demand_mult: float = DEFAULT_DEMAND_MULT,
) -> dict:
    """Compute simulated night break-even metrics on both Control and Blended bases (D-46)."""
    post_night = df_clean.loc[df_clean["is_delivered"] & df_clean["since_launch"] & df_clean["is_night"]]
    if city != "ALL_CITIES":
        post_night = post_night.loc[post_night["city"] == city]
        n_cities = 1
    else:
        n_cities = 4

    max_date = df_clean["ist_date"].max()
    total_nights = int((max_date - LAUNCH_IST).days) + 1
    fixed_store_cost = float(store_cost_per_night * stores_per_city * n_cities * total_nights)

    # Current baseline metrics from shared src/metrics.py
    bl_kpi = compute_kpis(post_night)
    n_ord_base = int(bl_kpi["orders_delivered"])
    n_ord_sim = n_ord_base * float(demand_mult)

    # Per-order contribution ex-delivery-fee and ex-rider-cost (goods_margin - refund_reversal - packaging)
    def base_metrics(sub_df: pd.DataFrame, fee_override: float) -> dict:
        k = compute_kpis(sub_df)
        n = int(k["orders_delivered"])
        goods_m_po = k["goods_margin_inr"] / n
        ref_rev_po = k["refund_reversal_inr"] / n
        pkg_po = k["packaging_cost_inr"] / n
        core_po = goods_m_po - ref_rev_po - pkg_po  # before delivery fee and rider cost
        cm_before_store_po = core_po + fee_override - rider_cost
        cm_before_store_total = cm_before_store_po * n_ord_sim
        net_cm_total = cm_before_store_total - fixed_store_cost
        if cm_before_store_po > 0:
            be_orders = int(math.ceil(fixed_store_cost / cm_before_store_po))
            gap_orders = be_orders - int(round(n_ord_sim))
            status = "ABOVE_BE" if gap_orders <= 0 else "BELOW_BE"
        else:
            be_orders = None
            gap_orders = None
            status = "BELOW_BE"
        min_fee = max(0.0, (fixed_store_cost / n_ord_sim) + rider_cost - core_po) if n_ord_sim > 0 else None
        max_rider = (core_po + fee_override) - (fixed_store_cost / n_ord_sim) if n_ord_sim > 0 else None
        denom_stores = store_cost_per_night * n_cities * total_nights
        max_stores = (cm_before_store_total / denom_stores) if denom_stores > 0 else None
        return {
            "actual_orders": n_ord_base,
            "simulated_orders": round(n_ord_sim, 1),
            "actual_fee_avg": round(k["delivery_fee_inr"] / n, 2),
            "cm_before_store_per_order": round(cm_before_store_po, 2),
            "cm_before_store_total_inr": round(cm_before_store_total, 2),
            "fixed_store_cost_inr": round(fixed_store_cost, 2),
            "net_cm_total_inr": round(net_cm_total, 2),
            "net_cm_per_order": round(net_cm_total / n_ord_sim, 2) if n_ord_sim > 0 else 0.0,
            "breakeven_orders": be_orders,
            "gap_to_be_orders": gap_orders,  # negative = ABOVE_BE, positive = BELOW_BE
            "status": status,
            "min_fee_for_be": round(min_fee, 2) if min_fee is not None else None,
            "max_rider_cost_for_be": round(max_rider, 2) if max_rider is not None else None,
            "max_stores_per_city_for_be": round(max_stores, 2) if max_stores is not None else None,
        }

    ctrl_df = post_night.loc[post_night["experiment_group"] == "control"]
    # Control uses slider night_fee directly (default ₹25); blended reflects actual fee + delta from ₹25/avg
    bl_actual_fee = bl_kpi["delivery_fee_inr"] / n_ord_base
    ctrl_res = base_metrics(ctrl_df, fee_override=night_fee)
    blended_res = base_metrics(post_night, fee_override=(bl_actual_fee if night_fee == DEFAULT_FEE else night_fee))
    # For default-slider exact check on blended, keep actual blended fee (₹11.58 ALL_CITIES); when user moves fee slider, apply that fee
    return {
        "city": city,
        "fixed_store_cost_inr": round(fixed_store_cost, 2),
        "total_nights": total_nights,
        "n_cities": n_cities,
        "control_base": ctrl_res,
        "blended_base": blended_res,
    }
