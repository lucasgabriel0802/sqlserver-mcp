"""Database health and diagnostics for SQL Server."""

from __future__ import annotations

from typing import Any

from .connection import ConnectionManager
from .inspector import _rows_to_dicts


def database_health(cm: ConnectionManager) -> dict[str, Any]:
    with cm.connect() as conn:
        cur = conn.cursor()

        cur.execute(
            """
            SELECT DB_NAME() AS database_name,
                   @@VERSION AS sql_version,
                   SERVERPROPERTY('Edition') AS edition
            """
        )
        server_info = _rows_to_dicts(cur)

        cur.execute(
            """
            SELECT name AS logical_name,
                   type_desc,
                   CAST(size * 8.0 / 1024 AS DECIMAL(18, 2)) AS size_mb,
                   CAST(FILEPROPERTY(name, 'SpaceUsed') * 8.0 / 1024 AS DECIMAL(18, 2)) AS used_mb
              FROM sys.database_files
            """
        )
        files = _rows_to_dicts(cur)

        cur.execute(
            """
            SELECT r.session_id,
                   r.blocking_session_id,
                   r.status,
                   r.command,
                   r.wait_type,
                   r.wait_time AS wait_time_ms,
                   r.total_elapsed_time AS elapsed_ms,
                   s.login_name,
                   s.host_name,
                   s.program_name
              FROM sys.dm_exec_requests r
              JOIN sys.dm_exec_sessions s ON s.session_id = r.session_id
             WHERE r.session_id <> @@SPID
               AND s.is_user_process = 1
             ORDER BY r.total_elapsed_time DESC
            """
        )
        active_requests = _rows_to_dicts(cur)

        cur.execute(
            """
            SELECT TOP 10
                   OBJECT_NAME(ips.object_id) AS table_name,
                   i.name AS index_name,
                   CAST(ips.avg_fragmentation_in_percent AS DECIMAL(5, 2)) AS avg_fragmentation_pct,
                   ips.page_count
              FROM sys.dm_db_index_physical_stats(DB_ID(), NULL, NULL, NULL, 'LIMITED') ips
              JOIN sys.indexes i ON i.object_id = ips.object_id AND i.index_id = ips.index_id
             WHERE ips.index_id > 0
               AND ips.page_count > 100
             ORDER BY ips.avg_fragmentation_in_percent DESC
            """
        )
        fragmented_indexes = _rows_to_dicts(cur)

    return {
        "server": server_info[0] if server_info else {},
        "files": files,
        "active_requests": active_requests,
        "blocking_count": sum(1 for r in active_requests if r.get("blocking_session_id", 0) > 0),
        "top_fragmented_indexes": fragmented_indexes,
    }