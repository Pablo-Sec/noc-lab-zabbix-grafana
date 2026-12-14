# NOC Lab — Monitoring, Observability and Automated Incident Remediation

[🇧🇷 Português](README.md) | 🇺🇸 English

An **IT monitoring and automation** lab built with **Zabbix 7.0 LTS**, **Grafana** and a custom
**remediation API** (Python + Ansible). When a service goes down, Zabbix detects it, the
automation fixes it, **verifies** the fix and reports the result back to Zabbix — with
guardrails so the automation never makes an incident worse.

> **Status:** ✅ Complete — 5 incident scenarios executed and measured (Dec 2026)

![NOC Lab architecture diagram](diagramas/arquitetura.svg)

## What this project demonstrates

| Area | In practice |
|---|---|
| **Monitoring (Zabbix)** | 5 Linux/Windows hosts, official templates + **5 custom templates**, tagged triggers with hysteresis |
| **Observability (Grafana)** | 2 dashboards **provisioned as code** (NOC overview + remediation board) |
| **Automation / Remediation** | Zabbix webhook → FastAPI service → **Ansible playbooks**; plus **native** remote commands |
| **Automation safety** | Token auth, action/host allowlist, anti-loop **circuit breaker**, deduplication, dry-run, least-privilege user (sudo for **one** command) |
| **Infrastructure as code** | `docker compose`, Zabbix provisioned through its **API** (`provision.py`), generated dashboards |
| **Service management** | Business services + **monthly SLA (99.5% target)**, false-positive tuning as code |
| **Documentation** | Architecture, step-by-step install, per-incident **runbooks**, test scenarios with evidence |

## Incident scenarios — measured results

Every number below was **observed** in the lab, not estimated.

| # | Incident | Response | Detection (TTD) | Fix |
|---|---|---|---|---|
| S1 | Nginx down | Webhook → Ansible restarts it and checks HTTP 200 | 55 s | **2.63 s** |
| S2 | `/mnt/lab-data` at 89% | Webhook → Ansible deletes `*.tmp` (no sudo); recovers < 70% | 32 s | **3.38 s** (89% → 1%) |
| S3 | Windows Time stopped | **Native** Zabbix remote command | 15 s | same second |
| S4 | Nginx down 4× in a row | 3 remediations; the **circuit breaker blocks** the 4th and escalates | 56–60 s | 2.5–3.1 s · 🛑 4th blocked |
| S5 | Wazuh SIEM stopped | **Deliberately not automated** → analyst investigates (possible T1562) | 64 s | ~3 min (human) |

Screenshots of every scenario: [evidencias/](evidencias/README.md)

### Real issues found (and fixed) while testing

| Symptom | Root cause | Fix |
|---|---|---|
| Webhook action `Failed`, no clear message | In the Zabbix 7.0 API a media type is created **disabled** when `status` is omitted | `status: 0` in `provision.py` |
| Ansible: "playbook could not be found" | Docker `COPY` kept 700 permissions from `scp`; the unprivileged user couldn't read the folder | `RUN chmod -R a+rX /app` |
| Remote command `Unknown metric system.run` | The `AllowKey` wildcard does not cross the comma in `system.run[cmd,mode]` | `AllowKey=system.run[net start W32Time,*]` |
| "StateRepository is not running" alert | On-demand Windows service (false positive) | Host-level LLD exclusion via macro, as code |

Architecture diagrams (Mermaid) and full documentation (Portuguese) are in the
[main README](README.md) and [docs/](docs/).

## Roadmap

- [x] Phase 1 — VM5 `zbx-server` (Ubuntu 24.04, .40)
- [x] Phase 2 — Docker stack (Zabbix + PostgreSQL + Grafana)
- [x] Phase 3 — Agents + API provisioning
- [x] Phase 4 — Remediation API + restricted user + SSH key
- [x] Phase 5 — Grafana dashboards
- [x] Phase 6 — Scenarios S1–S5 with evidence
- [x] Phase 7 — Tuning, SLA, security review and publishing

## Next steps (what a production NOC would still add)

- Human notifications (e-mail / Teams / Telegram) with on-call escalation
- Network monitoring via SNMP (switches, routers, links)
- Maintenance windows for planned work
- PSK/TLS encryption between server and agents (today: unencrypted, isolated network)
- ITSM integration (automatic tickets in GLPI/ServiceNow)
- Zabbix server high availability

## Related project

[soc-lab-wazuh](https://github.com/Pablo-Sec/soc-lab-wazuh) — the SOC lab (Wazuh SIEM) that this NOC lab also monitors.
