# NOC Lab — Monitoramento, Observabilidade e Remediação Automática de Incidentes

🇧🇷 Português | [🇺🇸 English](README.en.md)

Laboratório de **monitoramento e automação de TI** com **Zabbix 7.0 LTS**, **Grafana** e uma
**API de remediação** própria (Python + Ansible). Quando um serviço cai, o Zabbix detecta, a
automação corrige, **verifica** se a correção funcionou e devolve o resultado para o Zabbix —
com proteções para não piorar o incidente.

> **Status:** ✅ Concluído — 5 cenários de incidente executados e medidos (dez/2026)

---

## O que este projeto demonstra

| Área | Na prática |
|---|---|
| **Monitoramento (Zabbix)** | 5 hosts Linux/Windows, templates oficiais + **5 templates próprios**, triggers com histerese e tags |
| **Observabilidade (Grafana)** | 2 dashboards **provisionados como código** (visão geral do NOC + painel de remediação) |
| **Automação / Remediação** | Webhook do Zabbix → API FastAPI → **playbooks Ansible**; e remediação **nativa** por comando remoto |
| **Segurança da automação** | Token, allowlist de ações e hosts, **disjuntor** anti-loop, deduplicação, dry-run, usuário com sudo para **1 comando** |
| **Infra como código** | `docker compose`, provisionamento do Zabbix pela **API** (`provision.py`), dashboards gerados por script |
| **Gestão de serviço** | Serviços de negócio + **SLA mensal (meta 99,5%)**, tuning de falso positivo como código |
| **Documentação** | Arquitetura, instalação passo a passo, **runbooks** por incidente, cenários de teste com evidências |

## Arquitetura

![Diagrama de arquitetura do NOC Lab](diagramas/arquitetura.svg)

```mermaid
flowchart LR
    subgraph VMnet8["Rede isolada VMnet8 — 192.168.100.0/24"]
        subgraph VM5["VM5 zbx-server .40 (Docker)"]
            ZS[Zabbix Server 7.0]
            ZW[Zabbix Web]
            PG[(PostgreSQL)]
            GF[Grafana]
            RA[API de Remediação<br/>FastAPI + Ansible]
        end
        VM3["VM3 linux-endpoint .30<br/>Nginx + /mnt/lab-data"]
        VM2["VM2 win-srv01 .20<br/>Windows Time"]
        VM1["VM1 wazuh-server .10<br/>SIEM Wazuh"]
    end
    ZS -- "coleta 10050/tcp" --> VM3 & VM2 & VM1
    ZS --- PG
    ZW --- PG
    GF -- "API Zabbix (leitura)" --> ZW
    ZS -- "webhook (evento)" --> RA
    RA -- "SSH + Ansible" --> VM3
    RA -- "resultado (sender + comentário)" --> ZS
    ZS -. "comando remoto nativo" .-> VM2
```

### Ciclo de vida de um incidente (cenário S1 — Nginx cai)

```mermaid
sequenceDiagram
    participant N as Nginx (VM3)
    participant Z as Zabbix
    participant A as API de Remediação
    participant P as Ansible
    N->>Z: porta 80 não responde (2 checagens)
    Z->>Z: trigger HIGH "Nginx fora do ar" (tag remediation=restart-nginx)
    Z->>A: webhook com evento + tags
    A->>A: token ✔ catálogo ✔ host ✔ duplicado? ✔ disjuntor ✔
    A-->>Z: comentário "iniciando (tentativa 1/3)"
    A->>P: restart_service.yml --limit linux-endpoint
    P->>N: diagnóstico → restart → verifica HTTP 200
    P-->>A: rc=0, duração
    A-->>Z: zabbix_sender (resultado/duração) + comentário "SUCESSO em Xs"
    N->>Z: porta 80 OK → problema RESOLVIDO
```

## Cenários de incidente — resultados medidos

Todos os números abaixo foram **observados** no laboratório (13/12/2026 e 10/12/2026), não estimados.

