# Part Trace Replay

**Industrial data engineering · production genealogy**

[AI.DATA.VISION](https://ai-data-vision.fragrant-poetry-678a.workers.dev/) · MIT · Python 3.10+

Reconstruct the inspection and quality history of a manufacturing part when events from factory systems arrive late, out of order, twice, or without a reliable part identity.

A quality engineer investigating a rejected PCB needs its production context, both inspection attempts and the subsequent quality decision. Discarding the earlier result or guessing the missing part ID undermines traceability. Part Trace Replay preserves the source records and accounts for every record by linking, quarantining or suppressing an identical retry.

## Quick start

```bash
python -m part_trace_replay replay examples --mapping examples/mapping.json --out output/replay
python -m part_trace_replay show output/replay/replay.json PCB-001
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

Open `output/replay/index.html` for the timeline and exception tables. The full JSON contains original input values, source row numbers, normalized UTC times, join evidence and input hashes.

[Example report](docs/example-report.html) · [Event contract and architecture](docs/contract.md) · [Portfolio architecture](docs/portfolio.md)

Install with `python -m pip install .` in a virtual environment if you prefer the `part-trace-replay` CLI.

## Fictional manufacturing scenario

A camera at station ST-01 goes offline and uploads the initial inspection after the part has already been reworked and reinspected. The sample also contains an ambiguous part identity and a conflict between two versions of the same event ID.

| Input or outcome | Count |
| --- | ---: |
| Source records | 14 |
| Part histories | 3 |
| Linked inspections | 3 |
| Late inspections | 1 |
| Quarantined records | 5 |
| Identical retries suppressed | 1 |

PCB-001 retains its original reject, the QMS rework entry, the new passing inspection and the final QMS acceptance. The timeline uses event time even though the first camera record arrived after the second inspection.

```mermaid
flowchart LR
  A[MES work order CSV] --> N[Normalize identity and time]
  B[Camera JSONL] --> N
  C[QMS review CSV] --> N
  N --> D[Deduplicate and reconcile]
  D --> H[Part histories]
  D --> Q[Quarantine and retry log]
```

## Integration

The camera records use inspection identifiers, model versions and policy versions compatible with [Inspection Gate](https://github.com/One-Million-Lines/inspection-gate) and [Station Shadow](https://github.com/One-Million-Lines/station-shadow). Quality decisions are independent events.

The core reads local files, requires no cloud account, runs offline, and produces byte-for-byte deterministic JSON for identical inputs. It is suitable for developing and testing an integration contract with brownfield data exports. For a live environment, put approved gateways and durable event storage before the replay step, then publish normalized histories to a governed data platform.

The fixture uses fictional identifiers and times. The reference implementation is file replay. It does not integrate with production MES, PLC, historians or a real QMS. Use source-specific contracts and engineer validation before relying on inferred identities in a production quality process.

## PCB inspection image evidence

| Original solder bridge | Reinspection after rework |
| --- | --- |
| ![Original solder bridge](examples/synthetic_images/images/pcb-insp-001.png) | ![Reinspection after rework](examples/synthetic_images/images/pcb-reinspect-001.png) |

The generated camera frames show distinct PCB inspection events, including the initial solder bridge, reinspection and unreadable part ID. The camera export contains relative image references and SHA-256 digests. The test reconciles MES/QMS events and verifies that evidence survives histories, retries and quarantine. Images are supporting evidence for the genealogy.

All images are deterministic, procedurally generated test fixtures with explicit expected results. They do not represent photographs of customer equipment. The images, manifest and generation script are committed to the repository.

```bash
python -m pip install -r requirements-test.txt
python -m part_trace_replay replay examples/synthetic_images --mapping examples/synthetic_images/mapping.json --out output/image-replay
python -m part_trace_replay show output/image-replay/replay.json PCB-001
python -m unittest discover -s tests -v
```

The source generator can be run with `python -m examples.generate_synthetic_images` from the repository root. Existing committed fixtures can be tested without regenerating them. See the manifest under `examples/synthetic_images/` for sample-level context and expected results.

## License

MIT. See [LICENSE](LICENSE). All included events are synthetic.
