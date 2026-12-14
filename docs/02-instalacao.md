# 02 — Instalação passo a passo

> Cada fase termina com uma **verificação**. Só avance quando a verificação passar.
> Tire um **snapshot** das VMs antes de cada fase que altera o sistema.
>
> ⚠️ **Tire snapshots com a VM DESLIGADA.** Na Fase 1, um snapshot com a VM ligada (6 GB de RAM,
> VMware rodando sobre o Hyper-V do Windows) levou ~12 min para copiar a memória. Durante a cópia
> o Ubuntu ficou congelado e mostrou `rcu_preempt detected stalls` e `task blocked for more than
> 120 seconds`. Não houve dano: o snapshot concluiu (`Done with snapshot`) e a VM voltou sozinha.
> Desligada, a VM não tem RAM para salvar e o snapshot fica pronto em segundos.

---

## Fase 1 — Criar a VM5 `zbx-server`

1. VMware → *Create a New Virtual Machine* → ISO **Ubuntu Server 24.04 LTS**.
2. Hardware: **4 vCPU, 6 GB RAM, 60 GB** de disco, rede **VMnet8 (NAT)**.
3. Pasta da VM: `C:\VMs\SOC-Lab\VM5-zbx-server\` (fora do OneDrive, como as outras).
4. Na instalação: usuário `socadmin`, marcar **Install OpenSSH server**.
5. IP fixo `192.168.100.40/24`, gateway e DNS iguais aos das outras VMs (netplan).
6. `sudo apt update && sudo apt full-upgrade -y`, fuso: `sudo timedatectl set-timezone America/Sao_Paulo`.

**Verificação:** `ip a` mostra .40; `ping 192.168.100.30` responde; SSH do Windows funciona.
**Snapshot:** `01-ubuntu-limpo`.

---

## Fase 2 — Stack Docker (Zabbix + PostgreSQL + Grafana)

```bash
git clone <este-repositório> ~/noc-lab && cd ~/noc-lab
bash scripts/vm5-zbx-server/01-instalar-docker.sh
exit   # saia e entre de novo (grupo docker)

cd ~/noc-lab/docker
cp .env.example .env
nano .env            # troque TODAS as senhas (openssl rand -hex 24)
chmod 600 .env
docker compose up -d postgres zabbix-server zabbix-web grafana
docker compose ps
```

> A API de remediação fica para a Fase 4 (ela precisa das contas criadas na Fase 3).

**Verificação:**
- `docker compose ps` → 4 serviços `running` / postgres `healthy`.
- `http://192.168.100.40:8080` → login do Zabbix (`Admin` / `zabbix`).
  **Troque a senha do Admin imediatamente** (User settings → Profile → Change password).
- `http://192.168.100.40:3000` → login do Grafana com a senha do `.env`.

**Snapshot:** `02-stack-docker`.

---

## Fase 3 — Agentes e provisionamento

### 3.1 Agentes Linux (VM5, VM3, VM1)

```bash
# VM5 (monitora a si mesma + Docker)
bash scripts/comum/instalar-agente-linux.sh "Zabbix server" "192.168.100.40,172.20.0.0/24"
bash scripts/vm5-zbx-server/02-preparar-agente-docker.sh

# VM3 e VM1 (copie a pasta scripts/ via scp ou clone o repo)
bash instalar-agente-linux.sh linux-endpoint
bash instalar-agente-linux.sh wazuh-server
```

### 3.2 Agente Windows (VM2)

Baixe em <https://www.zabbix.com/download_agents> o **Zabbix agent 2 · 7.0 · Windows · amd64 · OpenSSL · MSI**:

```powershell
msiexec /i zabbix_agent2-7.0.<x>-windows-amd64-openssl.msi /qn SERVER=192.168.100.40 SERVERACTIVE=192.168.100.40 HOSTNAME=win-srv01
Set-ExecutionPolicy -Scope Process Bypass
.\configurar-agente.ps1
```

### 3.3 Provisionar o Zabbix pela API (na VM5)

