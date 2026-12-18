"""Small brownfield case with seeded outcomes and explicit fault injection."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = "2026-01-12T08:"


def ts(minute, second=0, offset="Z"):
    return f"{BASE}{minute:02}:{second:02}{offset}"


def event(event_id, time, ingested, **fields):
    return {"event_id": event_id, "event_time": time, "ingested_at": ingested, **fields}


def csv_file(path, records):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def generate():
    mes = [
        event("MES-001", ts(0), ts(0, 1), part_id="PCB-001", station="ST-01", work_order="WO-01", variant="matte"),
        event("MES-002", ts(1), ts(1, 1), part_id="PCB-002", station="ST-01", work_order="WO-01", variant="matte"),
        event("MES-003", ts(12), ts(12, 1), part_id="PCB-041", station="ST-02", work_order="WO-02", variant="matte"),
    ]

    def camera(event_id, inspection, part, minute, **values):
        fields = {"inspection_id": inspection, "part_id": part, "station": "cam-east-1",
                  "work_order": "WO-01", "variant": "matte", "model_version": "baseline-v1",
                  "policy_version": "shift-v1", "attempt": 1, "score": 0.85,
                  "route": "reject", "evidence_ref": f"synthetic://pcb/{inspection}"}
        fields.update(values)
        return event(event_id, ts(minute), ts(minute, 2), **fields)

    first = camera("CAM-001", "PCB-INSP-001", "PCB-001", 2)
    first["ingested_at"] = ts(9)
    repeat = {**first, "ingested_at": ts(10)}
    reinspection = camera("CAM-002", "PCB-REINSPECT-001", "PCB-001", 6, attempt=2, score=0.15, route="pass")
    ambiguous = camera("CAM-003", "PCB-INSP-AMB", "", 3)
    unmatched = camera("CAM-004", "PCB-INSP-NONE", "PCB-999", 4)
    conflict1 = camera("CAM-005", "PCB-INSP-002", "PCB-002", 4)
    conflict2 = {**conflict1, "score": 0.55, "route": "review"}
    unique = camera("CAM-006", "PCB-INSP-041", "", 13, station="cam-west-2", work_order="WO-02")
    cameras = [reinspection, unique, repeat, conflict1, unmatched, first, ambiguous, conflict2]
    quality = [
        event("QMS-001", ts(5), ts(5, 1), inspection_id="PCB-INSP-001", part_id="PCB-001", decision="rework"),
        event("QMS-002", ts(7), ts(7, 1), inspection_id="PCB-REINSPECT-001", part_id="PCB-001", decision="accept"),
        event("QMS-003", ts(8), ts(8, 1), inspection_id="PCB-INSP-NONE", part_id="PCB-999", decision="hold"),
    ]
    csv_file(ROOT / "mes.csv", mes)
    (ROOT / "camera.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in cameras), encoding="utf-8")
    csv_file(ROOT / "quality.csv", quality)


if __name__ == "__main__":
    generate()
