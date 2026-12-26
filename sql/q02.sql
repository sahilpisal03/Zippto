-- Q2: Net GMV (GMV minus refunds) by city since launch (L1-L8), ranked.
-- Also includes contribution margin ranking with and without night store cost (D-02, D-04, D-14, D-19, D-24, D-35, D-40).
SELECT
    city,
    ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv_inr,
    RANK() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS rank_net_gmv,
    ROUND(SUM(contribution_margin), 2) AS cm_with_store_cost_inr,
    RANK() OVER (ORDER BY SUM(contribution_margin) DESC) AS rank_with_store_cost,
    ROUND(SUM(contribution_margin + allocated_night_store_cost), 2) AS cm_without_store_cost_inr,
    RANK() OVER (ORDER BY SUM(contribution_margin + allocated_night_store_cost) DESC) AS rank_without_store_cost
FROM read_parquet('data/processed/orders_clean.parquet')
WHERE is_delivered = TRUE
  AND since_launch = TRUE
GROUP BY city
ORDER BY rank_net_gmv;
