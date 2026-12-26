-- Q7: City with the most negative contribution margin per delivered night order since launch (L1-L8).
-- Uses D-04 headline rule (all night-enabled store-nights incl. empty). Applies: D-04, D-19, D-24, D-35, D-40.
SELECT
    city,
    COUNT(*) AS night_delivered_orders,
    ROUND(SUM(contribution_margin) / COUNT(*), 2) AS cm_per_night_order_inr,
    ROUND(SUM(contribution_margin + allocated_night_store_cost) / COUNT(*), 2) AS cm_before_store_cost_per_order_inr,
    ROUND(SUM(allocated_night_store_cost) / COUNT(*), 2) AS night_store_cost_per_order_inr,
    ROUND(SUM(contribution_margin), 2) AS total_night_cm_inr
FROM read_parquet('data/processed/orders_clean.parquet')
WHERE is_delivered = TRUE
  AND since_launch = TRUE
  AND is_night = TRUE
GROUP BY city
ORDER BY cm_per_night_order_inr ASC;
