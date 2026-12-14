"""Schema inspection helpers for Microsoft SQL Server."""

from __future__ import annotations

from typing import Any

from .connection import ConnectionManager


def _rows_to_dicts(cursor: Any) -> list[dict[str, Any]]:
    columns = [col[0] for col in cursor.description] if cursor.description else []
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def list_tables(cm: ConnectionManager, schema: str | None = None) -> list[dict[str, Any]]:
    sql = """
    SELECT s.name AS schema_name,
           t.name AS table_name,
           SUM(ISNULL(ps.row_count, 0)) AS approx_rows,
           t.create_date,
           t.modify_date
      FROM sys.tables t
      JOIN sys.schemas s ON s.schema_id = t.schema_id
      LEFT JOIN sys.dm_db_partition_stats ps
             ON ps.object_id = t.object_id AND ps.index_id IN (0, 1)
     WHERE t.is_ms_shipped = 0
       AND (? IS NULL OR s.name = ?)
     GROUP BY s.name, t.name, t.create_date, t.modify_date
     ORDER BY s.name, t.name
    """
    with cm.connect() as conn:
        cur = conn.cursor()
        cur.execute(sql, (schema, schema))
        return _rows_to_dicts(cur)


def list_views(cm: ConnectionManager, schema: str | None = None) -> list[dict[str, Any]]:
    sql = """
    SELECT s.name AS schema_name,
           v.name AS view_name,
           v.create_date,
           v.modify_date
      FROM sys.views v
      JOIN sys.schemas s ON s.schema_id = v.schema_id
     WHERE v.is_ms_shipped = 0
       AND (? IS NULL OR s.name = ?)
     ORDER BY s.name, v.name
    """
    with cm.connect() as conn:
        cur = conn.cursor()
        cur.execute(sql, (schema, schema))
        return _rows_to_dicts(cur)


def list_procedures(cm: ConnectionManager, schema: str | None = None) -> list[dict[str, Any]]:
    sql = """
    SELECT s.name AS schema_name,
           p.name AS procedure_name,
           p.type_desc,
           p.create_date,
           p.modify_date
      FROM sys.procedures p
      JOIN sys.schemas s ON s.schema_id = p.schema_id
     WHERE p.is_ms_shipped = 0
       AND (? IS NULL OR s.name = ?)
     ORDER BY s.name, p.name
    """
    with cm.connect() as conn:
        cur = conn.cursor()
        cur.execute(sql, (schema, schema))
        return _rows_to_dicts(cur)


def inspect_table(
    cm: ConnectionManager, table_name: str, schema: str = "dbo"
) -> dict[str, Any]:
    if "." in table_name and schema == "dbo":
        parts = table_name.split(".", 1)
        schema, table_name = parts[0].strip("[]"), parts[1].strip("[]")
    else:
        table_name = table_name.strip("[]")

    with cm.connect() as conn:
        cur = conn.cursor()

        cur.execute(
            """
            SELECT c.column_id,
                   c.name AS column_name,
                   ty.name AS data_type,
                   c.max_length,
                   c.precision,
                   c.scale,
                   c.is_nullable,
                   c.is_identity,
                   dc.definition AS default_value
              FROM sys.columns c
              JOIN sys.tables t ON t.object_id = c.object_id
              JOIN sys.schemas s ON s.schema_id = t.schema_id
              JOIN sys.types ty ON ty.user_type_id = c.user_type_id
              LEFT JOIN sys.default_constraints dc ON dc.object_id = c.default_object_id
             WHERE s.name = ? AND t.name = ?
             ORDER BY c.column_id
            """,
            (schema, table_name),
        )
        columns = _rows_to_dicts(cur)

        cur.execute(
            """
            SELECT i.name AS index_name,
                   i.type_desc,
                   i.is_primary_key,
                   i.is_unique,
                   c.name AS column_name,
                   ic.key_ordinal,
                   ic.is_included_column
              FROM sys.indexes i
              JOIN sys.tables t ON t.object_id = i.object_id
              JOIN sys.schemas s ON s.schema_id = t.schema_id
              JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
              JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
             WHERE s.name = ? AND t.name = ? AND i.index_id > 0
             ORDER BY i.is_primary_key DESC, i.name, ic.is_included_column, ic.key_ordinal
            """,
            (schema, table_name),
        )
        indexes = _rows_to_dicts(cur)

        cur.execute(
            """
            SELECT fk.name AS fk_name,
                   cp.name AS column_name,
                   sr.name AS referenced_schema,
                   tr.name AS referenced_table,
                   cr.name AS referenced_column,
                   fk.delete_referential_action_desc,
                   fk.update_referential_action_desc
              FROM sys.foreign_keys fk
              JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
              JOIN sys.tables tp ON tp.object_id = fk.parent_object_id
              JOIN sys.schemas sp ON sp.schema_id = tp.schema_id
              JOIN sys.columns cp ON cp.object_id = tp.object_id AND cp.column_id = fkc.parent_column_id
              JOIN sys.tables tr ON tr.object_id = fk.referenced_object_id
              JOIN sys.schemas sr ON sr.schema_id = tr.schema_id
              JOIN sys.columns cr ON cr.object_id = tr.object_id AND cr.column_id = fkc.referenced_column_id
             WHERE sp.name = ? AND tp.name = ?
             ORDER BY fk.name, fkc.constraint_column_id
            """,
            (schema, table_name),
        )
        foreign_keys = _rows_to_dicts(cur)

        cur.execute(
            """
            SELECT tr.name AS trigger_name,
                   tr.is_disabled,
                   tr.is_instead_of_trigger
              FROM sys.triggers tr
              JOIN sys.tables t ON t.object_id = tr.parent_id
              JOIN sys.schemas s ON s.schema_id = t.schema_id
             WHERE s.name = ? AND t.name = ?
             ORDER BY tr.name
            """,
            (schema, table_name),
        )
        triggers = _rows_to_dicts(cur)

    return {
        "schema": schema,
        "table": table_name,
        "columns": columns,
        "indexes": indexes,
        "foreign_keys": foreign_keys,
        "triggers": triggers,
    }