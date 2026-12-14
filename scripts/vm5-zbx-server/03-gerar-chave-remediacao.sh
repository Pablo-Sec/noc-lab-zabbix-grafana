#!/usr/bin/env bash
# VM5 — gera a chave SSH exclusiva da automação e o known_hosts fixo.
# Uso (da raiz do repositório): bash scripts/vm5-zbx-server/03-gerar-chave-remediacao.sh
set -euo pipefail

SECRETS=docker/secrets
mkdir -p "$SECRETS"
chmod 700 "$SECRETS"

if [[ ! -f "$SECRETS/remediation_ssh_key" ]]; then
  # Chave ed25519 SEM senha (a automação roda sozinha) — por isso o usuário remoto é
  # extremamente restrito (sudo para 1 comando) e a chave nunca sai desta pasta.
  ssh-keygen -t ed25519 -N "" -C "noc-lab-remediation" -f "$SECRETS/remediation_ssh_key"
fi
chmod 600 "$SECRETS/remediation_ssh_key"

# Fixa a identidade do linux-endpoint: se a chave do host mudar, o Ansible recusa conectar.
ssh-keyscan -t ed25519 192.168.100.30 > "$SECRETS/known_hosts"
chmod 644 "$SECRETS/known_hosts"

echo
echo "Chave PÚBLICA (copie para o linux-endpoint no passo seguinte):"
cat "$SECRETS/remediation_ssh_key.pub"
