#!/usr/bin/env bash
# VM5 — permite ao Zabbix Agent 2 ler o Docker (template "Docker by Zabbix agent 2").
# Rode DEPOIS de: bash ../comum/instalar-agente-linux.sh "Zabbix server" "192.168.100.40,172.20.0.0/24"
set -euo pipefail

# O agente roda como usuário "zabbix"; ler /var/run/docker.sock exige o grupo docker.
# Atenção: o grupo docker equivale a root na VM — aceitável no lab, documentado no README.
sudo usermod -aG docker zabbix
sudo systemctl restart zabbix-agent2

# Libera a porta 10050 para a rede dos containers (o zabbix-server conecta por 172.20.0.1)
if sudo ufw status | grep -q "Status: active"; then
  sudo ufw allow from 172.20.0.0/24 to any port 10050 proto tcp comment "Zabbix server container"
fi
echo "[OK] agente com acesso ao Docker"
