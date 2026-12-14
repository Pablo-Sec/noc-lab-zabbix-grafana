#!/usr/bin/env python3
"""
Provisiona o Zabbix do NOC Lab via API (configuração como código).

O que este script cria/atualiza (idempotente: pode rodar várias vezes):
  - Grupos de hosts (Lab/*) e grupo de templates (Templates/Lab)
  - 5 templates próprios (Nginx, disco lab-data, Windows Time, Wazuh, motor de remediação)
  - Hosts do lab com seus templates
  - Contas de serviço svc-grafana (leitura) e svc-remediation (webhook + reconhecimento)
  - Media type webhook que chama a API de remediação
  - Script de comando remoto (remediação nativa no Windows)
  - 2 ações: remediação externa (webhook -> Ansible) e nativa (comando remoto)
  - Tuning (exclusão de falso positivo no Windows), serviços de negócio e SLA mensal

Uso (na VM5, a partir da raiz do repositório):
    python3 -m venv .venv && . .venv/bin/activate
    pip install -r zabbix/requirements.txt
    python3 zabbix/provision.py            # pede a senha do Admin do Zabbix
"""
from __future__ import annotations

import getpass
import os
import sys
import time
from pathlib import Path

from zabbix_utils import ZabbixAPI

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / "docker" / ".env"
WEBHOOK_JS = Path(__file__).resolve().parent / "mediatype" / "remediation-webhook.js"

RUNBOOK_BASE = os.getenv(
    "RUNBOOK_BASE",
    "https://github.com/Pablo-Sec/noc-lab-zabbix-grafana/blob/main/docs/07-runbooks.md",
)

# Constantes da API do Zabbix 7.0
ITEM_AGENT, ITEM_TRAPPER = 0, 2
VT_FLOAT, VT_TEXT, VT_UINT = 0, 4, 3
SEV_WARNING, SEV_AVERAGE, SEV_HIGH = 2, 3, 4
ROLE_USER = "1"
PERM_READ = 2
COND_TAG_NAME, OP_EQUAL = 25, 0
OPER_MESSAGE, OPER_REMOTE_CMD = 0, 1
MEDIATYPE_WEBHOOK = 4
ACK_AND_MESSAGE = 6  # 2 (reconhecer) + 4 (adicionar mensagem)

LAB_TRAPPER_NET = "172.20.0.0/24"  # rede Docker de onde a API de remediação envia dados


