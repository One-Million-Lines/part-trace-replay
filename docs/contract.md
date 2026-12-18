# Event contract and architecture

## Source inputs

The input directory contains the following files.

| File | Fields in addition to event_id, event_time, ingested_at |
| --- | --- |
| mes.csv | part_id, station, work_order, variant |
| camera.jsonl | inspection_id, part_id (optional), station, work_order, variant, model_version, policy_version, attempt, score, route, evidence_ref (optional) |
| quality.csv | inspection_id, part_id (optional), decision |

All time values require ISO 8601 offsets. Normalization stores UTC along with the original values. Ingestion before the event is quarantined. The mapping JSON supplies a version, station_aliases, match_window_seconds and late_after_seconds. Alias mapping is explicit and case-sensitive.

## Reconciliation rules

1. Validate required context and times. Quarantine malformed events.
2. Scope event IDs by source. Identical valid payloads apart from their ingestion time are retried from the earliest arrival; different valid payloads for the same source ID are quarantined as conflicts. Separate camera events sharing an inspection ID are also quarantined.
3. Match a camera event to MES context with the same station, work order and variant, with event time within the specified window following the MES event. When present, require the explicit part ID too. Link only when the candidates establish exactly one physical part. Retain MES event IDs as evidence.
4. Link QMS events through a reconciled inspection ID and reject conflicting part identity or a decision preceding inspection time.
5. Sort each history by event time, then source and ID. Keep separate attempts and their source records.

Every input record appears exactly once in histories, quarantine or retries. Deterministic output includes hashes of source inputs and mappings. Late arrivals refer to event ingestion delay, even when the record was in order in the input file.

## Example expected links

- PCB-001 → PCB-INSP-001 and PCB-REINSPECT-001, plus two QMS records.
- PCB-041 → PCB-INSP-041 using a unique context match.
- PCB-INSP-AMB → ambiguous because PCB-001 and PCB-002 are both plausible.
- PCB-INSP-NONE → unmatched. A linked QMS decision does not exist.
- CAM-005 → conflicting duplicate, both versions quarantined.

## Production extension

Use read-only connectors for MES CSV/REST, approved OPC UA or MQTT gateways and QMS exports. Persist raw records with durable offsets and schema versioning. Add business-effective asset aliases, explicit identity mappings, source sequence numbers and watermark policy. Use a quarantine review workflow with correction provenance. A lakehouse version can replace local file outputs with bronze raw events, silver canonical data and a gold genealogy view.

The implementation uses a local in-memory reconciliation for small data sets and performs a scan of MES events for each inspection. For larger installations, index by station, work order, product and event-time range. Authorization, retention, connector monitoring and plant-specific identity acceptance remain deployment work.
