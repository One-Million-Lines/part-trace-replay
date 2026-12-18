"""Deterministic, auditable reconciliation of MES, camera and quality events."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from .common import digest, metric, number, read_csv, read_json, report, table, text, write_json

SOURCES = ("mes", "camera", "quality")
FIELDS = {
    "mes": ("part_id", "station", "work_order", "variant"),
    "camera": ("inspection_id", "station", "work_order", "variant", "model_version", "policy_version", "attempt", "route"),
    "quality": ("inspection_id", "decision"),
}


def timestamp(value: str) -> datetime:
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timestamp must include an offset")
    return result.astimezone(timezone.utc)


def event_payload(row: dict) -> str:
    """An identical retry can carry a different ingestion timestamp."""
    return json.dumps({k: v for k, v in row.items() if k != "ingested_at"}, sort_keys=True)


def load_sources(folder: Path) -> tuple[list[dict], dict]:
    files = {"mes": folder / "mes.csv", "camera": folder / "camera.jsonl", "quality": folder / "quality.csv"}
    records = []
    for source, path in files.items():
        if source == "camera":
            raw = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        else:
            raw = read_csv(path)
        for index, row in enumerate(raw, 1):
            if not isinstance(row, dict):
                raise ValueError(f"{source} record {index}: expected object")
            records.append({"source": source, "record": index, "raw": row})
    return records, {name: digest(path) for name, path in files.items()}


def clean(records: list[dict], aliases: dict) -> tuple[dict, list, list]:
    grouped = defaultdict(list)
    exceptions = []
    retries = []
    for record in records:
        source, raw = record["source"], record["raw"]
        try:
            for field in ("event_id", "event_time", "ingested_at", *FIELDS[source]):
                if str(raw.get(field, "") or "").strip() == "":
                    raise ValueError(f"missing {field}")
            occurred = timestamp(raw["event_time"])
            ingested = timestamp(raw["ingested_at"])
            if ingested < occurred:
                raise ValueError("ingestion precedes event time")
            if source == "camera":
                attempt = number(raw["attempt"], "attempt", 1)
                if not attempt.is_integer() or raw["route"] not in ("pass", "review", "reject", "error"):
                    raise ValueError("invalid attempt or route")
                if raw["route"] != "error":
                    number(raw.get("score"), "score", 0, 1)
            if source == "quality" and raw["decision"] not in ("accept", "reject", "rework", "hold"):
                raise ValueError("invalid quality decision")
            grouped[(source, raw["event_id"])].append({
                **record, "event_time": occurred.isoformat(), "ingested_at": ingested.isoformat(),
                "station": aliases.get(raw.get("station"), raw.get("station")),
                "late_seconds": (ingested - occurred).total_seconds(),
            })
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            exceptions.append({**record, "reason": f"invalid_event: {exc}"})
    eligible = {source: [] for source in SOURCES}
    for (source, _), copies in sorted(grouped.items()):
        if len({event_payload(r["raw"]) for r in copies}) > 1:
            exceptions.extend({**r, "reason": "conflicting_duplicate"} for r in copies)
            continue
        copies.sort(key=lambda r: (r["ingested_at"], r["record"]))
        eligible[source].append(copies[0])
        retries.extend({**r, "reason": "identical_retry"} for r in copies[1:])
    return eligible, exceptions, retries


def reconcile(folder: Path, mapping: Path, output: Path) -> dict[str, Any]:
    config = read_json(mapping)
    window = number(config["match_window_seconds"], "match_window_seconds", 0)
    late_after = number(config["late_after_seconds"], "late_after_seconds", 0)
    aliases = config["station_aliases"]
    records, hashes = load_sources(folder)
    eligible, exceptions, retries = clean(records, aliases)
    by_part = defaultdict(list)
    mes = eligible["mes"]
    for r in mes:
        by_part[r["raw"]["part_id"]].append({**r, "link": "source_part_id"})

    camera_ids = defaultdict(list)
    for r in eligible["camera"]:
        camera_ids[r["raw"]["inspection_id"]].append(r)
    linked = {}
    for inspection_id, copies in sorted(camera_ids.items()):
        if len(copies) != 1:
            exceptions.extend({**r, "reason": "duplicate_inspection_id"} for r in copies)
            continue
        r = copies[0]
        raw = r["raw"]
        part = raw.get("part_id")
        occurred = timestamp(r["event_time"])
        candidates = []
        for event in mes:
            origin = event["raw"]
            if part and origin["part_id"] != part:
                continue
            gap = (occurred - timestamp(event["event_time"])).total_seconds()
            if (0 <= gap <= window and event["station"] == r["station"] and
                    origin["work_order"] == raw["work_order"] and origin["variant"] == raw["variant"]):
                candidates.append(event)
        candidate_parts = sorted({event["raw"]["part_id"] for event in candidates})
        if len(candidate_parts) != 1:
            exceptions.append({**r, "reason": "ambiguous_part" if candidates else "unmatched_part",
                               "candidate_parts": candidate_parts})
            continue
        # Multiple MES events for one part still establish identity; retain evidence references.
        inferred = candidate_parts[0]
        entry = {**r, "link": "explicit_part_id" if part else "unique_context_match",
                 "matched_mes_events": sorted({e["raw"]["event_id"] for e in candidates})}
        by_part[inferred].append(entry)
        linked[inspection_id] = (inferred, entry)

    for r in eligible["quality"]:
        raw = r["raw"]
        target = linked.get(raw["inspection_id"])
        if not target:
            exceptions.append({**r, "reason": "unmatched_inspection"})
            continue
        part, inspection = target
        if raw.get("part_id") and raw["part_id"] != part:
            exceptions.append({**r, "reason": "conflicting_part_id"})
            continue
        if timestamp(r["event_time"]) < timestamp(inspection["event_time"]):
            exceptions.append({**r, "reason": "decision_precedes_inspection"})
            continue
        by_part[part].append({**r, "link": "explicit_inspection_id"})

    histories = {part: sorted(events, key=lambda r: (r["event_time"], SOURCES.index(r["source"]), r["raw"]["event_id"]))
                 for part, events in sorted(by_part.items())}
    result = {"schema_version": 1, "inputs": {**hashes, "mapping": digest(mapping)},
              "mapping_version": config["version"], "histories": histories,
              "exceptions": exceptions, "retries": retries,
              "summary": {"parts": len(histories), "linked_inspections": len(linked), "raw_records": len(records),
                          "quarantined_records": len(exceptions), "retries": len(retries),
                          "late_inspections": sum(r["late_seconds"] > late_after for _, r in linked.values())}}
    if sum(map(len, histories.values())) + len(exceptions) + len(retries) != len(records):
        raise RuntimeError("reconciliation did not account for every input record")
    write_json(output / "replay.json", result)
    create_report(output / "index.html", result)
    return result


def create_report(path: Path, result: dict) -> None:
    summary = result["summary"]
    body = '<div class="metrics">' + "".join(metric(label, summary[key]) for key, label in [
        ("parts", "Part histories"), ("linked_inspections", "Linked inspections"), ("quarantined_records", "Quarantined records"),
        ("retries", "Identical retries"), ("late_inspections", "Late inspections")]) + "</div>"
    body += "<h2>Part histories</h2><p>Times are normalized to UTC. Reinspections remain separate events. All source values remain available in the JSON export.</p>"
    for part, events in result["histories"].items():
        body += f"<h3>{text(part)}</h3>" + table(["Event UTC", "Source", "Event", "Inspection", "Outcome", "Link", "Ingestion delay (s)"], [
            [r["event_time"], r["source"], r["raw"]["event_id"], r["raw"].get("inspection_id", ""),
             r["raw"].get("route", r["raw"].get("decision", "production")), r["link"], r["late_seconds"]] for r in events])
    body += "<h2>Quarantine</h2>" + table(["Source", "Record", "Event", "Reason", "Candidates"], [
        [r["source"], r["record"], r["raw"].get("event_id", ""), r["reason"], ", ".join(r.get("candidate_parts", []))] for r in result["exceptions"]])
    body += "<h2>Suppressed retries</h2>" + table(["Source", "Record", "Event"], [[r["source"], r["record"], r["raw"]["event_id"]] for r in result["retries"]])
    report(path, "Part Trace Replay", "Manufacturing genealogy", f"{summary['raw_records']} source observations · mapping {result['mapping_version']}", body)
