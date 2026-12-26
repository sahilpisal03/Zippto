-- Q8: Night repeat rate since launch (L1-L8) — all three D-05 definitions.
-- Applies: D-05, D-24, D-40. Headline: 2+ delivered NIGHT orders since launch.
WITH post_del AS (
    SELECT customer_id, created_at_ist, is_night
    FROM read_parquet('data/processed/orders_clean.parquet')
    WHERE is_delivered = TRUE AND since_launch = TRUE
),
night_custs AS (
    SELECT customer_id, MIN(created_at_ist) AS first_night_ts, COUNT(*) AS night_orders
    FROM post_del
    WHERE is_night = TRUE
    GROUP BY customer_id
),
any_counts AS (
    SELECT p.customer_id, COUNT(*) AS any_orders
    FROM post_del p
    INNER JOIN night_custs n ON p.customer_id = n.customer_id
    GROUP BY p.customer_id
),
after_counts AS (
    SELECT p.customer_id, COUNT(*) AS after_orders
    FROM post_del p
    INNER JOIN night_custs n ON p.customer_id = n.customer_id
    WHERE p.created_at_ist >= n.first_night_ts
    GROUP BY p.customer_id
)
SELECT
    'headline_night_2plus' AS metric_id,
    '2+ delivered night orders (L1-L8)' AS definition,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS numerator_customers,
    COUNT(*) AS denominator_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct
FROM night_custs
UNION ALL
SELECT
    'comparison_any_2plus' AS metric_id,
    '2+ delivered orders of any kind (L1-L8)' AS definition,
    SUM(CASE WHEN any_orders >= 2 THEN 1 ELSE 0 END) AS numerator_customers,
    COUNT(*) AS denominator_customers,
    ROUND(100.0 * SUM(CASE WHEN any_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct
FROM any_counts
UNION ALL
SELECT
    'comparison_after_first_night_2plus' AS metric_id,
    '2+ delivered orders from/after first night order (L1-L8)' AS definition,
    SUM(CASE WHEN after_orders >= 2 THEN 1 ELSE 0 END) AS numerator_customers,
    COUNT(*) AS denominator_customers,
    ROUND(100.0 * SUM(CASE WHEN after_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct
FROM after_counts;
