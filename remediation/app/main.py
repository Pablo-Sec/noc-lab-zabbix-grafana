"""API de remediação de incidentes — recebe eventos do Zabbix e executa playbooks Ansible.

Fluxo:  Trigger (tag remediation=X) -> Ação do Zabbix -> webhook -> POST /webhook/zabbix
        -> validações (token, catálogo, host, deduplicação, disjuntor)
        -> Ansible em segundo plano -> resultado volta ao Zabbix (sender + comentário no evento)
"""
from __future__ import annotations

import hmac
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from .catalog import Remediation, load_catalog, tag_value
from .config import settings
from .guardrails import AttemptLimiter, EventDeduplicator
from .reporting import RESULT_BLOCKED, RESULT_FAILED, RESULT_OK, Reporter
from .runner import run_playbook

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("remediation")

catalog = load_catalog(settings.catalog_file)
limiter = AttemptLimiter(settings.max_attempts, settings.window_minutes * 60)
dedup = EventDeduplicator()
reporter = Reporter(settings)
_stop = threading.Event()


def _heartbeat() -> None:
    while not _stop.wait(settings.heartbeat_seconds):
        reporter.send_metrics({"remediation.heartbeat": 1})


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not settings.token:
        raise RuntimeError("REMEDIATION_TOKEN não definido — a API não sobe sem autenticação")
    log.info("catálogo carregado: %s | dry_run=%s | disjuntor=%s/%smin",
             list(catalog), settings.dry_run, settings.max_attempts, settings.window_minutes)
    reporter.send_metrics({"remediation.heartbeat": 1})
    threading.Thread(target=_heartbeat, daemon=True).start()
    yield
    _stop.set()


app = FastAPI(title="NOC Lab — API de Remediação", version="1.0.0", lifespan=lifespan)


class ZabbixEvent(BaseModel):
    event_id: str
    event_value: str = "1"
    host: str
    host_ip: str | None = None
    trigger_name: str
    severity: str | None = None
    event_time: str | None = None
    tags: list[dict] = Field(default_factory=list)


def _block(event: ZabbixEvent, action: str | None, reason: str) -> dict:
    """Não executa nada: registra, avisa o Zabbix e escala para humano."""
    msg = f"[auto-remediação] BLOQUEADA ({reason}). Escalando para intervenção humana."
    reporter.write_history({"event_id": event.event_id, "host": event.host, "action": action,
                            "status": "blocked", "reason": reason})
    reporter.send_metrics({"remediation.result": RESULT_BLOCKED,
                           "remediation.last": f"{event.host} | {action} | BLOQUEADA: {reason}"})
    reporter.acknowledge(event.event_id, msg)
    return {"status": "blocked", "reason": reason}


def _execute(event: ZabbixEvent, rem: Remediation) -> None:
    attempt = limiter.count(event.host, rem.name)
    reporter.acknowledge(event.event_id,
                         f"[auto-remediação] iniciando '{rem.name}' (tentativa {attempt}/"
                         f"{settings.max_attempts}{', DRY-RUN' if settings.dry_run else ''})")
    result = run_playbook(settings.ansible_dir, rem, event.host, settings.dry_run)
    status = "success" if result.success else "failed"
    reporter.write_history({"event_id": event.event_id, "host": event.host, "action": rem.name,
                            "status": status, "duration_s": result.duration,
                            "return_code": result.return_code, "dry_run": settings.dry_run,
                            "trigger": event.trigger_name})
    reporter.send_metrics({
        "remediation.result": RESULT_OK if result.success else RESULT_FAILED,
        "remediation.duration": result.duration,
        "remediation.last": f"{event.host} | {rem.name} | {status.upper()} em {result.duration}s",
    })
    verdict = "SUCESSO" if result.success else f"FALHOU (rc={result.return_code})"
    reporter.acknowledge(event.event_id,
                         f"[auto-remediação] '{rem.name}' {verdict} em {result.duration}s.\n"
                         f"{result.output_tail[-1500:]}")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "dry_run": settings.dry_run, "remediations": sorted(catalog)}


@app.get("/history")
def history(limit: int = 20) -> list[dict]:
    return reporter.read_history(min(max(limit, 1), 200))


@app.post("/webhook/zabbix", status_code=202)
def zabbix_webhook(event: ZabbixEvent, background: BackgroundTasks,
                   x_remediation_token: str = Header(default="")) -> dict:
    # 1) autenticação — comparação em tempo constante
    if not hmac.compare_digest(x_remediation_token.encode(), settings.token.encode()):
        raise HTTPException(status_code=401, detail="token inválido")

    action = tag_value(event.tags, "remediation")

    # 2) recuperação: só registra (o Zabbix já fechou o problema)
    if event.event_value == "0":
        reporter.write_history({"event_id": event.event_id, "host": event.host,
                                "action": action, "status": "recovered"})
        return {"status": "recovery-logged"}

    # 3) o mesmo evento nunca roda duas vezes
    if not dedup.first_time(event.event_id):
        return {"status": "duplicate-ignored"}

    # 4) allowlist: ação existe no catálogo e o host é permitido para ela
    if not action or action not in catalog:
        return _block(event, action, f"ação '{action}' fora do catálogo")
    rem = catalog[action]
    if event.host not in rem.allowed_hosts:
        return _block(event, action, f"host '{event.host}' não autorizado para '{action}'")

    # 5) disjuntor: evita loop de remediação
    if not limiter.try_acquire(event.host, action):
        return _block(event, action, f"limite de {settings.max_attempts} tentativas em "
                                     f"{settings.window_minutes} min atingido")

    background.add_task(_execute, event, rem)
    return {"status": "accepted", "action": action, "dry_run": settings.dry_run}
