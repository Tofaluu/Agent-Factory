"""Collects rows in memory, then makes the database match them in one transaction."""

from psycopg.sql import SQL, Identifier

COLUMNS = """SELECT a.attname, i.indrelid IS NOT NULL
FROM pg_attribute a LEFT JOIN pg_index i ON i.indrelid = a.attrelid AND i.indisprimary AND a.attnum = ANY (i.indkey)
WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum"""
MERGE = """MERGE INTO {table} AS t USING incoming AS s ON {same}
WHEN MATCHED AND ({old}) IS DISTINCT FROM ({new}) THEN UPDATE SET {update}
WHEN NOT MATCHED THEN INSERT ({names}) VALUES ({values})
WHEN NOT MATCHED BY SOURCE THEN DELETE"""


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
        with db.cursor() as cursor:
            return sum(self.merge(cursor, table) for table in tables)

    def merge(self, cursor, table):
        columns = cursor.execute(COLUMNS, (table,)).fetchall()
        names = [name for name, _ in columns]
        keys = [name for name, is_key in columns if is_key]
        rest = [name for name, is_key in columns if not is_key]
        copy_table = "CREATE TEMP TABLE incoming (LIKE {} INCLUDING DEFAULTS) ON COMMIT DROP"
        cursor.execute(SQL(copy_table).format(Identifier(table)))
        with cursor.copy(SQL("COPY incoming ({}) FROM STDIN").format(each("{0}", names))) as copy:
            for row in self.get(table).values():
                copy.write_row([row.get(name) for name in names])
        cursor.execute(
            SQL(MERGE).format(
                table=Identifier(table),
                same=each("t.{0} = s.{0}", keys, " AND "),
                old=each("t.{0}", rest),
                new=each("s.{0}", rest),
                update=each("{0} = s.{0}", rest),
                names=each("{0}", names),
                values=each("s.{0}", names),
            )
        )
        changed = cursor.rowcount
        cursor.execute("DROP TABLE incoming")
        return changed


def each(pattern, names, between=", "):
    return SQL(between).join(SQL(pattern).format(Identifier(name)) for name in names)
