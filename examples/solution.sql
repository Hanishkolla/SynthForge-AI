-- Researcher-only example for the default 2025-01 month.
-- Do not include this file in an agent-visible workspace.
SELECT c.region AS region, SUM(o.amount_cents) AS revenue_cents
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status = 'paid'
  AND o.order_date >= '2025-01-01'
  AND o.order_date < '2025-02-01'
GROUP BY c.region
ORDER BY c.region;
