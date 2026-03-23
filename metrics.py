"""
metrics.py
Lightweight in-process metrics collector for demo dashboards.
"""

import threading
import time
from collections import defaultdict
from contextlib import contextmanager

_LOCK = threading.RLock()
_COUNTERS = defaultdict(float)


def incr(name: str, value: float = 1.0) -> None:
    with _LOCK:
        _COUNTERS[name] += float(value)


def set_value(name: str, value: float) -> None:
    with _LOCK:
        _COUNTERS[name] = float(value)


def observe_ms(name: str, elapsed_ms: float) -> None:
    with _LOCK:
        _COUNTERS[f"{name}_ms_sum"] += float(elapsed_ms)
        _COUNTERS[f"{name}_count"] += 1.0


@contextmanager
def timed(name: str):
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        observe_ms(name, elapsed_ms)


def snapshot(reset: bool = False) -> dict:
    with _LOCK:
        data = dict(_COUNTERS)
        if reset:
            _COUNTERS.clear()

    # Derived avg metrics
    out = {}
    for k, v in data.items():
        if k.endswith("_ms_sum"):
            continue
        if k.endswith("_count") and k[:-6] + "_ms_sum" in data:
            base = k[:-6]
            count = max(1.0, float(v))
            out[f"{base}_avg_ms"] = round(float(data.get(f"{base}_ms_sum", 0.0)) / count, 2)
        out[k] = round(v, 3) if isinstance(v, float) else v

    return out


def reset() -> None:
    with _LOCK:
        _COUNTERS.clear()
