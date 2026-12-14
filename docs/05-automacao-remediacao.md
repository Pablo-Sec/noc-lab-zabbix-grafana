# 05 — Automação e remediação de incidentes

## Dois modelos de remediação

| | **Nativa** (comando remoto do Zabbix) | **Externa** (webhook → API → Ansible) |
|---|---|---|
| Cenário | S3 — Windows Time | S1 Nginx, S2 disco |
| Como | Ação do Zabbix executa `net start W32Time` pelo agente | Ação chama o webhook; a API roda um playbook |
| Peças | Só Zabbix + agente | Zabbix + API + Ansible + SSH |
| Bom para | 1 comando simples, idempotente | Diagnóstico, várias etapas, **verificação** do resultado, vários sistemas |
| Limites | Sem verificação, sem lógica, depende de `AllowKey` | Mais peças para manter |

Saber **quando usar cada um** é a lição: comece simples (nativo) e evolua para o externo
quando precisar de lógica, verificação e auditoria.

## Componentes da API ([`remediation/`](../remediation))

| Arquivo | Responsabilidade |
|---|---|
| `app/main.py` | Endpoints `/webhook/zabbix`, `/health`, `/history`; orquestra o fluxo |
| `app/catalog.py` + `catalog.yml` | **Allowlist**: quais ações existem e em quais hosts podem rodar |
| `app/guardrails.py` | **Disjuntor** (tentativas por janela) e **deduplicação** de eventos |
| `app/runner.py` | Executa `ansible-playbook --limit <host>` com timeout |
| `app/reporting.py` | `zabbix_sender` (métricas), comentário/reconhecimento no evento, histórico JSONL |
| `ansible/playbooks/*.yml` | Diagnóstico → correção → **verificação** |
| `tests/` | Testes unitários dos guardrails e do catálogo |

## Guardrails — como a automação evita piorar um incidente

| Risco | Proteção |
|---|---|
| Alguém chamar a API e mandar executar coisas | Token compartilhado (comparação em tempo constante), API só em `127.0.0.1` + rede Docker |
| Trigger pedir uma ação inexistente/maliciosa | **Allowlist** em `catalog.yml`; nomes de playbook sem caminho (`../` é rejeitado) |
| Ação rodar no host errado | `allowed_hosts` por ação + `ansible-playbook --limit <host do evento>` |
| Webhook reenviado = execução dupla | Deduplicação por `event_id` |
| **Loop**: serviço cai, reinicia, cai de novo... | **Disjuntor**: máx. 3 tentativas por host+ação em 60 min; depois **bloqueia e escala** |
| Playbook travado | Timeout por ação (`timeout_seconds`) |
| Automação disparando automação | Triggers do motor não têm a tag `remediation` |
| Credencial com poder demais | Usuário `zbxremediate`: sem senha, só chave, `sudo` para **um** comando; limpeza de disco sem sudo (grupo `labdata`) |
| Servidor falso no lugar do endpoint | `known_hosts` fixo + `StrictHostKeyChecking=yes` |
| Testar sem risco | `REMEDIATION_DRY_RUN=true` → Ansible em `--check` |
| Automação morrer em silêncio | Heartbeat + trigger `nodata` de 3 min |
| Sem rastreabilidade | Cada passo vira comentário no evento do Zabbix + linha em `remediations.jsonl` |

> Por que **não** usar `become: true` no Ansible? O `become` executa um shell Python como root,
> então exigiria `sudo` amplo. Chamando `sudo -n /usr/bin/systemctl restart nginx` direto, o
> sudoers libera **só** esse comando. Troca de conveniência por menor privilégio — documentada.

## Contrato do webhook

`POST /webhook/zabbix` — header `X-Remediation-Token: <token>`

```json
{
  "event_id": "12345",
  "event_value": "1",
  "host": "linux-endpoint",
  "host_ip": "192.168.100.30",
  "trigger_name": "Nginx fora do ar em linux-endpoint",
  "severity": "High",
  "event_time": "2026.12.10 10:00:00",
  "tags": [{"tag": "remediation", "value": "restart-nginx"}]
}
```

| Resposta | Quando |
|---|---|
| `202 accepted` | Validado; playbook roda em segundo plano |
| `202 blocked` | Fora do catálogo, host não autorizado ou disjuntor aberto (resultado = 2, escala) |
| `202 duplicate-ignored` | Evento já processado |
| `202 recovery-logged` | Evento de recuperação (só registra) |
| `401` | Token inválido |

## Testes unitários

```bash
cd remediation
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
python -m pytest -v
```

## Como adicionar uma nova remediação

1. Escreva o playbook em `remediation/ansible/playbooks/` (diagnóstico → correção → verificação).
2. Registre no `catalog.yml` com `allowed_hosts`.
3. Se precisar de privilégio, libere **só o comando exato** no sudoers do host.
4. Crie o trigger com a tag `remediation=<nome-da-ação>` (no `provision.py`).
5. Escreva o runbook manual em [07-runbooks.md](07-runbooks.md) — a automação pode falhar.
6. Teste primeiro com `REMEDIATION_DRY_RUN=true`.
