"""SQL to query graph, using sqlglot.

Supported: one ``SELECT`` over base tables joined with inner joins, written as
``FROM a JOIN b ON ...`` and/or comma joins with equality predicates in
``WHERE``. The select list is kept as text (for the PostgreSQL rewrite) but
otherwise ignored, so ``SELECT MIN(t.title) ...`` queries work.

Predicates are split into conjuncts:

- ``x.col = y.col`` with two different relations: a join edge.
- A predicate that references a single relation: a filter on that relation.
- A predicate that references no relation (``1 = 1``): ignored.
- Anything else that references two or more relations (``a.x < b.y``, an
  ``OR`` across relations): rejected, because only inner equi-joins are in
  scope.

Statistics (base cardinalities and selectivities) come from a :class:`Stats`
object, usually loaded from YAML; see ``examples/`` and :meth:`Stats.from_dict`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import sqlglot
import yaml
from sqlglot import exp

from joinviz.graph import JoinEdge, QueryGraph, Relation

DIALECT = "postgres"


class UnsupportedQueryError(ValueError):
    """The query uses a feature outside the supported subset of SQL."""


@dataclass
class Stats:
    """Statistics used to annotate a parsed query.

    - ``cardinalities``: base cardinality by alias or by table name (alias wins).
    - ``filters``: combined filter selectivity by alias. If an alias has filters
      in the query but no entry here, each filter conjunct counts as
      ``default_filter_selectivity``.
    - ``joins``: selectivity by unordered alias pair. Missing pairs use
      ``1 / min(card_left, card_right)``: the selectivity of a key/foreign-key
      join in which the smaller base table holds the key (each row of the
      larger table matches one row of the smaller one).
    """

    cardinalities: dict[str, float] = field(default_factory=dict)
    filters: dict[str, float] = field(default_factory=dict)
    joins: dict[frozenset[str], float] = field(default_factory=dict)
    default_cardinality: float = 1000.0
    default_filter_selectivity: float = 0.1

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Stats:
        """Read the YAML layout::

        cardinalities: {title: 2528312, mc: 2609129}
        filters: {t: 0.2}
        joins:
          - [t, mc, 3.9e-7]
        default_cardinality: 1000
        default_filter_selectivity: 0.1
        """
        data = data or {}
        joins: dict[frozenset[str], float] = {}
        for entry in data.get("joins", []) or []:
            if len(entry) != 3:
                raise ValueError(f"join selectivity entries are [left, right, value]: {entry}")
            joins[frozenset((str(entry[0]), str(entry[1])))] = float(entry[2])
        return cls(
            cardinalities={str(k): float(v) for k, v in (data.get("cardinalities") or {}).items()},
            filters={str(k): float(v) for k, v in (data.get("filters") or {}).items()},
            joins=joins,
            default_cardinality=float(data.get("default_cardinality", 1000.0)),
            default_filter_selectivity=float(data.get("default_filter_selectivity", 0.1)),
        )

    @classmethod
    def from_yaml(cls, path: str | Path) -> Stats:
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(yaml.safe_load(f))


@dataclass(frozen=True)
class ParsedQuery:
    """Structure of a query before statistics are attached."""

    aliases: list[str]
    tables: dict[str, str]  # alias -> table name
    filters: dict[str, list[str]]  # alias -> SQL text of filter conjuncts
    joins: list[tuple[str, str, str]]  # (alias, alias, SQL text of the equality)
    select_sql: str  # the select list as SQL text

    def to_graph(self, stats: Stats | None = None) -> QueryGraph:
        stats = stats or Stats()
        rels = []
        for alias in self.aliases:
            table = self.tables[alias]
            card = stats.cardinalities.get(
                alias, stats.cardinalities.get(table, stats.default_cardinality)
            )
            conjuncts = self.filters.get(alias, [])
            if alias in stats.filters:
                sel = stats.filters[alias]
            else:
                sel = stats.default_filter_selectivity ** len(conjuncts)
            rels.append(Relation(alias, card, sel, table=table, filters=tuple(conjuncts)))
        index = {a: i for i, a in enumerate(self.aliases)}
        grouped: dict[frozenset[str], list[str]] = {}
        for a, b, text in self.joins:
            grouped.setdefault(frozenset((a, b)), []).append(text)
        edges = []
        for pair, texts in grouped.items():
            a, b = sorted(pair, key=index.__getitem__)
            if pair in stats.joins:
                sel = stats.joins[pair]
            else:
                smallest = min(rels[index[a]].cardinality, rels[index[b]].cardinality)
                sel = 1.0 / max(smallest, 1.0)
            edges.append(JoinEdge(index[a], index[b], sel, tuple(texts)))
        return QueryGraph(rels, edges)


def parse_sql(sql: str) -> ParsedQuery:
    """Parse SQL into a :class:`ParsedQuery` (no statistics attached)."""
    try:
        statements = [s for s in sqlglot.parse(sql, dialect=DIALECT) if s is not None]
    except sqlglot.errors.ParseError as e:
        raise UnsupportedQueryError(f"could not parse SQL: {e}") from e
    if len(statements) != 1:
        raise UnsupportedQueryError("expected exactly one SQL statement")
    select = statements[0]
    if not isinstance(select, exp.Select):
        raise UnsupportedQueryError("only SELECT queries are supported")
    for key in ("group", "having", "with_", "with"):
        if select.args.get(key):
            raise UnsupportedQueryError(f"{key.strip('_').upper()} is not supported")
    if select.find(exp.Subquery) is not None or any(
        isinstance(node, exp.Select) and node is not select for node in select.walk()
    ):
        raise UnsupportedQueryError("subqueries are not supported")
    if select.find(exp.Window) is not None:
        raise UnsupportedQueryError("window functions are not supported")

    from_ = select.args.get("from_") or select.args.get("from")
    if from_ is None:
        raise UnsupportedQueryError("query has no FROM clause")
    tables: dict[str, str] = {}
    aliases: list[str] = []
    conjuncts: list[exp.Expression] = []

    def add_table(node: exp.Expression) -> None:
        if not isinstance(node, exp.Table):
            raise UnsupportedQueryError(f"only base tables are supported in FROM, got {node.sql()}")
        alias = node.alias_or_name
        if alias in tables:
            raise UnsupportedQueryError(f"relation alias {alias!r} is used twice")
        tables[alias] = node.name
        aliases.append(alias)

    add_table(from_.this)
    for join in select.args.get("joins") or []:
        side = (join.args.get("side") or "").upper()
        kind = (join.args.get("kind") or "").upper()
        if side or kind not in ("", "INNER", "CROSS"):
            raise UnsupportedQueryError(
                f"only inner joins are supported, got {(side + ' ' + kind).strip()} JOIN"
            )
        if join.args.get("using"):
            raise UnsupportedQueryError("JOIN ... USING is not supported; use ON")
        add_table(join.this)
        on = join.args.get("on")
        if on is not None:
            conjuncts.extend(_split_and(on))
    where = select.args.get("where")
    if where is not None:
        conjuncts.extend(_split_and(where.this))

    filters: dict[str, list[str]] = {}
    joins: list[tuple[str, str, str]] = []
    for pred in conjuncts:
        refs = _relations_of(pred, aliases)
        if not refs:
            continue
        if len(refs) == 1:
            filters.setdefault(refs.pop(), []).append(pred.sql(dialect=DIALECT))
            continue
        if (
            isinstance(pred, exp.EQ)
            and isinstance(pred.left, exp.Column)
            and isinstance(pred.right, exp.Column)
            and len(refs) == 2
        ):
            a, b = pred.left.table, pred.right.table
            joins.append((a, b, pred.sql(dialect=DIALECT)))
            continue
        raise UnsupportedQueryError(
            f"only equality join predicates between two columns are supported: {pred.sql()}"
        )

    select_sql = ", ".join(e.sql(dialect=DIALECT) for e in select.expressions) or "*"
    return ParsedQuery(aliases, tables, filters, joins, select_sql)


def parse(sql: str, stats: Stats | None = None) -> QueryGraph:
    """Parse SQL and attach statistics, returning a :class:`QueryGraph`."""
    return parse_sql(sql).to_graph(stats)


def _split_and(node: exp.Expression) -> list[exp.Expression]:
    while isinstance(node, exp.Paren):
        node = node.this
    if isinstance(node, exp.And):
        return _split_and(node.left) + _split_and(node.right)
    return [node]


def _relations_of(pred: exp.Expression, aliases: list[str]) -> set[str]:
    refs: set[str] = set()
    for col in pred.find_all(exp.Column):
        table = col.table
        if not table:
            if len(aliases) == 1:
                refs.add(aliases[0])
                continue
            raise UnsupportedQueryError(f"column {col.sql()} must be qualified with a table alias")
        if table not in aliases:
            raise UnsupportedQueryError(f"unknown relation {table!r} in {pred.sql()}")
        refs.add(table)
    return refs
