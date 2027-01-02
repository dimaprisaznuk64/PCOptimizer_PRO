from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from app.settings import data_root

from .service import NetworkError, NetworkService

log = logging.getLogger("pcoptimizer.network")

MAX_HOST_LEN = 253
DEFAULT_WINDOW = 120
DEFAULT_TIMEOUT_MS = 1000
DEFAULT_HISTORY_LIMIT = 50

_HOST_RE = re.compile(r"[A-Za-z0-9:](?:[A-Za-z0-9._:-]*[A-Za-z0-9])?")
_TIME_RE = re.compile(r"(?:time|час)\s*[=<]\s*(\d+)", re.IGNORECASE)


def validate_host(host: str) -> str:
    clean = (host or "").strip()
    if (
        not clean
        or len(clean) > MAX_HOST_LEN
        or not _HOST_RE.fullmatch(clean)
        or ".." in clean
    ):
        raise NetworkError(f"invalid host: {(clean or '<empty>')[:60]}")
    return clean


@dataclass(frozen=True, slots=True)
class PingPreset:
    key: str
    host: str
    label_key: str


PRESETS: tuple[PingPreset, ...] = (
    PingPreset("cloudflare", "1.1.1.1", "net_preset_cloudflare"),
    PingPreset("google", "8.8.8.8", "net_preset_google"),
    PingPreset("quad9", "9.9.9.9", "net_preset_quad9"),
    PingPreset("steam", "store.steampowered.com", "net_preset_steam"),
    PingPreset("pubg", "www.pubg.com", "net_preset_pubg"),
)


@dataclass(frozen=True, slots=True)
class ProbeSample:
    ts: float
    host: str
    rtt_ms: float | None
    jitter_ms: float | None
    ok: bool
    error: str | None = None


@dataclass(frozen=True, slots=True)
class PingStats:
    count: int
    received: int
    last_ms: float | None
    min_ms: float | None
    avg_ms: float | None
    max_ms: float | None
    jitter_ms: float | None
    loss_percent: float


@dataclass(frozen=True, slots=True)
class InterfaceRate:
    name: str
    down_bps: float
    up_bps: float


def compute_stats(samples: Sequence[ProbeSample]) -> PingStats:
    count = len(samples)
    rtts = [float(s.rtt_ms) for s in samples if s.rtt_ms is not None]
    received = len(rtts)
    loss = round(100.0 * (count - received) / count, 1) if count else 0.0
    diffs: list[float] = []
    for i in range(1, count):
        cur = samples[i].rtt_ms
        prev = samples[i - 1].rtt_ms
        if cur is not None and prev is not None and samples[i].host == samples[i - 1].host:
            diffs.append(abs(cur - prev))
    return PingStats(
        count=count,
        received=received,
        last_ms=samples[-1].rtt_ms if samples else None,
        min_ms=round(min(rtts), 1) if rtts else None,
        avg_ms=round(sum(rtts) / received, 1) if rtts else None,
        max_ms=round(max(rtts), 1) if rtts else None,
        jitter_ms=round(sum(diffs) / len(diffs), 1) if diffs else None,
        loss_percent=loss,
    )


def _default_counters() -> dict[str, Any]:
    import psutil

    return dict(psutil.net_io_counters(pernic=True))


def _counter_int(raw: Any, attr: str, index: int) -> int:
    if isinstance(raw, dict):
        return max(0, int(raw[attr]))
    value = getattr(raw, attr, None)
    if value is not None:
        return max(0, int(value))
    return max(0, int(raw[index]))