# ----------------------------------------------------------------------------- utilidades
def load_env(path: Path) -> None:
    """Carrega docker/.env para os.environ (sem sobrescrever o que já existe)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.split(" #")[0].strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def need(name: str) -> str:
    value = os.getenv(name, "")
    if not value or value == "TROQUE-ME":
        sys.exit(f"[ERRO] variável {name} não definida (veja docker/.env)")
    return value


def log(msg: str) -> None:
    print(f"  - {msg}")


# ----------------------------------------------------------------------------- get-or-create
def hostgroup(api: ZabbixAPI, name: str) -> str:
    found = api.hostgroup.get(filter={"name": [name]})
    if found:
        return found[0]["groupid"]
    log(f"grupo de hosts criado: {name}")
    return api.hostgroup.create(name=name)["groupids"][0]


def templategroup(api: ZabbixAPI, name: str) -> str:
    found = api.templategroup.get(filter={"name": [name]})
    if found:
        return found[0]["groupid"]
    log(f"grupo de templates criado: {name}")
    return api.templategroup.create(name=name)["groupids"][0]


def template(api: ZabbixAPI, name: str, tgroup_id: str | None = None) -> str:
    found = api.template.get(filter={"host": [name]})
    if found:
        return found[0]["templateid"]
    if tgroup_id is None:
        sys.exit(f"[ERRO] template padrão não encontrado: {name}")
    log(f"template criado: {name}")
    return api.template.create(host=name, groups=[{"groupid": tgroup_id}])["templateids"][0]


def valuemap(api: ZabbixAPI, hostid: str, name: str, mappings: dict[str, str]) -> str:
    found = api.valuemap.get(hostids=[hostid], filter={"name": [name]})
    if found:
        return found[0]["valuemapid"]
    return api.valuemap.create(
        hostid=hostid,
        name=name,
        mappings=[{"value": k, "newvalue": v} for k, v in mappings.items()],
    )["valuemapids"][0]


def item(api: ZabbixAPI, hostid: str, key: str, **params) -> str:
    found = api.item.get(hostids=[hostid], filter={"key_": [key]})
    if found:
        api.item.update(itemid=found[0]["itemid"], **params)
        return found[0]["itemid"]
    log(f"item criado: {params['name']}")
    return api.item.create(hostid=hostid, key_=key, **params)["itemids"][0]


def trigger(api: ZabbixAPI, hostid: str, description: str, **params) -> str:
    found = api.trigger.get(hostids=[hostid], filter={"description": [description]})
    if found:
        api.trigger.update(triggerid=found[0]["triggerid"], **params)
        return found[0]["triggerid"]
    log(f"trigger criado: {description}")
    return api.trigger.create(description=description, **params)["triggerids"][0]


def agent_interface(ip: str) -> dict:
    return {"type": 1, "main": 1, "useip": 1, "ip": ip, "dns": "", "port": "10050"}


def host(api: ZabbixAPI, name: str, ip: str | None, groups: list[str], templates: list[str]) -> str:
    found = api.host.get(
        filter={"host": [name]},
        selectParentTemplates=["templateid"],
        selectHostGroups=["groupid"],
        selectInterfaces=["interfaceid", "ip"],
    )
    if not found:
        params = {
            "host": name,
            "groups": [{"groupid": g} for g in groups],
            "templates": [{"templateid": t} for t in templates],
        }
        if ip:
            params["interfaces"] = [agent_interface(ip)]
        log(f"host criado: {name} ({ip or 'sem interface'})")
        return api.host.create(**params)["hostids"][0]

    h = found[0]
    hostid = h["hostid"]
    linked = {t["templateid"] for t in h["parentTemplates"]}
    in_groups = {g["groupid"] for g in h["hostgroups"]}
    missing_t = [t for t in templates if t not in linked]
    missing_g = [g for g in groups if g not in in_groups]
    if missing_t or missing_g:
        api.host.massadd(
            hosts=[{"hostid": hostid}],
            templates=[{"templateid": t} for t in missing_t],
            groups=[{"groupid": g} for g in missing_g],
        )
        log(f"host atualizado: {name} (+{len(missing_t)} templates, +{len(missing_g)} grupos)")
    if ip and h["interfaces"] and h["interfaces"][0]["ip"] != ip:
        api.hostinterface.update(interfaceid=h["interfaces"][0]["interfaceid"], ip=ip, useip=1)
        log(f"interface de {name} ajustada para {ip}")
    return hostid


# ----------------------------------------------------------------------------- templates do lab
def build_templates(api: ZabbixAPI, tg: str) -> dict[str, str]:
    t = {}

    # 1) Nginx — disponibilidade do serviço web (remediação externa via Ansible)
    t["nginx"] = tid = template(api, "LAB Nginx", tg)
    item(api, tid, "net.tcp.service[http,,80]", name="Nginx: porta HTTP 80 respondendo",
         type=ITEM_AGENT, value_type=VT_UINT, delay="30s",
         tags=[{"tag": "component", "value": "nginx"}])
    item(api, tid, "proc.num[nginx]", name="Nginx: processos em execução",
         type=ITEM_AGENT, value_type=VT_UINT, delay="30s",
         tags=[{"tag": "component", "value": "nginx"}])
    trigger(api, tid, "Nginx fora do ar em {HOST.NAME}",
            expression="max(/LAB Nginx/net.tcp.service[http,,80],#2)=0",
            priority=SEV_HIGH, manual_close=0,
            comments="2 checagens seguidas sem resposta na porta 80. "
                     "Remediação automática: reinício do serviço via Ansible.",
            url=f"{RUNBOOK_BASE}#rb-01--nginx-fora-do-ar",
            tags=[{"tag": "remediation", "value": "restart-nginx"},
                  {"tag": "service", "value": "nginx"},
                  {"tag": "scope", "value": "availability"}])

    # 2) Disco — partição dedicada do lab (remediação externa via Ansible)
    t["disk"] = tid = template(api, "LAB Disco lab-data", tg)
    item(api, tid, "vfs.fs.size[/mnt/lab-data,pused]", name="Lab-data: espaço usado (%)",
         type=ITEM_AGENT, value_type=VT_FLOAT, delay="30s", units="%",
         tags=[{"tag": "component", "value": "storage"}])
    trigger(api, tid, "Partição /mnt/lab-data acima de 80% em {HOST.NAME}",
            expression="last(/LAB Disco lab-data/vfs.fs.size[/mnt/lab-data,pused])>80",
            recovery_mode=1,  # histerese: só normaliza abaixo de 70%
            recovery_expression="last(/LAB Disco lab-data/vfs.fs.size[/mnt/lab-data,pused])<70",
            priority=SEV_AVERAGE,
            url=f"{RUNBOOK_BASE}#rb-02--disco-lab-data-cheio",
            tags=[{"tag": "remediation", "value": "cleanup-lab-data"},
                  {"tag": "scope", "value": "capacity"}])

    # 3) Windows Time — remediação NATIVA do Zabbix (comando remoto no agente)
    t["w32time"] = tid = template(api, "LAB Windows Time", tg)
    item(api, tid, "service.info[W32Time,state]", name="Serviço W32Time: estado (0 = rodando)",
         type=ITEM_AGENT, value_type=VT_UINT, delay="30s",
         tags=[{"tag": "component", "value": "time-sync"}])
    trigger(api, tid, "Serviço Windows Time parado em {HOST.NAME}",
            expression="last(/LAB Windows Time/service.info[W32Time,state])<>0",
            priority=SEV_AVERAGE,
            comments="Sem sincronismo de hora, os logs perdem a ordem e a correlação no SIEM quebra.",
            url=f"{RUNBOOK_BASE}#rb-03--windows-time-parado",
            tags=[{"tag": "remediation-native", "value": "start-w32time"},
                  {"tag": "service", "value": "w32time"}])

    # 4) Wazuh — monitorar o SIEM. SEM auto-remediação: decisão humana.
    t["wazuh"] = tid = template(api, "LAB Wazuh manager", tg)
    for proc in ("wazuh-analysisd", "wazuh-remoted"):
        item(api, tid, f"proc.num[{proc}]", name=f"Wazuh: processos {proc}",
             type=ITEM_AGENT, value_type=VT_UINT, delay="1m",
             tags=[{"tag": "component", "value": "siem"}])
    trigger(api, tid, "SIEM Wazuh: analysisd parado em {HOST.NAME}",
            expression="last(/LAB Wazuh manager/proc.num[wazuh-analysisd])=0",
            priority=SEV_HIGH,
            comments="O SOC está cego enquanto o analysisd estiver parado. Escalar para o analista.",
            url=f"{RUNBOOK_BASE}#rb-05--siem-wazuh-parado",
            tags=[{"tag": "scope", "value": "security"},
                  {"tag": "escalation", "value": "human"}])

    # 5) Motor de remediação — dados enviados pela própria API (zabbix_sender)
    t["engine"] = tid = template(api, "LAB Remediation engine", tg)
    vm = valuemap(api, tid, "Resultado da remediação",
                  {"0": "Falhou", "1": "Sucesso", "2": "Bloqueada (guardrail)"})
    trap = {"type": ITEM_TRAPPER, "trapper_hosts": LAB_TRAPPER_NET,
            "tags": [{"tag": "component", "value": "automation"}]}
    item(api, tid, "remediation.result", name="Remediação: resultado", value_type=VT_UINT,
         valuemapid=vm, **trap)
    item(api, tid, "remediation.duration", name="Remediação: duração", value_type=VT_FLOAT,
         units="s", **trap)
    item(api, tid, "remediation.last", name="Remediação: última execução", value_type=VT_TEXT, **trap)
    item(api, tid, "remediation.heartbeat", name="Remediação: heartbeat da API",
         value_type=VT_UINT, **trap)
    # Estes triggers NÃO têm a tag "remediation" de propósito (evita loop de automação).
    trigger(api, tid, "Auto-remediação FALHOU — intervenção humana necessária",
            expression="last(/LAB Remediation engine/remediation.result)=0",
            priority=SEV_HIGH, manual_close=1,
            url=f"{RUNBOOK_BASE}#rb-04--auto-remediação-falhou-ou-bloqueada",
            tags=[{"tag": "escalation", "value": "human"}])
    trigger(api, tid, "Auto-remediação BLOQUEADA pelo guardrail — intervenção humana necessária",
            expression="last(/LAB Remediation engine/remediation.result)=2",
            priority=SEV_AVERAGE, manual_close=1,
            url=f"{RUNBOOK_BASE}#rb-04--auto-remediação-falhou-ou-bloqueada",
            tags=[{"tag": "escalation", "value": "human"}])
    trigger(api, tid, "API de remediação sem heartbeat há 3 minutos",
            expression="nodata(/LAB Remediation engine/remediation.heartbeat,3m)=1",
            priority=SEV_HIGH,
            url=f"{RUNBOOK_BASE}#rb-04--auto-remediação-falhou-ou-bloqueada",
            tags=[{"tag": "escalation", "value": "human"}])
    return t


# ----------------------------------------------------------------------------- usuários, mídia e ações
def mediatype(api: ZabbixAPI, url: str, token: str) -> str:
    name = "Remediation API (webhook)"
    params = [
        {"name": "url", "value": url},
        {"name": "token", "value": token},
        {"name": "event_id", "value": "{EVENT.ID}"},
        {"name": "event_value", "value": "{EVENT.VALUE}"},
        {"name": "host", "value": "{HOST.HOST}"},
        {"name": "host_ip", "value": "{HOST.IP}"},
        {"name": "trigger_name", "value": "{EVENT.NAME}"},
        {"name": "severity", "value": "{EVENT.SEVERITY}"},
        {"name": "event_time", "value": "{EVENT.DATE} {EVENT.TIME}"},
        {"name": "tags", "value": "{EVENT.TAGSJSON}"},
    ]
    body = {
        # Atenção: na API do Zabbix 7.0 um media type nasce DESABILITADO (status=1) se
        # isto for omitido — a ação dispara, mas o envio falha em silêncio (lição do S1).
        "status": 0,
        "script": WEBHOOK_JS.read_text(encoding="utf-8"),
        "parameters": params,
        "timeout": "10s",
        "message_templates": [
            {"eventsource": 0, "recovery": 0, "subject": "PROBLEM: {EVENT.NAME}", "message": "{EVENT.NAME}"},
            {"eventsource": 0, "recovery": 1, "subject": "RESOLVED: {EVENT.NAME}", "message": "{EVENT.NAME}"},
        ],
    }
    found = api.mediatype.get(filter={"name": [name]})
    if found:
        api.mediatype.update(mediatypeid=found[0]["mediatypeid"], **body)
        return found[0]["mediatypeid"]
    log(f"media type criado: {name}")
    return api.mediatype.create(name=name, type=MEDIATYPE_WEBHOOK, **body)["mediatypeids"][0]


def usergroup(api: ZabbixAPI, name: str, group_ids: list[str]) -> str:
    rights = [{"id": g, "permission": PERM_READ} for g in group_ids]
    found = api.usergroup.get(filter={"name": [name]})
    if found:
        api.usergroup.update(usrgrpid=found[0]["usrgrpid"], hostgroup_rights=rights)
        return found[0]["usrgrpid"]
    log(f"grupo de usuários criado: {name}")
    return api.usergroup.create(name=name, hostgroup_rights=rights)["usrgrpids"][0]


def user(api: ZabbixAPI, username: str, password: str, ugroup: str, medias: list | None = None) -> str:
    found = api.user.get(filter={"username": [username]})
    params = {"roleid": ROLE_USER, "usrgrps": [{"usrgrpid": ugroup}]}
    if medias is not None:
        params["medias"] = medias
    if found:
        api.user.update(userid=found[0]["userid"], **params)
        return found[0]["userid"]
    log(f"conta de serviço criada: {username}")
    return api.user.create(username=username, passwd=password, **params)["userids"][0]


def remote_script(api: ZabbixAPI) -> str:
    name = "Lab - Iniciar Windows Time"
    found = api.script.get(filter={"name": [name]})
    if found:
        return found[0]["scriptid"]
    log(f"script de comando remoto criado: {name}")
    return api.script.create(
        name=name, command="net start W32Time",
        type=0,          # script
        scope=1,         # usado em operação de ação
        execute_on=0,    # executa no agente do host com problema
    )["scriptids"][0]


def action(api: ZabbixAPI, name: str, tag: str, operations: list, recovery: list | None = None) -> None:
    body = {
        "esc_period": "1h",
        "status": 0,
        "filter": {"evaltype": 0, "conditions": [
            {"conditiontype": COND_TAG_NAME, "operator": OP_EQUAL, "value": tag}]},
        "operations": operations,
    }
    if recovery is not None:
        body["recovery_operations"] = recovery
    found = api.action.get(filter={"name": [name]})
    if found:
        api.action.update(actionid=found[0]["actionid"], **body)
        return
    log(f"ação criada: {name}")
    api.action.create(name=name, eventsource=0, **body)


# ----------------------------------------------------------------------------- tuning e SLA
def exclude_windows_service(api: ZabbixAPI, hostid: str, windows_tpl: str, service: str) -> None:
    """Tuning de alerta: tira um serviço da descoberta (LLD) de serviços do Windows.

    Lição do cenário S3: o template padrão alertou "StateRepository is not running", mas
    esse serviço do Windows é sob demanda e para sozinho quando ocioso (falso positivo).
    Em vez de apagar o trigger, estendemos a lista de exclusão do template SÓ neste host,
    mantendo todas as exclusões originais.
    """
    macro = "{$SERVICE.NAME.NOT_MATCHES}"
    tpl = api.usermacro.get(hostids=[windows_tpl], filter={"macro": [macro]})
    if not tpl:
        log(f"[AVISO] macro {macro} não encontrada no template; tuning ignorado")
        return
    wanted = f"{tpl[0]['value']}|^{service}$"
    found = api.usermacro.get(hostids=[hostid], filter={"macro": [macro]})
    if found:
        if f"^{service}$" not in found[0]["value"]:
            api.usermacro.update(hostmacroid=found[0]["hostmacroid"],
                                 value=f"{found[0]['value']}|^{service}$")
            log(f"tuning: {service} adicionado à exclusão de serviços")
        return
    api.usermacro.create(hostid=hostid, macro=macro, value=wanted,
                         description=f"Tuning NOC Lab: exclui {service} (falso positivo, cenário S3)")
    log(f"tuning: {service} excluído da descoberta de serviços")


def business_service(api: ZabbixAPI, name: str, problem_tag: str, problem_value: str) -> None:
    """Serviço de negócio: fica 'com problema' quando houver problema com a tag indicada."""
    body = {
        "algorithm": 2,  # status = o problema mais grave entre os filhos/problemas
        "sortorder": 0,
        "problem_tags": [{"tag": problem_tag, "operator": OP_EQUAL, "value": problem_value}],
        "tags": [{"tag": "sla", "value": "lab"}],
    }
    found = api.service.get(filter={"name": [name]})
    if found:
        api.service.update(serviceid=found[0]["serviceid"], **body)
        return
    log(f"serviço de negócio criado: {name}")
    api.service.create(name=name, **body)


def sla(api: ZabbixAPI, name: str, slo: str, tz: str) -> None:
    """SLA mensal sobre todos os serviços com a tag sla=lab (Services -> SLA report)."""
    body = {"slo": slo, "period": 2, "timezone": tz,  # 2 = mensal
            "service_tags": [{"tag": "sla", "operator": OP_EQUAL, "value": "lab"}]}
    found = api.sla.get(filter={"name": [name]})
    if found:
        api.sla.update(slaid=found[0]["slaid"], **body)
        return
    log(f"SLA criado: {name} (meta {slo}%)")
    api.sla.create(name=name, effective_date=int(time.time()) // 86400 * 86400, **body)


# ----------------------------------------------------------------------------- main
def main() -> None:
    load_env(ENV_FILE)
    zbx_url = os.getenv("ZBX_URL", "http://127.0.0.1:8080")
    admin_user = os.getenv("ZBX_ADMIN_USER", "Admin")
    admin_pass = os.getenv("ZBX_ADMIN_PASSWORD") or getpass.getpass(f"Senha do {admin_user} no Zabbix: ")

    api = ZabbixAPI(url=zbx_url)
    api.login(user=admin_user, password=admin_pass)
    print(f"[OK] conectado ao Zabbix {api.version} em {zbx_url}")

    try:
        print("[1/6] grupos")
        g = {n: hostgroup(api, f"Lab/{n}") for n in ("Infra", "Linux", "Windows", "Security")}
        tg = templategroup(api, "Templates/Lab")

        print("[2/6] templates do lab")
        t = build_templates(api, tg)
        linux = template(api, "Linux by Zabbix agent")
        windows = template(api, "Windows by Zabbix agent")
        docker = template(api, "Docker by Zabbix agent 2")

        print("[3/6] hosts")
        # O host padrão "Zabbix server" passa a monitorar a própria VM5 pelo gateway da rede Docker
        host(api, "Zabbix server", "172.20.0.1", [g["Infra"]], [linux, docker])
        host(api, "linux-endpoint", "192.168.100.30", [g["Linux"]], [linux, t["nginx"], t["disk"]])
        win = host(api, "win-srv01", "192.168.100.20", [g["Windows"]], [windows, t["w32time"]])
        host(api, "wazuh-server", "192.168.100.10", [g["Security"]], [linux, t["wazuh"]])
        host(api, "remediation-engine", None, [g["Infra"]], [t["engine"]])

        print("[4/6] contas de serviço e webhook")
        mt = mediatype(api, "http://remediation-api:8000/webhook/zabbix", need("REMEDIATION_TOKEN"))
        ug = usergroup(api, "Lab - Contas de serviço", list(g.values()))
        user(api, need("ZBX_GRAFANA_USER"), need("ZBX_GRAFANA_PASSWORD"), ug)
        svc = user(api, need("ZBX_REMEDIATION_USER"), need("ZBX_REMEDIATION_PASSWORD"), ug, medias=[{
            "mediatypeid": mt, "sendto": "remediation-api", "active": 0,
            "severity": 63, "period": "1-7,00:00-24:00"}])

        print("[5/6] ações de remediação")
        notify = {"operationtype": OPER_MESSAGE,
                  "opmessage": {"default_msg": 1, "mediatypeid": mt},
                  "opmessage_usr": [{"userid": svc}]}
        action(api, "Lab - Auto-remediação externa (webhook -> Ansible)", "remediation",
               operations=[{**notify, "esc_step_from": 1, "esc_step_to": 1}],
               recovery=[notify])
        sid = remote_script(api)
        action(api, "Lab - Auto-remediação nativa (comando remoto)", "remediation-native",
               operations=[{"operationtype": OPER_REMOTE_CMD, "esc_step_from": 1, "esc_step_to": 1,
                            "opcommand": {"scriptid": sid},
                            "opcommand_hst": [{"hostid": "0"}]}])  # 0 = o host do problema

        print("[6/6] tuning de alertas e SLA")
        exclude_windows_service(api, win, windows, "StateRepository")
        business_service(api, "Lab - Site web (Nginx)", "service", "nginx")
        business_service(api, "Lab - Sincronismo de hora (Windows)", "service", "w32time")
        sla(api, "Lab - Disponibilidade mensal", "99.5", os.getenv("TZ", "America/Sao_Paulo"))
        print("[OK] provisionamento concluído")
    finally:
        api.logout()


if __name__ == "__main__":
    main()
