# 08 — Competências demonstradas

Mapeamento entre o que vagas de **Estágio em Monitoramento e Automação de TI** pedem e onde
este projeto prova cada ponto.

## Responsabilidades típicas da vaga

| Responsabilidade | Evidência no projeto |
|---|---|
| Administração e configuração do **Zabbix** | Stack 7.0 LTS em Docker, hosts, grupos, contas de serviço, media type, ações ([03](03-monitoramento-zabbix.md)) |
| Criação de **novas soluções de monitoramento** | 5 templates próprios (Nginx, disco, Windows Time, Wazuh, motor de automação) com triggers, tags, histerese e `nodata` |
| Desenvolvimento e atualização de **dashboards no Grafana** | 2 dashboards provisionados e gerados por código ([04](04-dashboards-grafana.md)) |
| **Integração** monitoramento ↔ automação | Webhook do Zabbix → API → Ansible → resultado de volta ao Zabbix (sender + API) |
| **Remediação de incidentes** | 4 cenários remediados/contidos + 1 escalado de propósito ([06](06-cenarios-incidentes.md)) |
| **Documentação técnica** e melhoria de processos | Arquitetura, instalação, 5 runbooks, troubleshooting, decisões registradas |

## Requisitos e diferenciais

| Requisito | Evidência |
|---|---|
| Lógica de programação | API em Python (FastAPI), disjuntor, deduplicação, testes unitários |
| Infraestrutura e redes | Rede isolada, portas, firewall (UFW/Windows), NAT Docker, SSH com known_hosts |
| Linux | Ubuntu, systemd, sudoers, partição loop, permissões com setgid |
| Windows | Agente MSI, serviços, firewall, `AllowKey` |
| Ferramentas de automação | Ansible, Docker Compose, API do Zabbix, webhook |
| Zabbix e Grafana | Projeto inteiro |

## Perguntas de entrevista que este projeto prepara

1. Qual a diferença entre **item, trigger e ação** no Zabbix?
2. Checagem **passiva x ativa** — quem abre a conexão e em que porta?
3. O que é **histerese** e por que usei no trigger de disco?
4. Por que o trigger do Nginx usa `max(...,#2)` e não `last()`?
5. Quando usar **comando remoto nativo** e quando usar **webhook + Ansible**?
6. Como evitar que uma automação entre em **loop** ou piore o incidente?
7. Por que o Wazuh **não** é reiniciado automaticamente?
8. Como você monitora a **própria automação**?
9. Por que o Grafana usa uma conta **somente leitura** no Zabbix?
10. O que é **MTTR** e como esse projeto ajuda a reduzi-lo?
