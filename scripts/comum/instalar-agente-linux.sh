#!/usr/bin/env bash
# Instala e configura o Zabbix Agent 2 (7.0 LTS) em Ubuntu 24.04.
# Uso: bash instalar-agente-linux.sh <hostname-no-zabbix> [servidores-permitidos]
#   VM3:  bash instalar-agente-linux.sh linux-endpoint
#   VM1:  bash instalar-agente-linux.sh wazuh-server
#   VM5:  bash instalar-agente-linux.sh "Zabbix server" "192.168.100.40,172.20.0.0/24"
set -euo pipefail

HOSTNAME_ZBX="${1:?informe o hostname do Zabbix}"
SERVERS="${2:-192.168.100.40}"
ZBX_SERVER="192.168.100.40"
CONF=/etc/zabbix/zabbix_agent2.conf
PKG=zabbix-release_latest_7.0+ubuntu24.04_all.deb

cd /tmp
wget -q "https://repo.zabbix.com/zabbix/7.0/ubuntu/pool/main/z/zabbix-release/${PKG}"
sudo dpkg -i "${PKG}"
sudo apt-get update
sudo apt-get install -y zabbix-agent2

# Server = quem pode CONSULTAR o agente (checks passivos, porta 10050)
# ServerActive = para onde o agente ENVIA dados (checks ativos, porta 10051)
sudo sed -i "s|^Server=.*|Server=${SERVERS}|"            "$CONF"
sudo sed -i "s|^ServerActive=.*|ServerActive=${ZBX_SERVER}|" "$CONF"
sudo sed -i "s|^Hostname=.*|Hostname=${HOSTNAME_ZBX}|"    "$CONF"

# Firewall: se o UFW estiver ativo, libera a 10050 só para o servidor Zabbix
if sudo ufw status | grep -q "Status: active"; then
  sudo ufw allow from "${ZBX_SERVER}" to any port 10050 proto tcp comment "Zabbix agent"
fi

sudo systemctl enable --now zabbix-agent2
sudo systemctl restart zabbix-agent2
systemctl is-active zabbix-agent2
sudo grep -E "^(Server|ServerActive|Hostname)=" "$CONF"   # o .conf é 640 root:zabbix
echo "[OK] agente instalado como '${HOSTNAME_ZBX}'"
