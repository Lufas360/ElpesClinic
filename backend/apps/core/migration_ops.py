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


def append_only_except_cleared(table: str, *columns: str) -> migrations.RunSQL:
    """Like `append_only`, but an UPDATE that only sets `columns` to NULL is allowed
    (anonymization erases consent proof; rgpd-tecnico.md §3.1)."""
    function = f"{table}_guard"
    trigger = f"{table}_append_only"
    ignored = " - ".join(f"'{column}'" for column in columns)
    cleared = " AND ".join(f"NEW.{column} IS NULL" for column in columns)
    return migrations.RunSQL(
        sql=[
            f"""
CREATE OR REPLACE FUNCTION {function}() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND {cleared}
       AND (to_jsonb(NEW) - {ignored}) = (to_jsonb(OLD) - {ignored}) THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'Table % is append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;
""",
            f"CREATE TRIGGER {trigger} BEFORE UPDATE OR DELETE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION {function}();",
        ],
        reverse_sql=[
            f"DROP TRIGGER IF EXISTS {trigger} ON {table};",
            f"DROP FUNCTION IF EXISTS {function}();",
        ],
    )
