"""Executa um playbook Ansible do catálogo e devolve o resultado."""
from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .catalog import Remediation


@dataclass
class RunResult:
    success: bool
    return_code: int
    duration: float
    output_tail: str


def build_command(ansible_dir: Path, rem: Remediation, host: str, dry_run: bool) -> list[str]:
    extra = {**rem.extra_vars, "target_host": host}
    cmd = [
        "ansible-playbook",
        str(ansible_dir / "playbooks" / rem.playbook),
        "--limit", host,                 # nunca roda fora do host do evento
        "--extra-vars", json.dumps(extra),
    ]
    if dry_run:
        cmd.append("--check")
    return cmd


def run_playbook(ansible_dir: Path, rem: Remediation, host: str, dry_run: bool) -> RunResult:
    cmd = build_command(ansible_dir, rem, host, dry_run)
    start = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=ansible_dir, capture_output=True, text=True,
                              timeout=rem.timeout_seconds, check=False)
        output = (proc.stdout or "") + (proc.stderr or "")
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        output, rc = f"timeout após {rem.timeout_seconds}s", 124
    duration = round(time.monotonic() - start, 2)
    tail = "\n".join(output.strip().splitlines()[-15:])
    return RunResult(success=rc == 0, return_code=rc, duration=duration, output_tail=tail)
