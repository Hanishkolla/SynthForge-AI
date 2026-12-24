"""Seeded multi-table SQL environments and independent Python oracles."""
from __future__ import annotations
import random
from collections import defaultdict, Counter
from .materials import Blueprint, SqlMaterial, Table

def _data(seed: int):
    r = random.Random(seed)
    customers = [(1,"East"),(2,"East"),(3,"West"),(4,"North"),(5,"West"),(6,"South")]
    tie = r.randint(500, 990)
    orders = [(1,1,"2025-01-01","paid",tie),(2,1,"2025-01-02","paid",tie),
              (3,2,"2025-01-02","paid",r.randint(1000,2000)),
              (4,3,"2025-01-03","paid",r.randint(50,150)),
              (5,4,"2025-01-03","cancelled",9999),(6,5,"2025-01-04","pending",8888),
              (7,3,"2025-01-04","paid",r.randint(300,600)),(8,4,"2025-01-05","paid",r.randint(400,800))]
    orders.append((9,5,"2025-01-06","paid",r.randint(20,80)))
    for i in range(10,18):
        orders.append((i,r.randint(1,4),f"2025-01-{r.randint(1,7):02}","paid",r.randint(50,300)))
    # order 1 exactly paid in multiple transactions, 2 partial, 3 missing, 4 overpaid.
    payments = [(1,1,tie//2),(2,1,tie-tie//2),(3,2,tie-1),(4,4,orders[3][4]+5)]
    for o in orders[6:]:
        payments.append((len(payments)+1,o[0],o[4]))
    events = [(1,"A","purchase"),(2,"A","purchase"),(3,"B","view"),(4,"B","purchase"),
              (5,"C","view"),(6,"C","view"),(7,"C","view"),(8,"D","purchase")]
    # Add a seeded unique event and maintain guaranteed repeated keys.
    key=f"Z{r.randint(100,999)}"
    events.extend([(9,key,"view"),(10,key,"view")])
    tables = (
        Table("customers",(("customer_id","INTEGER"),("region","TEXT")),tuple(customers)),
        Table("orders",(("order_id","INTEGER"),("customer_id","INTEGER"),("order_date","TEXT"),
                        ("status","TEXT"),("amount_cents","INTEGER")),tuple(orders)),
        Table("payments",(("payment_id","INTEGER"),("order_id","INTEGER"),("amount_cents","INTEGER")),tuple(payments)),
        Table("events",(("event_row_id","INTEGER"),("event_key","TEXT"),("event_type","TEXT")),tuple(events)),
    )
    return customers,orders,payments,events,tables

SQL_FAMILIES = (
    "analytics.customer_segments", "analytics.ranked_orders", "analytics.payment_reconciliation",
    "analytics.duplicate_events", "analytics.running_revenue", "analytics.regional_average",
)

def sql_blueprint(family: str, seed: int) -> Blueprint:
    customers, orders, payments, events, tables = _data(seed)
    paid=[o for o in orders if o[3]=="paid"]
    totals=defaultdict(int)
    for o in paid: totals[o[1]]+=o[4]
    if family == SQL_FAMILIES[0]:
        cols=(("customer_id","integer"),("paid_cents","integer"),("segment","text"))
        rows=tuple((i,totals[i],"high" if totals[i]>=1000 else "active" if totals[i]>0 else "inactive")
                   for i,_ in customers)
        ref="""WITH totals AS (SELECT customer_id,SUM(amount_cents) AS paid_cents FROM orders
WHERE status='paid' GROUP BY customer_id)
SELECT c.customer_id,COALESCE(t.paid_cents,0) AS paid_cents,
CASE WHEN COALESCE(t.paid_cents,0)>=1000 THEN 'high' WHEN COALESCE(t.paid_cents,0)>0 THEN 'active'
ELSE 'inactive' END AS segment FROM customers c LEFT JOIN totals t ON c.customer_id=t.customer_id
ORDER BY c.customer_id"""
        neg={"inner_join":ref.replace("LEFT JOIN","JOIN"),
             "wrong_threshold":ref.replace(">=1000",">=1")}
        title="Segment every retail customer"
        instruction="Return one row per customer, including customers without paid orders. Sum only paid order cents. Segment high if >=1000, active if 1–999, otherwise inactive. Return customer_id, paid_cents, segment sorted by customer_id."
        difficulty=2
    elif family == SQL_FAMILIES[1]:
        cols=(("customer_id","integer"),("order_id","integer"),("amount_cents","integer"),("position","integer"))
        grouped=defaultdict(list)
        for o in paid: grouped[o[1]].append(o)
        rows=tuple((cid,o[0],o[4],i+1) for cid in sorted(grouped)
                   for i,o in enumerate(sorted(grouped[cid], key=lambda x:(-x[4],x[0]))[:2]))
        ref="""WITH ranked AS (SELECT customer_id,order_id,amount_cents,
ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY amount_cents DESC,order_id ASC) AS position
FROM orders WHERE status='paid')
SELECT customer_id,order_id,amount_cents,position FROM ranked WHERE position<=2 ORDER BY customer_id,position"""
        neg={"no_top_limit":ref.replace("WHERE position<=2",""),
             "wrong_tie_break":ref.replace("order_id ASC","order_id DESC")}
        title="Rank each customer's top paid orders"
        instruction="Return the two highest paid orders per customer (or fewer if unavailable). Rank by amount_cents descending, then order_id ascending. Use 1-based position. Return customer_id, order_id, amount_cents, position sorted by customer_id, position."
        difficulty=3
    elif family == SQL_FAMILIES[2]:
        cols=(("order_id","integer"),("expected_cents","integer"),("paid_cents","integer"),("difference_cents","integer"))
        received=defaultdict(int)
        for _,oid,amount in payments: received[oid]+=amount
        rows=tuple((o[0],o[4],received[o[0]],o[4]-received[o[0]]) for o in paid if o[4]!=received[o[0]])
        ref="""WITH p AS (SELECT order_id,SUM(amount_cents) AS total FROM payments GROUP BY order_id)
SELECT o.order_id,o.amount_cents AS expected_cents,COALESCE(p.total,0) AS paid_cents,
o.amount_cents-COALESCE(p.total,0) AS difference_cents FROM orders o LEFT JOIN p ON p.order_id=o.order_id
WHERE o.status='paid' AND o.amount_cents<>COALESCE(p.total,0) ORDER BY o.order_id"""
        neg={"missing_payment_ignored":ref.replace("LEFT JOIN","JOIN"),
             "absolute_difference":ref.replace("o.amount_cents-COALESCE(p.total,0) AS","ABS(o.amount_cents-COALESCE(p.total,0)) AS")}
        title="Reconcile payments against paid orders"
        instruction="For paid orders only, sum all payments; missing payments count as zero. Report mismatches, including overpayments. Return order_id, expected_cents, paid_cents and signed difference_cents (expected minus paid), sorted by order_id."
        difficulty=3
    elif family == SQL_FAMILIES[3]:
        cols=(("event_key","text"),("event_type","text"),("duplicate_count","integer"))
        counts=Counter((k,t) for _,k,t in events)
        rows=tuple((k,t,n) for (k,t),n in sorted(counts.items()) if n>1)
        ref="""SELECT event_key,event_type,COUNT(*) AS duplicate_count FROM events
GROUP BY event_key,event_type HAVING COUNT(*)>1 ORDER BY event_key,event_type"""
        neg={"include_unique":ref.replace("HAVING COUNT(*)>1",""),
             "wrong_count":ref.replace("COUNT(*) AS","COUNT(DISTINCT event_key) AS")}
        title="Detect duplicated event keys and types"
        instruction="An event is duplicate when event_key and event_type both match. Return only groups with >1 row: event_key,event_type,duplicate_count sorted by event_key,event_type."
        difficulty=2
    elif family == SQL_FAMILIES[4]:
        cols=(("order_date","text"),("daily_cents","integer"),("running_cents","integer"))
        by_day=defaultdict(int)
        for o in paid: by_day[o[2]]+=o[4]
        running=0; result=[]
        for day,amount in sorted(by_day.items()):
            running+=amount;result.append((day,amount,running))
        rows=tuple(result)
        ref="""WITH daily AS (SELECT order_date,SUM(amount_cents) AS daily_cents FROM orders
WHERE status='paid' GROUP BY order_date)
SELECT order_date,daily_cents,SUM(daily_cents) OVER (ORDER BY order_date ROWS UNBOUNDED PRECEDING)
AS running_cents FROM daily ORDER BY order_date"""
        neg={"wrong_running_total":ref.replace("ROWS UNBOUNDED PRECEDING","ROWS CURRENT ROW"),
             "include_unpaid":ref.replace("WHERE status='paid'","")}
        title="Calculate daily cumulative revenue"
        instruction="Using only paid orders, aggregate daily revenue cents over observed dates and compute cumulative revenue through each day. Return order_date,daily_cents,running_cents sorted by date."
        difficulty=3
    elif family == SQL_FAMILIES[5]:
        cols=(("region","text"),("order_count","integer"),("avg_cents","number"))
        region=dict(customers); grouped=defaultdict(list)
        for o in paid: grouped[region[o[1]]].append(o[4])
        rows=tuple((k,len(a),sum(a)/len(a)) for k,a in sorted(grouped.items()))
        ref="""SELECT c.region,COUNT(*) AS order_count,AVG(o.amount_cents) AS avg_cents FROM orders o
JOIN customers c ON c.customer_id=o.customer_id WHERE o.status='paid' GROUP BY c.region ORDER BY c.region"""
        neg={"include_unpaid":ref.replace("WHERE o.status='paid'",""),
             "sum_not_average":ref.replace("AVG(o.amount_cents)","SUM(o.amount_cents)")}
        title="Average paid order amount by region"
        instruction="Return region,order_count,avg_cents for regions with paid orders only. Use every paid order, not distinct amounts. Keep the numeric average unrounded; sort by region."
        difficulty=2
    else:
        raise ValueError("unknown SQL family")
    return Blueprint(family,"data_analytics","sql_analytics",title,instruction,difficulty,
                     SqlMaterial(tables,cols,rows,ref,neg))
