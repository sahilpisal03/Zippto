-- Q1: Delivered orders after cleaning (all 16 weeks, P1-P8 & L1-L8).
-- Applies: D-24, D-27, D-40. Pools P1-P8 and L1-L8 for Q1 total count only.
SELECT
    COUNT(*) AS delivered_orders_all_16w
FROM read_parquet('data/processed/orders_clean.parquet')
WHERE is_delivered = TRUE;
