# 06 — Cenários de incidente

> Regra do projeto: **só registrar o que foi observado**. Os campos "Resultado observado"
> são preenchidos durante a execução, com prints em `evidencias/fase6/`.

Antes de começar: snapshot de todas as VMs; Grafana aberto no dashboard **Remediação automática**;
`docker compose logs -f remediation-api` aberto num terminal da VM5.

Métricas registradas em cada cenário:
- **TTD** (tempo para detectar): hora da falha → hora do problema no Zabbix.
- **TTR** (tempo para remediar): hora do problema → hora do RESOLVED.

---

## S1 — Nginx fora do ar (remediação externa)

**Executar (VM3):** `bash scripts/caos/s1-derrubar-nginx.sh`

**Esperado:**
1. Em ~30–60 s: problema HIGH *Nginx fora do ar em linux-endpoint*.
2. Comentário no problema: `[auto-remediação] iniciando 'restart-nginx' (tentativa 1/3)`.
3. Log da API: playbook `restart_service.yml` com estado antes `inactive` → depois `active`, HTTP 200.
4. Comentário: `'restart-nginx' SUCESSO em Xs`; problema RESOLVED.
5. Grafana: resultado = SUCESSO, duração plotada.

**Resultado observado (2026-12-10):** ✅ remediado automaticamente.

| Horário (BRT) | Evento |
|---|---|
| 21:01:36 | `systemctl stop nginx` na VM3 (o relógio da VM3 está em UTC: 00:01:36) |
| 21:02:31 | Problema HIGH aberto no Zabbix (evento 144) |
| 21:02:34 | API: `status: success`, `duration_s: 2.63`, `return_code: 0` |
| 21:02:36 | VM3 mostra `nginx=active` |
| 21:03:01 | Problema RESOLVED (duração do problema: 30 s) |

- **TTD:** 55 s (2 checagens de 30 s, como projetado com `max(...,#2)`)
- **Tempo da remediação:** 2,63 s (playbook completo, com verificação HTTP 200)
- **TTR:** 30 s do problema aberto até o RESOLVED · **indisponibilidade total:** ~60 s
- Evidências: `S1-*.png` (laço da VM3, log da API, tela de Problems com comentários)

**Problemas encontrados até o S1 funcionar (e corrigidos):**
1. **Webhook criado desabilitado.** Na API do Zabbix 7.0, um media type criado sem
   `status: 0` nasce desligado. A ação disparava, mas o envio aparecia como `Failed`
   sem mensagem clara. Isolado por etapas: DNS do container ✅ → HTTP do container ✅ →
   tela de Media types mostrou `Disabled`. Correção: `status: 0` no `provision.py`.
2. **Playbook "not found".** O `scp` do Windows criou pastas 700 e o `COPY` do Dockerfile
   manteve essas permissões. O usuário sem privilégio do container não conseguia ler
   `playbooks/`. A automação **falhou de forma segura**: abriu "Auto-remediação FALHOU"
   (`escalation: human`) em vez de insistir. Correção: `RUN chmod -R a+rX /app` no Dockerfile.

---

## S2 — Partição /mnt/lab-data cheia (remediação externa + histerese)

**Executar (VM3):** `bash scripts/caos/s2-encher-disco.sh`

**Esperado:**
1. Uso sobe para > 80% → problema AVERAGE.
2. Playbook `cleanup_disk.yml` remove o `dump-*.tmp`, mostra `df` antes/depois.
3. Uso cai para < 70% → RESOLVED (observar no gráfico a linha cruzando os dois limites).

**Resultado observado (2026-12-13):** ✅ remediado automaticamente, de primeira.

| Horário (BRT) | Evento |
|---|---|
| 20:02:01 | Arquivo `.tmp` de 400 MB criado → uso em **89%** (VM3 em UTC: 23:02:01) |
| 20:02:33 | Problema AVERAGE aberto no Zabbix (evento 187) |
| 20:02:37 | API: `status: success`, `duration_s: 3.38`, `return_code: 0` |
| 20:02:45 | Primeira leitura do `df` após a limpeza: **1%** |
| 20:03:03 | Problema RESOLVED (duração: 30 s) |

