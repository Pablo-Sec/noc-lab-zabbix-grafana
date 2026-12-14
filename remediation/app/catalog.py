"""Catálogo (allowlist) de remediações permitidas.

Só o que está em catalog.yml pode ser executado. O trigger do Zabbix diz QUAL
remediação quer (tag "remediation"); o catálogo diz SE pode e ONDE pode.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Remediation:
    name: str
    playbook: str
    description: str
    allowed_hosts: tuple[str, ...]
    extra_vars: dict = field(default_factory=dict)
    timeout_seconds: int = 120


class CatalogError(ValueError):
    pass


def load_catalog(path: Path) -> dict[str, Remediation]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = data.get("remediations") or {}
    catalog: dict[str, Remediation] = {}
    for name, cfg in entries.items():
        if not cfg.get("playbook") or not cfg.get("allowed_hosts"):
            raise CatalogError(f"remediação '{name}' precisa de 'playbook' e 'allowed_hosts'")
        playbook = cfg["playbook"]
        if "/" in playbook or "\\" in playbook or ".." in playbook:
            raise CatalogError(f"playbook inválido em '{name}': use só o nome do arquivo")
        catalog[name] = Remediation(
            name=name,
            playbook=playbook,
            description=cfg.get("description", ""),
            allowed_hosts=tuple(cfg["allowed_hosts"]),
            extra_vars=dict(cfg.get("extra_vars") or {}),
            timeout_seconds=int(cfg.get("timeout_seconds", 120)),
        )
    return catalog


def tag_value(tags: list[dict], name: str) -> str | None:
    """Retorna o valor da tag `name` no formato {EVENT.TAGSJSON} do Zabbix."""
    for tag in tags or []:
        if tag.get("tag") == name:
            return (tag.get("value") or "").strip() or None
    return None
