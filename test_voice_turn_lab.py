from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import unittest

from voice_turn_lab import load, report

ROOT = Path(__file__).resolve().parent


def run_sample(*args):
    return subprocess.run([sys.executable, "voice_turn_lab.py", "sample.jsonl", *args],
                          cwd=ROOT, capture_output=True, text=True)


def entry(event, ts_ms, turn_id="t"):
    return json.dumps(dict(event=event, ts_ms=ts_ms, turn_id=turn_id)) + "\n"


class VoiceTurnTest(unittest.TestCase):
    def test_sample_cli(self):
        result = run_sample("--max-p95-ms", "430")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["turn_counts"], dict(complete=1, interrupted=1, incomplete=1))
        self.assertEqual(output["latencies_ms"]["end_to_end_first_audio_ms"],
                         dict(samples=1, p50=430, p95=430, p99=430))
        self.assertEqual(output["latencies_ms"]["transcription_ms"]["samples"], 2)

    def test_budget_failure_preserves_report(self):
        result = run_sample("--max-p95-ms", "429")
        self.assertEqual(result.returncode, 1)
        self.assertIn("exceeds", result.stderr)
        self.assertIn("latencies_ms", json.loads(result.stdout))

    def test_invalid_sequences_and_schema(self):
        first = entry("speech_end", 1)
        for trace, message in [
            ("[]\n", "exactly"),
            (entry("speech_end", True), "integer"),
            (entry("speech_end", 0, " "), "turn_id"),
            (entry("unexpected", 0), "unknown event"),
            (entry("interrupted", 1), "follow speech_end"),
            (first + first, "duplicate"),
            (first + entry("transcript_final", 0), "nondecreasing"),
            (first + entry("audio_first", 2), "expected"),
            (first + entry("interrupted", 1) + entry("transcript_final", 2), "terminal"),
        ]:
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, message):
                    load(StringIO(trace))

    def test_nearest_rank_and_missing_metrics(self):
        trace = "".join(entry("speech_end", 0, str(turn)) + entry("transcript_final", turn, str(turn))
                        for turn in range(1, 21))
        output = report(load(StringIO(trace)))
        self.assertEqual(output["latencies_ms"]["transcription_ms"], dict(samples=20, p50=10, p95=19, p99=20))
        self.assertEqual(output["latencies_ms"]["first_audio_ms"], dict(samples=0, p50=None, p95=None, p99=None))

    def test_missing_threshold_samples_are_not_a_pass(self):
        with TemporaryDirectory() as work:
            source = Path(work) / "empty.jsonl"
            source.write_text("", encoding="utf-8")
            result = subprocess.run([sys.executable, "voice_turn_lab.py", str(source), "--max-p95-ms", "500"],
                                    cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no first-audio samples", result.stderr)
        self.assertEqual(json.loads(result.stdout)["turns"], [])