```bash
cd ~/noc-lab
python3 -m venv .venv && . .venv/bin/activate
pip install -r zabbix/requirements.txt
python3 zabbix/provision.py      # pede a senha do Admin
```

**Verificação:**
- Data collection → Hosts: os 5 hosts aparecem; ícone **ZBX verde** em 4 deles
  (o `remediation-engine` não tem agente — é normal).
- Teste manual de um agente a partir do container:
  `docker exec -it noc-lab-zabbix-server-1 zabbix_get -s 192.168.100.30 -k agent.ping` → `1`
  (se o comando não existir na imagem, use *Monitoring → Latest data*).
- Monitoring → Latest data → `linux-endpoint` → "Nginx: porta HTTP 80 respondendo" = 1.

**Snapshot:** `03-monitoramento` (todas as VMs).

---

## Fase 4 — API de remediação

### 4.1 Chave SSH exclusiva (VM5)

```bash
cd ~/noc-lab
bash scripts/vm5-zbx-server/03-gerar-chave-remediacao.sh   # mostra a chave pública
```

### 4.2 Preparar o endpoint (VM3)

```bash
bash preparar-endpoint.sh "ssh-ed25519 AAAA...  noc-lab-remediation"
```

Cria: Nginx, partição `/mnt/lab-data` (512 MB), usuário `zbxremediate` (sem senha,
só chave, sudo para **apenas** `systemctl restart nginx`).

### 4.3 Subir a API (VM5)

```bash
cd ~/noc-lab/docker
docker compose up -d --build remediation-api
curl -s http://127.0.0.1:8000/health
docker compose logs -f remediation-api
```

**Verificação:**
- `/health` → `{"status":"ok", ..., "remediations":["cleanup-lab-data","restart-nginx"]}`.
- Teste de conexão do Ansible **sem alterar nada**:
  `docker compose exec remediation-api ansible linux-endpoint -m ping` → `pong`.
- Teste de segurança: chamada sem token deve dar **401**:
  `curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8000/webhook/zabbix -H 'Content-Type: application/json' -d '{}'`
- Zabbix → Latest data → `remediation-engine` → "heartbeat da API" = 1.
- Primeira rodada recomendada com `REMEDIATION_DRY_RUN=true` no `.env`
  (`docker compose up -d remediation-api` para aplicar).

**Snapshot:** `04-remediacao`.

---

## Fase 5 — Grafana

Os dashboards e o datasource sobem sozinhos (provisionamento). Confira:

- Connections → Data sources → **Zabbix** → *Save & test* → verde.
- Dashboards → pasta **NOC Lab** → "Visão geral" e "Remediação automática".

Detalhes e ajustes em [04-dashboards-grafana.md](04-dashboards-grafana.md).

---

## Problemas comuns

| Sintoma | Causa provável | Solução |
|---|---|---|
| `cp: cannot create regular file '.env': Permission denied` | `scp -r` do Windows criou as pastas sem permissão de escrita | `chmod -R u+rwX ~/noc-lab` |
| Pasta **NOC Lab** não aparece no Grafana, log diz `finished to provision dashboards` sem erro | `scp` criou pastas `drwx------`; o Grafana roda como uid 472 e não consegue entrar nelas | `chmod -R go+rX ~/noc-lab/docker/grafana && docker compose restart grafana` |
| Host com ícone ZBX vermelho | Firewall/`Server=` errado | `sudo ufw status`; conferir `Server=` no agente; no Windows conferir a regra da porta 10050 |
| `Zabbix server` vermelho | Container conecta por 172.20.0.1 | `Server=` da VM5 precisa ter `172.20.0.0/24` |
| Datasource do Grafana falha | Conta `svc-grafana` não criada | Rodar `provision.py` antes; senha igual à do `.env` |
| Webhook "HTTP 401" no Zabbix | Token diferente | `.env` → rodar `provision.py` de novo e `docker compose up -d remediation-api` |
| Ansible "Host key verification failed" | `known_hosts` desatualizado | Rodar de novo o `03-gerar-chave-remediacao.sh` |
| Remote command negado no Windows | `AllowKey` ausente | Rodar `configurar-agente.ps1` e reiniciar o agente |
