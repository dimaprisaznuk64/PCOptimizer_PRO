from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.network import (
    NetworkError,
    NetworkMonitor,
    ProbeSample,
    compute_stats,
    validate_host,
)


def _ping_reply(rtt: int | float) -> tuple[int, str]:
    text = f"time<{int(rtt)}ms" if rtt < 1 else f"time={int(rtt)}ms"
    return 0, f"Reply from 1.1.1.1: bytes=32 {text} TTL=56\n"


def _sample(host: str, rtt: float | None, ts: float = 0.0) -> ProbeSample:
    return ProbeSample(ts=ts, host=host, rtt_ms=rtt, jitter_ms=None, ok=rtt is not None)


# ---------- validate_host ----------


@pytest.mark.parametrize("host", ["1.1.1.1", "8.8.8.8", "host.example.com", "2001:db8::1", "store.steampowered.com"])
def test_validate_host_accepts_valid_targets(host: str) -> None:
    assert validate_host(f"  {host}  ") == host


@pytest.mark.parametrize("host", ["-t", "-n 5", "", "   ", "..", "a..b", "host name", "foo;bar", "a" * 254, "-a"])
def test_validate_host_rejects_flags_and_junk(host: str) -> None:
    with pytest.raises(NetworkError):
        validate_host(host)


# ---------- probe_once & stats ----------


def test_probe_once_passes_bounded_ping_args_and_parses_en_uk(tmp_path: Path) -> None:
    calls: list[tuple[tuple[str, ...], float]] = []
    outputs = [
        (0, "Reply from 1.1.1.1: bytes=32 time=12ms TTL=56"),
        (0, "Reply from 1.1.1.1: bytes=32 time<1ms TTL=56"),
        (0, "Відповідь від 1.1.1.1: байтів=32 час=15мс TTL=56"),
    ]

    def run(args: Any, timeout: float) -> tuple[int, str]:
        calls.append((tuple(args), timeout))
        return outputs[len(calls) - 1]

    mon = NetworkMonitor(run=run, store=tmp_path / "h.json", timeout_ms=1200)
    first = mon.probe_once(" 1.1.1.1 ")
    second = mon.probe_once("1.1.1.1")
    third = mon.probe_once("1.1.1.1")

    assert calls[0][0] == ("ping", "-n", "1", "-w", "1200", "1.1.1.1")
    assert calls[0][1] >= 3.0
    assert first.rtt_ms == 12.0 and first.ok and first.error is None and first.jitter_ms is None
    assert second.rtt_ms == 1.0 and second.jitter_ms == 11.0
    assert third.rtt_ms == 15.0 and third.jitter_ms == 14.0
    assert len(mon.samples("1.1.1.1")) == 3


def test_probe_once_loss_and_exceptions_become_failed_samples(tmp_path: Path) -> None:
    mode = {"kind": "timeout"}

    def run(args: Any, timeout: float) -> tuple[int, str]:
        if mode["kind"] == "raise":
            raise RuntimeError("socket exploded")
        if mode["kind"] == "empty":
            return 1, ""
        return 1, "Pinging 1.1.1.1...\nRequest timed out.\nRequest timed out.\n"

    mon = NetworkMonitor(run=run, store=tmp_path / "h.json")
    lost = mon.probe_once("1.1.1.1")
    assert lost.ok is False and lost.rtt_ms is None and lost.error == "Request timed out."

    mode["kind"] = "empty"
    empty = mon.probe_once("1.1.1.1")
    assert empty.ok is False and empty.error == "no reply"

    mode["kind"] = "raise"
    failed = mon.probe_once("1.1.1.1")
    assert failed.ok is False and failed.error == "socket exploded"
    assert mon.stats("1.1.1.1").loss_percent == 100.0


def test_probe_once_invalid_host_raises_without_calling_ping(tmp_path: Path) -> None:
    called = []
    mon = NetworkMonitor(
        run=lambda args, timeout: called.append(args) or (0, ""),
        store=tmp_path / "h.json",
    )
    with pytest.raises(NetworkError):
        mon.probe_once("-t")
    assert called == []


