# 07 — Runbooks

Cada trigger tem um link (campo URL) para o runbook correspondente.
Regra: **toda automação tem um procedimento manual equivalente** — automação falha.

Estrutura de cada runbook: **Impacto → Diagnóstico → Correção → Verificação → Registro**.

---

## RB-01 — Nginx fora do ar

- **Trigger:** Nginx fora do ar em {HOST} (HIGH) · **Automação:** `restart-nginx`
- **Impacto:** site/aplicação indisponível para usuários.

**Diagnóstico**
```bash
systemctl status nginx --no-pager
journalctl -u nginx -n 50 --no-pager
sudo nginx -t                 # configuração válida?
df -h / ; free -h             # falta disco/memória?
ss -ltnp | grep ':80'         # outra coisa ocupando a porta?
```
**Correção:** se `nginx -t` falhar, corrija/reverta a config **antes** de reiniciar.
Depois: `sudo systemctl restart nginx`.
**Verificação:** `curl -I http://localhost/` → `200`; problema RESOLVED no Zabbix.
**Registro:** comentário no problema com causa raiz e o que foi feito.

---

## RB-02 — Disco lab-data cheio

- **Trigger:** Partição /mnt/lab-data acima de 80% (AVERAGE) · **Automação:** `cleanup-lab-data`
- **Impacto:** aplicações que gravam ali falham ao escrever.

**Diagnóstico**
```bash
df -h /mnt/lab-data
sudo du -ah /mnt/lab-data | sort -rh | head -n 15
```
**Correção:** remover só o que é descartável (`*.tmp`, `*.bak`). Nunca apagar sem saber o que é.
Se o crescimento for legítimo → abrir mudança para aumentar a partição.
**Verificação:** uso < 70% → problema fecha (histerese).
**Registro:** o que ocupava o espaço e quem gerou.

---

## RB-03 — Windows Time parado

- **Trigger:** Serviço Windows Time parado (AVERAGE) · **Automação:** comando remoto nativo
- **Impacto:** relógio deriva → logs fora de ordem → correlação do SIEM e Kerberos afetados.

**Diagnóstico (PowerShell admin)**
```powershell
Get-Service W32Time | Format-List *
Get-WinEvent -LogName System -MaxEvents 20 | Where-Object ProviderName -like '*Time*'
w32tm /query /status
```
**Correção:** `Start-Service W32Time; w32tm /resync`.
**Verificação:** `Get-Service W32Time` → `Running`; problema RESOLVED.
**Registro:** quem/o que parou o serviço (Event ID 7036 / 7040 no log System).

---

## RB-04 — Auto-remediação falhou ou bloqueada

- **Triggers:** *Auto-remediação FALHOU*, *BLOQUEADA pelo guardrail*, *sem heartbeat*
- **Impacto:** o incidente original **não** está sendo tratado sozinho.

**Diagnóstico (VM5)**
```bash
cd ~/noc-lab/docker
docker compose ps remediation-api
docker compose logs --tail 100 remediation-api
curl -s http://127.0.0.1:8000/history | python3 -m json.tool | head -n 60
```
| Situação | Ação |
|---|---|
| **Bloqueada pelo disjuntor** | O serviço caiu 3+ vezes em 60 min — **pare de reiniciar** e investigue a causa raiz (RB-01/02). |
| **Falhou (rc≠0)** | Leia a saída do Ansible no comentário do evento (SSH? sudo? verificação HTTP?). |
| **Sem heartbeat** | `docker compose up -d remediation-api`; verifique logs de erro na subida. |
| **Fora do catálogo / host não autorizado** | Trigger com tag errada ou host novo — corrigir tag ou `catalog.yml` (com revisão). |

**Verificação:** incidente original resolvido; feche manualmente o problema do motor
(*Update → Close problem*) com comentário explicando a causa.
**Registro:** se a falha revelou bug na automação, abrir issue e corrigir o playbook.

---

## RB-05 — SIEM Wazuh parado

- **Trigger:** SIEM Wazuh: analysisd parado (HIGH) · **Automação:** nenhuma (de propósito)
- **Impacto:** o SOC está **cego** — eventos de segurança não são analisados.

**Diagnóstico (VM1)**
```bash
sudo systemctl status wazuh-manager --no-pager
sudo tail -n 50 /var/ossec/logs/ossec.log
sudo journalctl -u wazuh-manager --since "30 min ago" --no-pager
last -n 10 ; sudo grep -i "systemctl stop wazuh" /var/log/auth.log | tail
```
**Pergunta-chave:** a parada foi **operacional** (erro, falta de recurso, atualização) ou
**intencional** (alguém desativando a defesa — MITRE T1562.001)? Se não houver mudança
aprovada que explique, tratar como **incidente de segurança** e acionar o SOC.

**Correção:** `sudo systemctl start wazuh-manager` após entender a causa.
**Verificação:** processos de volta no Zabbix; agentes `Active` no dashboard do Wazuh.
**Registro:** causa, quem parou, por quanto tempo o SOC ficou cego (janela sem detecção).
