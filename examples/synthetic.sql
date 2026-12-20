-- All six tables of the synthetic PostgreSQL dataset (see docker/).
SELECT COUNT(*)
FROM r0, r1, r2, r3, r4, r5
WHERE r0.c1 = r1.c0
  AND r0.c5 = r5.c0
  AND r1.c2 = r2.c1
  AND r2.c3 = r3.c2
  AND r3.c4 = r4.c3
  AND r4.c5 = r5.c4;
