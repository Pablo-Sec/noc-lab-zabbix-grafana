#!/usr/bin/env bash
# Cenário S4 — rodar na VM3. Testa o DISJUNTOR da automação.
# Derruba o nginx 4 vezes seguidas, sempre esperando a automação reerguer.
# Esperado: tentativas 1-3 remediadas; na 4ª a API BLOQUEIA e escala para humano
# (trigger "Auto-remediação BLOQUEADA pelo guardrail"). O nginx fica parado de propósito.
set -euo pipefail
for i in 1 2 3 4; do
  echo "[$(date '+%H:%M:%S')] queda $i/4"
  sudo systemctl stop nginx
  if [[ $i -lt 4 ]]; then
    echo "  aguardando a automação reerguer o nginx..."
    until systemctl is-active --quiet nginx; do sleep 5; done
    echo "  [$(date '+%H:%M:%S')] nginx voltou. Esperando o Zabbix fechar o problema (90s)..."
    sleep 90
  fi
done
echo "Agora confira: o problema do nginx deve continuar aberto + trigger de BLOQUEIO."
echo "Para encerrar o teste (ação humana do runbook RB-04):  sudo systemctl start nginx"
