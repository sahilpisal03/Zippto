-- Q10: Duplicate rows removed in deduplication (order rows and -R refund rows separately).
-- Applies: D-07, D-24, D-27, D-32. Reads outputs/data_quality.csv.
SELECT
    step,
    issue,
    rows_affected AS duplicate_rows_removed,
    notes
FROM read_csv_auto('outputs/data_quality.csv', header=TRUE)
WHERE step IN ('5_deduplicate_orders', '5b_deduplicate_refunds')
ORDER BY step;
