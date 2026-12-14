#!/usr/bin/env bash
# VM3 (linux-endpoint, 192.168.100.30) — prepara os alvos dos cenários de incidente:
#   1) Nginx (serviço que vamos derrubar e a automação vai reerguer)
#   2) Partição de teste /mnt/lab-data (512 MB) — encher ESTA partição é seguro,
#      o disco do sistema nunca é afetado
#   3) Usuário zbxremediate: só login por chave, sudo para UM comando
# Uso: bash preparar-endpoint.sh "ssh-ed25519 AAAA... noc-lab-remediation"
set -euo pipefail

PUBKEY="${1:?cole a chave pública gerada na VM5 entre aspas}"

echo "[1/3] Nginx"
sudo apt-get update
sudo apt-get install -y nginx
sudo systemctl enable --now nginx
if sudo ufw status | grep -q "Status: active"; then
  sudo ufw allow from 192.168.100.0/24 to any port 80 proto tcp comment "Nginx lab"
fi

echo "[2/3] Partição de teste /mnt/lab-data"
IMG=/srv/lab-disk/lab-data.img
if [[ ! -f "$IMG" ]]; then
  sudo mkdir -p /srv/lab-disk
  sudo fallocate -l 512M "$IMG"
  sudo mkfs.ext4 -q -F "$IMG"
fi
sudo mkdir -p /mnt/lab-data
grep -q "$IMG" /etc/fstab || echo "$IMG /mnt/lab-data ext4 loop,defaults 0 0" | sudo tee -a /etc/fstab
sudo systemctl daemon-reload
mountpoint -q /mnt/lab-data || sudo mount /mnt/lab-data
sudo groupadd -f labdata
sudo mkdir -p /mnt/lab-data/cache
sudo chgrp labdata /mnt/lab-data/cache
sudo chmod 2775 /mnt/lab-data/cache   # setgid: arquivos novos herdam o grupo labdata

echo "[3/3] Usuário da automação: zbxremediate"
id zbxremediate &>/dev/null || sudo useradd --create-home --shell /bin/bash zbxremediate
sudo passwd -l zbxremediate               # sem senha: só entra por chave
sudo usermod -aG labdata zbxremediate
sudo install -d -m 700 -o zbxremediate -g zbxremediate /home/zbxremediate/.ssh
echo "$PUBKEY" | sudo tee /home/zbxremediate/.ssh/authorized_keys >/dev/null
sudo chown zbxremediate:zbxremediate /home/zbxremediate/.ssh/authorized_keys
sudo chmod 600 /home/zbxremediate/.ssh/authorized_keys

# Menor privilégio: sudo SOMENTE para reiniciar o nginx. Validado com visudo antes de instalar.
TMP=$(mktemp)
echo "zbxremediate ALL=(root) NOPASSWD: /usr/bin/systemctl restart nginx" > "$TMP"
sudo visudo -cf "$TMP"
sudo install -m 440 -o root -g root "$TMP" /etc/sudoers.d/zbxremediate
rm -f "$TMP"

echo
systemctl is-active nginx
df -h /mnt/lab-data
sudo -l -U zbxremediate | tail -n 2
echo "[OK] endpoint pronto"
