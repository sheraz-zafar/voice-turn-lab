#!/usr/bin/env python3
"""Measure synthetic voice pipeline timing from a JSON Lines event stream."""
import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import sys

STAGES = ("speech_end", "transcript_final", "response_start", "audio_first", "audio_end")
TERMINAL = {"audio_end", "interrupted"}
METRICS = {
    "transcription_ms": ("speech_end", "transcript_final"),
    "response_setup_ms": ("transcript_final", "response_start"),
    "first_audio_ms": ("response_start", "audio_first"),
    "end_to_end_first_audio_ms": ("speech_end", "audio_first"),
}


@dataclass
class Turn:
    stages: dict[str, int] = field(default_factory=dict)

    def add(self, event: str, time: int) -> None:
        if event in self.stages:
            raise ValueError(f"duplicate event {event!r}")
        if TERMINAL.intersection(self.stages):
            raise ValueError("event after terminal state")
        if self.stages and time < max(self.stages.values()):
            raise ValueError("timestamps must be nondecreasing within a turn")
        if event == "interrupted":
            if not self.stages:
                raise ValueError("interruption must follow speech_end")
        elif event != STAGES[len(self.stages)]:
            raise ValueError(f"expected {STAGES[len(self.stages)]!r}, got {event!r}")
        self.stages[event] = time

    def summary(self) -> dict:
        status = ("interrupted" if "interrupted" in self.stages else
                  "complete" if "audio_end" in self.stages else "incomplete")
        durations = {
            name: self.stages[end] - self.stages[start]
            for name, (start, end) in METRICS.items()
            if start in self.stages and end in self.stages
        }
        return {"status": status, "last_event": next(reversed(self.stages)), "latencies_ms": durations}


def load(lines) -> dict[str, Turn]:
    turns: dict[str, Turn] = {}
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
            if not isinstance(entry, dict) or set(entry) != {"turn_id", "event", "ts_ms"}:
                raise ValueError("expected exactly turn_id, event, ts_ms")
            ident, event, time = entry["turn_id"], entry["event"], entry["ts_ms"]
            if not isinstance(ident, str) or not ident.strip():
                raise ValueError("turn_id must be a nonempty string")
            if not isinstance(event, str) or event not in (*STAGES, "interrupted"):
                raise ValueError(f"unknown event {event!r}")
            if type(time) is not int or time < 0:
                raise ValueError("ts_ms must be a nonnegative integer")
            turns.setdefault(ident, Turn()).add(event, time)
        except ValueError as error:
            raise ValueError(f"line {number}: {error}") from error
    return turns


def report(turns: dict[str, Turn]) -> dict:
    details = [{"turn_id": ident, **turns[ident].summary()} for ident in sorted(turns)]
    counts = {status: sum(row["status"] == status for row in details)
              for status in ("complete", "interrupted", "incomplete")}
    metrics = {}
    for name in METRICS:
        values = sorted(row["latencies_ms"][name] for row in details if name in row["latencies_ms"])
        metrics[name] = {
            "samples": len(values),
            **{f"p{p}": values[(p * len(values) + 99) // 100 - 1] if values else None
               for p in (50, 95, 99)},
        }
    return {"turn_counts": counts, "latencies_ms": metrics, "turns": details}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("event_log", type=Path, help="UTF-8 JSON Lines input")
    parser.add_argument("--max-p95-ms", type=int, help="maximum speech-end to first-audio p95")
    args = parser.parse_args(argv)
    if args.max_p95_ms is not None and args.max_p95_ms < 0:
        parser.error("--max-p95-ms must be nonnegative")
    try:
        with args.event_log.open(encoding="utf-8") as stream:
            result = report(load(stream))
    except (OSError, ValueError) as error:
        print(f"voice-turn-lab: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    p95 = result["latencies_ms"]["end_to_end_first_audio_ms"]["p95"]
    if args.max_p95_ms is not None:
        if p95 is None:
            print("voice-turn-lab: no first-audio samples for threshold check", file=sys.stderr)
            return 2
        if p95 > args.max_p95_ms:
            print(f"voice-turn-lab: p95 {p95} ms exceeds {args.max_p95_ms} ms", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