class NetworkMonitor:
    def __init__(
        self,
        *,
        run: Callable[[Sequence[str], float], tuple[int, str]] | None = None,
        gateway: Callable[[], str | None] | None = None,
        counters: Callable[[], dict[str, Any]] | None = None,
        clock: Callable[[], float] | None = None,
        wall_clock: Callable[[], float] | None = None,
        store: Path | None = None,
        window: int = DEFAULT_WINDOW,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        history_limit: int = DEFAULT_HISTORY_LIMIT,
    ) -> None:
        self._run = run or NetworkService._default_run
        self._gateway = gateway or NetworkService._default_gateway
        self._counters = counters or _default_counters
        self._clock = clock or time.monotonic
        self._wall_clock = wall_clock or time.time
        self._store = Path(store) if store is not None else data_root() / "network_history.json"
        self._window = max(10, int(window))
        self._timeout_ms = max(100, int(timeout_ms))
        self._history_limit = max(1, int(history_limit))
        self._lock = threading.RLock()
        self._samples: deque[ProbeSample] = deque(maxlen=self._window)
        self._prev_io: dict[str, tuple[float, int, int]] = {}
        self._history: list[dict[str, Any]] = []
        self._gateway_cache: str | None = None
        self._gateway_at: float = 0.0
        self.load_error: str | None = None
        self._load_history()

    @property
    def store(self) -> Path:
        return self._store

    def wall_now(self) -> float:
        return float(self._wall_clock())

    def cached_gateway(self) -> str | None:
        with self._lock:
            return self._gateway_cache

    def refresh_gateway(self, ttl_s: float = 300.0) -> str | None:
        with self._lock:
            if self._gateway_at and self._clock() - self._gateway_at < ttl_s:
                return self._gateway_cache
        try:
            gw = self._gateway()
        except Exception:
            gw = None
        clean_gw: str | None = None
        if gw:
            try:
                clean_gw = validate_host(str(gw))
            except NetworkError:
                clean_gw = None
        with self._lock:
            self._gateway_cache = clean_gw
            self._gateway_at = float(self._clock())
        return clean_gw

    def presets(self) -> list[PingPreset]:
        result: list[PingPreset] = []
        with self._lock:
            gw = self._gateway_cache
        if gw:
            result.append(PingPreset("gateway", gw, "net_preset_gateway"))
        known_hosts = {p.host for p in result}
        for preset in PRESETS:
            if preset.host not in known_hosts:
                result.append(preset)
        result.append(PingPreset("custom", "", "net_preset_custom"))
        return result

    def probe_once(self, host: str) -> ProbeSample:
        clean = validate_host(host)
        args = ("ping", "-n", "1", "-w", str(self._timeout_ms), clean)
        timeout_s = max(3.0, self._timeout_ms / 1000.0 + 2.0)
        code = 1
        error: str | None = None
        rtt: float | None = None
        try:
            code, out = self._run(args, timeout_s)
            times = [float(m) for m in _TIME_RE.findall(out or "")]
            rtt = times[0] if times else None
            if rtt is None:
                if code != 0 and out:
                    lines = [line.strip() for line in out.splitlines() if line.strip()]
                    informative = [
                        line
                        for line in lines
                        if not line.lower().startswith(
                            ("pinging ", "обмін пакетами", "обмен пакетами")
                        )
                    ]
                    chosen = informative[0] if informative else (lines[0] if lines else "")
                    error = chosen[:120] if chosen else "no reply"
                else:
                    error = "no reply"
        except Exception as exc:
            error = str(exc) or type(exc).__name__

        with self._lock:
            prev_rtt = next(
                (s.rtt_ms for s in reversed(self._samples) if s.host == clean and s.rtt_ms is not None),
                None,
            )
            jitter = round(abs(rtt - prev_rtt), 1) if rtt is not None and prev_rtt is not None else None
            sample = ProbeSample(
                ts=self._wall_clock(),
                host=clean,
                rtt_ms=rtt,
                jitter_ms=jitter,
                ok=rtt is not None,
                error=error,
            )
            self._samples.append(sample)
        return sample

    def samples(self, host: str | None = None) -> list[ProbeSample]:
        with self._lock:
            items = list(self._samples)
        if host is None:
            return items
        clean = host.strip()
        return [s for s in items if s.host == clean]

    def stats(self, host: str | None = None) -> PingStats:
        return compute_stats(self.samples(host))

    def reset(self) -> None:
        with self._lock:
            self._samples.clear()

    def interface_rates(self) -> list[InterfaceRate]:
        now = float(self._clock())
        try:
            snap = self._counters()
        except Exception as exc:
            log.debug("interface counters unavailable: %s", exc)
            return []
        out: list[InterfaceRate] = []
        current_names: set[str] = set()
        with self._lock:
            for name, raw in snap.items():
                label = str(name)
                if "loopback" in label.lower():
                    continue
                try:
                    sent = _counter_int(raw, "bytes_sent", 0)
                    recv = _counter_int(raw, "bytes_recv", 1)
                except (KeyError, IndexError, TypeError, ValueError):
                    continue
                prev = self._prev_io.get(label)
                if prev is not None and now > prev[0]:
                    dt = now - prev[0]
                    down = max(0.0, (recv - prev[2]) / dt)
                    up = max(0.0, (sent - prev[1]) / dt)
                else:
                    down = up = 0.0
                self._prev_io[label] = (now, sent, recv)
                current_names.add(label)
                out.append(InterfaceRate(label, down, up))
            for stale in set(self._prev_io) - current_names:
                del self._prev_io[stale]
        out.sort(key=lambda r: (-(r.down_bps + r.up_bps), r.name))
        return out

    def finish_session(
        self,
        host: str | None = None,
        started_at: float | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            all_items = self.samples()
            if started_at is not None:
                all_items = [s for s in all_items if s.ts >= started_at - 0.001]
            target_host = host.strip() if host else (all_items[-1].host if all_items else "")
            items = [s for s in all_items if s.host == target_host]
            if not items:
                return None
            st = compute_stats(items)
            ended = items[-1].ts
            entry: dict[str, Any] = {
                "host": target_host,
                "ts": ended,
                "ended_at": datetime.fromtimestamp(ended).strftime("%Y-%m-%d %H:%M:%S"),
                "duration_s": max(0.0, round(ended - items[0].ts, 1)),
                "count": st.count,
                "received": st.received,
                "loss_percent": st.loss_percent,
                "min_ms": st.min_ms,
                "avg_ms": st.avg_ms,
                "max_ms": st.max_ms,
                "jitter_ms": st.jitter_ms,
            }
            self._history.append(entry)
            del self._history[: max(0, len(self._history) - self._history_limit)]
            self._save_history()
            return dict(entry)

    def history(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(h) for h in reversed(self._history)]

    def clear_history(self) -> None:
        with self._lock:
            self._history.clear()
            self._save_history()

    def _load_history(self) -> None:
        try:
            if not self._store.exists():
                return
            raw = json.loads(self._store.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                raise ValueError("expected JSON list")
            self._history = [item for item in raw if isinstance(item, dict)][-self._history_limit:]
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            self.load_error = str(exc)
            self._history = []
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            quarantine = self._store.with_name(f"{self._store.name}.corrupt-{stamp}")
            try:
                os.replace(self._store, quarantine)
            except OSError:
                pass

    def _save_history(self) -> None:
        tmp = self._store.with_name(f"{self._store.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            self._store.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(self._history, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self._store)
        except OSError as exc:
            log.warning("network history save failed: %s", exc)
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
