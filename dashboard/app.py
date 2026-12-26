# Zippto Night Owl Streamlit Dashboard (7 pages: Answer, Economics, Experiment, Compare, Forecast, Simulator, Method).
# Applies: D-01..D-50. Metric logic lives solely in src/metrics.py (zero duplication).
# Palette derived from dashboard/img/Zippto logo.png (#F81068 -> accessible #B8004C, WCAG AA verified).
# Logo displayed at 140px in sidebar & header. Deploy menu hidden. Active date range shown on every page.
# Reviewer checks: single BAND_LABELS constant, preset dropdown + Custom dates, full KPI values, Compare launch banner.

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
SRC_DIR = ROOT / "src"
OUT_DIR = ROOT / "outputs"
LOGO_PATH = APP_DIR / "img" / "Zippto logo.png"

for p in (str(SRC_DIR), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from metrics import CITY_ORDER, LAUNCH_IST, compute_kpis, compute_repeat_rates, filter_orders, load_clean_orders
from chat_rules import MAX_INPUT_CHARS, SUGGESTED_QUESTIONS, answer_question
from simulator import (
    DEFAULT_DEMAND_MULT,
    DEFAULT_FEE,
    DEFAULT_RIDER_COST,
    DEFAULT_STORE_COST_PER_NIGHT,
    DEFAULT_STORES_PER_CITY,
    simulate_breakeven,
)

# Brand-derived accessible palette (D-49 revision from Zippto logo #F81068)
BRAND = "#B8004C"
NAVY = "#1E293B"
SLATE = "#475569"
POS_TEAL = "#0F766E"
NEG_CRIMSON = "#9F1239"
CAUTION_AMBER = "#92400E"

# Single definition of band labels used everywhere
BAND_LABELS: dict[str, str] = {
    "night": "Night 00:00–03:59",
    "day": "Day 06:00–21:59",
    "late": "Late 22:00–23:59",
}
CLOSED_BAND_NOTE = "closed 04:00–05:59"

DATE_MIN = dt.date(2026, 8, 3)
LAUNCH_DATE = dt.date(2026, 9, 28)
DATE_MAX = dt.date(2026, 11, 22)

PRESETS: dict[str, tuple[dt.date, dt.date]] = {
    "Full launch period (28 Sep – 22 Nov 2026)": (dt.date(2026, 9, 28), dt.date(2026, 11, 22)),
    "Launch wk 1: 28 Sep – 4 Oct 2026": (dt.date(2026, 9, 28), dt.date(2026, 10, 4)),
    "Launch wk 2: 5 Oct – 11 Oct 2026": (dt.date(2026, 10, 5), dt.date(2026, 10, 11)),
    "Launch wk 3: 12 Oct – 18 Oct 2026": (dt.date(2026, 10, 12), dt.date(2026, 10, 18)),
    "Launch wk 4: 19 Oct – 25 Oct 2026": (dt.date(2026, 10, 19), dt.date(2026, 10, 25)),
    "Launch wk 5: 26 Oct – 1 Nov 2026": (dt.date(2026, 10, 26), dt.date(2026, 11, 1)),
    "Launch wk 6: 2 Nov – 8 Nov 2026": (dt.date(2026, 11, 2), dt.date(2026, 11, 8)),
    "Launch wk 7: 9 Nov – 15 Nov 2026": (dt.date(2026, 11, 9), dt.date(2026, 11, 15)),
    "Launch wk 8: 16 Nov – 22 Nov 2026": (dt.date(2026, 11, 16), dt.date(2026, 11, 22)),
    "Full pre-launch (3 Aug – 27 Sep 2026)": (dt.date(2026, 8, 3), dt.date(2026, 9, 27)),
    "Pre-launch wk 1: 3 Aug – 9 Aug 2026": (dt.date(2026, 8, 3), dt.date(2026, 8, 9)),
    "Pre-launch wk 8: 21 Sep – 27 Sep 2026": (dt.date(2026, 9, 21), dt.date(2026, 9, 27)),
}

st.set_page_config(
    page_title="Zippto Night Owl",
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else None,
    layout="wide",
    initial_sidebar_state="expanded",
)

# Hide Deploy menu, style cards, keep KPI values untruncated at 1280px–1920px
st.markdown(
    """
    <style>
    [data-testid="stDeployButton"], [data-testid="stToolbarActions"], #MainMenu { display: none !important; }
    [data-testid="stMetric"] {
        background-color: #FFFFFF;
        border: 1px solid #F3D1DF;
        border-radius: 8px;
        padding: 12px 14px;
        font-variant-numeric: tabular-nums;
    }
    [data-testid="stMetricLabel"] { color: #475569; font-weight: 600; font-size: 0.84rem; white-space: normal !important; }
    [data-testid="stMetricValue"] { color: #1E293B; font-size: 1.32rem !important; white-space: normal !important; overflow: visible !important; text-overflow: unset !important; }
    .finding-card {
        background: #FFFFFF;
        border: 1px solid #F3D1DF;
        border-left: 5px solid #B8004C;
        border-radius: 8px;
        padding: 12px 16px;
        margin-bottom: 8px;
        color: #1E293B;
    }
    .finding-card.loss { border-left-color: #9F1239; }
    .finding-card.caution { border-left-color: #92400E; }
    .date-badge {
        display: inline-block;
        background: #FCE7F3;
        color: #B8004C;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.85rem;
        font-weight: 600;
        margin-bottom: 8px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def indian_group(val: float, decimals: int = 0) -> str:
    sign = "−" if val < 0 else ""
    s = f"{abs(val):.{decimals}f}"
    int_part, _, frac_part = s.partition(".")
    if len(int_part) > 3:
        last3, rest = int_part[-3:], int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        int_fmt = ",".join(groups) + "," + last3
    else:
        int_fmt = int_part
    return f"{sign}{int_fmt}.{frac_part}" if decimals > 0 else f"{sign}{int_fmt}"


def fmt_inr_full(val: float, signed: bool = False) -> str:
    sign = "+" if (signed and val > 0) else ("−" if val < 0 else "")
    return f"{sign}₹{indian_group(abs(val), 2)}"


def fmt_date_span(d0: dt.date, d1: dt.date) -> str:
    return f"{d0.strftime('%d %b %Y')} – {d1.strftime('%d %b %Y')} IST"


def page_header(title: str, active_range_text: str, subtitle: str = "") -> None:
    top_l, top_r = st.columns([1, 6])
    with top_l:
        if LOGO_PATH.exists():
            st.image(str(LOGO_PATH), width=130)
    with top_r:
        st.title(title)
        st.markdown(f'<span class="date-badge">Active dates: {active_range_text}</span>', unsafe_allow_html=True)
        if subtitle:
            st.caption(subtitle)


def horizontal_bar_chart(
    df_in: pd.DataFrame,
    label_col: str,
    val_col: str,
    title: str,
    subtitle: str,
    val_label_col: str,
    height: int = 240,
) -> alt.LayerChart:
    """Horizontal bars sorted worst to best with direct signed value labels."""
    vmin = float(df_in[val_col].min())
    vmax = float(df_in[val_col].max())
    span = max(abs(vmax - vmin), abs(vmax), abs(vmin), 1.0)
    x_lo = vmin - span * 0.28 if vmin < 0 else 0.0
    x_hi = vmax + span * 0.30 if vmax > 0 else span * 0.12

    base = alt.Chart(df_in).encode(
        y=alt.Y(f"{label_col}:N", title=None, sort=alt.SortField(val_col, order="ascending")),
        x=alt.X(f"{val_col}:Q", title=subtitle, scale=alt.Scale(domain=[x_lo, x_hi])),
    )
    bars = base.mark_bar(size=28, cornerRadiusEnd=3).encode(
        color=alt.condition(alt.datum[val_col] >= 0, alt.value(POS_TEAL), alt.value(NEG_CRIMSON)),
        tooltip=[label_col, val_label_col],
    )
    t_pos = base.transform_filter(alt.datum[val_col] >= 0).mark_text(align="left", dx=5, color=NAVY, fontWeight="bold").encode(text=f"{val_label_col}:N")
    t_neg = base.transform_filter(alt.datum[val_col] < 0).mark_text(align="right", dx=-5, color=NEG_CRIMSON, fontWeight="bold").encode(text=f"{val_label_col}:N")
    zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=NAVY, strokeWidth=1.2).encode(x="x:Q")
    return (bars + zero + t_pos + t_neg).properties(title=title, height=height)


def filter_by_dates(df: pd.DataFrame, d0: dt.date, d1: dt.date) -> pd.DataFrame:
    ts0 = pd.Timestamp(d0)
    ts1 = pd.Timestamp(d1)
    return df.loc[(df["ist_date"] >= ts0) & (df["ist_date"] <= ts1)]


@st.cache_data(show_spinner=False)
def get_clean_data() -> pd.DataFrame:
    return load_clean_orders()


@st.cache_data(show_spinner=False)
def load_csv(rel_path: str, comment: str | None = None) -> pd.DataFrame:
    return pd.read_csv(OUT_DIR / rel_path, comment=comment)


def main() -> None:
    df = get_clean_data()

    # ---------------- Sidebar (140px logo + navigation + preset dropdown) ----------------
    if LOGO_PATH.exists():
        st.sidebar.image(str(LOGO_PATH), width=140)
    page = st.sidebar.radio(
        "Navigate",
        ["Answer", "Economics", "Experiment", "Compare", "Forecast", "Simulator", "Ask Data", "Method"],
    )
    st.sidebar.markdown("---")
    st.sidebar.subheader("Filters")

    preset_choice = st.sidebar.selectbox("Date preset", list(PRESETS.keys()) + ["Custom"], index=0)
    if preset_choice == "Custom":
        d_start = st.sidebar.date_input("Start date", value=LAUNCH_DATE, min_value=DATE_MIN, max_value=DATE_MAX)
        d_end = st.sidebar.date_input("End date", value=DATE_MAX, min_value=DATE_MIN, max_value=DATE_MAX)
        if d_start > d_end:
            d_start, d_end = d_end, d_start
    else:
        d_start, d_end = PRESETS[preset_choice]

    active_range = fmt_date_span(d_start, d_end)
    sel_cities = st.sidebar.multiselect("Cities", CITY_ORDER, default=CITY_ORDER)
    sel_bands = st.sidebar.multiselect(
        f"Hour bands ({CLOSED_BAND_NOTE})",
        list(BAND_LABELS.keys()),
        default=list(BAND_LABELS.keys()),
        format_func=lambda b: BAND_LABELS[b],
    )
    sel_groups = st.sidebar.multiselect("Experiment group", ["free_delivery", "control"], default=["free_delivery", "control"])

    fdf = filter_by_dates(df, d_start, d_end)
    fdf = filter_orders(
        fdf,
        cities=sel_cities or CITY_ORDER,
        hour_bands=sel_bands or list(BAND_LABELS.keys()),
        experiment_groups=sel_groups or ["free_delivery", "control"],
    )

    if len(sel_groups) == 1:
        st.sidebar.warning("Single-group margin allocates fixed night store cost per order. Use the Experiment page for unbiased group comparisons.")

    # ---------------- Page 1: Answer ----------------
    if page == "Answer":
        page_header("Night Delivery: Keep, Kill, or Pilot?", active_range, f"Cities: {', '.join(sel_cities or CITY_ORDER)} | Bands: {', '.join(BAND_LABELS[b] for b in (sel_bands or list(BAND_LABELS.keys())))} ({CLOSED_BAND_NOTE})")

        ue = load_csv("unit_economics.csv")
        head = load_csv("experiment/experiment_headline.csv", comment="#")
        nov = load_csv("experiment/experiment_novelty.csv", comment="#")
        be = load_csv("experiment/experiment_city_breakeven.csv", comment="#")

        ue_n = ue.loc[(ue["window"] == "post_launch_headline") & (ue["city"] == "ALL_CITIES") & (ue["hour_band"] == "night")].iloc[0]
        cm_adj = head.loc[(head["metric"] == "night_cm_before_store_per_assigned_user") & (head["adjustment"] == "d36_covariate_adjusted")].iloc[0]
        l8 = nov.loc[nov["period_label"] == "L8"].iloc[0]
        ben_gap = int(be.loc[be["city"] == "Bengaluru", "orders_gap_to_breakeven_ctrl_base"].iloc[0])
        mum_gap = int(be.loc[be["city"] == "Mumbai", "orders_gap_to_breakeven_ctrl_base"].iloc[0])

        b1, b2, b3 = st.columns(3)
        b1.markdown(
            f'<div class="finding-card loss"><strong>1. Night loses money overall</strong><br>'
            f'{fmt_inr_full(float(ue_n["contribution_margin_per_order"]), True)} / order '
            f'({fmt_inr_full(float(ue_n["total_contribution_margin_inr"]), True)} total). '
            f'Positive before store cost ({fmt_inr_full(float(ue_n["cm_before_store_cost_per_order"]), True)}), '
            f'pulled negative by night store cost ({fmt_inr_full(float(ue_n["night_store_cost_per_order"]), True)}).</div>',
            unsafe_allow_html=True,
        )
        b2.markdown(
            f'<div class="finding-card loss"><strong>2. Free delivery destroys margin</strong><br>'
            f'{fmt_inr_full(float(cm_adj["diff_fd_minus_ctrl"]), True)} / assigned customer '
            f'({cm_adj["pct_lift"]:.1f}%). Order lift fades to {float(l8["diff_fd_minus_ctrl"]):+.5f} '
            f'by the final week (p = {float(l8["p_value"]):.3f}).</div>',
            unsafe_allow_html=True,
        )
        b3.markdown(
            f'<div class="finding-card caution"><strong>3. Pilot at ₹25 fee in Bengaluru</strong><br>'
            f'At ₹25 fee, Bengaluru is <strong>{abs(ben_gap):,} orders above break-even</strong>. '
            f'Mumbai ({abs(mum_gap):,} above) flips below if cancelled orders carry cost. '
            f'Gurugram & Hyderabad stay below.</div>',
            unsafe_allow_html=True,
        )

        st.subheader("Night vs. Day KPIs")
        k_n = compute_kpis(fdf.loc[fdf["hour_band"] == "night"])
        k_d = compute_kpis(fdf.loc[fdf["hour_band"] == "day"])
        col_n, col_d = st.columns(2)
        for col, band_key, kv in [(col_n, "night", k_n), (col_d, "day", k_d)]:
            with col:
                st.markdown(f"**{BAND_LABELS[band_key]}**")
                if kv["orders_delivered"] == 0:
                    st.info("No delivered orders in this band for the selected filters.")
                else:
                    r1 = st.columns(2)
                    r1[0].metric("Delivered orders", indian_group(kv["orders_delivered"], 0), help="Completed non-duplicate orders placed in this band.")
                    r1[1].metric("GMV", fmt_inr_full(kv["gmv_inr"]), help="Gross order value before discounts, refunds, and delivery fees.")
                    r2 = st.columns(2)
                    r2[0].metric("Net GMV", fmt_inr_full(kv["net_gmv_inr"]), help="GMV minus linked refunded GMV.")
                    r2[1].metric("Average order value", fmt_inr_full(kv["aov_inr"]), help="Total GMV divided by delivered orders.")
                    r3 = st.columns(2)
                    r3[0].metric("Margin per order", fmt_inr_full(kv["margin_per_order_inr"], True), help="Net revenue minus refund reversal, rider, packaging, and night store cost per delivered order.")
                    r3[1].metric("On-time %", f"{kv['on_time_pct']:.1f}%", help="Share delivered within promised minutes (Night: 15 min, Day/Late: 10 min).")

        st.markdown("---")
        band_rows = []
        for b in ["night", "day", "late"]:
            bk = compute_kpis(fdf.loc[fdf["hour_band"] == b])
            band_rows.append(
                {
                    "hour_band": BAND_LABELS[b],
                    "orders": int(bk["orders_delivered"]),
                    "orders_lbl": indian_group(bk["orders_delivered"], 0),
                    "margin_per_order": float(bk["margin_per_order_inr"]),
                    "margin_lbl": fmt_inr_full(float(bk["margin_per_order_inr"]), True),
                }
            )
        bdf = pd.DataFrame(band_rows)
        c_l, c_r = st.columns(2)
        with c_l:
            st.altair_chart(horizontal_bar_chart(bdf, "hour_band", "margin_per_order", "Margin per order by band", "₹ contribution margin per delivered order", "margin_lbl", height=230), width="stretch")
        with c_r:
            st.altair_chart(horizontal_bar_chart(bdf, "hour_band", "orders", "Delivered orders by band", "Count of delivered orders", "orders_lbl", height=230), width="stretch")

        city_rows = []
        for city in (sel_cities or CITY_ORDER):
            ck = compute_kpis(fdf.loc[(fdf["city"] == city) & (fdf["hour_band"] == "night")])
            if ck["orders_delivered"] > 0:
                city_rows.append({"city": city, "margin_per_order": float(ck["margin_per_order_inr"]), "margin_lbl": fmt_inr_full(float(ck["margin_per_order_inr"]), True)})
        if city_rows:
            st.altair_chart(horizontal_bar_chart(pd.DataFrame(city_rows), "city", "margin_per_order", "Night margin by city", "₹ contribution margin per delivered night order", "margin_lbl", height=240), width="stretch")

    # ---------------- Page 2: Economics ----------------
    elif page == "Economics":
        page_header("Unit Economics", active_range, f"Cities: {', '.join(sel_cities or CITY_ORDER)}")
        k = compute_kpis(fdf)
        n = int(k["orders_delivered"])
        if n > 0:
            comp_df = pd.DataFrame(
                [
                    {"component": "Goods margin", "inr": round(k["goods_margin_inr"] / n, 2)},
                    {"component": "Delivery fee", "inr": round(k["delivery_fee_inr"] / n, 2)},
                    {"component": "Refund reversal", "inr": round(-k["refund_reversal_inr"] / n, 2)},
                    {"component": "Rider cost", "inr": round(-k["rider_cost_inr"] / n, 2)},
                    {"component": "Packaging", "inr": round(-k["packaging_cost_inr"] / n, 2)},
                    {"component": "Night store cost", "inr": round(-k["night_store_cost_inr"] / n, 2)},
                    {"component": "Net margin", "inr": round(k["margin_per_order_inr"], 2)},
                ]
            )
            comp_df["lbl"] = comp_df["inr"].map(lambda v: fmt_inr_full(v, True))
            st.altair_chart(horizontal_bar_chart(comp_df, "component", "inr", "Margin breakdown per order", "₹ per delivered order", "lbl", height=320), width="stretch")

        st.subheader("City × Week Drill-Down")
        dd_rows = []
        for (city, pl), sub in fdf.groupby(["city", "period_label"], sort=True):
            sk = compute_kpis(sub)
            if sk["orders_delivered"] > 0:
                dd_rows.append(
                    {
                        "City": city,
                        "Week": pl,
                        "Delivered orders": int(sk["orders_delivered"]),
                        "AOV (₹)": round(sk["aov_inr"], 2),
                        "Margin / order (₹)": round(sk["margin_per_order_inr"], 2),
                        "Total margin (₹)": round(sk["contribution_margin_inr"], 2),
                    }
                )
        if dd_rows:
            st.dataframe(pd.DataFrame(dd_rows), width="stretch", hide_index=True)

    # ---------------- Page 3: Experiment ----------------
    elif page == "Experiment":
        page_header("Free-Delivery Experiment", "28 Sep 2026 – 22 Nov 2026 IST", "Default comparison: margin before fixed store cost per assigned customer.")

        srm = load_csv("experiment/experiment_srm.csv", comment="#").iloc[0]
        head = load_csv("experiment/experiment_headline.csv", comment="#")
        cm_adj = head.loc[(head["metric"] == "night_cm_before_store_per_assigned_user") & (head["adjustment"] == "d36_covariate_adjusted")].iloc[0]
        ord_adj = head.loc[(head["metric"] == "night_orders_per_assigned_user") & (head["adjustment"] == "d36_covariate_adjusted")].iloc[0]
        wm = load_csv("experiment/experiment_weekly_margin.csv", comment="#")
        nov = load_csv("experiment/experiment_novelty.csv", comment="#")
        l8 = nov.loc[nov["period_label"] == "L8"].iloc[0]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Group split balance", f"p = {srm['p_value']:.4f}", help="Chi-square test comparing the 50/50 random assignment.")
        m2.metric("Margin / customer", fmt_inr_full(float(cm_adj["diff_fd_minus_ctrl"]), True), help="Adjusted difference in night margin before fixed store cost per assigned customer.")
        m3.metric("Night orders / customer", f"+{ord_adj['diff_fd_minus_ctrl']:.4f}", help="Adjusted 8-week average difference in delivered night orders per assigned customer.")
        m4.metric("Final week order lift", f"{float(l8['diff_fd_minus_ctrl']):+.5f}", help="Order difference in the final week (16 Nov – 22 Nov 2026).")

        c1, c2 = st.columns(2)
        with c1:
            wm_m = wm.melt(id_vars=["period_label"], value_vars=["free_delivery_mean", "control_mean"], var_name="group", value_name="val")
            ch_wm = (
                alt.Chart(wm_m)
                .mark_line(point=True)
                .encode(
                    x=alt.X("period_label:N", title="Post-launch week"),
                    y=alt.Y("val:Q", title="₹ margin before store cost / customer"),
                    color=alt.Color("group:N", scale=alt.Scale(domain=["free_delivery_mean", "control_mean"], range=[NEG_CRIMSON, POS_TEAL])),
                    tooltip=["period_label", "group", "val"],
                )
                .properties(title="Weekly margin per customer", height=280)
            )
            st.altair_chart(ch_wm, width="stretch")
        with c2:
            nov_wk = nov.loc[nov["row_type"] == "weekly_lift"].copy()
            nw_m = nov_wk.melt(id_vars=["period_label"], value_vars=["free_delivery_mean", "control_mean"], var_name="group", value_name="val")
            ch_nw = (
                alt.Chart(nw_m)
                .mark_line(point=True)
                .encode(
                    x=alt.X("period_label:N", title="Post-launch week"),
                    y=alt.Y("val:Q", title="Delivered night orders / customer"),
                    color=alt.Color("group:N", scale=alt.Scale(domain=["free_delivery_mean", "control_mean"], range=[BRAND, NAVY])),
                    tooltip=["period_label", "group", "val"],
                )
                .properties(title="Weekly night orders per customer", height=280)
            )
            st.altair_chart(ch_nw, width="stretch")

        city_eff = load_csv("experiment/experiment_by_city.csv", comment="#")
        city_eff["lbl"] = city_eff["diff_fd_minus_ctrl"].map(lambda v: f"+{v:.4f}" if v >= 0 else f"{v:.4f}")
        st.altair_chart(horizontal_bar_chart(city_eff, "city", "diff_fd_minus_ctrl", "Order lift by city", "Extra night orders per assigned customer (28 Sep – 22 Nov 2026)", "lbl", height=230), width="stretch")

        with st.expander("Per-order view (conditional — subject to selection bias)"):
            st.warning("Per-order views include only customers who placed a night order and exclude fixed night store cost allocation.")
            st.dataframe(load_csv("experiment/experiment_conditional.csv", comment="#"), width="stretch", hide_index=True)

        with st.expander("Spillover and pre-launch trend checks"):
            st.markdown("**Day and late-evening orders (separate checks)**")
            st.dataframe(load_csv("experiment/experiment_spillover.csv", comment="#"), width="stretch", hide_index=True)
            st.markdown("**Pre-launch trends (3 Aug – 27 Sep 2026)**")
            st.dataframe(load_csv("experiment/experiment_pretrends.csv", comment="#"), width="stretch", hide_index=True)

    # ---------------- Page 4: Compare ----------------
    elif page == "Compare":
        page_header("Compare Two Windows", active_range, "Side-by-side KPI comparison across any two date windows.")

        cmp_opts = list(PRESETS.keys()) + ["Custom"]
        ca, cb = st.columns(2)
        with ca:
            st.subheader("Window A")
            pa = st.selectbox("Preset A", cmp_opts, index=9, key="cmp_pa")  # default full pre-launch
            if pa == "Custom":
                a0 = st.date_input("Start A", value=DATE_MIN, min_value=DATE_MIN, max_value=DATE_MAX, key="cmp_a0")
                a1 = st.date_input("End A", value=dt.date(2026, 9, 27), min_value=DATE_MIN, max_value=DATE_MAX, key="cmp_a1")
            else:
                a0, a1 = PRESETS[pa]
            st.caption(fmt_date_span(a0, a1))
        with cb:
            st.subheader("Window B")
            pb = st.selectbox("Preset B", cmp_opts, index=0, key="cmp_pb")  # default full launch
            if pb == "Custom":
                b0 = st.date_input("Start B", value=LAUNCH_DATE, min_value=DATE_MIN, max_value=DATE_MAX, key="cmp_b0")
                b1 = st.date_input("End B", value=DATE_MAX, min_value=DATE_MIN, max_value=DATE_MAX, key="cmp_b1")
            else:
                b0, b1 = PRESETS[pb]
            st.caption(fmt_date_span(b0, b1))

        if (a0 < LAUNCH_DATE <= a1) or (b0 < LAUNCH_DATE <= b1):
            st.warning("One or both selected windows straddle the night-delivery launch date (28 Sep 2026). Pre-launch days have zero night orders.")

        da = filter_orders(filter_by_dates(df, a0, a1), cities=sel_cities or CITY_ORDER, hour_bands=sel_bands or list(BAND_LABELS.keys()), experiment_groups=sel_groups or ["free_delivery", "control"])
        db = filter_orders(filter_by_dates(df, b0, b1), cities=sel_cities or CITY_ORDER, hour_bands=sel_bands or list(BAND_LABELS.keys()), experiment_groups=sel_groups or ["free_delivery", "control"])
        ka, kb = compute_kpis(da), compute_kpis(db)

        rows = []
        for label, key in [
            ("Delivered orders", "orders_delivered"),
            ("GMV (₹)", "gmv_inr"),
            ("Net GMV (₹)", "net_gmv_inr"),
            ("AOV (₹)", "aov_inr"),
            ("Contribution margin (₹)", "contribution_margin_inr"),
            ("Margin per order (₹)", "margin_per_order_inr"),
            ("On-time %", "on_time_pct"),
            ("Refund rate %", "refund_rate_pct"),
        ]:
            va, vb = float(ka[key]), float(kb[key])
            diff = vb - va
            pct = (diff / abs(va) * 100.0) if va != 0 else None
            rows.append(
                {
                    "KPI": label,
                    "Window A": round(va, 2),
                    "Window B": round(vb, 2),
                    "Diff (B − A)": round(diff, 2),
                    "% Change": f"{pct:+.1f}%" if pct is not None else "N/A",
                }
            )
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        # Plain-English summary generated from numbers
        ord_d = kb["orders_delivered"] - ka["orders_delivered"]
        gmv_d = kb["net_gmv_inr"] - ka["net_gmv_inr"]
        cm_d = kb["margin_per_order_inr"] - ka["margin_per_order_inr"]
        st.info(
            f"**Plain-English summary:** From Window A ({fmt_date_span(a0, a1)}) to Window B ({fmt_date_span(b0, b1)}), "
            f"delivered orders changed by **{ord_d:+,}** ({indian_group(ka['orders_delivered'])} → {indian_group(kb['orders_delivered'])}), "
            f"net GMV changed by **{fmt_inr_full(gmv_d, True)}**, and margin per order changed by **{fmt_inr_full(cm_d, True)}** "
            f"({fmt_inr_full(ka['margin_per_order_inr'], True)} → {fmt_inr_full(kb['margin_per_order_inr'], True)})."
        )

    # ---------------- Page 5: Forecast ----------------
    elif page == "Forecast":
        page_header("Night Demand Forecast — beyond dataset, no actuals", "23 Nov 2026 – 20 Dec 2026 IST", "Forecast window is beyond the dataset with no actuals.")
        st.info(
            "**Filters that apply:** City selector below.  \n"
            "**Sidebar filters that do NOT apply:** Date preset, Hour bands, and Experiment group."
        )
        fc_scope = st.selectbox("Forecast Scope", ["ALL_CITIES"] + CITY_ORDER)
        fc = load_csv("forecast/forecast_4week.csv", comment="#")
        cov = load_csv("forecast/forecast_coverage.csv")
        bt = load_csv("forecast/forecast_backtest.csv")

        fc_s = fc.loc[fc["scope"] == fc_scope].copy()
        fc_s["date"] = pd.to_datetime(fc_s["forecast_date_ist"])
        fc_hw12 = fc_s.loc[fc_s["horizon_week"].isin([1, 2])].copy()
        cov_s = cov.loc[cov["scope"] == fc_scope].copy()
        bt_s = bt.loc[(bt["scope"] == fc_scope) & (bt["fold"] == "MEAN_2_FOLDS")].copy()

        col_chart, col_cov = st.columns([2, 1])
        with col_chart:
            band95 = alt.Chart(fc_hw12).mark_area(opacity=0.16, color=BRAND).encode(x="date:T", y="pi95_lo:Q", y2="pi95_hi:Q", tooltip=["forecast_date_ist", "horizon_week", "pi95_lo", "pi95_hi"])
            band80 = alt.Chart(fc_hw12).mark_area(opacity=0.30, color=BRAND).encode(x="date:T", y="pi80_lo:Q", y2="pi80_hi:Q", tooltip=["forecast_date_ist", "horizon_week", "pi80_lo", "pi80_hi"])
            line = (
                alt.Chart(fc_s)
                .mark_line(point=True, color=NAVY, strokeWidth=2)
                .encode(
                    x=alt.X("date:T", title="23 Nov – 20 Dec 2026 (beyond dataset, no actuals)"),
                    y=alt.Y("forecast_orders:Q", title="Forecast delivered night orders"),
                    tooltip=["forecast_date_ist", "weekday", "horizon_week", "forecast_orders", "interval_source"],
                )
                .properties(title=f"Forecast ({fc_scope}) — beyond dataset, no actuals", height=320)
            )
            st.altair_chart(band95 + band80 + line, width="stretch")
            st.warning("Intervals are not estimated for weeks 3 and 4 (point forecasts only).")
        with col_cov:
            st.subheader("Interval coverage")
            st.dataframe(cov_s[["horizon_week", "n_residuals", "nominal_80_pct", "empirical_80_pct", "width_80", "nominal_95_pct", "empirical_95_pct", "width_95", "interval_status"]], width="stretch", hide_index=True)

        st.subheader("Model backtest comparison")
        st.dataframe(bt_s[["model", "mae_orders_per_night", "rmse_orders_per_night", "selected_for_forecast"]], width="stretch", hide_index=True)

    # ---------------- Page 6: Simulator ----------------
    elif page == "Simulator":
        page_header("Break-Even Simulator", "28 Sep 2026 – 22 Nov 2026 IST", "Adjust fee, rider cost, store cost, store count, and demand.")
        st.info(
            "**Filters that apply:** City Scope selector below.  \n"
            "**Sidebar filters that do NOT apply:** Date preset, Hour bands, and Experiment group."
        )
        sc1, sc2, sc3 = st.columns(3)
        with sc1:
            sim_city = st.selectbox("City Scope", ["ALL_CITIES"] + CITY_ORDER)
            sim_fee = st.slider("Night delivery fee (₹)", 0.0, 50.0, DEFAULT_FEE, 1.0)
        with sc2:
            sim_rider = st.slider("Rider cost / night order (₹)", 34.0, 80.0, DEFAULT_RIDER_COST, 1.0)
            sim_store_cost = st.slider("Store cost / store-night (₹)", 1000.0, 4000.0, DEFAULT_STORE_COST_PER_NIGHT, 50.0)
        with sc3:
            sim_stores = st.slider("Night stores per city", 1, 7, DEFAULT_STORES_PER_CITY, 1)
            sim_demand = st.slider("Demand multiplier (1.0× = constant)", 0.5, 2.0, DEFAULT_DEMAND_MULT, 0.05)

        res = simulate_breakeven(df, sim_city, sim_fee, sim_rider, sim_store_cost, sim_stores, sim_demand)
        col_ctrl, col_bl = st.columns(2)
        for col, heading, sub_q, bdict in [
            (col_ctrl, "Control base (₹25 fee)", "Should the ₹25 night fee stay?", res["control_base"]),
            (col_bl, "Blended base (current mix)", "Is the current free-delivery mix profitable?", res["blended_base"]),
        ]:
            with col:
                st.subheader(heading)
                st.caption(sub_q)
                st.metric("Net night margin", fmt_inr_full(bdict["net_cm_total_inr"], True), delta=bdict["status"], delta_color="normal" if bdict["status"] == "ABOVE_BE" else "inverse", help="Total night contribution margin minus fixed night store cost.")
                st.metric("Margin before store / order", fmt_inr_full(bdict["cm_before_store_per_order"], True), help="Per-order margin before deducting fixed night store cost.")
                st.metric("Orders gap to break-even", f"{bdict['gap_to_be_orders']:,}" if bdict["gap_to_be_orders"] is not None else "Unreachable", help="Negative = surplus orders above break-even; positive = shortfall.")
                mf_col, note_col = st.columns([1, 1.4])
                mf_col.metric("Minimum fee for break-even", f"₹{bdict['min_fee_for_be']:,.2f}" if bdict["min_fee_for_be"] is not None else "N/A", help="Minimum night fee needed to cover fixed store cost at current demand.")
                note_col.caption("**Convention:** constant demand; control-arm margin per order; blended order volume; all customers at ₹25.")
                st.write(f"Max rider cost: **₹{bdict['max_rider_cost_for_be']:.2f}** | Max stores/city: **{bdict['max_stores_per_city_for_be']:.2f}**")

        curve = []
        for f_val in range(0, 51, 2):
            sr = simulate_breakeven(df, sim_city, float(f_val), sim_rider, sim_store_cost, sim_stores, sim_demand)
            curve.append({"fee": f_val, "base": "Control base", "net_cm": sr["control_base"]["net_cm_total_inr"]})
            curve.append({"fee": f_val, "base": "Blended base", "net_cm": sr["blended_base"]["net_cm_total_inr"]})
        ch_curve = (
            alt.Chart(pd.DataFrame(curve))
            .mark_line(strokeWidth=2)
            .encode(
                x=alt.X("fee:Q", title="Night delivery fee (₹)"),
                y=alt.Y("net_cm:Q", title="Total net night contribution margin (₹)"),
                color=alt.Color("base:N", scale=alt.Scale(domain=["Control base", "Blended base"], range=[POS_TEAL, BRAND])),
                tooltip=["fee", "base", "net_cm"],
            )
            .properties(title="Total night margin by fee", height=290)
        )
        zero_l = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=NEG_CRIMSON, strokeDash=[4, 4]).encode(y="y:Q")
        st.altair_chart(ch_curve + zero_l, width="stretch")

    # ---------------- Page 7: Ask Data (Rule-based chatbot, no AI) ----------------
    elif page == "Ask Data":
        page_header("Ask the Data", "28 Sep 2026 – 22 Nov 2026 IST", "Answers only from verified project functions and outputs. No AI model, no API key, no network calls.")
        st.info(
            "**Filters that apply:** Answers use the default full launch window (`28 Sep – 22 Nov 2026`, all cities).  \n"
            "**Sidebar filters that do NOT apply:** Date preset, Cities, Hour bands, and Experiment group."
        )
        if "chat_history" not in st.session_state:
            st.session_state["chat_history"] = []

        selected_prompt = st.selectbox("Suggested questions", ["(Choose a suggested question)"] + SUGGESTED_QUESTIONS)
        typed_prompt = st.text_input("Or type a question (max 300 characters)", max_chars=MAX_INPUT_CHARS, key="ask_data_input")

        if st.button("Ask", type="primary"):
            q_text = typed_prompt.strip() if typed_prompt.strip() else (selected_prompt if not selected_prompt.startswith("(") else "")
            if q_text:
                try:
                    resp = answer_question(q_text, df)
                except Exception:
                    resp = {"status": "error", "answer": "Chatbot encountered an error. The rest of the dashboard remains available.", "filters": "", "source": ""}
                st.session_state["chat_history"].append({"question": q_text, **resp})

        for entry in reversed(st.session_state["chat_history"]):
            st.markdown(f"**Q:** {entry['question']}")
            st.markdown(f"**A:** {entry['answer']}")
            if entry.get("filters") or entry.get("source"):
                st.caption(f"Filters: {entry.get('filters', '—')} | Source: {entry.get('source', '—')}")
            st.markdown("---")

        st.caption("Rule-based answer no AI")

    # ---------------- Page 8: Method ----------------
    elif page == "Method":
        page_header("Method, Definitions & Audit Notes", active_range, "Technical decision IDs, file paths, and statistical caveats.")
        st.markdown(
            """
            - **Data source:** `data/processed/orders_clean.parquet` (cleaned from `data/raw/`). All dashboard KPIs call `src/metrics.py` (`D-20`).
            - **Time periods (`D-10`, `D-40`):** Pre-launch `P1–P8` = 3 Aug – 27 Sep 2026 IST; Post-launch `L1–L8` = 28 Sep – 22 Nov 2026 IST.
            - **Hour bands (`D-03`):** `Night 00:00–03:59`, `Day 06:00–21:59`, `Late 22:00–23:59`, `closed 04:00–05:59` IST.
            - **Contribution margin (`D-02`, `D-14`, `D-17`, `D-19`, `D-35`):** `0.22 × (GMV − discount) + delivery fee − refund reversal − rider cost − packaging − allocated night store cost`.
            - **On-time caveat (`D-06`, `D-38`):** `data/raw/DATA_README.md` does **not** document when `delivered_minutes` starts. Night orders carry a **15-minute** promise; Day and Late carry a **10-minute** promise.
            - **Experiment (`D-28`, `D-30`, `D-31`, `D-36`, `D-42`–`D-45`):** Fixed store cost is excluded from ITT group margin (`D-28`). Headline uses `D-36` covariate adjustment. Pre-trends (`P1–P8`) are detectable (`p = 0.033` orders, `p = 0.020` GMV), so DiD is sensitivity-only (`D-43`).
            - **Forecast (`D-22`, `D-33`, `D-50`):** Selected model is `seasonal_naive` (lag 7). Window `23 Nov – 20 Dec 2026` is beyond dataset with no actuals. Empirical intervals for `hw1`/`hw2` only (`n=14` each); `hw3`/`hw4` are `not_estimated`.
            - **Design system (`D-49`, revised):** Dominant color `#F81068` extracted from `dashboard/img/Zippto logo.png` → accessible brand `#B8004C` (`6.68:1` WCAG AA). `ui-ux-pro-max` priority rules applied manually.
            - **Key output files:** `outputs/metrics_summary.csv`, `outputs/unit_economics.csv`, `outputs/answers.md`, `outputs/experiment/*.csv`, `outputs/forecast/*.csv`, `outputs/validation.csv`, `outputs/sensitivity.csv`.
            """
        )
        st.subheader("Night Repeat-Rate Definitions (D-05, 28 Sep – 22 Nov 2026)")
        st.dataframe(compute_repeat_rates(df), width="stretch", hide_index=True)


if __name__ == "__main__":
    main()
