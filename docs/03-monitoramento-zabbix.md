# 03 — Monitoramento no Zabbix

Tudo abaixo é criado por [`zabbix/provision.py`](../zabbix/provision.py) — nada é clicado à mão.

## Hosts e templates

| Host | Grupo | Templates |
|---|---|---|
| Zabbix server (VM5) | Lab/Infra | Linux by Zabbix agent, Docker by Zabbix agent 2, Zabbix server health |
| linux-endpoint | Lab/Linux | Linux by Zabbix agent, **LAB Nginx**, **LAB Disco lab-data** |
| win-srv01 | Lab/Windows | Windows by Zabbix agent, **LAB Windows Time** |
| wazuh-server | Lab/Security | Linux by Zabbix agent, **LAB Wazuh manager** |
| remediation-engine | Lab/Infra | **LAB Remediation engine** |

Templates oficiais dão a base (CPU, memória, disco, rede, serviços).
Os templates **LAB** são as soluções de monitoramento criadas para este ambiente.

## Templates próprios

### LAB Nginx
| Item | Chave | Intervalo |
|---|---|---|
| Nginx: porta HTTP 80 respondendo | `net.tcp.service[http,,80]` | 30s |
| Nginx: processos em execução | `proc.num[nginx]` | 30s |

**Trigger** — *Nginx fora do ar* (HIGH): `max(/LAB Nginx/net.tcp.service[http,,80],#2)=0`
→ exige **2 falhas seguidas** para evitar falso positivo por uma checagem perdida.
Tags: `remediation=restart-nginx`, `service=nginx`, `scope=availability`.

### LAB Disco lab-data
| Item | Chave | Intervalo |
|---|---|---|
| Lab-data: espaço usado (%) | `vfs.fs.size[/mnt/lab-data,pused]` | 30s |

**Trigger** — *Partição acima de 80%* (AVERAGE), com **histerese**:
problema em `> 80`, só normaliza em `< 70`. Sem isso, um disco oscilando em 79–81%
abriria e fecharia alertas sem parar ("flapping").
Tag: `remediation=cleanup-lab-data`.

### LAB Windows Time
| Item | Chave | Intervalo |
|---|---|---|
| Serviço W32Time: estado | `service.info[W32Time,state]` (0 = rodando) | 30s |

**Trigger** — *Windows Time parado* (AVERAGE): `last(...)<>0`.
Por que esse serviço? Sem hora sincronizada, logs de máquinas diferentes ficam fora de
ordem e a correlação no SIEM quebra — ligação direta com o SOC lab.
Tag: `remediation-native=start-w32time`.

### LAB Wazuh manager
| Item | Chave | Intervalo |
|---|---|---|
| Wazuh: processos wazuh-analysisd | `proc.num[wazuh-analysisd]` | 1m |
| Wazuh: processos wazuh-remoted | `proc.num[wazuh-remoted]` | 1m |

**Trigger** — *SIEM Wazuh: analysisd parado* (HIGH). Tags `scope=security`, `escalation=human`.
**Sem** tag de remediação: decisão humana (ver [01-arquitetura.md](01-arquitetura.md)).

### LAB Remediation engine (itens *trapper*, alimentados pela API)
| Item | Tipo | Significado |
|---|---|---|
| Remediação: resultado | uint + value map | 0 Falhou · 1 Sucesso · 2 Bloqueada |
| Remediação: duração | float (s) | Tempo do playbook |
| Remediação: última execução | texto | `host | ação | STATUS em Xs` |
| Remediação: heartbeat da API | uint | 1 a cada 60 s |

Triggers (todos **sem** tag `remediation` — automação não pode disparar automação):
- *Auto-remediação FALHOU* (HIGH, fechamento manual)
- *Auto-remediação BLOQUEADA pelo guardrail* (AVERAGE, fechamento manual)
- *API de remediação sem heartbeat há 3 minutos* (HIGH) — `nodata(...,3m)=1`
  → **monitorar o monitor**: se a automação morrer, alguém fica sabendo.

Itens trapper só aceitam dados vindos de `172.20.0.0/24` (rede Docker) — ninguém de fora
consegue forjar um "sucesso".

## Boas práticas aplicadas

- **Tags em tudo** — triggers e itens com tags permitem filtrar ações, painéis e relatórios.
- **Link de runbook no trigger** (campo URL) — quem recebe o alerta chega direto no procedimento.
- **Severidade com critério** — HIGH = impacto em serviço/segurança; AVERAGE = degradação.
- **Ações por tag, não por nome de trigger** — novo trigger com a tag já entra na automação.
- **Contas de serviço com papel "User"** e permissão de leitura só nos grupos `Lab/*`.
