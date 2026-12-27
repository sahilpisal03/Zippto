# Builds reports/report.pdf using flowing ReportLab Platypus (separate from cfo_memo.pdf).
# Applies: D-40, D-42 to D-54; exact 10-section order, 2cm margins, 10pt body / 14pt leading, 12pt bold magenta headings.
# Every table cell is a wrapping Paragraph with shaded repeating headers; figures scale to frame width with captions below.
# Indian number grouping throughout; page numbers at the bottom of every page.

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "outputs"
FIG_DIR = OUT_DIR / "figures"
DASH_SHOT = ROOT / "docs" / "screenshots" / "image.png"
FORECAST_PNG = Path(r"C:\Users\WELCOME\.gemini\antigravity\brain\0d39a9c8-5264-4448-9270-e853e0ff3a8a\scratch\forecast_all_cities.png")
LOGO_PATH = ROOT / "dashboard" / "img" / "Zippto logo.png"
PDF_PATH = ROOT / "reports" / "report.pdf"
FONT_DIR = ROOT / ".venv" / "Lib" / "site-packages" / "matplotlib" / "mpl-data" / "fonts" / "ttf"

BRAND = colors.HexColor("#B8004C")
NAVY = colors.HexColor("#1E293B")
SLATE = colors.HexColor("#475569")
TINT = colors.HexColor("#FDF8FA")
STRIPE = colors.HexColor("#F8FAFC")
BORDER = colors.HexColor("#CBD5E1")


def _register_fonts() -> None:
    pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Italic", str(FONT_DIR / "DejaVuSans-Oblique.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-BoldItalic", str(FONT_DIR / "DejaVuSans-BoldOblique.ttf")))
    pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu-Italic", boldItalic="DejaVu-BoldItalic")


def _inr_ind(val: float, dec: int = 2, signed: bool = False) -> str:
    sign = ""
    if val < 0:
        sign = "−"
    elif signed and val > 0:
        sign = "+"
    s = f"{abs(val):.{dec}f}"
    whole, *rest = s.split(".")
    frac = "." + rest[0] if rest else ""
    if len(whole) > 3:
        last3, head = whole[-3:], whole[:-3]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + last3
    return f"{sign}₹{whole}{frac}"


def _esc(s: object) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _scaled_image(path: Path, max_w: float, max_h: float) -> Image:
    with PILImage.open(path) as im:
        iw, ih = im.size
    scale = min(max_w / iw, max_h / ih)
    return Image(str(path), width=iw * scale, height=ih * scale)


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(BRAND)
    canvas.setLineWidth(3)
    canvas.line(0, A4[1] - 1.5, A4[0], A4[1] - 1.5)
    canvas.setFont("DejaVu", 8)
    canvas.setFillColor(SLATE)
    canvas.drawString(2 * cm, 1.0 * cm, "Zippto Night Owl Analysis — Technical Report")
    canvas.drawRightString(A4[0] - 2 * cm, 1.0 * cm, f"Page {doc.page}")
    canvas.restoreState()


def _mk_table(headers: list[str], rows: list[list[str]], col_widths: list[float], st_h: ParagraphStyle, st_c: ParagraphStyle, header_bg=NAVY) -> Table:
    data = [[Paragraph(_esc(h), st_h) for h in headers]]
    for r in rows:
        data.append([Paragraph(_esc(c), st_c) for c in r])
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, STRIPE]),
        ("GRID", (0, 0), (-1, -1), 0.45, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]))
    return t


