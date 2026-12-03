# Voice Turn Lab

Measure where a real-time voice turn spends its time. The CLI analyzes synthetic JSON Lines traces to separate transcription, response setup, and first-audio delay, and shows which turns were interrupted or left incomplete. It runs locally and has no dependencies or telephony account requirements.

## Quickstart

Requires Python 3.9+. From this directory:

```sh
python3 voice_turn_lab.py sample.jsonl
python3 voice_turn_lab.py sample.jsonl --max-p95-ms 500 > report.json
```

The sample contains one complete, one interrupted, and one incomplete turn. End-to-end first-audio p95 is **430 ms** (one measured sample).

## Event format

Each nonblank line is a JSON object with exactly three fields:

```json
{"turn_id":"sample-a","event":"speech_end","ts_ms":100}
```

Use a nonempty synthetic turn ID and nonnegative integer timestamps in milliseconds from a single monotonic clock. Events for different turns can interleave. Events for each turn must be in this sequence, with nondecreasing timestamps:

`speech_end` → `transcript_final` → `response_start` → `audio_first` → `audio_end`

An optional terminal `interrupted` event can replace any remaining stages after speech end but before audio ends. A turn without a terminal event is incomplete. Missing stages cannot be skipped and later filled in. Duplicate events and invalid traces fail with a line-numbered error.

## Reading the report

| Metric | Clock starts | Clock stops |
| --- | --- | --- |
| Transcription | Speech ends | Transcript finalizes |
| Response setup | Transcript finalizes | Response starts |
| First audio | Response starts | First audio observed |
| End-to-end first audio | Speech ends | First audio observed |

For each metric the report gives sample count and nearest-rank p50, p95, and p99; unobserved values are `null`. Interrupted and incomplete turns contribute only measured intervals. A low p95 is not meaningful on its own if many turns never produce audio. This tool does not capture audio, correct clock skew, or establish production latency from a synthetic trace.

Exit 0 means success; 1 means the optional p95 budget was exceeded; 2 means invalid input or no first-audio sample for a requested threshold. A threshold failure still writes the report.

## Development

```sh
python3 -m unittest -v
```

Use synthetic fixtures in bug reports. Do not include customer traces, transcripts, phone numbers, or credentials.

MIT licensed.
