# Smoke tests for redesigned 6-page dashboard & break-even simulator (Stage 6).
# Applies: D-20, D-22, D-23, D-46, D-49, D-50.
# Verifies default-slider simulator matches experiment_city_breakeven.csv and unit_economics.csv,
# headline values match metrics_summary.csv, forecast hw3/hw4 are blank, and all 6 pages render via AppTest.
# Reviewer checks: exits 0 with zero exceptions.

from __future__ import annotations

import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT / "src"), str(ROOT / "dashboard")):
    if p not in sys.path:
        sys.path.insert(0, p)

from metrics import CITY_ORDER, compute_kpis, load_clean_orders
from simulator import simulate_breakeven


def main() -> None:
    df = load_clean_orders()

    # 1. Default-slider simulator matches experiment_city_breakeven.csv (control & blended)
    be = pd.read_csv(ROOT / "outputs" / "experiment" / "experiment_city_breakeven.csv", comment="#")
    for city in CITY_ORDER:
        sim = simulate_breakeven(df, city=city)
        ref = be.loc[be["city"] == city].iloc[0]
        assert math.isclose(sim["control_base"]["cm_before_store_per_order"], float(ref["ctrl_cm_before_store_per_order"]), abs_tol=0.02)
        assert abs(sim["control_base"]["gap_to_be_orders"] - int(ref["orders_gap_to_breakeven_ctrl_base"])) <= 2
        assert math.isclose(sim["blended_base"]["net_cm_total_inr"], float(ref["net_night_cm_blended_inr"]), abs_tol=5.0)

    # 2. Default-slider simulator matches unit_economics.csv (ALL_CITIES night)
    ue = pd.read_csv(ROOT / "outputs" / "unit_economics.csv")
    ue_n = ue.loc[(ue["window"] == "post_launch_headline") & (ue["city"] == "ALL_CITIES") & (ue["hour_band"] == "night")].iloc[0]
    sim_all = simulate_breakeven(df, city="ALL_CITIES")
    assert math.isclose(sim_all["blended_base"]["net_cm_total_inr"], float(ue_n["total_contribution_margin_inr"]), abs_tol=5.0)

    # 3. Every headline value matches metrics_summary.csv
    ms = pd.read_csv(ROOT / "outputs" / "metrics_summary.csv")
    for scope, band_filter in [
        ("post_launch_night", "night"),
        ("post_launch_day", "day"),
        ("post_launch_late", "late"),
    ]:
        ref = ms.loc[ms["scope"] == scope].iloc[0]
        k = compute_kpis(df.loc[df["since_launch"] & (df["hour_band"] == band_filter)])
        assert int(k["orders_delivered"]) == int(ref["orders_delivered"])
        assert math.isclose(k["gmv_inr"], float(ref["gmv_inr"]), abs_tol=0.01)
        assert math.isclose(k["net_gmv_inr"], float(ref["net_gmv_inr"]), abs_tol=0.01)
        assert math.isclose(k["aov_inr"], float(ref["aov_inr"]), abs_tol=0.01)
        assert math.isclose(k["margin_per_order_inr"], float(ref["margin_per_order_inr"]), abs_tol=0.01)
        assert math.isclose(k["on_time_pct"], float(ref["on_time_pct"]), abs_tol=0.01)

    # 4. Monotonicity check
    assert simulate_breakeven(df, night_fee=35.0)["control_base"]["net_cm_total_inr"] > sim_all["control_base"]["net_cm_total_inr"]
    assert simulate_breakeven(df, stores_per_city=6)["control_base"]["net_cm_total_inr"] < sim_all["control_base"]["net_cm_total_inr"]

    # 5. Forecast D-50 check
    fc = pd.read_csv(ROOT / "outputs" / "forecast" / "forecast_4week.csv", comment="#")
    assert (fc["forecast_orders"] >= 0).all()
    hw34 = fc.loc[fc["horizon_week"].isin([3, 4])]
    assert (hw34["interval_source"] == "not_estimated").all()
    assert hw34["pi80_lo"].isna().all() and hw34["pi95_hi"].isna().all()

    # 6. Headless AppTest across all 8 pages (including Ask Data)
    from streamlit.testing.v1 import AppTest

    pages = ["Answer", "Economics", "Experiment", "Compare", "Forecast", "Simulator", "Ask Data", "Method"]
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=60)
    at.run()
    assert not at.exception, f"Answer exception: {at.exception}"
    for p_name in pages[1:]:
        at.sidebar.radio[0].set_value(p_name).run()
        assert not at.exception, f"Page '{p_name}' exception: {at.exception}"
        if p_name == "Ask Data":
            at.text_input[0].set_value("What is the night margin per order?").run()
            at.button[0].click().run()
            assert not at.exception, f"Ask Data submit exception: {at.exception}"

    print("ALL 8-PAGE DASHBOARD, SIMULATOR & ASK DATA SMOKE TESTS PASSED (exact match to metrics_summary.csv).")


if __name__ == "__main__":
    main()
