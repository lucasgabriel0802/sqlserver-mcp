"""Query execution, safety guards, and execution plan analysis for SQL Server."""

from __future__ import annotations

import re
from typing import Any

from .connection import ConnectionManager


_READONLY_START = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
_FORBIDDEN_IN_READONLY = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|TRUNCATE|EXEC|EXECUTE|GRANT|REVOKE|DENY|BACKUP|RESTORE|DBCC)\b",
    re.IGNORECASE,
)
_DML_START = re.compile(r"^\s*(INSERT|UPDATE|DELETE|MERGE)\b", re.IGNORECASE)
_DDL_START = re.compile(r"^\s*(CREATE|ALTER|DROP|TRUNCATE)\b", re.IGNORECASE)


def _strip_comments_and_strings(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    no_line = re.sub(r"--.*?$", " ", no_block, flags=re.MULTILINE)
    no_strings = re.sub(r"'(?:''|[^'])*'", "''", no_line)
    return no_strings


def execute_query(cm: ConnectionManager, sql: str, limit: int = 100) -> dict[str, Any]:
    cleaned = _strip_comments_and_strings(sql)
    if not _READONLY_START.match(cleaned):
        raise PermissionError("mssql_query aceita apenas instruções SELECT ou WITH (CTE).")
    if _FORBIDDEN_IN_READONLY.search(cleaned):
        raise PermissionError(
            "Comando bloqueado em mssql_query (somente leitura). Use mssql_execute_dml ou mssql_execute_ddl."
        )

    with cm.connect() as conn:
        cur = conn.cursor()
        cur.execute(sql)
        columns = [c[0] for c in cur.description] if cur.description else []
        rows = cur.fetchmany(limit + 1)
        truncated = len(rows) > limit
        if truncated:
            rows = rows[:limit]
        data = [dict(zip(columns, r)) for r in rows]
        return {
            "row_count": len(data),
            "truncated": truncated,
            "columns": columns,
            "rows": data,
        }


def execute_dml(cm: ConnectionManager, sql: str) -> dict[str, Any]:
    name, cfg = cm.get_active()
    if not cfg.allow_dml:
        raise PermissionError(
            f"DML desabilitado no banco '{name}'. Habilite allow_dml=true para executar INSERT/UPDATE/DELETE."
        )
    cleaned = _strip_comments_and_strings(sql)
    if not _DML_START.match(cleaned):
        raise ValueError("mssql_execute_dml aceita apenas INSERT, UPDATE, DELETE ou MERGE.")

    with cm.connect(autocommit=False) as conn:
        cur = conn.cursor()
        try:
            cur.execute(sql)
            affected = cur.rowcount
            conn.commit()
            return {"status": "committed", "rows_affected": affected}
        except Exception:
            conn.rollback()
            raise


def execute_ddl(cm: ConnectionManager, sql: str) -> dict[str, Any]:
    name, cfg = cm.get_active()
    if not cfg.allow_ddl:
        raise PermissionError(
            f"DDL desabilitado no banco '{name}'. Habilite allow_ddl=true para executar CREATE/ALTER/DROP."
        )
    cleaned = _strip_comments_and_strings(sql)
    if not _DDL_START.match(cleaned):
        raise ValueError("mssql_execute_ddl aceita apenas CREATE, ALTER, DROP ou TRUNCATE.")

    with cm.connect(autocommit=False) as conn:
        cur = conn.cursor()
        try:
            cur.execute(sql)
            conn.commit()
            return {"status": "committed", "message": "DDL executado com sucesso."}
        except Exception:
            conn.rollback()
            raise


def explain_plan(cm: ConnectionManager, sql: str) -> dict[str, Any]:
    cleaned = _strip_comments_and_strings(sql)
    if not _READONLY_START.match(cleaned) or _FORBIDDEN_IN_READONLY.search(cleaned):
        raise PermissionError("mssql_explain_plan aceita apenas consultas SELECT/WITH.")

    with cm.connect(autocommit=True) as conn:
        cur = conn.cursor()
        cur.execute("SET SHOWPLAN_TEXT ON")
        try:
            cur.execute(sql)
            plan_lines: list[str] = []
            while True:
                if cur.description:
                    for row in cur.fetchall():
                        plan_lines.append(str(row[0]))
                if not cur.nextset():
                    break
        finally:
            try:
                cur.execute("SET SHOWPLAN_TEXT OFF")
            except Exception:
                pass

    full_text = "\n".join(plan_lines)
    warnings: list[str] = []
    if "Table Scan" in full_text:
        warnings.append("Detectado Table Scan (tabela sem índice clusterizado/adequado).")
    if "Clustered Index Scan" in full_text or "Index Scan" in full_text:
        warnings.append("Detectado Index/Clustered Index Scan (avaliar seletividade/WHERE/índices).")

    return {
        "plan": plan_lines,
        "warnings": warnings,
    }