- **TTD:** 32 s · **remediação:** 3,38 s · **TTR:** 30 s · **impacto total:** ~1 min
- Limpeza **sem sudo**: só a pasta do grupo `labdata`, só `*.tmp`/`*.bak`.
- Evidências: `S2-*.png` (laço `df` na VM3, log da API, tela de Problems)

---

## S3 — Windows Time parado (remediação nativa)

**Executar (VM2, PowerShell admin):** `.\s3-parar-w32time.ps1`

**Esperado:**
1. Problema AVERAGE *Serviço Windows Time parado em win-srv01*.
2. Ação "Auto-remediação nativa" executa `net start W32Time` pelo agente
   (Zabbix → Problems → coluna *Actions* mostra o comando e o resultado).
3. W32Time volta a `Running` → RESOLVED. **Nenhuma** chamada aparece no log da API.

**Resultado observado (2026-12-13):** ✅ remediado pelo próprio Zabbix (sem API, sem Ansible).

| Horário (BRT) | Evento |
|---|---|
| 20:23:22 | `Stop-Service W32Time` na VM2 (relógio da VM2 em UTC: 23:23:22) |
| 20:23:27 | Template padrão também alerta "W32Time is not running" (fica sem ação, só informativo) |
| 20:23:37 | Problema AVERAGE "Serviço Windows Time parado" + **Remote command: Executed** (mesmo segundo) |
| 20:23:42 | Laço mostra **`Running`** |

- **TTD:** 15 s · **remediação:** disparada no mesmo segundo da detecção
- **Indisponibilidade do serviço:** ~20 s (resolução do laço: 10 s)
- O log da API não registrou nenhuma chamada: a correção foi 100% nativa.
- Evidências: `S3-*.png`

**Problemas encontrados até o S3 funcionar (e corrigidos):**
1. **`AllowKey` que nunca combinava.** O servidor envia `system.run[<comando>,<modo>]`,
   com dois parâmetros, e o curinga `*` não atravessa a vírgula. Com
   `system.run[net start W32Time*]`, o agente recusou com `Unknown metric system.run`.
   A ação ficou `Failed`, e a falha foi **segura**: na dúvida, o agente negou.
   Correção: `AllowKey=system.run[net start W32Time,*]`, que continua sendo só esse comando.
2. **A ação não se repete em um problema já aberto.** Depois de corrigir o agente,
   foi preciso deixar o problema resolver e provocar a falha de novo.
3. **Falso positivo durante o teste.** O template padrão alertou "StateRepository is
   not running (startup type automatic)". É um serviço sob demanda do Windows, que
   voltou sozinho em 3 min. Foi tratado com acknowledge como falso positivo e entrou
   como item de *tuning* (excluir do LLD de serviços).

---

## S4 — Serviço caindo em loop (disjuntor)

**Executar (VM3):** `bash scripts/caos/s4-flapping-disjuntor.sh`

**Esperado:**
1. Quedas 1, 2 e 3 → remediadas (comentários "tentativa 1/3, 2/3, 3/3").
2. Queda 4 → API responde `blocked` → resultado = 2 → problema
   *Auto-remediação BLOQUEADA pelo guardrail* + o problema do Nginx **continua aberto**.