def main() -> None:
    _register_fonts()

    dq = pd.read_csv(OUT_DIR / "data_quality.csv")
    ans = pd.read_csv(OUT_DIR / "answers.csv")
    ue = pd.read_csv(OUT_DIR / "unit_economics.csv")
    srm = pd.read_csv(OUT_DIR / "experiment" / "experiment_srm.csv", comment="#").iloc[0]
    hd = pd.read_csv(OUT_DIR / "experiment" / "experiment_headline.csv", comment="#")
    conv = pd.read_csv(OUT_DIR / "experiment" / "experiment_conversion.csv", comment="#")
    sp = pd.read_csv(OUT_DIR / "experiment" / "experiment_spillover.csv", comment="#")
    nv = pd.read_csv(OUT_DIR / "experiment" / "experiment_novelty.csv", comment="#")
    wm = pd.read_csv(OUT_DIR / "experiment" / "experiment_weekly_margin.csv", comment="#")
    bc = pd.read_csv(OUT_DIR / "experiment" / "experiment_by_city.csv", comment="#").set_index("city")
    pt_df = pd.read_csv(OUT_DIR / "pilot_thresholds.csv").set_index("metric")
    mm = pd.read_csv(OUT_DIR / "memo_metrics.csv").set_index("metric")
    sens = pd.read_csv(OUT_DIR / "sensitivity.csv", comment="#")
    bt = pd.read_csv(OUT_DIR / "forecast" / "forecast_backtest.csv")
    cov = pd.read_csv(OUT_DIR / "forecast" / "forecast_coverage.csv")

    st_title = ParagraphStyle("Title", fontName="DejaVu-Bold", fontSize=16, leading=20, textColor=BRAND, spaceAfter=4)
    st_h = ParagraphStyle("H", fontName="DejaVu-Bold", fontSize=12, leading=15, textColor=BRAND, spaceBefore=10, spaceAfter=4, keepWithNext=True)
    st_sub = ParagraphStyle("Sub", fontName="DejaVu-Bold", fontSize=10, leading=13, textColor=NAVY, spaceBefore=8, spaceAfter=3, keepWithNext=True)
    st_body = ParagraphStyle("Body", fontName="DejaVu", fontSize=10, leading=14, textColor=NAVY, spaceAfter=4)
    st_item = ParagraphStyle("Item", fontName="DejaVu", fontSize=10, leading=14, textColor=NAVY, leftIndent=14, firstLineIndent=-14, spaceAfter=2.5)
    st_cap = ParagraphStyle("Cap", fontName="DejaVu-Italic", fontSize=8.0, leading=10.5, textColor=SLATE, spaceBefore=3, spaceAfter=6)
    st_th = ParagraphStyle("TH", fontName="DejaVu-Bold", fontSize=7.4, leading=9.5, textColor=colors.white)
    st_tc = ParagraphStyle("TC", fontName="DejaVu", fontSize=7.1, leading=9.2, textColor=NAVY)
    st_tc_sm = ParagraphStyle("TCS", fontName="DejaVu", fontSize=6.6, leading=8.5, textColor=NAVY)

    PDF_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(PDF_PATH), pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
        title="Zippto Night Owl — Technical Report",
    )
    W = doc.width
    story = []

    # ---- SECTION 1 ----
    story.append(Paragraph("Zippto Night Owl Delivery — Technical Analysis Report", st_title))
    story.append(Paragraph("Data window: P1–P8 (3 Aug – 27 Sep 2026 IST) pre-launch; L1–L8 (28 Sep – 22 Nov 2026 IST) post-launch. Separate from the one-page CFO memo.", st_cap))
    story.append(Paragraph("1. Question and Definitions", st_h))
    story.append(Paragraph(
        "Zippto launched midnight-to-4 AM IST delivery across four cities on 28 Sep 2026 with a free-delivery experiment. "
        "This report answers whether night orders are margin-positive, whether free delivery builds repeat ordering, and defines the pilot recommendation.",
        st_body,
    ))
    defs = [
        ["Timezone & Periods", "All timestamps converted to IST before deduplication. Pre-launch: P1–P8 (3 Aug–27 Sep 2026). Post-launch: L1–L8 (28 Sep–22 Nov 2026)."],
        ["Hour Bands", "Night: 00:00–03:59 IST; Day: 06:00–21:59 IST; Late: 22:00–23:59 IST. Hours 04:00–05:59 IST are closed (zero orders)."],
        ["GMV & Net Revenue", "GMV is gross order value before discount and fee. Net revenue = 0.22 × (GMV − discount) + delivery fee − refund reversal."],
        ["Refunds", "Refund rows (suffixed −R) link to original orders by stripping −R and are never counted as orders. Reversal = 0.22 × refunded GMV."],
        ["Contribution Margin", "Net revenue − rider cost (₹58 night, ₹42 late, ₹34 day) − packaging (₹7) − allocated night store cost (₹2,300/store-night)."],
        ["On-Time %", "Delivered minutes ≤ promised minutes (delivered orders only). Night: 15-min promise; Day & Late: 10-min promise. Clock start undocumented."],
        ["Experiment Unit", "Intention-to-treat (ITT) on all 42,000 assigned customers (21,098 free delivery vs 20,902 control). Fixed store cost excluded from group comparisons."],
        ["Break-Even Rule", "Integer break-even = ceil(cost / margin). Gap = break-even − actual (negative = surplus above break-even; positive = shortfall)."],
        ["Cities & Stores", "Bengaluru, Mumbai, Hyderabad, Gurugram — 4 night-enabled stores per city (16 total × 56 nights = ₹20,60,800 fixed cost)."],
    ]
    story.append(_mk_table(["Term", "Exact Definition"], defs, [W * 0.25, W * 0.75], st_th, st_tc))
    story.append(PageBreak())

    # ---- SECTION 2 ----
    story.append(Paragraph("2. Data Audit and Cleaning", st_h))
    story.append(Paragraph(
        "Source files in data/raw/ were loaded strictly as text, audited, and cleaned in the locked 8-step sequence. "
        "Every step reconciles counts before and after in outputs/data_quality.csv.",
        st_body,
    ))
    dq_rows = [
        [r["step"], r["issue"], f"{int(r['rows_before']):,}", f"{int(r['rows_affected']):,}", f"{int(r['rows_after']):,}"]
        for _, r in dq.iterrows()
    ]
    story.append(_mk_table(["Step", "Issue / File", "Before", "Affected", "After"], dq_rows, [W * 0.24, W * 0.40, W * 0.12, W * 0.12, W * 0.12], st_th, st_tc_sm))
    story.append(Spacer(1, 10))
    story.append(_scaled_image(FIG_DIR / "01_hour_by_source_before_after_utc.png", W, 3.0 * 72))
    story.append(Paragraph("Figure 2.1. Order hour distribution by source system before and after converting UTC markers (+05:30) to IST.", st_cap))
    story.append(Paragraph("Key checks: 0 test customer IDs remaining; 3,685 duplicate rows removed (3,562 orders + 123 −R refunds); 10,005 unique refunds matched 100% (0 unmatched); 97,912 city spelling variants standardised (0 mismatches vs stores.csv).", st_body))
    story.append(PageBreak())

    # ---- SECTION 3 ----
    story.append(Paragraph("3. The 12 Business Questions (DuckDB SQL)", st_h))
    story.append(Paragraph(
        "Each business question is answered by one standalone SQL file in sql/ executed via DuckDB (src/run_queries.py). "
        "Q12 asserts bidirectional equality against outputs/experiment/experiment_headline.csv.",
        st_body,
    ))
    q_rows = [[r["question_id"], r["sql_file"], r["question"], r["answer"], r["verification_status"]] for _, r in ans.iterrows()]
    story.append(_mk_table(["ID", "SQL File", "Question", "Answer", "Check"], q_rows, [W * 0.06, W * 0.13, W * 0.30, W * 0.40, W * 0.11], st_th, st_tc_sm))
    story.append(PageBreak())

    # ---- SECTION 4 ----
    story.append(Paragraph("4. Unit Economics by Band and City (L1–L8)", st_h))
    story.append(Paragraph(
        "Post-launch (28 Sep – 22 Nov 2026 IST) contribution margin per delivered order, net of goods margin (22%), delivery fee, "
        "refund reversal, rider cost, packaging, and allocated fixed night store cost (₹20,60,800 total; 0 empty store-nights).",
        st_body,
    ))
    ue_hl = ue.loc[(ue["window"] == "post_launch_headline") & (ue["hour_band"].isin(["night", "day", "late"]))]
    ue_rows = [
        [r["city"], str(r["hour_band"]).title(), f"{int(r['delivered_orders']):,}", _inr_ind(float(r["aov_inr"])),
         _inr_ind(float(r["cm_before_store_cost_per_order"]), signed=True), _inr_ind(float(r["night_store_cost_per_order"])),
         _inr_ind(float(r["contribution_margin_per_order"]), signed=True), _inr_ind(float(r["total_contribution_margin_inr"]), signed=True),
         f"{float(r['on_time_pct']):.2f}%"]
        for _, r in ue_hl.iterrows()
    ]
    story.append(_mk_table(
        ["City", "Band", "Orders", "AOV", "CM Pre", "Store", "CM/Ord", "Total CM", "On-time"],
        ue_rows, [W * 0.13, W * 0.08, W * 0.10, W * 0.10, W * 0.10, W * 0.10, W * 0.10, W * 0.19, W * 0.10],
        st_th, st_tc_sm,
    ))
    story.append(Spacer(1, 10))
    story.append(_scaled_image(FIG_DIR / "08_clean_margin_by_city.png", W, 3.3 * 72))
    story.append(Paragraph("Figure 4.1. Post-launch (L1–L8) night contribution margin per order by city before and after fixed store cost.", st_cap))
    story.append(PageBreak())

    # ---- SECTION 5 ----
    story.append(Paragraph("5. Experiment Readout (L1–L8, ITT)", st_h))
    story.append(Paragraph(
        f"Randomisation check: no sample ratio mismatch (21,098 free delivery vs 20,902 control; chi² = {float(srm['chi2_stat']):.3f}, p = {float(srm['p_value']):.4f}). "
        "Headline estimates adjust for pre-launch order share and signup timing (D-36), with bootstrap 95% CIs (5,000 resamples, seed 42) and Holm correction within each family.",
        st_body,
    ))
    exp_rows = []
    for _, r in hd.iterrows():
        exp_rows.append([r["metric"], r["adjustment"], f"{float(r['diff_fd_minus_ctrl']):+.4f}", f"{float(r['pct_lift']):+.2f}%", f"[{float(r['ci_lo']):+.4f}, {float(r['ci_hi']):+.4f}]", f"{float(r['p_value_holm']):.4f}"])
    for _, r in conv.iterrows():
        ph = f"{float(r['p_value_holm']):.4f}" if pd.notna(r["p_value_holm"]) else "n/a"
        exp_rows.append([r["metric"], "z-test", f"{float(r['diff_fd_minus_ctrl'])*100:+.2f} pp", "—", f"[{float(r['ci_lo'])*100:+.2f}, {float(r['ci_hi'])*100:+.2f}] pp", ph])
    for _, r in sp.iterrows():
        exp_rows.append([r["metric"], "spillover", f"{float(r['diff_fd_minus_ctrl']):+.4f}", "—", f"[{float(r['ci_lo']):+.4f}, {float(r['ci_hi']):+.4f}]", f"{float(r['p_value_holm']):.4f}"])
    story.append(_mk_table(["Metric", "Basis", "Diff (FD−Ctrl)", "Lift", "95% CI", "p (Holm)"], exp_rows, [W * 0.32, W * 0.17, W * 0.12, W * 0.09, W * 0.21, W * 0.09], st_th, st_tc_sm))

    story.append(Paragraph("Weekly Novelty Curve — Night Orders/User & Margin Gap Before Store Cost (L1–L8)", st_sub))
    nv_w = nv.loc[nv["row_type"] == "weekly_lift"].reset_index(drop=True)
    wk_rows = [
        [nv_w.iloc[i]["period_label"], f"{float(nv_w.iloc[i]['diff_fd_minus_ctrl']):+.5f}",
         f"[{float(nv_w.iloc[i]['ci_lo']):+.5f}, {float(nv_w.iloc[i]['ci_hi']):+.5f}]", f"{float(nv_w.iloc[i]['p_value']):.4f}",
         _inr_ind(float(wm.iloc[i]["diff_fd_minus_ctrl"]), signed=True),
         f"[{_inr_ind(float(wm.iloc[i]['ci_lo']), signed=True)}, {_inr_ind(float(wm.iloc[i]['ci_hi']), signed=True)}]"]
        for i in range(len(nv_w))
    ]
    story.append(_mk_table(["Week", "Order Lift", "Order 95% CI", "p-val", "CM Gap/User", "CM Gap 95% CI"], wk_rows, [W * 0.09, W * 0.14, W * 0.23, W * 0.10, W * 0.15, W * 0.29], st_th, st_tc_sm))
    story.append(PageBreak())

    # ---- SECTION 6 ----
    story.append(Paragraph("6. Validation and Sensitivity", st_h))
    story.append(Paragraph(
        "All 8 SQL-vs-Python reconciliation checks passed within ±₹0.01 / ±0.0001 orders. "
        "The exact 3-term weekly margin decomposition identity passed all 8 weeks (max residual ₹0.000001). "
        "All 1,253 cancelled night orders carry a rider_id (237 unique riders).",
        st_body,
    ))
    sn_sub = sens.loc[sens["metric_type"] == "night_margin_breakeven_and_d45"]
    s_rows = [
        [r["decision_id"], str(r["scenario"]), _inr_ind(float(r["headline_value"]), signed=True),
         _inr_ind(float(r["total_night_cm_inr"]), signed=True), _inr_ind(float(r["d45_exp_diff_per_user"]), signed=True),
         f"{int(r['ben_ctrl_gap_to_be']):+d}", f"{int(r['mum_ctrl_gap_to_be']):+d}",
         f"{int(r['hyd_ctrl_gap_to_be']):+d}", f"{int(r['gur_ctrl_gap_to_be']):+d}"]
        for _, r in sn_sub.iterrows()
    ]
    story.append(_mk_table(
        ["ID", "Scenario", "CM/Ord", "Total CM", "D-45", "BEN", "MUM", "HYD", "GUR"],
        s_rows, [W * 0.10, W * 0.30, W * 0.10, W * 0.15, W * 0.09, W * 0.065, W * 0.065, W * 0.065, W * 0.065],
        st_th, st_tc_sm,
    ))
    story.append(Spacer(1, 10))
    story.append(_scaled_image(FIG_DIR / "10_clean_ontime_by_promise.png", W, 3.0 * 72))
    story.append(Paragraph("Figure 6.1. On-time delivery % grouped by promised minutes (15-min night vs 10-min day/late).", st_cap))
    story.append(Paragraph("Night repeat-rate definitions (D-05): 2+ delivered night orders = 85.72% (FD 88.11% vs Ctrl 83.26%); 2+ any order = 97.97%; 2+ from/after first night order (incl. first) = 94.77%.", st_body))
    story.append(PageBreak())

    # ---- SECTION 7 ----
    story.append(Paragraph("7. Forecast and Its Coverage (Beyond Dataset)", st_h))
    story.append(Paragraph(
        "Forecast window 23 Nov – 20 Dec 2026 IST (28 nights) is BEYOND THE DATASET (no actuals after 22 Nov 2026). "
        "Eight weeks of night history is short relative to a 4-week horizon. Empirical intervals are reported for Weeks 1–2 only (n=14 residuals each); Weeks 3–4 are point forecasts only.",
        st_body,
    ))
    bt_m = bt.loc[bt["fold"] == "MEAN_2_FOLDS"]
    bt_rows = [[r["scope"], r["model"], f"{float(r['mae_orders_per_night']):.2f}", f"{float(r['rmse_orders_per_night']):.2f}", "Yes" if r["selected_for_forecast"] else "No"] for _, r in bt_m.iterrows()]
    story.append(_mk_table(["Scope", "Model", "Mean MAE", "Mean RMSE", "Selected"], bt_rows, [W * 0.18, W * 0.36, W * 0.16, W * 0.16, W * 0.14], st_th, st_tc_sm))
    story.append(Spacer(1, 8))
    cov_all = cov.loc[cov["scope"] == "ALL_CITIES"]
    cov_rows = [
        [f"Week {int(r['horizon_week'])}", str(int(r["n_residuals"])),
         f"{r['empirical_80_pct']}%" if pd.notna(r["empirical_80_pct"]) else "—",
         f"{r['width_80']}" if pd.notna(r["width_80"]) else "—",
         f"{r['empirical_95_pct']}%" if pd.notna(r["empirical_95_pct"]) else "—",
         f"{r['width_95']}" if pd.notna(r["width_95"]) else "—",
         r["interval_status"]]
        for _, r in cov_all.iterrows()
    ]
    story.append(_mk_table(["Horizon", "n", "Emp 80%", "Width 80", "Emp 95%", "Width 95", "Status"], cov_rows, [W * 0.11, W * 0.08, W * 0.13, W * 0.13, W * 0.13, W * 0.13, W * 0.29], st_th, st_tc_sm))
    story.append(Spacer(1, 10))
    if FORECAST_PNG.exists():
        story.append(_scaled_image(FORECAST_PNG, W, 2.8 * 72))
        story.append(Paragraph("Figure 7.1. ALL_CITIES 28-night seasonal_naive forecast (23 Nov – 20 Dec 2026 IST, beyond dataset, no actuals).", st_cap))
    story.append(PageBreak())

    # ---- SECTION 8 ----
    story.append(Paragraph("8. Dashboard and Rule-Based Chatbot", st_h))
    story.append(Paragraph(
        "The live Streamlit dashboard (dashboard/app.py) serves eight pages built on shared metric logic in src/metrics.py "
        "with a brand-derived WCAG AA palette (#B8004C on #FDF8FA/#FFFFFF): Answer, Economics, Experiment, Compare, Forecast, Simulator, Ask the Data, and Method.",
        st_body,
    ))
    story.append(_scaled_image(DASH_SHOT, W, 4.1 * 72))
    story.append(Paragraph("Figure 8.1. Screenshot of the Zippto Night Owl dashboard (embedded from docs/screenshots/image.png).", st_cap))
    story.append(Paragraph("Ask the Data — rule-based chatbot (no AI model, no API key, no network calls):", st_sub))
    for bullet in [
        "• Maps user prompts (≤300 characters) to 10 approved priority-ordered rules in dashboard/chat_rules.py.",
        "• Calls live functions (src/metrics.py, dashboard/simulator.py) or fixed outputs/ files; never executes user text or builds file paths.",
        "• Verified by src/test_chatbot.py: 20/20 tests PASS (10 parity checks incl. independent Parquet minimum-fee check, 5 off-topic declines, 3 safety tests, 2 ambiguous inputs).",
        "• Verified by src/test_dashboard.py: all 8 pages render cleanly via headless AppTest and match outputs/metrics_summary.csv.",
    ]:
        story.append(Paragraph(bullet, st_item))
    story.append(PageBreak())

    # ---- SECTION 9 ----
    story.append(Paragraph("9. Pilot Design and Limits", st_h))
    bm_total = int(bc.loc["Bengaluru", "fd_n"] + bc.loc["Bengaluru", "ctrl_n"] + bc.loc["Mumbai", "fd_n"] + bc.loc["Mumbai", "ctrl_n"])
    n_15 = round(bm_total * 0.15)
    h_cm_unadj = abs(float(hd.loc[(hd["metric"] == "night_cm_before_store_per_assigned_user") & (hd["adjustment"] == "unadjusted"), "diff_fd_minus_ctrl"].iloc[0]))
    l8_cm_diff = abs(float(wm.loc[wm["period_label"] == "L8", "diff_fd_minus_ctrl"].iloc[0]))
    g1_lo = round(n_15 * h_cm_unadj * (6.0 / 8.0), 2)
    g1_hi = round(n_15 * l8_cm_diff * 6.0, 2)
    hg_ctrl = abs(float(mm.loc["hyd_gur_interim_6w_loss_ctrl_inr", "value"]))
    hyd_be2 = int(float(pt_df.loc["hyderabad_breakeven_orders_2_stores", "value"]))
    gur_be2 = int(float(pt_df.loc["gurugram_breakeven_orders_2_stores", "value"]))
    g_rows = [
        ["Gate 1: Six-week holdout", "Bengaluru & Mumbai; 15% ₹0 vs ₹25 (4,052 users from 27,015 total). Single Week 6 CI check on incremental CM.", f"6-wk exposure: {_inr_ind(g1_lo)} (L1–L8 avg) to {_inr_ind(g1_hi)} (L8 run-rate), incremental vs ₹25."],
        ["Gate 2: Mumbai payout audit", "No rider payout ledger exists in data/raw/. 2-week prospective Ops & Finance audit (done Week 3). Single threshold ₹36.51.", "₹13,836.76 / 379 cancelled orders (159 ctrl + 220 FD). Stress gap at ₹65 = +193 orders below BE."],
        ["Gate 3: HYD & GUR consolidation", f"Consolidate to 2 stores only if BOTH 6-wk orders ≥ 6/8 of 2-store BE (HYD {math.ceil(hyd_be2*6/8):,}; GUR {math.ceil(gur_be2*6/8):,}) AND BEN+MUM ≥90% of Wk 8 pace (0.08756).", f"Interim 4-store ₹25 loss (6 wks): {_inr_ind(hg_ctrl)} (total vs shutdown). Wk 12 on-time floor: 74.59%."],
    ]
    story.append(_mk_table(["Gate", "Design & Rule", "Key Numbers & Basis"], g_rows, [W * 0.23, W * 0.41, W * 0.36], st_th, st_tc))
    story.append(Spacer(1, 10))
    note_box = Table([[Paragraph(
        "<b>On-time floor note (D-54):</b> The Week 12 on-time floor (74.59%) is derived from the Bengaluru and Mumbai L8 control night on-time baseline (79.59% − 5 pp), "
        "not from Hyderabad (80.08% L1–L8) or Gurugram (79.92% L1–L8). Gate 3 assumes demand holds when moving from four stores to two.",
        ParagraphStyle("Note", fontName="DejaVu", fontSize=9.2, leading=12.6, textColor=NAVY),
    )]], colWidths=[W])
    note_box.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1.0, BRAND),
        ("BACKGROUND", (0, 0), (-1, -1), TINT),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(note_box)
    story.append(Paragraph("Principal Analytical Limits", st_sub))
    for lim in [
        "• Detectable pre-trends (P1–P8 slopes: orders p = 0.0311, GMV p = 0.0190) violate parallel trends; DiD is sensitivity only.",
        "• Adjusted pre-launch GMV was ₹35.26 lower in free delivery (p = 0.0292).",
        "• No rider payout ledger exists in data/raw/, so cancellation payout costs cannot be verified retrospectively.",
        "• delivered_minutes clock start is undocumented in DATA_README.md, affecting all on-time % comparisons.",
        "• Eight weeks of night history is short for a 4-week forecast; intervals are indicative for Weeks 1–2 only.",
        f"• Combined 6-week pilot exposure (15% holdout + HYD/GUR interim 4 stores at ₹25): {_inr_ind(g1_lo+hg_ctrl)} to {_inr_ind(g1_hi+hg_ctrl)}.",
    ]:
        story.append(Paragraph(lim, st_item))
    story.append(PageBreak())

    # ---- SECTION 10 ----
    story.append(Paragraph("10. AI Use and Errors Found (from docs/ai_log.md)", st_h))
    story.append(Paragraph(
        "Every use of AI assistance was logged in docs/ai_log.md with its verification method and any error caught. "
        "All real code bugs and prose estimation errors discovered during audit are summarised below.",
        st_body,
    ))
    ai_rows = [
        ["Checkpoint 1", "src/audit.py", "Real bug caught: Matched REFUNDED rows on exact order_id (0/10,128 matched). Fixed to strip −R suffix (10,128/10,128 matched; SHA-256 identical)."],
        ["Checkpoint 2", "src/clean.py", "Reproducible across two runs; EGM goldfish review did not run (logged explicitly)."],
        ["Stage 3 prep", "EGM reviews", "Fresh-context EGM flagged 4 blockers (missing docs/WORKFLOW.md path, D-07 dedup wording, margin reversal formula, default unit-economics window)."],
        ["Stage 5 fix", "src/validate.py", "Real bug caught: D-14b reused D-14a assuming +360 min left zero night refunds — missing 1,459 evening day refunds shifting INTO 00–03 IST. Fixed and re-verified."],
        ["Stage 7a thresholds", "src/pilot_thresholds.py", "Prose typo caught: Earlier reply typed 159/4,060 (₹39.38); code used true n_ctrl_del=4,067 (₹39.44). Later unified onto single all-cancelled threshold ₹36.51 and +193 gap."],
        ["Stage 7b chatbot", "src/test_chatbot.py", "Prose estimate caught: Earlier table wrote ₹20.47 minimum fee before code ran. Independent Parquet check confirms ₹36.10 control / ₹35.94 blended."],
    ]
    story.append(_mk_table(["Stage", "Component", "Verification & Error Found"], ai_rows, [W * 0.18, W * 0.21, W * 0.61], st_th, st_tc))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    print(f"Wrote {PDF_PATH}")


if __name__ == "__main__":
    main()
