import pytest

from joinviz.parser import Stats, UnsupportedQueryError, parse, parse_sql


def test_explicit_joins_and_filters() -> None:
    sql = """
    SELECT MIN(t.title) FROM title AS t
    JOIN movie_companies mc ON mc.movie_id = t.id AND mc.note IS NULL
    JOIN company_name cn ON cn.id = mc.company_id
    WHERE cn.country_code = '[us]' AND t.production_year > 2000 AND t.kind_id = 1
    """
    pq = parse_sql(sql)
    assert pq.aliases == ["t", "mc", "cn"]
    assert pq.tables == {"t": "title", "mc": "movie_companies", "cn": "company_name"}
    assert len(pq.filters["t"]) == 2 and len(pq.filters["mc"]) == 1
    assert {frozenset(j[:2]) for j in pq.joins} == {
        frozenset(["t", "mc"]),
        frozenset(["mc", "cn"]),
    }
    assert pq.select_sql == "MIN(t.title)"


def test_comma_joins_and_stats() -> None:
    sql = "SELECT * FROM a, b x, c WHERE a.id = x.a_id AND x.id = c.x_id AND c.v > 3"
    stats = Stats.from_dict(
        {
            "cardinalities": {"a": 100, "b": 1000, "c": 50},
            "filters": {"c": 0.5},
            "joins": [["a", "x", 0.01]],
        }
    )
    g = parse(sql, stats)
    assert g.names == ["a", "x", "c"]
    assert g.relations[1].table == "b"
    assert g.relations[1].cardinality == 1000  # looked up by table name
    assert g.relations[2].selectivity == 0.5
    assert g.edge_selectivity(0, 1) == 0.01
    assert g.edge_selectivity(1, 2) == pytest.approx(1 / 50)  # key/foreign-key default


def test_defaults_without_stats() -> None:
    g = parse("SELECT * FROM a JOIN b ON a.id = b.id WHERE a.x = 1 AND a.y = 2")
    assert g.relations[0].cardinality == 1000
    assert g.relations[0].selectivity == pytest.approx(0.01)
    assert g.relations[0].filters == ("a.x = 1", "a.y = 2")


def test_multiple_predicates_between_same_pair() -> None:
    g = parse("SELECT * FROM a JOIN b ON a.id = b.id AND a.k = b.k")
    assert len(g.edges) == 1
    assert len(g.edges[0].predicates) == 2


def test_single_table_and_unqualified_column() -> None:
    g = parse("SELECT * FROM a WHERE x = 1")
    assert g.n == 1 and g.relations[0].filters == ("x = 1",)


@pytest.mark.parametrize(
    "sql, message",
    [
        ("SELECT * FROM a LEFT JOIN b ON a.id = b.id", "inner joins"),
        ("SELECT * FROM a JOIN b USING (id)", "USING"),
        ("SELECT * FROM a, b WHERE a.x < b.y", "equality"),
        ("SELECT * FROM a, b WHERE a.x = 1 OR b.y = 2", "equality"),
        ("SELECT * FROM a, b WHERE x = 1", "qualified"),
        ("SELECT * FROM a, b WHERE z.x = a.y", "unknown relation"),
        ("SELECT * FROM a, a", "used twice"),
        ("SELECT * FROM (SELECT * FROM a) s", "subqueries"),
        ("SELECT * FROM a WHERE a.x IN (SELECT y FROM b)", "subqueries"),
        ("SELECT a.x, COUNT(*) FROM a GROUP BY a.x", "GROUP"),
        ("SELECT ROW_NUMBER() OVER () FROM a", "window"),
        ("INSERT INTO a VALUES (1)", "SELECT"),
        ("SELECT 1; SELECT 2", "one SQL statement"),
        ("SELECT 1", "FROM"),
        ("SELECT * FROM a WHERE", "parse"),
    ],
)
def test_unsupported(sql: str, message: str) -> None:
    with pytest.raises(UnsupportedQueryError, match=message):
        parse_sql(sql)


def test_bad_join_stats_entry() -> None:
    with pytest.raises(ValueError):
        Stats.from_dict({"joins": [["a", "b"]]})