3. Humano segue o [RB-04](07-runbooks.md#rb-04--auto-remediação-falhou-ou-bloqueada).

**Resultado observado (2026-12-13):** ✅ disjuntor funcionou exatamente como projetado.

| Queda | Parada (BRT) | Problema aberto | Ansible | Resultado |
|---|---|---|---|---|
| 1/4 | 20:56:04 | — | 20:57:04 · 2,74 s · evento 220 | ✅ `success` → recovered 20:57:32 |
| 2/4 | 20:58:35 | 20:59:31 | 20:59:35 · 3,07 s · evento 222 | ✅ `success` → recovered 21:00:01 |
| 3/4 | 21:01:05 | 21:02:01 | 21:02:04 · 2,50 s · evento 224 | ✅ `success` → recovered 21:02:31 |
| 4/4 | 21:03:35 | 21:04:31 | **não executado** | 🛑 **"Auto-remediação BLOQUEADA pelo guardrail"** aberto às 21:04:31 |

- O Nginx **ficou parado de propósito** depois da 4ª queda, e o problema HIGH continuou aberto.
- O alerta de bloqueio leva `escalation: human` e fica com fechamento manual: um humano
  precisa olhar a causa raiz antes de religar (RB-04).
- **Ação humana (RB-04):** o `journalctl` mostrou só paradas manuais, sem crash. Nginx
  religado manualmente → problema RESOLVED às 21:07:31; alerta de bloqueio fechado com
  comentário de causa raiz às 21:07:55. **MTTR com humano: ~4 min.**
- Remediações 1–3: entre 2,50 e 3,07 s cada · TTD: 56 a 60 s por queda.
- Evidências: `S4-*.png` (script na VM3, log da API, tela de Problems)

**Por que isso importa:** reiniciar em loop esconde a causa raiz (config quebrada, disco,
memória, ataque). Automação boa sabe a hora de parar.

---

## S5 — SIEM Wazuh parado (escalonamento humano)

**Executar (VM1):** `bash scripts/caos/s5-parar-wazuh.sh`

**Esperado:**
1. Problema HIGH *SIEM Wazuh: analysisd parado em wazuh-server*, tags `scope=security`,
   `escalation=human`.
2. **Nenhuma** ação automática. Aparece no painel "Escalados para humano".
3. Humano segue o [RB-05](07-runbooks.md#rb-05--siem-wazuh-parado) e religa o serviço.

**Resultado observado (2026-12-13):** ✅ alertado e **nenhuma** automação executada, como projetado.

| Horário (BRT) | Evento |
|---|---|
| 21:24:13 | `systemctl stop wazuh-manager` na VM1 (relógio da VM1 em UTC: 00:24:13) |
| 21:25:17 | Problema **HIGH** "SIEM Wazuh: analysisd parado em wazuh-server", com tags `component: siem`, `escalation: human`, `scope: security` |

| 21:24:20 | `journalctl`: "Wazuh v4.14.10 Stopped" / "Deactivated successfully": parada **limpa**, sem crash |
| ~21:27 | Analista investiga (RB-05): `last` mostra só `socadmin` via SSH de 192.168.100.1 (host do lab) → parada autorizada, sem indício de comprometimento |
| 21:27:17 | Wazuh religado manualmente (`active`) → problema RESOLVED, com acknowledge e comentário |

- **TTD:** 64 s · **MTTR com investigação humana:** ~3 min
- A coluna *Actions* ficou **vazia**: nenhuma ação casou, porque não há tag de remediação.
- Evidências: `S5-*.png`

---

## Placar

| Cenário | Detectou | Remediou | TTD | TTR | Observação |
|---|---|---|---|---|---|
| S1 | ✅ | ✅ (Ansible, 2,63 s) | 55 s | 30 s | 2 bugs de integração achados e corrigidos antes do sucesso |
| S2 | ✅ | ✅ (Ansible, 3,38 s) | 32 s | 30 s | Funcionou de primeira; 89% → 1% |
| S3 | ✅ | ✅ (nativo, comando remoto) | 15 s | serviço de volta em ~20 s | Bug do `AllowKey` achado e corrigido; 1 falso positivo tratado |
| S4 | ✅ 4/4 | ✅ 3× e 🛑 bloqueio na 4ª | 56–60 s | n/a (escala para humano) | Disjuntor 3/60 min funcionou de primeira |
| S5 | ✅ | n/a (humano, por projeto) | 64 s | ~3 min (humano) | Coluna Actions vazia = automação não agiu |