| # | Incidente | Resposta | Detecção (TTD) | Correção |
|---|---|---|---|---|
| S1 | Nginx parado | Webhook → Ansible reinicia e valida HTTP 200 | 55 s | **2,63 s** |
| S2 | Partição `/mnt/lab-data` em 89% | Webhook → Ansible apaga `*.tmp` (sem sudo); fecha < 70% | 32 s | **3,38 s** (89% → 1%) |
| S3 | Windows Time parado | **Comando remoto nativo** do Zabbix | 15 s | mesmo segundo |
| S4 | Nginx caindo 4× seguidas | 3 remediações; na 4ª o **disjuntor bloqueia** e escala | 56–60 s | 2,5–3,1 s · 🛑 4ª bloqueada |
| S5 | SIEM Wazuh parado | **Sem automação de propósito** → analista investiga | 64 s | ~3 min (humano) |

Linha do tempo de cada cenário: [docs/06-cenarios-incidentes.md](docs/06-cenarios-incidentes.md) · Prints: [evidencias/](evidencias/README.md)

### Problemas reais encontrados (e corrigidos) durante os testes

| Sintoma | Causa raiz | Correção |
|---|---|---|
| Ação do webhook `Failed`, sem mensagem clara | Na API do Zabbix 7.0, o media type nasce **desabilitado** se `status` for omitido | `status: 0` no `provision.py` |
| Ansible: "playbook could not be found" | `COPY` do Docker preservou permissões 700 vindas do `scp`; usuário sem privilégio não lia a pasta | `RUN chmod -R a+rX /app` no Dockerfile |
| Comando remoto `Failed: Unknown metric system.run` | O curinga do `AllowKey` não atravessa a vírgula de `system.run[cmd,modo]` | `AllowKey=system.run[net start W32Time,*]` |
| Alerta "StateRepository is not running" | Serviço sob demanda do Windows (falso positivo) | Exclusão no LLD **só nesse host**, via macro, como código |

Nos dois casos de falha, a automação **falhou de forma segura**: abriu alerta para humano em vez de insistir.

## Estrutura do repositório

```
docker/                 docker-compose.yml, .env.example, Grafana (provisionamento + dashboards)
zabbix/                 provision.py (API) e o script JS do webhook
remediation/            API FastAPI, catálogo (allowlist), playbooks Ansible, testes
scripts/                instalação por VM e scripts de caos (cenários S1–S5)
docs/                   arquitetura, instalação, monitoramento, dashboards, automação, cenários, runbooks
evidencias/             prints de cada fase
diagramas/              diagrama de arquitetura
```

## Documentação

1. [Arquitetura e decisões](docs/01-arquitetura.md)
2. [Instalação passo a passo](docs/02-instalacao.md)
3. [Monitoramento no Zabbix](docs/03-monitoramento-zabbix.md)
4. [Dashboards no Grafana](docs/04-dashboards-grafana.md)
5. [Automação e remediação](docs/05-automacao-remediacao.md)
6. [Cenários de incidente](docs/06-cenarios-incidentes.md)
7. [Runbooks](docs/07-runbooks.md)
8. [Competências demonstradas](docs/08-competencias.md)

## Roadmap

- [x] Fase 1 — VM5 `zbx-server` (Ubuntu 24.04, .40)
- [x] Fase 2 — Stack Docker (Zabbix + PostgreSQL + Grafana)
- [x] Fase 3 — Agentes nos hosts + provisionamento via API
- [x] Fase 4 — API de remediação + usuário restrito + chave SSH
- [x] Fase 5 — Dashboards no Grafana
- [x] Fase 6 — Cenários S1–S5 com evidências
- [x] Fase 7 — Tuning, SLA, revisão de segurança e publicação

## Próximos passos (o que um NOC de produção ainda teria)

- **Notificação para pessoas** (e-mail / Teams / Telegram) com escalonamento por horário
- **Monitoramento de rede via SNMP** (switches, roteadores, links)
- **Janelas de manutenção** para silenciar alertas planejados
- **Criptografia PSK/TLS** entre servidor e agentes (hoje: sem criptografia, rede isolada)
- **Integração com ITSM** (abrir chamado automático no GLPI/ServiceNow)
- Alta disponibilidade do Zabbix server

## Projeto relacionado

[soc-lab-wazuh](https://github.com/Pablo-Sec/soc-lab-wazuh) — o SOC lab (SIEM Wazuh) que este NOC lab também monitora.
