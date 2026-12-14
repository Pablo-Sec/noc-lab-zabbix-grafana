#!/usr/bin/env bash
# VM5 (zbx-server, 192.168.100.40) — instala Docker Engine + Compose pelo repositório oficial.
# Uso: bash 01-instalar-docker.sh   (depois faça logout/login para o grupo docker valer)
set -euo pipefail

sudo apt-get update
sudo apt-get install -y ca-certificates curl git python3-venv

sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"

docker --version || true
docker compose version || true
echo "[OK] Docker instalado. Saia e entre de novo na sessão SSH para usar docker sem sudo."
