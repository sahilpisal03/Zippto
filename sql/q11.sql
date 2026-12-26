-- Q11: Raw rows stamped in UTC in the unmodified raw file (headline), with post-test-removal beside it.
-- Applies: D-08, D-24, D-27. Reads outputs/data_checks.csv.
SELECT
    metric,
    CAST(value AS BIGINT) AS row_count,
    notes
FROM read_csv_auto('outputs/data_checks.csv', header=TRUE)
WHERE check_name = 'timestamps'
  AND metric IN ('rows_ending_Z_raw', 'rows_ending_Z_after_test_removal')
ORDER BY metric DESC;
