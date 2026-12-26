-- Q9: Refund rate (refunded GMV as % of GMV) for night and day (and late) since launch (L1-L8).
-- Refunds attributed to original order (D-14). Applies: D-14, D-24, D-29, D-40.
SELECT
    hour_band,
    ROUND(SUM(refund_gmv), 2) AS refund_gmv_inr,
    ROUND(SUM(gmv), 2) AS gmv_inr,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM read_parquet('data/processed/orders_clean.parquet')
WHERE is_delivered = TRUE
  AND since_launch = TRUE
GROUP BY hour_band
ORDER BY CASE hour_band WHEN 'night' THEN 1 WHEN 'day' THEN 2 ELSE 3 END;
