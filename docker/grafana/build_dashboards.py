#!/usr/bin/env python3
"""Gera os dashboards do Grafana como código (dashboards/*.json).

Mudou um painel? Edite aqui e rode:  python3 docker/grafana/build_dashboards.py
(Ajustes finos feitos na UI podem ser exportados por cima do JSON — ambos são versionados.)
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "dashboards"
DS = {"type": "alexanderzobnin-zabbix-datasource", "uid": "zabbix"}
LAB = "/^Lab\\//"   # regex do plugin Zabbix: todos os grupos "Lab/..."

_next_id = 0


def pid() -> int:
    global _next_id
    _next_id += 1
    return _next_id


def metric(ref: str, item: str, group: str = LAB, host: str = "/.*/") -> dict:
    return {"refId": ref, "datasource": DS, "queryType": "0",
            "group": {"filter": group}, "host": {"filter": host},
            "itemTag": {"filter": ""}, "item": {"filter": item},
            "functions": [], "options": {"showDisabledItems": False, "skipEmptyValues": False,
                                         "useZabbixValueMapping": True}}


def text_query(ref: str, item: str, host: str) -> dict:
    q = metric(ref, item, group="/.*/", host=host)
    q["queryType"] = "2"
    q["textFilter"] = ""
    q["useCaptureGroups"] = False
    return q


def problems_query(ref: str, tags: str = "") -> dict:
    return {"refId": ref, "datasource": DS, "queryType": "5",
            "group": {"filter": "/.*/"}, "host": {"filter": "/.*/"},
            "proxy": {"filter": ""}, "trigger": {"filter": ""}, "tags": {"filter": tags},
            "showProblems": "problems",
            "options": {"minSeverity": 0, "acknowledged": 2, "hostsInMaintenance": False,
                        "limit": 100, "sortProblems": "default",
                        "severities": [0, 1, 2, 3, 4, 5]}}


def grid(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def timeseries(title, targets, pos, unit="percent", max_=None, desc=""):
    defaults = {"unit": unit, "custom": {"lineWidth": 2, "fillOpacity": 10}}
    if max_ is not None:
        defaults["max"] = max_
        defaults["min"] = 0
    return {"id": pid(), "type": "timeseries", "title": title, "description": desc,
            "datasource": DS, "gridPos": pos, "targets": targets,
            "fieldConfig": {"defaults": defaults, "overrides": []},
            "options": {"legend": {"displayMode": "table", "placement": "bottom",
                                   "calcs": ["lastNotNull", "max"]},
                        "tooltip": {"mode": "multi"}}}


def stat(title, targets, pos, unit="none", thresholds=None, mappings=None, desc=""):
    return {"id": pid(), "type": "stat", "title": title, "description": desc,
            "datasource": DS, "gridPos": pos, "targets": targets,
            "fieldConfig": {"defaults": {
                "unit": unit, "mappings": mappings or [],
                "thresholds": {"mode": "absolute", "steps": thresholds or [
                    {"color": "green", "value": None}]}}, "overrides": []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                        "colorMode": "background", "graphMode": "area", "textMode": "value_and_name"}}


def problems(title, pos, tags=""):
    return {"id": pid(), "type": "alexanderzobnin-zabbix-triggers-panel", "title": title,
            "datasource": DS, "gridPos": pos, "targets": [problems_query("A", tags)],
            "options": {"layout": "table", "showTags": True, "showDatasourceName": False,
                        "hostField": True, "severityField": True, "statusField": True,
                        "ackField": True, "ageField": True, "descriptionField": True,
                        "pageSize": 10}}


def up_down_mappings():
    return [{"type": "value", "options": {
        "0": {"text": "FORA DO AR", "color": "red"},
        "1": {"text": "OK", "color": "green"}}}]


def dashboard(uid, title, panels, tags):
    return {"uid": uid, "title": title, "tags": tags, "timezone": "browser",
            "schemaVersion": 39, "version": 1, "editable": True, "refresh": "30s",
            "time": {"from": "now-3h", "to": "now"}, "panels": panels,
            "templating": {"list": []}, "annotations": {"list": []}}


def visao_geral():
    p = [
        problems("Problemas ativos no lab", grid(0, 0, 24, 7)),
        stat("Nginx (linux-endpoint)", [metric("A", "Nginx: porta HTTP 80 respondendo")],
             grid(0, 7, 6, 4), mappings=up_down_mappings(),
             thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}]),
        stat("Windows Time (win-srv01)", [metric("A", "/Serviço W32Time/")], grid(6, 7, 6, 4),
             mappings=[{"type": "value", "options": {"0": {"text": "RODANDO", "color": "green"}}},
                       {"type": "range", "options": {"from": 1, "to": 255,
                                                     "result": {"text": "PARADO", "color": "red"}}}],
             thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}]),
        stat("Wazuh analysisd (processos)", [metric("A", "Wazuh: processos wazuh-analysisd")],
             grid(12, 7, 6, 4),
             thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}],
             desc="0 = SIEM cego. Sem auto-remediação: escala para humano (RB-05)."),
        stat("Partição /mnt/lab-data", [metric("A", "Lab-data: espaço usado (%)")],
             grid(18, 7, 6, 4), unit="percent",
             thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 70},
                         {"color": "red", "value": 80}]),
        timeseries("CPU por host", [metric("A", "CPU utilization")], grid(0, 11, 12, 8), max_=100),
        timeseries("Memória por host", [metric("A", "Memory utilization")], grid(12, 11, 12, 8),
                   max_=100),
        timeseries("Partição /mnt/lab-data — gatilho 80% / normaliza 70%",
                   [metric("A", "Lab-data: espaço usado (%)")], grid(0, 19, 12, 8), max_=100,
                   desc="Histerese: o problema só fecha abaixo de 70% para evitar alerta piscando."),
        timeseries("Disponibilidade do Nginx (1 = OK, 0 = fora)",
                   [metric("A", "Nginx: porta HTTP 80 respondendo")], grid(12, 19, 12, 8),
                   unit="none", max_=1),
    ]
    return dashboard("noc-lab-overview", "NOC Lab — Visão geral", p, ["noc-lab", "zabbix"])


def remediacao():
    result_map = [{"type": "value", "options": {
        "0": {"text": "FALHOU", "color": "red"},
        "1": {"text": "SUCESSO", "color": "green"},
        "2": {"text": "BLOQUEADA", "color": "orange"}}}]
    p = [
        stat("Último resultado", [metric("A", "Remediação: resultado", group="/.*/",
                                         host="remediation-engine")],
             grid(0, 0, 6, 5), mappings=result_map,
             thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1},
                         {"color": "orange", "value": 2}]),
        stat("Duração da última remediação", [metric("A", "Remediação: duração", group="/.*/",
                                                     host="remediation-engine")],
             grid(6, 0, 6, 5), unit="s",
             thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 60},
                         {"color": "red", "value": 110}],
             desc="Tempo do playbook (diagnóstico + correção + verificação)."),
        stat("Heartbeat da API", [metric("A", "Remediação: heartbeat da API", group="/.*/",
                                         host="remediation-engine")],
             grid(12, 0, 6, 5), mappings=[{"type": "value", "options": {
                 "1": {"text": "ONLINE", "color": "green"}}}],
             desc="A API envia 1 a cada 60s. Sem dados por 3 min = trigger HIGH no Zabbix."),
        {"id": pid(), "type": "table", "title": "Última execução", "datasource": DS,
         "gridPos": grid(18, 0, 6, 5),
         "targets": [text_query("A", "Remediação: última execução", "remediation-engine")]},
        timeseries("Duração das remediações (s)",
                   [metric("A", "Remediação: duração", group="/.*/", host="remediation-engine")],
                   grid(0, 5, 12, 8), unit="s"),
        timeseries("Resultado ao longo do tempo (1 = sucesso, 0 = falha, 2 = bloqueada)",
                   [metric("A", "Remediação: resultado", group="/.*/", host="remediation-engine")],
                   grid(12, 5, 12, 8), unit="none"),
        problems("Problemas com remediação automática (tag remediation)", grid(0, 13, 24, 8),
                 tags="remediation"),
        problems("Escalados para humano (tag escalation)", grid(0, 21, 24, 7),
                 tags="escalation"),
    ]
    return dashboard("noc-lab-remediation", "NOC Lab — Remediação automática", p,
                     ["noc-lab", "automation"])


def main():
    OUT.mkdir(exist_ok=True)
    for name, build in (("01-visao-geral.json", visao_geral), ("02-remediacao.json", remediacao)):
        (OUT / name).write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n",
                                encoding="utf-8")
        print(f"gerado: {OUT / name}")


if __name__ == "__main__":
    main()
