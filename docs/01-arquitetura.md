# 01 — Arquitetura e decisões

## Inventário do lab

| VM | Hostname no Zabbix | IP | Papel | Novo? |
|---|---|---|---|---|
| VM5 | `Zabbix server` (VM `zbx-server`) | 192.168.100.40 | Zabbix + PostgreSQL + Grafana + API de remediação (Docker) | ✅ nova |
| VM3 | `linux-endpoint` | 192.168.100.30 | Ubuntu com Nginx e partição de teste `/mnt/lab-data` | reaproveitada |
| VM2 | `win-srv01` | 192.168.100.20 | Windows Server 2022 (serviço Windows Time) | reaproveitada |
| VM1 | `wazuh-server` | 192.168.100.10 | SIEM Wazuh (monitorado, **não** remediado) | reaproveitada |
| — | `remediation-engine` | — | Host lógico que recebe as métricas da automação | lógico |

Rede: VMnet8 (NAT) 192.168.100.0/24 — a mesma do [soc-lab-wazuh](https://github.com/Pablo-Sec/soc-lab-wazuh).
Kali (.50) não participa deste lab.

**Recursos da VM5:** 4 vCPU, 6 GB RAM, 60 GB disco, Ubuntu Server 24.04 LTS.

## Portas

| Origem → Destino | Porta | Uso |
|---|---|---|
| Zabbix server → agentes | 10050/tcp | Checagens passivas |
| Agentes / sender → Zabbix server | 10051/tcp | Checagens ativas / trapper |
| Navegador → VM5 | 8080/tcp | Interface do Zabbix |
| Navegador → VM5 | 3000/tcp | Grafana |
| API de remediação (container) → VM3 | 22/tcp | SSH do Ansible |
| VM5 localhost | 8000/tcp | API de remediação (**não** exposta na rede) |

## Decisões de projeto (e por quê)

| Decisão | Alternativa descartada | Motivo |
|---|---|---|
| **Zabbix 7.0 LTS** | 8.0 | 7.0 é a LTS mais adotada em produção hoje (suporte até 2029). Migrar para 8.0 fica como evolução. |
| **Docker Compose** na VM5 | Instalar pacotes direto no SO | Sobe/destrói o ambiente em minutos, versões fixas, configuração versionada no Git. |
| **PostgreSQL** | MySQL | Banco padrão recomendado para Zabbix em novas instalações; imagem oficial leve. |
| **Agente instalado no SO** (não em container) | Agent em container | Agente precisa ver o SO real (CPU, disco, processos, systemd). |
| **Provisionar Zabbix pela API** (`provision.py`) | Clicar na interface | Reprodutível, idempotente, revisável em pull request. É o que se espera de "automação". |
| **API própria entre Zabbix e Ansible** | Zabbix chamar o Ansible direto | Lugar único para **guardrails**: autenticação, allowlist, disjuntor, deduplicação, auditoria. |
| **Dois modelos de remediação** | Só um | Nativo (comando remoto) é simples para 1 comando; externo (Ansible) escala para lógica com diagnóstico e verificação. Saber quando usar cada um é o ponto. |
| **Wazuh sem auto-remediação** | Reiniciar automaticamente | SIEM parado pode ser sinal de ataque (T1562 — Impair Defenses). Reiniciar apagaria o sinal. Humano decide. |
| **Partição de teste de 512 MB** | Encher o disco do sistema | Teste realista sem risco de derrubar a VM. |

## Fluxo de dados

1. **Coleta** — o Zabbix server consulta os agentes a cada 30–60 s (porta 10050).
2. **Avaliação** — triggers comparam valores com limites (com histerese no disco).
3. **Ação** — se o trigger tem a tag `remediation`, a ação manda o evento ao webhook;
   se tem `remediation-native`, executa um comando remoto no agente.
4. **Execução** — a API valida e roda o playbook Ansible **só** no host do evento.
5. **Verificação** — o playbook prova que o serviço voltou (HTTP 200 / espaço liberado).
6. **Feedback** — resultado volta ao Zabbix: métricas via `zabbix_sender` (gráficos) e
   comentário + reconhecimento no próprio problema (auditoria).
7. **Visualização** — o Grafana lê o Zabbix pela API com uma conta **somente leitura**.
