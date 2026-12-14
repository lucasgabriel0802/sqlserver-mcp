"""Multi-database configuration and pyodbc connection manager for SQL Server."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import pyodbc


DEFAULT_CONFIG_FILENAME = ".sqlserver-mcp.json"


def detect_odbc_driver() -> str:
    """Return the newest installed SQL Server ODBC driver."""
    preferred = [
        "ODBC Driver 18 for SQL Server",
        "ODBC Driver 17 for SQL Server",
        "ODBC Driver 13 for SQL Server",
        "SQL Server Native Client 11.0",
        "SQL Server",
    ]
    installed = set(pyodbc.drivers())
    for drv in preferred:
        if drv in installed:
            return drv
    for drv in sorted(installed, reverse=True):
        if "SQL Server" in drv:
            return drv
    raise RuntimeError(
        "Nenhum driver ODBC para SQL Server encontrado. Instale o ODBC Driver 18 for SQL Server."
    )


@dataclass
class DatabaseConfig:
    server: str
    database: str
    port: int = 1433
    trusted_connection: bool = False
    user: str = ""
    password: str = ""
    driver: str = ""
    encrypt: str = "yes"
    trust_server_certificate: bool = True
    allow_dml: bool = False
    allow_ddl: bool = False
    timeout: int = 15
    description: str = ""

    def build_connection_string(self) -> str:
        drv = self.driver or detect_odbc_driver()
        server_part = self.server
        if self.port and "," not in server_part and "\\" not in server_part:
            server_part = f"{self.server},{self.port}"

        parts = [
            f"DRIVER={{{drv}}}",
            f"SERVER={server_part}",
            f"DATABASE={self.database}",
        ]
        if self.trusted_connection:
            parts.append("Trusted_Connection=yes")
        else:
            parts.append(f"UID={self.user}")
            parts.append(f"PWD={self.password}")

        if "ODBC Driver 18" in drv or "ODBC Driver 17" in drv:
            parts.append(f"Encrypt={self.encrypt}")
            parts.append(
                f"TrustServerCertificate={'yes' if self.trust_server_certificate else 'no'}"
            )
        return ";".join(parts)


class ConnectionManager:
    """Manages named SQL Server database configurations and active selection."""

    def __init__(self, config_path: str | None = None) -> None:
        self.config_path = self._resolve_config_path(config_path)
        self.databases: dict[str, DatabaseConfig] = {}
        self.active_name: str | None = None
        if self.config_path.exists():
            self.reload()

    @staticmethod
    def _resolve_config_path(explicit: str | None) -> Path:
        if explicit:
            return Path(explicit).expanduser().resolve()
        env_path = os.getenv("SQLSERVER_MCP_CONFIG")
        if env_path:
            return Path(env_path).expanduser().resolve()
        cwd_path = Path.cwd() / DEFAULT_CONFIG_FILENAME
        if cwd_path.exists():
            return cwd_path
        home_path = Path.home() / DEFAULT_CONFIG_FILENAME
        if home_path.exists():
            return home_path
        return cwd_path

    def reload(self) -> None:
        if not self.config_path.exists():
            raise FileNotFoundError(f"Arquivo de configuração não encontrado: {self.config_path}")
        raw = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.databases = {}
        for name, cfg in raw.get("databases", {}).items():
            self.databases[name] = DatabaseConfig(**cfg)
        default_name = raw.get("default")
        if default_name and default_name in self.databases:
            self.active_name = default_name
        elif self.databases:
            self.active_name = next(iter(self.databases))
        else:
            self.active_name = None

    def save(self) -> None:
        payload = {
            "default": self.active_name or "",
            "databases": {name: asdict(cfg) for name, cfg in self.databases.items()},
        }
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def create_config(self, path: str | None = None, overwrite: bool = False) -> Path:
        target = Path(path).expanduser().resolve() if path else self.config_path
        if target.exists() and not overwrite:
            raise FileExistsError(f"Arquivo já existe: {target}")
        self.config_path = target
        self.databases = {
            "principal": DatabaseConfig(
                server="localhost",
                database="master",
                trusted_connection=True,
                description="Exemplo local (ajuste server, database e autenticação)",
            )
        }
        self.active_name = "principal"
        self.save()
        return target

    def use_database(self, name: str) -> DatabaseConfig:
        if name not in self.databases:
            available = ", ".join(self.databases.keys()) or "(nenhum)"
            raise KeyError(f"Banco '{name}' não encontrado. Disponíveis: {available}")
        self.active_name = name
        return self.databases[name]

    def configure_database(self, name: str, **kwargs: Any) -> DatabaseConfig:
        if name in self.databases:
            cfg = self.databases[name]
            for k, v in kwargs.items():
                if v is not None and hasattr(cfg, k):
                    setattr(cfg, k, v)
        else:
            if "server" not in kwargs or "database" not in kwargs:
                raise ValueError("Novo banco exige ao menos 'server' e 'database'.")
            filtered = {k: v for k, v in kwargs.items() if v is not None}
            cfg = DatabaseConfig(**filtered)
            self.databases[name] = cfg
        if not self.active_name:
            self.active_name = name
        self.save()
        return cfg

    def get_active(self) -> tuple[str, DatabaseConfig]:
        if not self.active_name or self.active_name not in self.databases:
            raise RuntimeError(
                "Nenhum banco ativo configurado. Use mssql_create_config ou mssql_configure_database."
            )
        return self.active_name, self.databases[self.active_name]

    def connect(self, autocommit: bool = False) -> pyodbc.Connection:
        _, cfg = self.get_active()
        conn_str = cfg.build_connection_string()
        return pyodbc.connect(conn_str, timeout=cfg.timeout, autocommit=autocommit)