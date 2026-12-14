"""Devolve o resultado para o Zabbix (fecha o ciclo da automação).

1. zabbix_sender -> itens trapper do host "remediation-engine" (vira gráfico no Grafana)
2. API -> comentário + reconhecimento no próprio evento (trilha de auditoria no problema)
Falhas aqui são registradas em log, mas nunca derrubam a API.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from zabbix_utils import Sender, ZabbixAPI

from .config import Settings

log = logging.getLogger("remediation.reporting")

RESULT_FAILED, RESULT_OK, RESULT_BLOCKED = 0, 1, 2


class Reporter:
    def __init__(self, settings: Settings) -> None:
        self.s = settings

    def send_metrics(self, values: dict[str, object]) -> None:
        try:
            sender = Sender(server=self.s.zbx_server_host, port=self.s.zbx_server_port)
            for key, value in values.items():
                sender.send_value(self.s.engine_host, key, value)
        except Exception as exc:  # noqa: BLE001 — relatório nunca derruba a API
            log.warning("falha ao enviar métricas ao Zabbix: %s", exc)

    def acknowledge(self, event_id: str, message: str) -> None:
        if not (self.s.zbx_user and self.s.zbx_password):
            log.warning("credenciais da API do Zabbix ausentes; evento %s não comentado", event_id)
            return
        api = None
        try:
            api = ZabbixAPI(url=self.s.zbx_api_url)
            api.login(user=self.s.zbx_user, password=self.s.zbx_password)
            api.event.acknowledge(eventids=[event_id], action=6, message=message[:2000])
        except Exception as exc:  # noqa: BLE001
            log.warning("falha ao comentar o evento %s: %s", event_id, exc)
        finally:
            if api is not None:
                try:
                    api.logout()
                except Exception:  # noqa: BLE001
                    pass

    def write_history(self, record: dict) -> None:
        record = {"timestamp": datetime.now(timezone.utc).isoformat(), **record}
        try:
            self.s.log_file.parent.mkdir(parents=True, exist_ok=True)
            with self.s.log_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:
            log.warning("falha ao gravar histórico: %s", exc)
        log.info("remediação: %s", record)

    def read_history(self, limit: int = 20) -> list[dict]:
        if not self.s.log_file.exists():
            return []
        lines = self.s.log_file.read_text(encoding="utf-8").splitlines()[-limit:]
        return [json.loads(line) for line in reversed(lines) if line.strip()]
