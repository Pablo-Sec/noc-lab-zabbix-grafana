# Evidências

Prints reais tirados durante a execução do laboratório (dez/2026). Nenhum mostra senha ou token.

| Pasta | O que prova |
|---|---|
| `fase2/` | Stack Docker no ar, plugin Zabbix do Grafana assinado, dashboards provisionados como código |
| `fase3/` | `provision.py` criando tudo pela API, 4 agentes com ZBX verde, agente Windows configurado, Grafana com dados |
| `fase4/` | Usuário de automação com sudo para **1 comando**, 9 testes passando, API no ar, Ansible alcançando o endpoint, token errado → 401 |
| `fase6/` | Cenários S1–S5: falhas encontradas (`S*-0`, `S3-1`), correções e os resultados medidos |
| `fase7/` | Tuning do falso positivo, serviços de negócio e relatório de SLA |

Observação: `fase3/F3-3` mostra a linha `AllowKey` **original**, com o bug corrigido depois no cenário S3
(`fase6/S3-1` e `S3-2`).
