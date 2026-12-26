-- Q12: Experiment night orders per assigned user (free_delivery vs control, L1-L8) and % lift (ITT).
-- Reads data/raw/experiment_assignment.csv directly so zero-order users are included.
-- Applies: D-24, D-28, D-30, D-36 (unadjusted reference for experiment_headline.csv), D-40.
WITH night_per_user AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM read_parquet('data/processed/orders_clean.parquet')
    WHERE is_delivered = TRUE
      AND since_launch = TRUE
      AND is_night = TRUE
    GROUP BY customer_id
),
assigned AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(n.night_orders, 0) AS night_orders
    FROM read_csv_auto('data/raw/experiment_assignment.csv', header=TRUE) e
    LEFT JOIN night_per_user n ON e.customer_id = n.customer_id
),
grp AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        AVG(night_orders) AS night_orders_per_user
    FROM assigned
    GROUP BY experiment_group
)
SELECT
    fd.assigned_users AS fd_assigned_users,
    fd.total_night_orders AS fd_night_orders,
    ROUND(fd.night_orders_per_user, 6) AS fd_night_orders_per_user,
    ct.assigned_users AS ctrl_assigned_users,
    ct.total_night_orders AS ctrl_night_orders,
    ROUND(ct.night_orders_per_user, 6) AS ctrl_night_orders_per_user,
    ROUND(fd.night_orders_per_user - ct.night_orders_per_user, 6) AS diff_fd_minus_ctrl,
    ROUND(100.0 * (fd.night_orders_per_user - ct.night_orders_per_user) / ct.night_orders_per_user, 4) AS pct_lift
FROM grp fd
CROSS JOIN grp ct
WHERE fd.experiment_group = 'free_delivery'
  AND ct.experiment_group = 'control';