def test_compute_stats_jitter_only_between_adjacent_same_host_hits() -> None:
    samples = [
        _sample("1.1.1.1", 10.0),
        _sample("1.1.1.1", None),
        _sample("1.1.1.1", 20.0),
        _sample("8.8.8.8", 50.0),
        _sample("1.1.1.1", 16.0),
    ]
    st = compute_stats(samples)
    assert st.count == 5 and st.received == 4
    assert st.last_ms == 16.0
    assert st.min_ms == 10.0 and st.max_ms == 50.0 and st.avg_ms == 24.0
    # only adjacent non-None pairs of the same host: none of (10,None), (None,20), (20,other), (other,16)
    assert st.jitter_ms is None
    assert st.loss_percent == 20.0

    all_lost = compute_stats([_sample("1.1.1.1", None), _sample("1.1.1.1", None)])
    assert all_lost.last_ms is None and all_lost.avg_ms is None and all_lost.loss_percent == 100.0
    assert compute_stats([]).count == 0 and compute_stats([]).loss_percent == 0.0


def test_jitter_and_stats_track_per_host_and_respect_window(tmp_path: Path) -> None:
    replies = iter(["10", "50", "14", "60", "11"])
    outputs = {
        "10": _ping_reply(10),
        "50": (0, "Reply: time=50ms"),
        "14": _ping_reply(14),
        "60": (0, "Reply: time=60ms"),
        "11": _ping_reply(11),
    }

    def run(args: Any, timeout: float) -> tuple[int, str]:
        return outputs[next(replies)]

    mon = NetworkMonitor(run=run, store=tmp_path / "h.json", window=10)
    mon.probe_once("1.1.1.1")
    mon.probe_once("8.8.8.8")
    mon.probe_once("1.1.1.1")
    mon.probe_once("8.8.8.8")
    last = mon.probe_once("1.1.1.1")

    assert last.jitter_ms == 3.0  # |11 - 14| for 1.1.1.1, not |11 - 60|
    assert mon.samples("8.8.8.8")[-1].jitter_ms == 10.0  # |60 - 50|

    for _ in range(20):
        mon.probe_once("1.1.1.1")
    assert len(mon.samples()) == 10
    assert mon.stats("1.1.1.1").count == 10
    mon.reset()
    assert mon.samples() == []


# ---------- presets & gateway cache ----------


def test_presets_are_lazy_and_cache_gateway_with_ttl(tmp_path: Path) -> None:
    state = {"now": 100.0, "gw": "192.168.0.1", "calls": 0}

    def gateway() -> str | None:
        state["calls"] += 1
        return state["gw"]

    mon = NetworkMonitor(
        run=lambda args, timeout: (0, ""),
        gateway=gateway,
        clock=lambda: state["now"],
        store=tmp_path / "h.json",
    )
    initial = mon.presets()
    assert state["calls"] == 0
    assert "gateway" not in [p.key for p in initial]
    assert initial[-1].key == "custom"

    assert mon.refresh_gateway() == "192.168.0.1"
    assert mon.cached_gateway() == "192.168.0.1"
    with_gw = mon.presets()
    assert with_gw[0].key == "gateway" and with_gw[0].host == "192.168.0.1"
    assert with_gw[-1].key == "custom"

    state["now"] += 10.0
    assert mon.refresh_gateway() == "192.168.0.1"
    assert state["calls"] == 1

    state["now"] += 301.0
    state["gw"] = "10.0.0.1"
    assert mon.refresh_gateway() == "10.0.0.1"
    assert state["calls"] == 2


def test_presets_dedupe_gateway_matching_preset_and_ignore_invalid_gateway(tmp_path: Path) -> None:
    gw_value: list[str | None] = ["1.1.1.1"]
    mon = NetworkMonitor(
        run=lambda args, timeout: (0, ""),
        gateway=lambda: gw_value[0],
        store=tmp_path / "h.json",
    )
    mon.refresh_gateway()
    hosts = [p.host for p in mon.presets()]
    assert hosts.count("1.1.1.1") == 1

    gw_value[0] = "-t"
    assert mon.refresh_gateway(ttl_s=0) is None
    assert mon.presets()[0].key != "gateway"


# ---------- interface rates ----------


