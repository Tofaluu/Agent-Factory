"""Creates the tables. Everything but the reader's labels can be read again from the records, so a changed schema simply starts those over."""
import hashlib
from psycopg import sql
from psycopg.rows import tuple_row
from . import config


def apply(db):
    text = (config.HERE / "sql/schema.sql").read_text(encoding="utf-8"); version = hashlib.sha256(text.encode()).hexdigest()[:16]
    db.execute("CREATE TABLE IF NOT EXISTS schema_version (version text PRIMARY KEY)")
    if db.execute("SELECT 1 FROM schema_version WHERE version = %s", (version,)).fetchone(): return
    for name, in db.cursor(row_factory=tuple_row).execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename NOT IN ('cause_labels', 'schema_version')").fetchall():
        db.execute(sql.SQL("DROP TABLE {} CASCADE").format(sql.Identifier(name)))
    db.execute(text); db.execute("DELETE FROM schema_version"); db.execute("INSERT INTO schema_version VALUES (%s)", (version,))
