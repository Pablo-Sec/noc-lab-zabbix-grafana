"""Guardrails: proteções para a automação não piorar um incidente.

- AttemptLimiter: "disjuntor" — no máximo N tentativas por host+ação numa janela.
  Se o serviço cai de novo logo depois de remediado, o problema é outro (config,
  disco, ataque...) e reiniciar em loop só esconde a causa. Aí escalamos para humano.
- EventDeduplicator: o Zabbix pode reenviar o mesmo evento; cada event_id roda 1 vez.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict, defaultdict, deque
from typing import Callable


class AttemptLimiter:
    def __init__(self, max_attempts: int, window_seconds: float,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.max_attempts = max_attempts
        self.window = window_seconds
        self._clock = clock
        self._attempts: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def try_acquire(self, host: str, action: str) -> bool:
        """Registra uma tentativa se ainda houver 'crédito'. Retorna False se bloqueado."""
        now = self._clock()
        with self._lock:
            attempts = self._attempts[(host, action)]
            while attempts and now - attempts[0] > self.window:
                attempts.popleft()
            if len(attempts) >= self.max_attempts:
                return False
            attempts.append(now)
            return True

    def count(self, host: str, action: str) -> int:
        now = self._clock()
        with self._lock:
            return sum(1 for t in self._attempts[(host, action)] if now - t <= self.window)


class EventDeduplicator:
    def __init__(self, max_size: int = 1000) -> None:
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._max = max_size
        self._lock = threading.Lock()

    def first_time(self, event_id: str) -> bool:
        with self._lock:
            if event_id in self._seen:
                return False
            self._seen[event_id] = None
            if len(self._seen) > self._max:
                self._seen.popitem(last=False)
            return True
