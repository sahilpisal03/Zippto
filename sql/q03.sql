-- Q3: Share of delivered orders since launch (L1-L8) that are night orders (%).
-- Applies: D-03, D-10, D-24, D-40.
SELECT
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_delivered_orders,
    COUNT(*) AS total_delivered_orders_L1_L8,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM read_parquet('data/processed/orders_clean.parquet')
WHERE is_delivered = TRUE
  AND since_launch = TRUE;
