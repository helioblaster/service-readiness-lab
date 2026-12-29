"""Offline readiness simulator. Times are virtual integer milliseconds."""
import argparse
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    timeout_ms: int = 100
    max_attempts: int = 2
    backoff_ms: int = 20
    failure_threshold: int = 2
    cooldown_ms: int = 100

    def __post_init__(self):
        if any(type(v) is not int or v <= 0 for v in vars(self).values()):
            raise ValueError("configuration values must be positive integers")


@dataclass
class Circuit:
    failures: int = 0
    reopen_at: int = 0
    open: bool = False


def simulate(events, cfg=Config()):
    states = {}
    available = {}
    trace = []
    last_ts = -1
    for event in events:
        service, ts, probes = event["service"], event["at_ms"], event["probes"]
        if not isinstance(service, str) or not service or type(ts) is not int or ts < 0 or ts < last_ts:
            raise ValueError("invalid event or non-monotonic timestamp")
        if not isinstance(probes, list) or any(
            not isinstance(x, dict) or type(x.get("latency_ms")) is not int
            or x["latency_ms"] < 0 or type(x.get("status")) is not int
            or not 100 <= x["status"] <= 599 for x in probes
        ):
            raise ValueError("invalid probe data")
        last_ts = ts
        state = states.setdefault(service, Circuit())
        item = dict(service=service, at_ms=ts, attempts=0, elapsed_ms=0)
        if ts < available.get(service, 0):
            item.update(result="busy", circuit="open" if state.open else "closed")
        elif state.open and ts < state.reopen_at:
            item.update(result="blocked", circuit="open")
        else:
            half_open = state.open
            item["circuit_before"] = "half-open" if half_open else "closed"
            max_attempts = 1 if half_open else cfg.max_attempts
            for i, probe in enumerate(probes[:max_attempts]):
                if i:
                    item["elapsed_ms"] += cfg.backoff_ms * 2**(i - 1)
                item["attempts"] += 1
                item["elapsed_ms"] += min(probe["latency_ms"], cfg.timeout_ms)
                if probe["latency_ms"] >= cfg.timeout_ms:
                    item["result"] = "timeout"
                elif 200 <= probe["status"] < 300:
                    item["result"] = "ready"
                    break
                elif 400 <= probe["status"] < 500 and probe["status"] != 429:
                    item["result"] = "http_permanent"
                    break
                else:
                    item["result"] = "http_retryable"
            item.setdefault("result", "missing_probe")
            # Missing scripted responses are not evidence of service failure.
            if item["result"] == "missing_probe":
                item["circuit"] = "open" if state.open else "closed"
            else:
                if item["result"] == "ready":
                    state.failures, state.open, state.reopen_at = 0, False, 0
                else:
                    state.failures += 1
                    if half_open or state.failures >= cfg.failure_threshold:
                        state.open = True
                        state.reopen_at = ts + item["elapsed_ms"] + cfg.cooldown_ms
                item["circuit"] = "open" if state.open else "closed"
                available[service] = ts + item["elapsed_ms"]
        trace.append(item)
    return trace


def summarize(trace):
    counter = {}
    for row in trace:
        service = counter.setdefault(row["service"], {"checks": 0, "attempts": 0, "elapsed_ms": 0, "results": {}})
        service["checks"] += 1
        service["attempts"] += row["attempts"]
        service["elapsed_ms"] += row["elapsed_ms"]
        key = row["result"]
        service["results"][key] = service["results"].get(key, 0) + 1
    return counter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    try:
        events = json.loads(args.fixture.read_text(encoding="utf-8"))
        if not isinstance(events, list):
            raise ValueError("expected a list")
        trace = simulate(events)
        print(json.dumps({"trace": trace, "metrics_by_service": summarize(trace)}, indent=2, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"invalid fixture: {exc}\n")


if __name__ == "__main__":
    main()
