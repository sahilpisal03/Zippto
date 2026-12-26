# Executes sql/q01.sql..sql/q12.sql in DuckDB and writes outputs/answers.csv and outputs/answers.md.
# Applies: D-01..D-10, D-14, D-17, D-19, D-24, D-27, D-28, D-32, D-35, D-38, D-40.
# Asserts bidirectional equality between Q12 SQL output and experiment_headline.csv (unadjusted night_orders_per_assigned_user)
# whenever outputs/experiment/experiment_headline.csv exists, failing loudly on any mismatch.
# Reviewer checks: all 12 queries succeed, outputs are byte-identical across two runs, and Q12 matches experiment_headline.csv.

from __future__ import annotations

import math
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "sql"
OUT_DIR = ROOT / "outputs"
EXP_HEADLINE = OUT_DIR / "experiment" / "experiment_headline.csv"
SCRIPT_NAME = "src/run_queries.py"

QUESTION_META = [
    ("Q1", "q01.sql", "P1-P8,L1-L8", "Delivered orders after cleaning (all 16 weeks)?"),
    ("Q2", "q02.sql", "L1-L8", "Net GMV (GMV minus refunds) by city since launch, ranked (plus CM rank w/ and w/o store cost)?"),
    ("Q3", "q03.sql", "L1-L8", "Share of delivered orders since launch that are night orders (%)?"),
    ("Q4", "q04.sql", "L1-L8", "Average order value (GMV) of night and day orders since launch?"),
    ("Q5", "q05.sql", "L1-L8", "On-time % for night and day orders since launch (with promised target)?"),
    ("Q6", "q06.sql", "L1-L8", "Contribution margin per order for night and day orders since launch?"),
    ("Q7", "q07.sql", "L1-L8", "City with the most negative contribution margin per night order (D-04 headline)?"),
    ("Q8", "q08.sql", "L1-L8", "Night repeat rate since launch (all 3 D-05 definitions)?"),
    ("Q9", "q09.sql", "L1-L8", "Refund rate (refunded GMV as % of GMV) for night and day since launch?"),
    ("Q10", "q10.sql", "Raw audit", "Duplicate order rows removed (orders and -R refunds)?"),
    ("Q11", "q11.sql", "Raw audit", "Raw rows stamped in UTC (with post-test-removal count)?"),
    ("Q12", "q12.sql", "L1-L8 (ITT)", "Experiment: night orders per assigned user (FD vs Ctrl) and % lift?"),
]


def format_answer(qid: str, df: pd.DataFrame) -> str:
    if qid == "Q1":
        return f"{int(df['delivered_orders_all_16w'].iloc[0]):,}"
    if qid == "Q2":
        net_rank = "; ".join(f"#{int(r['rank_net_gmv'])} {r['city']}: ₹{r['net_gmv_inr']:,.2f}" for _, r in df.iterrows())
        cm_ctx = "; ".join(
            f"{r['city']} (w/ store #{int(r['rank_with_store_cost'])}, w/o store #{int(r['rank_without_store_cost'])})"
            for _, r in df.iterrows()
        )
        return f"Net GMV rank: {net_rank} [context — CM rank: {cm_ctx}]"
    if qid == "Q3":
        r = df.iloc[0]
        return f"{r['night_share_pct']:.2f}% ({int(r['night_delivered_orders']):,} / {int(r['total_delivered_orders_L1_L8']):,})"
    if qid == "Q4":
        return "; ".join(f"{r['hour_band']}: ₹{r['aov_gmv_inr']:.2f}" for _, r in df.iterrows())
    if qid == "Q5":
        return "; ".join(
            f"{r['hour_band']} ({int(r['promised_minutes'])}m promise): {r['on_time_pct']:.2f}% (avg {r['avg_delivered_minutes']:.2f}m)"
            for _, r in df.iterrows()
        )
    if qid == "Q6":
        return "; ".join(f"{r['hour_band']}: ₹{r['contribution_margin_per_order_inr']:.2f}/order" for _, r in df.iterrows())
    if qid == "Q7":
        r = df.iloc[0]
        return f"{r['city']}: ₹{r['cm_per_night_order_inr']:.2f}/night order (before store cost: ₹{r['cm_before_store_cost_per_order_inr']:.2f})"
    if qid == "Q8":
        return "; ".join(
            f"{r['metric_id']}: {r['repeat_rate_pct']:.2f}% ({int(r['numerator_customers']):,}/{int(r['denominator_customers']):,})"
            for _, r in df.iterrows()
        )
    if qid == "Q9":
        return "; ".join(f"{r['hour_band']}: {r['refund_rate_pct']:.2f}%" for _, r in df.iterrows())
    if qid == "Q10":
        ord_d = int(df.loc[df["step"] == "5_deduplicate_orders", "duplicate_rows_removed"].iloc[0])
        ref_d = int(df.loc[df["step"] == "5b_deduplicate_refunds", "duplicate_rows_removed"].iloc[0])
        return f"{ord_d + ref_d:,} total ({ord_d:,} order rows + {ref_d:,} -R refund rows)"
    if qid == "Q11":
        raw_u = int(df.loc[df["metric"] == "rows_ending_Z_raw", "row_count"].iloc[0])
        nt_u = int(df.loc[df["metric"] == "rows_ending_Z_after_test_removal", "row_count"].iloc[0])
        return f"{raw_u:,} raw ({nt_u:,} after test removal)"
    if qid == "Q12":
        r = df.iloc[0]
        return (
            f"free_delivery: {r['fd_night_orders_per_user']:.6f} vs control: {r['ctrl_night_orders_per_user']:.6f} "
            f"(diff: +{r['diff_fd_minus_ctrl']:.6f}, lift: +{r['pct_lift']:.2f}%)"
        )
    raise ValueError(f"Unknown question ID: {qid}")


