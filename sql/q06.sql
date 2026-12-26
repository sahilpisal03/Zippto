-- Q6: Contribution margin per delivered order for night and day (and late) since launch (L1-L8).
-- Applies: D-02, D-04, D-14, D-17, D-19, D-24, D-29, D-35, D-40.
SELECT
    hour_band,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(contribution_margin) / COUNT(*), 2) AS contribution_margin_per_order_inr,
    ROUND(SUM(contribution_margin), 2) AS total_contribution_margin_inr,
    ROUND(SUM(allocated_night_store_cost) / COUNT(*), 2) AS night_store_cost_per_order_inr,
    ROUND(SUM(refund_net_revenue_reversal) / COUNT(*), 2) AS refund_reversal_per_order_inr
FROM read_parquet('data/processed/orders_clean.parquet')
WHERE is_delivered = TRUE
  AND since_launch = TRUE
GROUP BY hour_band
ORDER BY CASE hour_band WHEN 'night' THEN 1 WHEN 'day' THEN 2 ELSE 3 END;
