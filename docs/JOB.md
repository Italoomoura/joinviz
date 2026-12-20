# Optional: running on the Join Order Benchmark (IMDB data)

The default Docker dataset is synthetic. The Join Order Benchmark (JOB) by Leis et al. uses real IMDB data, which is much more interesting for cardinality estimation, but it is several gigabytes and has its own license, so it is **not** part of this repository and must never be committed.

The schema, the queries and loading instructions are in the JOB repository: <https://github.com/gregrahn/join-order-benchmark>. Its README points to the CSV files used in the paper (May 2013 snapshot) and to the IMDB license terms. Read both before downloading.

Outline (adapt paths to your machine):

1. Start the container: `docker compose up -d`.
2. Create the tables with the JOB repository's `schema.sql` (and optionally `fkindexes.sql`), e.g. `docker compose exec -T postgres psql -U joinviz -d joinviz < schema.sql`.
3. Load each CSV with `\copy <table> from '<path>/<table>.csv' csv`, as described in that README, then run `ANALYZE;`.
4. Compare on any JOB query: `joinviz compare-pg path/to/1a.sql --time --timeout 60`.

Notes:

- joinviz needs one relation per alias and only inner equi-joins. JOB queries are of that form, but predicates such as `t.title LIKE '%x%' OR ...` are fine only while each `OR` touches a single table.
- With 10 or more relations, brute force is skipped automatically; DPsize and DPccp can take seconds in pure Python for the largest JOB queries.
- Statistics come from PostgreSQL (`reltuples`, `pg_stats`), so the plans shown are optimal *under joinviz's cost model with PostgreSQL's estimates*, which can be far from the true cardinalities. That gap is the main finding of the JOB paper.