def test_interface_rates_deltas_loopback_sort_reset_and_errors(tmp_path: Path) -> None:
    state = {
        "now": 10.0,
        "counters": {
            "Ethernet": {"bytes_sent": 1000, "bytes_recv": 5000},
            "Loopback Pseudo-Interface 1": {"bytes_sent": 999999, "bytes_recv": 999999},
            "Wi-Fi": {"bytes_sent": 100, "bytes_recv": 200},
        },
    }
    mon = NetworkMonitor(
        run=lambda args, timeout: (0, ""),
        counters=lambda: state["counters"],
        clock=lambda: state["now"],
        store=tmp_path / "h.json",
    )
    first = {r.name: r for r in mon.interface_rates()}
    assert set(first) == {"Ethernet", "Wi-Fi"}
    assert first["Ethernet"].down_bps == 0.0 and first["Ethernet"].up_bps == 0.0

    state["now"] = 12.0
    state["counters"] = {
        "Ethernet": {"bytes_sent": 3000, "bytes_recv": 7000},
        "Wi-Fi": {"bytes_sent": 150, "bytes_recv": 300},
    }
    ordered = mon.interface_rates()
    assert [r.name for r in ordered] == ["Ethernet", "Wi-Fi"]
    rates = {r.name: r for r in ordered}
    assert rates["Ethernet"].down_bps == 1000.0 and rates["Ethernet"].up_bps == 1000.0
    assert rates["Wi-Fi"].down_bps == 50.0 and rates["Wi-Fi"].up_bps == 25.0

    # same timestamp -> dt == 0 -> zero rates
    same_dt = {r.name: r for r in mon.interface_rates()}
    assert same_dt["Ethernet"].down_bps == 0.0

    # counter reset -> clamped to 0; disappeared interface evicted from state
    state["now"] = 13.0
    state["counters"] = {"Ethernet": {"bytes_sent": 10, "bytes_recv": 10}}
    rates = {r.name: r for r in mon.interface_rates()}
    assert rates["Ethernet"].down_bps == 0.0 and rates["Ethernet"].up_bps == 0.0
    assert "Wi-Fi" not in mon._prev_io

    def broken() -> dict[str, Any]:
        raise RuntimeError("psutil unavailable")

    broken_mon = NetworkMonitor(run=lambda a, t: (0, ""), counters=broken, store=tmp_path / "b.json")
    assert broken_mon.interface_rates() == []


# ---------- session history persistence ----------


def test_finish_session_filters_host_and_start_time_and_persists(tmp_path: Path) -> None:
    state = {"now": 100.0}
    mon = NetworkMonitor(
        run=lambda args, timeout: _ping_reply(10),
        wall_clock=lambda: state["now"],
        store=tmp_path / "net.json",
    )
    mon.probe_once("1.1.1.1")  # ts=100
    state["now"] = 101.0
    mon.probe_once("8.8.8.8")  # ts=101
    state["now"] = 102.0
    mon.probe_once("1.1.1.1")  # ts=102

    entry = mon.finish_session("1.1.1.1", started_at=100.5)
    assert entry is not None
    assert entry["host"] == "1.1.1.1" and entry["count"] == 1
    assert entry["avg_ms"] == 10.0 and entry["loss_percent"] == 0.0
    on_disk = json.loads((tmp_path / "net.json").read_text(encoding="utf-8"))
    assert isinstance(on_disk, list) and on_disk[0]["host"] == "1.1.1.1"

    assert mon.finish_session("8.8.8.8", started_at=102.5) is None

    loaded = NetworkMonitor(store=tmp_path / "net.json")
    assert len(loaded.history()) == 1
    assert loaded.history()[0]["host"] == "1.1.1.1"
    leftovers = [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]
    assert leftovers == []

    loaded.clear_history()
    assert loaded.history() == []
    assert NetworkMonitor(store=tmp_path / "net.json").history() == []


def test_history_limit_and_corrupt_store_quarantine(tmp_path: Path) -> None:
    state = {"now": 200.0}
    store = tmp_path / "net.json"
    mon = NetworkMonitor(
        run=lambda args, timeout: _ping_reply(20),
        wall_clock=lambda: state["now"],
        store=store,
        history_limit=2,
    )
    for i in range(3):
        state["now"] = 200.0 + i
        mon.probe_once("1.1.1.1")
        assert mon.finish_session("1.1.1.1", started_at=state["now"] - 1) is not None
    assert len(mon.history()) == 2

    store.write_text("{broken json", encoding="utf-8")
    reloaded = NetworkMonitor(store=store)
    assert reloaded.load_error is not None
    assert reloaded.history() == []
    assert not store.exists()
    assert list(tmp_path.glob("net.json.corrupt-*"))
