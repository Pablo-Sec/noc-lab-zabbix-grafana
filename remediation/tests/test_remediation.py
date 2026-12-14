"""Testes unitários dos guardrails e do catálogo (rodam sem Zabbix e sem Ansible).

    cd remediation && pip install -r requirements.txt pytest && python -m pytest -v
"""
from pathlib import Path

import pytest

from app.catalog import CatalogError, Remediation, load_catalog, tag_value
from app.guardrails import AttemptLimiter, EventDeduplicator
from app.runner import build_command

CATALOG = Path(__file__).resolve().parent.parent / "catalog.yml"


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_limiter_blocks_after_max_attempts():
    clock = FakeClock()
    lim = AttemptLimiter(max_attempts=3, window_seconds=3600, clock=clock)
    assert [lim.try_acquire("h", "a") for _ in range(4)] == [True, True, True, False]


def test_limiter_releases_after_window():
    clock = FakeClock()
    lim = AttemptLimiter(max_attempts=1, window_seconds=60, clock=clock)
    assert lim.try_acquire("h", "a")
    assert not lim.try_acquire("h", "a")
    clock.now = 61
    assert lim.try_acquire("h", "a")


def test_limiter_is_per_host_and_action():
    lim = AttemptLimiter(max_attempts=1, window_seconds=60, clock=FakeClock())
    assert lim.try_acquire("h1", "a")
    assert lim.try_acquire("h2", "a")
    assert lim.try_acquire("h1", "b")


def test_dedup_runs_each_event_once():
    d = EventDeduplicator()
    assert d.first_time("100")
    assert not d.first_time("100")
    assert d.first_time("101")


def test_tag_value_reads_zabbix_tagsjson():
    tags = [{"tag": "service", "value": "nginx"}, {"tag": "remediation", "value": "restart-nginx"}]
    assert tag_value(tags, "remediation") == "restart-nginx"
    assert tag_value(tags, "missing") is None
    assert tag_value([], "remediation") is None


def test_real_catalog_is_valid():
    cat = load_catalog(CATALOG)
    assert {"restart-nginx", "cleanup-lab-data"} <= set(cat)
    assert cat["restart-nginx"].allowed_hosts == ("linux-endpoint",)


def test_catalog_rejects_path_traversal(tmp_path):
    bad = tmp_path / "catalog.yml"
    bad.write_text("remediations:\n  x:\n    playbook: ../../etc/evil.yml\n    allowed_hosts: [h]\n")
    with pytest.raises(CatalogError):
        load_catalog(bad)


def test_catalog_requires_allowed_hosts(tmp_path):
    bad = tmp_path / "catalog.yml"
    bad.write_text("remediations:\n  x:\n    playbook: ok.yml\n")
    with pytest.raises(CatalogError):
        load_catalog(bad)


def test_command_is_limited_to_event_host_and_supports_dry_run():
    rem = Remediation(name="r", playbook="p.yml", description="", allowed_hosts=("h",),
                      extra_vars={"service_name": "nginx"})
    cmd = build_command(Path("/app/ansible"), rem, "h", dry_run=True)
    assert cmd[cmd.index("--limit") + 1] == "h"
    assert '"target_host": "h"' in cmd[cmd.index("--extra-vars") + 1]
    assert cmd[-1] == "--check"
