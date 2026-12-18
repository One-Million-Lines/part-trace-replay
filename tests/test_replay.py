from pathlib import Path
import tempfile
import unittest

from part_trace_replay.replay import reconcile, timestamp

ROOT = Path(__file__).resolve().parents[1]


class ReplayTests(unittest.TestCase):
    def test_fixture_and_genealogy(self):
        with tempfile.TemporaryDirectory() as folder:
            result = reconcile(ROOT / "examples", ROOT / "examples/mapping.json", Path(folder))
            self.assertEqual(result["summary"], {"parts": 3, "linked_inspections": 3, "raw_records": 14,
                                                 "quarantined_records": 5, "retries": 1, "late_inspections": 1})
            history = result["histories"]["PCB-001"]
            self.assertEqual([r["raw"]["event_id"] for r in history], ["MES-001", "CAM-001", "QMS-001", "CAM-002", "QMS-002"])
            self.assertEqual(result["histories"]["PCB-041"][1]["link"], "unique_context_match")
            self.assertEqual({r["reason"] for r in result["exceptions"]},
                             {"ambiguous_part", "unmatched_part", "conflicting_duplicate", "unmatched_inspection"})
            ambiguous = next(r for r in result["exceptions"] if r["reason"] == "ambiguous_part")
            self.assertEqual(ambiguous["candidate_parts"], ["PCB-001", "PCB-002"])
            first = (Path(folder) / "replay.json").read_bytes()
            reconcile(ROOT / "examples", ROOT / "examples/mapping.json", Path(folder))
            self.assertEqual(first, (Path(folder) / "replay.json").read_bytes())

    def test_time_zones(self):
        self.assertEqual(timestamp("2026-01-12T09:00:00+01:00"), timestamp("2026-01-12T08:00:00Z"))
        with self.assertRaisesRegex(ValueError, "offset"):
            timestamp("2026-01-12T08:00:00")


if __name__ == "__main__":
    unittest.main()
