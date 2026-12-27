"""Collects rows in memory, then makes the database match them in one transaction."""

from psycopg import sql


class Rows:
    def __init__(self):
        self.tables = {}

    def put(self, table, key, **row):
        """Adds a row, or replaces the one with the same key."""
        self.tables.setdefault(table, {})[key] = row

    def get(self, table):
        return self.tables.get(table, {})

    def write(self, db, tables):
        """Adds what is new, updates what differs and deletes what is gone. Returns how many rows that was."""
        changed = 0
        for table in tables:
            with db.cursor() as c:
                c.execute(
                    "SELECT a.attname, i.indrelid IS NOT NULL FROM pg_attribute a LEFT JOIN pg_index i ON i.indrelid = a.attrelid AND i.indisprimary "
                    "AND a.attnum = ANY (i.indkey) WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum",
                    (table,),
                )
                info = c.fetchall()
                names = [n for n, _ in info]
                keys = [n for n, k in info if k]
                rest = [n for n in names if n not in keys]
                I = sql.Identifier

                def both(left, right, cols):
                    return (
                        sql.SQL(", ").join(sql.SQL("{}.{}").format(I(left), I(n)) for n in cols)
                        if right is None
                        else None
                    )

                c.execute(
                    sql.SQL("CREATE TEMP TABLE incoming (LIKE {} INCLUDING DEFAULTS) ON COMMIT DROP").format(
                        I(table)
                    )
                )
                with c.copy(
                    sql.SQL("COPY incoming ({}) FROM STDIN").format(sql.SQL(", ").join(map(I, names)))
                ) as copy:
                    for row in self.get(table).values():
                        copy.write_row([row.get(n) for n in names])
                c.execute(
                    sql.SQL("""
                    MERGE INTO {table} AS t USING incoming AS s ON {same}
                    WHEN MATCHED AND ({old}) IS DISTINCT FROM ({new}) THEN UPDATE SET {update}
                    WHEN NOT MATCHED THEN INSERT ({names}) VALUES ({values})
                    WHEN NOT MATCHED BY SOURCE THEN DELETE""").format(
                        table=I(table),
                        same=sql.SQL(" AND ").join(sql.SQL("t.{0} = s.{0}").format(I(k)) for k in keys),
                        old=both("t", None, rest),
                        new=both("s", None, rest),
                        update=sql.SQL(", ").join(sql.SQL("{0} = s.{0}").format(I(n)) for n in rest),
                        names=sql.SQL(", ").join(map(I, names)),
                        values=both("s", None, names),
                    )
                )
                changed += c.rowcount
                c.execute("DROP TABLE incoming")
        return changed
