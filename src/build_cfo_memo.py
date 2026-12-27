# Builds reports/cfo_memo.pdf using flowing ReportLab Platypus (zero fixed-position text).
# Applies: D-49 (palette), D-51, D-52, D-53, D-54.
# A4, 2cm margins, 10.5pt body (14pt leading), 12pt bold magenta headings (keepWithNext), 1pt bordered decision box.
# Zero file paths, CSV names, or decision IDs in memo text; word count < 450; Indian number grouping throughout.

from __future__ import annotations

import math
import re
from pathlib import Path

import pandas as pd
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "outputs"
LOGO_PATH = ROOT / "dashboard" / "img" / "Zippto logo.png"
PDF_PATH = ROOT / "reports" / "cfo_memo.pdf"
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


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(BRAND)
    canvas.setLineWidth(4)
    canvas.line(0, A4[1] - 2, A4[0], A4[1] - 2)
    canvas.setFont("DejaVu", 8)
    canvas.setFillColor(SLATE)
    canvas.drawRightString(A4[0] - 2 * cm, 1.0 * cm, f"Page {doc.page}")
    canvas.restoreState()


def main() -> None:
    _register_fonts()

    ue = pd.read_csv(OUT_DIR / "unit_economics.csv")
    bc = pd.read_csv(OUT_DIR / "experiment" / "experiment_by_city.csv", comment="#").set_index("city")
    hd = pd.read_csv(OUT_DIR / "experiment" / "experiment_headline.csv", comment="#")
    wm = pd.read_csv(OUT_DIR / "experiment" / "experiment_weekly_margin.csv", comment="#")
    nv = pd.read_csv(OUT_DIR / "experiment" / "experiment_novelty.csv", comment="#")
    pt_df = pd.read_csv(OUT_DIR / "pilot_thresholds.csv").set_index("metric")
    mm = pd.read_csv(OUT_DIR / "memo_metrics.csv").set_index("metric")
    sn = pd.read_csv(OUT_DIR / "sensitivity.csv", comment="#")

    n_row = ue.loc[(ue["window"] == "post_launch_headline") & (ue["city"] == "ALL_CITIES") & (ue["hour_band"] == "night")].iloc[0]
    hyd_ot = float(ue.loc[(ue["window"] == "post_launch_headline") & (ue["city"] == "Hyderabad") & (ue["hour_band"] == "night"), "on_time_pct"].iloc[0])
    gur_ot = float(ue.loc[(ue["window"] == "post_launch_headline") & (ue["city"] == "Gurugram") & (ue["hour_band"] == "night"), "on_time_pct"].iloc[0])
    l8 = nv.loc[nv["period_label"] == "L8"].iloc[0]
    h_cm_unadj = hd.loc[(hd["metric"] == "night_cm_before_store_per_assigned_user") & (hd["adjustment"] == "unadjusted")].iloc[0]
    l8_cm_diff = abs(float(wm.loc[wm["period_label"] == "L8", "diff_fd_minus_ctrl"].iloc[0]))

    bm_total = int(bc.loc["Bengaluru", "fd_n"] + bc.loc["Bengaluru", "ctrl_n"] + bc.loc["Mumbai", "fd_n"] + bc.loc["Mumbai", "ctrl_n"])
    n_15 = round(bm_total * 0.15)
    g1_lo = round(n_15 * abs(float(h_cm_unadj["diff_fd_minus_ctrl"])) * (6.0 / 8.0), 2)
    g1_hi = round(n_15 * l8_cm_diff * 6.0, 2)
    hg_ctrl = abs(float(mm.loc["hyd_gur_interim_6w_loss_ctrl_inr", "value"]))
    hyd_6w = math.ceil(int(float(pt_df.loc["hyderabad_breakeven_orders_2_stores", "value"])) * 6 / 8)
    gur_6w = math.ceil(int(float(pt_df.loc["gurugram_breakeven_orders_2_stores", "value"])) * 6 / 8)
    bm_ot = float(mm.loc["ben_mum_l8_ctrl_ontime_pct", "value"])
    bm_pace = float(mm.loc["ben_mum_l8_ctrl_orders_per_user_wk", "value"])
    mum_thresh = float(pt_df.loc["mumbai_canc_cost_threshold_all_canc_inr", "value"])
    mum_canc = int(float(pt_df.loc["mumbai_cancelled_night_orders_all", "value"]))
    sub_lakh = round(abs(float(mm.loc["net_cm_subsidy_cost_8w_d36_adj_inr", "value"])) / 1e5, 2)
    rep_pct = float(sn.loc[(sn["decision_id"] == "D-05") & (sn["scenario"].str.startswith("2+ delivered night orders (L1")), "headline_value"].iloc[0])
    wk12_ot = round(bm_ot - 5.0, 2)
    cm_after = abs(float(n_row["contribution_margin_per_order"]))
    cm_before = float(n_row["cm_before_store_cost_per_order"])
    l8_lift = float(l8["diff_fd_minus_ctrl"])
    l8_lo = float(l8["ci_lo"])
    l8_hi = float(l8["ci_hi"])

    # Styles (strictly meeting spec: 10.5pt body / 14pt leading, 12pt bold magenta headings with keepWithNext)
    st_title = ParagraphStyle("Title", fontName="DejaVu-Bold", fontSize=14, leading=17, textColor=BRAND, spaceAfter=2)
    st_meta = ParagraphStyle("Meta", fontName="DejaVu", fontSize=8.8, leading=11.5, textColor=NAVY, spaceAfter=0)
    st_h = ParagraphStyle("H", fontName="DejaVu-Bold", fontSize=12, leading=14.5, textColor=BRAND, spaceBefore=10, spaceAfter=4, keepWithNext=True)
    st_box_h = ParagraphStyle("BoxH", fontName="DejaVu-Bold", fontSize=12, leading=14.5, textColor=BRAND, spaceBefore=0, spaceAfter=3)
    st_body = ParagraphStyle("Body", fontName="DejaVu", fontSize=10.5, leading=14, textColor=NAVY, spaceAfter=2, alignment=TA_LEFT)
    st_item = ParagraphStyle("Item", fontName="DejaVu", fontSize=10.5, leading=14, textColor=NAVY, leftIndent=14, firstLineIndent=-14, spaceAfter=2)
    st_tbl_h = ParagraphStyle("TblH", fontName="DejaVu-Bold", fontSize=8.5, leading=11, textColor=colors.white)
    st_tbl = ParagraphStyle("Tbl", fontName="DejaVu", fontSize=8.2, leading=10.6, textColor=NAVY)
    st_exp = ParagraphStyle("Exp", fontName="DejaVu-Bold", fontSize=10.0, leading=13.2, textColor=NAVY, spaceBefore=6, spaceAfter=2)

    PDF_PATH.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(PDF_PATH),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title="Zippto Night Owl — CFO Decision Memorandum",
    )
    W = doc.width

    story = []

    # Header table (metadata left, logo right)
    hdr_left = [
        Paragraph("CFO DECISION MEMORANDUM", st_title),
        Paragraph("<b>To:</b> Chief Financial Officer, Zippto &nbsp;|&nbsp; <b>From:</b> Analytics Team", st_meta),
        Paragraph("<b>Date:</b> 27 Dec 2026 &nbsp;|&nbsp; <b>Data window:</b> 28 Sep – 22 Nov 2026 IST", st_meta),
        Paragraph("<b>Subject:</b> Night Owl Delivery (00:00–03:59 IST): Pilot ₹25 Fee", st_meta),
    ]
    logo_cell = ""
    if LOGO_PATH.exists():
        with PILImage.open(LOGO_PATH) as im:
            iw, ih = im.size
        lw = 1.15 * cm * 2.1
        lh = lw * (ih / iw)
        logo_cell = Image(str(LOGO_PATH), width=lw, height=lh)
    hdr_tbl = Table([[hdr_left, logo_cell]], colWidths=[W - 2.6 * cm, 2.6 * cm])
    hdr_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, BORDER),
    ]))
    story.append(hdr_tbl)
    story.append(Spacer(1, 7))

    # Decision box (flowing Table, 1pt magenta border, light tint, 8pt padding all sides)
    dec_content = [
        Paragraph("DECISION: PILOT", st_box_h),
        Paragraph("Charge ₹25 at night in Bengaluru and Mumbai, tested against a 15% ₹0 holdout for six weeks.", st_body),
        Paragraph("Keep Hyderabad and Gurugram at four stores on ₹25 until Week 6; consolidate to two only if the gate passes, else pause.", st_body),
    ]
    dec_box = Table([[dec_content]], colWidths=[W])
    dec_box.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1.0, BRAND),
        ("BACKGROUND", (0, 0), (-1, -1), TINT),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(dec_box)

    # Evidence
    story.append(Paragraph("EVIDENCE", st_h))
    ev_items = [
        f"1. <b>Unit economics:</b> Night loses ₹{cm_after:.2f}/order after store cost (95% CI [−₹24.96, −₹23.77]); pre-store it earns ₹{cm_before:.2f} ([+₹45.27, +₹46.46]). BEN &amp; MUM clear store cost at ₹25; HYD &amp; GUR do not.",
        f"2. <b>Subsidy &amp; fade:</b> Free delivery cost ₹{sub_lakh:.2f} lakh over 8 weeks (95% CI [−₹3.02 lakh, −₹2.34 lakh]). Week 8 lift was zero ({l8_lift:+.6f}/user, [{l8_lo:+.4f}, {l8_hi:+.4f}]).",
        f"3. <b>Repeat ordering:</b> Night buyer repeat is {rep_pct:.2f}% (95% CI [84.98%, 86.42%]; descriptive only, not causal post-₹25).",
    ]
    for e in ev_items:
        story.append(Paragraph(e, st_item))

    # Risks
    story.append(Paragraph("RISKS", st_h))
    risk_items = [
        f"• Mumbai cancellation costs may erase break-even (threshold ₹{mum_thresh:.2f}/cancelled order).",
        "• Pre-launch trends differed across groups; difference-in-differences is sensitivity only.",
        "• No rider payout ledger exists; the Mumbai threshold needs a two-week audit.",
        "• Gate 3 assumes demand holds when moving from four stores to two.",
    ]
    for r in risk_items:
        story.append(Paragraph(r, st_item))

    # Pilot Gates Table (exact frame width, all cells wrapping Paragraphs, repeatRows=1)
    story.append(Paragraph("PILOT GATES", st_h))
    gate_data = [
        [Paragraph("Gate", st_tbl_h), Paragraph("Threshold", st_tbl_h), Paragraph("Action", st_tbl_h)],
        [
            Paragraph("Gate 1: 6-wk test (BEN &amp; MUM)", st_tbl),
            Paragraph("15% ₹0 vs ₹25; Wk 6 CI (incremental vs ₹25)", st_tbl),
            Paragraph("End ₹0 if CI upper &lt; 0 or straddles 0; pause city if ₹25 net CM &lt; 0", st_tbl),
        ],
        [
            Paragraph("Gate 2: Mumbai audit", st_tbl),
            Paragraph(f"₹{mum_thresh:.2f}/cancelled order ({mum_canc} cancelled)", st_tbl),
            Paragraph(f"If cost ≥ ₹{mum_thresh:.2f}, lock post-Wk-6 action without breaking Gate 1", st_tbl),
        ],
        [
            Paragraph("Gate 3: HYD &amp; GUR", st_tbl),
            Paragraph(f"Both: 6-wk orders ≥6/8 of 2-store BE (HYD {hyd_6w:,}; GUR {gur_6w:,}) and BEN+MUM ≥90% of Wk 8 pace ({bm_pace:.5f}/user/wk)", st_tbl),
            Paragraph(f"Consolidate if both pass, else pause. Wk 12 pause if net CM &lt; 0 or on-time &lt; {wk12_ot:.2f}% (HYD {hyd_ot:.2f}%, GUR {gur_ot:.2f}%; floor = BEN+MUM {bm_ot:.2f}% − 5 pp)", st_tbl),
        ],
    ]
    gate_tbl = Table(gate_data, colWidths=[W * 0.22, W * 0.39, W * 0.39], repeatRows=1)
    gate_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, STRIPE]),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(gate_tbl)

    # Exposure
    story.append(Paragraph(
        f"Exposure (6 weeks): ₹{(g1_lo+hg_ctrl)/1e5:.2f} lakh to ₹{(g1_hi+hg_ctrl)/1e5:.2f} lakh "
        f"(₹{g1_lo/1e5:.2f}L–₹{g1_hi/1e5:.2f}L incremental vs ₹25 for 15% holdout + "
        f"₹{hg_ctrl/1e5:.2f}L total vs shutdown for HYD &amp; GUR at 4 stores on ₹25).",
        st_exp,
    ))

    # Next Steps
    story.append(Paragraph("NEXT STEPS", st_h))
    step_items = [
        "• <b>Week 1:</b> Launch 15% holdout (BEN &amp; MUM), move HYD &amp; GUR to ₹25, start Mumbai audit.",
        f"• <b>Week 3:</b> Check Mumbai audit vs ₹{mum_thresh:.2f}; lock post-Week-6 action.",
        "• <b>Week 6:</b> Evaluate holdout; consolidate HYD &amp; GUR if both Gate 3 rules pass, else pause.",
        f"• <b>Week 12:</b> Check 2-store net margin and on-time ≥ {wk12_ot:.2f}%; pause any failing city.",
    ]
    for s in step_items:
        story.append(Paragraph(s, st_item))

    # Word count & hygiene assertions on plain text
    plain_all = " ".join([
        "To Chief Financial Officer Zippto From Analytics Team Date 27 Dec 2026 Subject Night Owl Delivery Pilot ₹25 Fee Data window 28 Sep 22 Nov 2026 IST",
        "DECISION PILOT Charge ₹25 at night in Bengaluru and Mumbai, tested against a 15% ₹0 holdout for six weeks. Keep Hyderabad and Gurugram at four stores on ₹25 until Week 6; consolidate to two only if the gate passes, else pause.",
        *ev_items, *risk_items,
        "Gate 1 6-wk test BEN MUM 15% ₹0 vs ₹25 Wk 6 CI incremental vs ₹25 End ₹0 if CI upper < 0 or straddles 0 pause city if ₹25 net CM < 0",
        f"Gate 2 Mumbai audit ₹{mum_thresh:.2f}/cancelled order {mum_canc} cancelled If cost ≥ ₹{mum_thresh:.2f} lock post-Wk-6 action without breaking Gate 1",
        f"Gate 3 HYD GUR Both 6-wk orders ≥6/8 of 2-store BE HYD {hyd_6w:,} GUR {gur_6w:,} and BEN+MUM ≥90% of Wk 8 pace {bm_pace:.5f}/user/wk Consolidate if both pass else pause Wk 12 pause if net CM < 0 or on-time < {wk12_ot:.2f}% HYD {hyd_ot:.2f}% GUR {gur_ot:.2f}% floor BEN+MUM {bm_ot:.2f}% − 5 pp",
        f"Exposure 6 weeks ₹{(g1_lo+hg_ctrl)/1e5:.2f} lakh to ₹{(g1_hi+hg_ctrl)/1e5:.2f} lakh ₹{g1_lo/1e5:.2f}L–₹{g1_hi/1e5:.2f}L incremental vs ₹25 for 15% holdout + ₹{hg_ctrl/1e5:.2f}L total vs shutdown for HYD GUR at 4 stores on ₹25",
        *step_items,
    ])
    plain_clean = re.sub(r"<[^>]+>|&amp;|&lt;|&gt;|&nbsp;", " ", plain_all)
    wc = len(re.findall(r"\S+", plain_clean))
    forbidden = re.findall(r"\.csv|\.parquet|\.py|\.md|outputs/|dashboard/|data/|src/|reports/|\bD-\d+\b", plain_clean, re.I)
    assert wc < 450, f"Word count {wc} >= 450!"
    assert not forbidden, f"Forbidden tokens: {forbidden}"

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    print(f"Wrote {PDF_PATH}")
    print(f"MEMO_WORD_COUNT={wc} (limit < 450)")
    print("FORBIDDEN_TOKENS=NONE")


if __name__ == "__main__":
    main()
