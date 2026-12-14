"""Configuração da API de remediação (tudo via variáveis de ambiente)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "sim"}


@dataclass(frozen=True)
class Settings:
    token: str = os.getenv("REMEDIATION_TOKEN", "")
    dry_run: bool = _bool("REMEDIATION_DRY_RUN")
    max_attempts: int = int(os.getenv("REMEDIATION_MAX_ATTEMPTS", "3"))
    window_minutes: int = int(os.getenv("REMEDIATION_WINDOW_MINUTES", "60"))

    zbx_api_url: str = os.getenv("ZBX_API_URL", "http://zabbix-web:8080")
    zbx_server_host: str = os.getenv("ZBX_SERVER_HOST", "zabbix-server")
    zbx_server_port: int = int(os.getenv("ZBX_SERVER_PORT", "10051"))
    zbx_user: str = os.getenv("ZBX_REMEDIATION_USER", "")
    zbx_password: str = os.getenv("ZBX_REMEDIATION_PASSWORD", "")
    engine_host: str = os.getenv("ZBX_ENGINE_HOST", "remediation-engine")

    base_dir: Path = Path(os.getenv("REMEDIATION_BASE_DIR", Path(__file__).resolve().parent.parent))
    log_file: Path = Path(os.getenv("REMEDIATION_LOG_FILE", "/var/log/remediation/remediations.jsonl"))
    heartbeat_seconds: int = int(os.getenv("REMEDIATION_HEARTBEAT_SECONDS", "60"))

    @property
    def catalog_file(self) -> Path:
        return self.base_dir / "catalog.yml"

    @property
    def ansible_dir(self) -> Path:
        return self.base_dir / "ansible"


settings = Settings()
