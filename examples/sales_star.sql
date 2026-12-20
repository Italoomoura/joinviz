-- Star schema: one fact table and four dimensions.
SELECT SUM(s.amount)
FROM sales s, customer c, product p, store st, date_dim d
WHERE s.customer_id = c.id
  AND s.product_id = p.id
  AND s.store_id = st.id
  AND s.date_id = d.id
  AND c.segment = 'enterprise'
  AND p.category = 'books'
  AND d.year = 2024;
