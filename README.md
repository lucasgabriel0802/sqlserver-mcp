# sqlserver-mcp

Open-source **Model Context Protocol (MCP)** Server for **Microsoft SQL Server** — multi-database management, schema inspection, execution plans, and health diagnostics.

Inspired by [`firebird-mcp`](https://github.com/lucasgabriel0802/firebird-mcp).

## Features

- **Multi-database management** via `.sqlserver-mcp.json` (or `SQLSERVER_MCP_CONFIG`) with dynamic switching (`mssql_use_database`).
- **Authentication**: supports both **SQL Server Authentication** and **Windows Authentication** (`trusted_connection`), with automatic ODBC driver detection (`ODBC Driver 18/17 for SQL Server`).
- **Read-only by default**: `mssql_query` enforces `SELECT` / `WITH` queries only; write operations require explicit `allow_dml` or `allow_ddl` flags per database.
- **Schema inspection**: list tables (with approximate row counts), views, stored procedures, and inspect columns, indexes, primary keys, foreign keys, and triggers.
- **Execution plan analysis**: analyze query plans via `SET SHOWPLAN_TEXT ON` without executing the query, highlighting Table Scans and Index Scans.
- **Database health**: check SQL Server version, file sizes/space used, active/blocked requests, and top fragmented indexes.

## Requirements

- Python 3.10+
- Microsoft ODBC Driver 18 (or 17) for SQL Server

## Installation

```bash
git clone https://github.com/lucasgabriel0802/sqlserver-mcp.git
cd sqlserver-mcp
python -m venv .venv
.venv\Scripts\activate
pip install -e .
```

## Configuration

Copy `.sqlserver-mcp.example.json` to `.sqlserver-mcp.json` and configure your databases:

```json
{
  "default": "principal",
  "databases": {
    "principal": {
      "server": "localhost\\SQLEXPRESS",
      "port": 1433,
      "database": "MyDatabase",
      "trusted_connection": true,
      "user": "",
      "password": "",
      "encrypt": "yes",
      "trust_server_certificate": true,
      "allow_dml": false,
      "allow_ddl": false,
      "description": "Primary database (read-only)"
    }
  }
}
```

### MCP Client Configuration (`mcp_config.json`)

```json
{
  "mcpServers": {
    "sqlserver": {
      "command": "C:\\MCP\\sqlserver-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "sqlserver_mcp.server"],
      "env": {
        "SQLSERVER_MCP_CONFIG": "C:\\MCP\\sqlserver-mcp\\.sqlserver-mcp.json"
      }
    }
  }
}
```

## Available Tools (14)

| Category | Tool | Description |
| :--- | :--- | :--- |
| Config | `mssql_create_config` | Create a starter `.sqlserver-mcp.json` |
| Config | `mssql_list_databases` | List configured databases (passwords masked) |
| Config | `mssql_use_database` | Switch active database |
| Config | `mssql_configure_database` | Create or update a database entry |
| Config | `mssql_reload_config` | Reload configuration from disk |
| Inspection | `mssql_list_tables` | List user tables with approximate row counts |
| Inspection | `mssql_list_views` | List user views |
| Inspection | `mssql_list_procedures` | List stored procedures |
| Inspection | `mssql_inspect_table` | Inspect columns, indexes, FKs, and triggers |
| Query | `mssql_query` | Execute read-only `SELECT` / `WITH` queries |
| Query | `mssql_execute_dml` | Execute `INSERT`/`UPDATE`/`DELETE`/`MERGE` (`allow_dml=true`) |
| Query | `mssql_execute_ddl` | Execute `CREATE`/`ALTER`/`DROP`/`TRUNCATE` (`allow_ddl=true`) |
| Performance | `mssql_explain_plan` | Analyze execution plan (`SET SHOWPLAN_TEXT ON`) |
| Health | `mssql_database_health` | Check version, files, locks/blocking, and fragmentation |