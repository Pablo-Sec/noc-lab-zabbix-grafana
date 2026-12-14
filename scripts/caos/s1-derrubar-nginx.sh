#!/usr/bin/env bash
# Cenário S1 — rodar na VM3 (linux-endpoint). Simula queda do serviço web.
# Esperado: trigger "Nginx fora do ar" (~30-60s) -> webhook -> Ansible reinicia -> problema resolve.
set -euo pipefail
echo "[$(date '+%H:%M:%S')] parando nginx..."
sudo systemctl stop nginx
systemctl is-active nginx || true
echo "Acompanhe: Zabbix > Monitoring > Problems  |  Grafana > NOC Lab > Remediação automática"
echo "Observando o estado do nginx a cada 10s (Ctrl+C para sair):"
while true; do
  printf '[%s] nginx=%s\n' "$(date '+%H:%M:%S')" "$(systemctl is-active nginx || true)"
  sleep 10
done
