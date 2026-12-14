# 04 — Dashboards no Grafana

## Como o Grafana se conecta

- **Plugin:** Zabbix para Grafana (`alexanderzobnin-zabbix-app`), instalado na subida do container.
- **Datasource provisionado** em [`docker/grafana/provisioning/datasources/zabbix.yml`](../docker/grafana/provisioning/datasources/zabbix.yml)
  usando a conta **somente leitura** `svc-grafana`. O Admin do Zabbix nunca é usado pelo Grafana.
- **Dashboards como código:** [`docker/grafana/build_dashboards.py`](../docker/grafana/build_dashboards.py)
  gera os JSON em `docker/grafana/dashboards/`, que o Grafana carrega da pasta **NOC Lab**.

## Dashboard 1 — NOC Lab · Visão geral

Pensado para a "TV do NOC": o que está quebrado agora e onde.

| Painel | Tipo | Pergunta que responde |
|---|---|---|
| Problemas ativos no lab | Problems (Zabbix) | O que está quebrado agora, há quanto tempo, já foi reconhecido? |
| Nginx / Windows Time / Wazuh / Disco | Stat com cores | Os serviços críticos estão de pé? |
| CPU por host / Memória por host | Time series | Algum host está saturado? |
| Partição /mnt/lab-data | Time series | Quando cruzou 80% e quando voltou abaixo de 70%? |
| Disponibilidade do Nginx | Time series | Quanto tempo ficou fora (MTTR visual)? |

## Dashboard 2 — NOC Lab · Remediação automática

Pensado para o time de automação: a automação está funcionando e é confiável?

| Painel | Pergunta |
|---|---|
| Último resultado / Duração / Heartbeat / Última execução | A automação está viva e o que fez por último? |
| Duração das remediações | Está ficando mais lenta? |
| Resultado ao longo do tempo | Quantas falhas e bloqueios? |
| Problemas com tag `remediation` | Quais incidentes a automação tratou? (comentários dela aparecem no problema) |
| Escalados para humano (tag `escalation`) | O que precisa de gente agora? |

## Ajustando painéis

1. Edite na interface do Grafana (o provisionamento permite `allowUiUpdates`).
2. *Share → Export → Save to file* e substitua o JSON em `docker/grafana/dashboards/`.
3. Ou altere o `build_dashboards.py` e rode `python3 docker/grafana/build_dashboards.py`.
4. Commit — o dashboard fica versionado como qualquer código.

> Os nomes de item nos filtros (ex.: `CPU utilization`) precisam ser iguais aos do Zabbix.
> Se um painel aparecer vazio, confira o nome em *Latest data* e ajuste o filtro.

## Evidências

_Preencher após a Fase 5 com prints em `evidencias/fase5/`._
