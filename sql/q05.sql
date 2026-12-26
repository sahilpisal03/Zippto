-- Q5: On-time % (delivered_minutes <= promised_minutes) since launch (L1-L8), showing promised_minutes per band.
-- Applies: D-06, D-24, D-29, D-38, D-40. Note: DATA_README.md is silent on when the delivery clock starts.
SELECT
    hour_band,
    MIN(promised_minutes) AS promised_minutes,
    COUNT(*) AS delivered_orders,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes
FROM read_parquet('data/processed/orders_clean.parquet')
WHERE is_delivered = TRUE
  AND since_launch = TRUE
GROUP BY hour_band
ORDER BY CASE hour_band WHEN 'night' THEN 1 WHEN 'day' THEN 2 ELSE 3 END;
