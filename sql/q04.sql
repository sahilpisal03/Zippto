-- Q4: Average order value (GMV) of night and day (and late) delivered orders since launch (L1-L8).
-- Applies: D-01, D-03, D-24, D-29, D-40.
SELECT
    hour_band,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr
FROM read_parquet('data/processed/orders_clean.parquet')
WHERE is_delivered = TRUE
  AND since_launch = TRUE
GROUP BY hour_band
ORDER BY CASE hour_band WHEN 'night' THEN 1 WHEN 'day' THEN 2 ELSE 3 END;
