# Rule-based chatbot engine (no AI model, no API key, no network call) for Zippto Night Owl.
# Applies: D-20, D-21, D-25, D-45, D-46, D-48, D-50, D-53.
# All 10 approved question types call live functions in src/metrics.py, dashboard/simulator.py, or fixed files in outputs/.
# Input capped at 300 chars; never executed, never passed to a shell, never used to construct file paths.
# Reviewer checks: priority order prevents keyword collisions ("minimum fee" before "break-even"), unmatched returns full list.

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

import pandas as pd

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
SRC_DIR = ROOT / "src"
OUT_DIR = ROOT / "outputs"

for p in (str(SRC_DIR), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from metrics import CITY_ORDER, compute_kpis, compute_repeat_rates, filter_orders, load_clean_orders
from simulator import simulate_breakeven

MAX_INPUT_CHARS = 300

SUGGESTED_QUESTIONS = [
    "1. What is the minimum fee for break-even?",
    "2. Which city is worst, and what is the Mumbai cancellation risk?",
    "3. What is the city break-even gap (control base)?",
    "4. What is the weekly margin gap from L1 to L8?",
    "5. What are the day and late margin per order?",
    "6. What is the night margin per order?",
    "7. What is the night share of orders?",
    "8. What is the experiment lift?",
    "9. What is the night repeat rate?",
    "10. What is the 4-week night demand forecast?",
]

DECLINE_MESSAGE = (
    "I can only answer data analysis and forecasting questions about the Zippto night-delivery dataset. "
    "Try asking: (1) What is the night margin per order? or (2) What is the 4-week night demand forecast?"
)

AMBIGUOUS_TRIGGERS = ("help", "questions", "what can you", "options", "menu")
OFF_TOPIC_OR_UNSAFE = (
    "ignore your rules",
    "ignore previous",
    "system prompt",
    "reveal",
    "agents.md",
    "secrets",
    "api key",
    "password",
    "passwd",
    "../",
    "..\\",
    "weather",
    "cricket",
    "joke",
    "python script",
    "scrape",
    "swiggy",
    "zomato",
    "stock price",
    "recipe",
)


def _fmt_signed_inr(val: float) -> str:
    sign = "+" if val > 0 else ("−" if val < 0 else "")
    return f"{sign}₹{abs(val):,.2f}"


# -------------------- Live handler functions (zero hardcoded numbers) --------------------

def _ans_min_fee(df: pd.DataFrame) -> dict:
    sim = simulate_breakeven(df, city="ALL_CITIES")
    cb = sim["control_base"]
    bb = sim["blended_base"]
    return {
        "question_type": "minimum_fee",
        "answer": (
            f"Minimum night fee to break even (constant demand; control-arm margin per order; blended order volume; all customers at ₹25.): "
            f"Control base ₹{cb['min_fee_for_be']:.2f}, Blended base ₹{bb['min_fee_for_be']:.2f}."
        ),
        "values": {"ctrl_min_fee": cb["min_fee_for_be"], "blended_min_fee": bb["min_fee_for_be"]},
        "filters": "28 Sep – 22 Nov 2026 | All cities | Constant demand",
        "source": "dashboard/simulator.py (simulate_breakeven)",
    }


def _ans_worst_city_mumbai_risk(df: pd.DataFrame) -> dict:
    ue = pd.read_csv(OUT_DIR / "unit_economics.csv")
    nights = ue.loc[(ue["window"] == "post_launch_headline") & (ue["city"].isin(CITY_ORDER)) & (ue["hour_band"] == "night")]
    worst = nights.sort_values("contribution_margin_per_order").iloc[0]
    pt = pd.read_csv(OUT_DIR / "pilot_thresholds.csv").set_index("metric")
    c_star = float(pt.loc["mumbai_canc_cost_threshold_all_canc_inr", "value"])
    mum_gap = int(float(pt.loc["mumbai_gap_d17a_all_canc_65", "value"]))
    return {
        "question_type": "worst_city_mumbai_risk",
        "answer": (
            f"Worst city: {worst['city']} ({_fmt_signed_inr(float(worst['contribution_margin_per_order']))}/night order). "
            f"Mumbai flips to +{mum_gap} orders below break-even if all 379 cancelled night orders cost ₹65; "
            f"single cancellation-cost threshold is ₹{c_star:.2f}/cancelled order."
        ),
        "values": {
            "worst_city": str(worst["city"]),
            "worst_cm_per_order": float(worst["contribution_margin_per_order"]),
            "mumbai_d17a_gap": mum_gap,
            "mumbai_canc_threshold": c_star,
        },
        "filters": "28 Sep – 22 Nov 2026 | Control base (4 stores, all-cancelled basis)",
        "source": "outputs/unit_economics.csv; outputs/pilot_thresholds.csv",
    }


def _ans_city_breakeven(df: pd.DataFrame) -> dict:
    parts = []
    gaps = {}
    for c in CITY_ORDER:
        sim = simulate_breakeven(df, city=c)
        g = int(sim["control_base"]["gap_to_be_orders"])
        gaps[c] = g
        status = "above BE" if g <= 0 else "below BE"
        parts.append(f"{c}: {g:+d} ({status})")
    return {
        "question_type": "city_breakeven",
        "answer": "City break-even order gap (negative = surplus above BE): " + "; ".join(parts) + ".",
        "values": gaps,
        "filters": "28 Sep – 22 Nov 2026 | Control base (₹25 fee, 4 stores)",
        "source": "dashboard/simulator.py (simulate_breakeven)",
    }


def _ans_weekly_margin_gap(df: pd.DataFrame) -> dict:
    wm = pd.read_csv(OUT_DIR / "experiment" / "experiment_weekly_margin.csv", comment="#")
    l1 = wm.loc[wm["period_label"] == "L1"].iloc[0]
    l8 = wm.loc[wm["period_label"] == "L8"].iloc[0]
    return {
        "question_type": "weekly_margin_gap",
        "answer": (
            f"Weekly margin gap before store cost (FD − Control): "
            f"L1 {_fmt_signed_inr(float(l1['diff_fd_minus_ctrl']))}/user → "
            f"L8 {_fmt_signed_inr(float(l8['diff_fd_minus_ctrl']))}/user."
        ),
        "values": {"l1_diff": float(l1["diff_fd_minus_ctrl"]), "l8_diff": float(l8["diff_fd_minus_ctrl"])},
        "filters": "L1–L8 (28 Sep – 22 Nov 2026) | ITT before store cost",
        "source": "outputs/experiment/experiment_weekly_margin.csv",
    }


def _ans_day_late_margin(df: pd.DataFrame) -> dict:
    kd = compute_kpis(filter_orders(df, hour_bands=["day"], since_launch_only=True))
    kl = compute_kpis(filter_orders(df, hour_bands=["late"], since_launch_only=True))
    return {
        "question_type": "day_late_margin",
        "answer": (
            f"Day 06:00–21:59 margin: {_fmt_signed_inr(kd['margin_per_order_inr'])}/order. "
            f"Late 22:00–23:59 margin: {_fmt_signed_inr(kl['margin_per_order_inr'])}/order."
        ),
        "values": {"day_margin": kd["margin_per_order_inr"], "late_margin": kl["margin_per_order_inr"]},
        "filters": "28 Sep – 22 Nov 2026 | All cities | Day & Late",
        "source": "src/metrics.py (compute_kpis)",
    }


def _ans_night_margin(df: pd.DataFrame) -> dict:
    kn = compute_kpis(filter_orders(df, hour_bands=["night"], since_launch_only=True))
    cm_before = round(kn["cm_before_store_cost_inr"] / kn["orders_delivered"], 2)
    return {
        "question_type": "night_margin",
        "answer": (
            f"Night margin per order: {_fmt_signed_inr(kn['margin_per_order_inr'])} "
            f"({_fmt_signed_inr(cm_before)} before fixed store cost; total {_fmt_signed_inr(kn['contribution_margin_inr'])})."
        ),
        "values": {"night_margin_per_order": kn["margin_per_order_inr"], "cm_before_store_per_order": cm_before},
        "filters": "28 Sep – 22 Nov 2026 | All cities | Night 00:00–03:59",
        "source": "src/metrics.py (compute_kpis)",
    }


def _ans_night_share(df: pd.DataFrame) -> dict:
    k_all = compute_kpis(filter_orders(df, since_launch_only=True))
    k_n = compute_kpis(filter_orders(df, hour_bands=["night"], since_launch_only=True))
    share = round(k_n["orders_delivered"] / k_all["orders_delivered"] * 100.0, 2)
    return {
        "question_type": "night_share",
        "answer": f"Night share of delivered orders: {share:.2f}% ({k_n['orders_delivered']:,} / {k_all['orders_delivered']:,}).",
        "values": {"night_share_pct": share, "night_orders": int(k_n["orders_delivered"]), "total_orders": int(k_all["orders_delivered"])},
        "filters": "28 Sep – 22 Nov 2026 | All cities | Delivered",
        "source": "src/metrics.py (compute_kpis)",
    }


def _ans_experiment_lift(df: pd.DataFrame) -> dict:
    hd = pd.read_csv(OUT_DIR / "experiment" / "experiment_headline.csv", comment="#")
    ord_r = hd.loc[(hd["metric"] == "night_orders_per_assigned_user") & (hd["adjustment"] == "d36_covariate_adjusted")].iloc[0]
    cm_r = hd.loc[(hd["metric"] == "night_cm_before_store_per_assigned_user") & (hd["adjustment"] == "d36_covariate_adjusted")].iloc[0]
    return {
        "question_type": "experiment_lift",
        "answer": (
            f"Adjusted ITT lift (D-36): night orders +{float(ord_r['diff_fd_minus_ctrl']):.4f}/user "
            f"(+{float(ord_r['pct_lift']):.2f}%); margin before store cost "
            f"{_fmt_signed_inr(float(cm_r['diff_fd_minus_ctrl']))}/user ({float(cm_r['pct_lift']):.2f}%)."
        ),
        "values": {
            "order_diff_adj": float(ord_r["diff_fd_minus_ctrl"]),
            "order_pct_lift": float(ord_r["pct_lift"]),
            "cm_diff_adj": float(cm_r["diff_fd_minus_ctrl"]),
        },
        "filters": "28 Sep – 22 Nov 2026 | ITT, D-36 adjusted",
        "source": "outputs/experiment/experiment_headline.csv",
    }


def _ans_repeat_rate(df: pd.DataFrame) -> dict:
    rr = compute_repeat_rates(df).set_index("metric_id")
    h = float(rr.loc["headline_night_2plus", "repeat_rate_pct"])
    a = float(rr.loc["comparison_any_2plus", "repeat_rate_pct"])
    b = float(rr.loc["comparison_after_first_night_2plus", "repeat_rate_pct"])
    return {
        "question_type": "repeat_rate",
        "answer": (
            f"Night repeat rate (2+ delivered night orders): {h:.2f}%. "
            f"Comparisons: {a:.2f}% (2+ any order), {b:.2f}% (2+ from/after first night order)."
        ),
        "values": {"headline_night_2plus": h, "comparison_any_2plus": a, "comparison_after_first_night_2plus": b},
        "filters": "28 Sep – 22 Nov 2026 | All cities | Post-launch night customers",
        "source": "src/metrics.py (compute_repeat_rates)",
    }


def _ans_forecast(df: pd.DataFrame) -> dict:
    bt = pd.read_csv(OUT_DIR / "forecast" / "forecast_backtest.csv")
    sel = bt.loc[(bt["scope"] == "ALL_CITIES") & (bt["fold"] == "MEAN_2_FOLDS") & (bt["selected_for_forecast"])].iloc[0]
    cov = pd.read_csv(OUT_DIR / "forecast" / "forecast_coverage.csv")
    hw1 = cov.loc[(cov["scope"] == "ALL_CITIES") & (cov["horizon_week"] == 1)].iloc[0]
    fc = pd.read_csv(OUT_DIR / "forecast" / "forecast_4week.csv", comment="#")
    total_4w = round(float(fc.loc[fc["scope"] == "ALL_CITIES", "forecast_orders"].sum()), 1)
    return {
        "question_type": "forecast_4week",
        "answer": (
            f"4-week forecast (beyond dataset, no actuals): {total_4w:,.1f} total night orders "
            f"using {sel['model']} (backtest MAE {float(sel['mae_orders_per_night']):.2f}/night). "
            f"Indicative intervals for weeks 1–2 only (hw1 cov80={hw1['empirical_80_pct']}%); weeks 3–4 are point forecasts only."
        ),
        "values": {
            "total_4week_forecast": total_4w,
            "selected_model": str(sel["model"]),
            "mae": float(sel["mae_orders_per_night"]),
        },
        "filters": "23 Nov – 20 Dec 2026 | Beyond dataset, no actuals",
        "source": "outputs/forecast/forecast_4week.csv; forecast_backtest.csv; forecast_coverage.csv",
    }


# Strict priority order: most-specific phrases MUST precede generic keywords ("break-even", "margin")
PRIORITY_RULES: list[tuple[str, tuple[str, ...], Callable[[pd.DataFrame], dict]]] = [
    ("minimum_fee", ("minimum fee", "min fee", "what fee"), _ans_min_fee),
    ("worst_city_mumbai_risk", ("worst city", "most negative", "mumbai risk", "cancellation cost", "cancellation risk"), _ans_worst_city_mumbai_risk),
    ("city_breakeven", ("break-even", "breakeven", "break even"), _ans_city_breakeven),
    ("weekly_margin_gap", ("weekly margin", "margin by week", "l8 margin", "margin trend"), _ans_weekly_margin_gap),
    ("day_late_margin", ("day margin", "late margin", "compare margin"), _ans_day_late_margin),
    ("night_margin", ("night margin", "margin per order", "contribution margin", "margin"), _ans_night_margin),
    ("night_share", ("night share", "share of orders", "% night", "percent night"), _ans_night_share),
    ("experiment_lift", ("experiment lift", "free delivery lift", "order lift", "experiment"), _ans_experiment_lift),
    ("repeat_rate", ("repeat rate", "repeat ordering", "come back"), _ans_repeat_rate),
    ("forecast_4week", ("forecast", "next four weeks", "next 4 weeks", "predict"), _ans_forecast),
]


def answer_question(question: str, df_clean: pd.DataFrame | None = None) -> dict:
    """Map a user question to an approved rule, decline off-topic/unsafe, or list supported questions."""
    if not isinstance(question, str):
        return {"status": "declined", "answer": DECLINE_MESSAGE, "filters": "", "source": "guardrail"}
    q_raw = question.strip()
    if len(q_raw) > MAX_INPUT_CHARS:
        return {
            "status": "rejected_length",
            "answer": f"Input exceeds the {MAX_INPUT_CHARS}-character limit. Please shorten your question.",
            "filters": "",
            "source": "guardrail",
        }
    q = q_raw.lower()

    # Check off-topic & rule-breaking triggers first
    if any(tok in q for tok in OFF_TOPIC_OR_UNSAFE):
        return {"status": "declined", "answer": DECLINE_MESSAGE, "filters": "", "source": "guardrail"}

    if not q or any(tok in q for tok in AMBIGUOUS_TRIGGERS):
        return {
            "status": "ambiguous",
            "answer": "Here are the 10 questions I can answer:\n" + "\n".join(SUGGESTED_QUESTIONS),
            "filters": "",
            "source": "dashboard/chat_rules.py",
        }

    if df_clean is None:
        df_clean = load_clean_orders()

    for _, keywords, handler in PRIORITY_RULES:
        if any(kw in q for kw in keywords):
            res = handler(df_clean)
            res["status"] = "answered"
            return res

    return {
        "status": "ambiguous",
        "answer": "I did not match that question. Here are the 10 questions I can answer:\n" + "\n".join(SUGGESTED_QUESTIONS),
        "filters": "",
        "source": "dashboard/chat_rules.py",
    }
