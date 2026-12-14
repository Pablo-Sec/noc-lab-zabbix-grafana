#!/usr/bin/env bash
# Cenário S5 — rodar na VM1 (wazuh-server). Simula o SIEM parado.
# Esperado: trigger HIGH "SIEM Wazuh: analysisd parado" e NENHUMA auto-remediação
# (decisão de projeto: parar o SIEM pode ser sinal de ataque — quem decide é o analista).
set -euo pipefail
echo "[$(date '+%H:%M:%S')] parando wazuh-manager..."
sudo systemctl stop wazuh-manager
echo "Confira o alerta no Zabbix/Grafana. Depois siga o runbook RB-05 e religue com:"
echo "  sudo systemctl start wazuh-manager && sudo systemctl status wazuh-manager --no-pager"
