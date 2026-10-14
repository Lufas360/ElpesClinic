"""Database-level guards used by migrations (data-model.md: append-only tables)."""

from django.db import migrations

FORBID_FUNCTION = """
CREATE OR REPLACE FUNCTION elpes_forbid_mutation() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Table % is append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;
"""


def append_only(table: str) -> migrations.RunSQL:
    """Refuse every UPDATE and DELETE on `table`, including queryset and bulk writes."""
    trigger = f"{table}_append_only"
    return migrations.RunSQL(
        sql=[
            FORBID_FUNCTION,
            f"CREATE TRIGGER {trigger} BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION elpes_forbid_mutation();",
        ],
        reverse_sql=[f"DROP TRIGGER IF EXISTS {trigger} ON {table};"],
    )