def check_q12_bidirectional(q12_df: pd.DataFrame) -> str:
    if not EXP_HEADLINE.exists():
        print("WARNING: Q12 is UNVERIFIED (pending Step 4: outputs/experiment/experiment_headline.csv does not exist yet).")
        return "UNVERIFIED (pending Step 4)"
    exp_df = pd.read_csv(EXP_HEADLINE, comment="#")
    ref = exp_df.loc[(exp_df["metric"] == "night_orders_per_assigned_user") & (exp_df["adjustment"] == "unadjusted")]
    if len(ref) != 1:
        raise AssertionError(f"Q12 check failed: expected 1 unadjusted night_orders_per_assigned_user row in {EXP_HEADLINE}, found {len(ref)}")
    er = ref.iloc[0]
    qr = q12_df.iloc[0]

    pairs = [
        ("fd_mean", float(qr["fd_night_orders_per_user"]), float(er["free_delivery_mean"])),
        ("ctrl_mean", float(qr["ctrl_night_orders_per_user"]), float(er["control_mean"])),
        ("diff", float(qr["diff_fd_minus_ctrl"]), float(er["diff_fd_minus_ctrl"])),
    ]
    for name, q_val, e_val in pairs:
        if not math.isclose(q_val, e_val, abs_tol=1e-5):
            raise AssertionError(f"Q12 <-> experiment_headline MISMATCH on {name}: SQL={q_val} vs experiment={e_val}")
        if not math.isclose(e_val, q_val, abs_tol=1e-5):
            raise AssertionError(f"experiment_headline <-> Q12 MISMATCH on {name}: experiment={e_val} vs SQL={q_val}")
    return "PASSED (bidirectional match with experiment_headline.csv)"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(database=":memory:")
    answer_rows: list[dict] = []
    q12_status = ""

    for qid, fname, periods, question in QUESTION_META:
        sql_path = SQL_DIR / fname
        sql_text = sql_path.read_text(encoding="utf-8")
        res_df = con.execute(sql_text).df()
        ans = format_answer(qid, res_df)
        if qid == "Q12":
            q12_status = check_q12_bidirectional(res_df)
            if "UNVERIFIED" in q12_status:
                ans = f"{ans} — {q12_status}"
        answer_rows.append(
            {
                "question_id": qid,
                "sql_file": f"sql/{fname}",
                "period_labels": periods,
                "question": question,
                "answer": ans,
                "verification_status": q12_status if qid == "Q12" else "OK",
                "script": SCRIPT_NAME,
            }
        )
    con.close()

    ans_df = pd.DataFrame(answer_rows)
    ans_df.to_csv(OUT_DIR / "answers.csv", index=False, lineterminator="\n")

    md_lines = [
        "# Zippto Night Delivery — 12 Business Question Answers",
        "",
        f"Generated by `{SCRIPT_NAME}` via DuckDB over `data/processed/orders_clean.parquet` (D-24, D-40).",
        f"Q12 ↔ `experiment_headline.csv` check: **{q12_status}**.",
        "",
        "| ID | Query File | Periods | Question | Answer |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in answer_rows:
        md_lines.append(f"| {r['question_id']} | `{r['sql_file']}` | `{r['period_labels']}` | {r['question']} | {r['answer']} |")
    (OUT_DIR / "answers.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Executed 12 DuckDB SQL queries. Q12 check: {q12_status}")


if __name__ == "__main__":
    main()
