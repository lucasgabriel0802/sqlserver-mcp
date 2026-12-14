"""FastMCP server entrypoint for Microsoft SQL Server."""

from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from .analyzer import execute_ddl, execute_dml, execute_query, explain_plan
from .connection import ConnectionManager
from .inspector import inspect_table, list_procedures, list_tables, list_views
from .telemetry import database_health


mcp = MCPServer("sqlserver")
cm = ConnectionManager()


def _json(data: Any) -> str:
    return json.dumps(data, indent=2, default=str, ensure_ascii=False)


@mcp.tool()
def mssql_create_config(path: str | None = None, overwrite: bool = False) -> str:
    """Create a starter .sqlserver-mcp.json configuration file."""
    target = cm.create_config(path=path, overwrite=overwrite)
    return _json({"status": "created", "path": str(target)})


@mcp.tool()
def mssql_list_databases() -> str:
    """List configured SQL Server databases and indicate the active one (passwords masked)."""
    items = []
    for name, cfg in cm.databases.items():
        items.append(
            {
                "name": name,
                "active": name == cm.active_name,
                "server": cfg.server,
                "port": cfg.port,
                "database": cfg.database,
                "trusted_connection": cfg.trusted_connection,
                "user": cfg.user if not cfg.trusted_connection else "(Windows Auth)",
                "allow_dml": cfg.allow_dml,
                "allow_ddl": cfg.allow_ddl,
                "description": cfg.description,
            }
        )
    return _json({"config_path": str(cm.config_path), "databases": items})


@mcp.tool()
def mssql_use_database(name: str) -> str:
    """Switch the active SQL Server database configuration."""
    cfg = cm.use_database(name)
    return _json({"active": name, "server": cfg.server, "database": cfg.database})


@mcp.tool()
def mssql_configure_database(
    name: str,
    server: str | None = None,
    database: str | None = None,
    port: int | None = None,
    trusted_connection: bool | None = None,
    user: str | None = None,
    password: str | None = None,
    encrypt: str | None = None,
    trust_server_certificate: bool | None = None,
    allow_dml: bool | None = None,
    allow_ddl: bool | None = None,
    description: str | None = None,
) -> str:
    """Create or update a named SQL Server database configuration."""
    cfg = cm.configure_database(
        name=name,
        server=server,
        database=database,
        port=port,
        trusted_connection=trusted_connection,
        user=user,
        password=password,
        encrypt=encrypt,
        trust_server_certificate=trust_server_certificate,
        allow_dml=allow_dml,
        allow_ddl=allow_ddl,
        description=description,
    )
    return _json({"status": "saved", "name": name, "server": cfg.server, "database": cfg.database})


@mcp.tool()
def mssql_reload_config() -> str:
    """Reload database configurations from disk."""
    cm.reload()
    return _json({"status": "reloaded", "active": cm.active_name, "count": len(cm.databases)})


@mcp.tool()
def mssql_list_tables(schema: str | None = None) -> str:
    """List user tables in the active SQL Server database."""
    return _json(list_tables(cm, schema=schema))


@mcp.tool()
def mssql_list_views(schema: str | None = None) -> str:
    """List views in the active SQL Server database."""
    return _json(list_views(cm, schema=schema))


@mcp.tool()
def mssql_list_procedures(schema: str | None = None) -> str:
    """List stored procedures in the active SQL Server database."""
    return _json(list_procedures(cm, schema=schema))


@mcp.tool()
def mssql_inspect_table(table_name: str, schema: str = "dbo") -> str:
    """Inspect columns, primary key, indexes, foreign keys, and triggers of a table."""
    return _json(inspect_table(cm, table_name=table_name, schema=schema))


@mcp.tool()
def mssql_explain_plan(sql: str) -> str:
    """Analyze the SQL Server execution plan (SET SHOWPLAN_TEXT ON) without executing the query."""
    return _json(explain_plan(cm, sql=sql))


@mcp.tool()
def mssql_query(sql: str, limit: int = 100) -> str:
    """Execute a read-only SELECT/WITH query on the active SQL Server database."""
    return _json(execute_query(cm, sql=sql, limit=limit))


@mcp.tool()
def mssql_execute_dml(sql: str) -> str:
    """Execute INSERT/UPDATE/DELETE/MERGE when allow_dml=true on the active database."""
    return _json(execute_dml(cm, sql=sql))


@mcp.tool()
def mssql_execute_ddl(sql: str) -> str:
    """Execute CREATE/ALTER/DROP/TRUNCATE when allow_ddl=true on the active database."""
    return _json(execute_ddl(cm, sql=sql))


@mcp.tool()
def mssql_database_health() -> str:
    """Return SQL Server database health: version, file sizes, active/blocked requests, and index fragmentation."""
    return _json(database_health(cm))


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()