#!/usr/bin/env bash
# Cenário S2 — rodar na VM3 (linux-endpoint). Enche SOMENTE a partição de teste de 512 MB.
# Esperado: trigger ">80%" -> Ansible apaga *.tmp -> uso cai abaixo de 70% -> problema resolve.
set -euo pipefail
DIR=/mnt/lab-data/cache
mountpoint -q /mnt/lab-data || { echo "ERRO: /mnt/lab-data não está montada"; exit 1; }
df -h /mnt/lab-data
echo "[$(date '+%H:%M:%S')] criando arquivo temporário de 400 MB..."
sudo fallocate -l 400M "$DIR/dump-$(date +%s).tmp"
df -h /mnt/lab-data
echo "Observando a cada 10s (Ctrl+C para sair):"
while true; do
  printf '[%s] %s\n' "$(date '+%H:%M:%S')" "$(df -h /mnt/lab-data | tail -n 1)"
  sleep 10
done
