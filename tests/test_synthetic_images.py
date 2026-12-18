"""Replay real image references through duplicate, late and ambiguous events."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from part_trace_replay.replay import reconcile
from PIL import Image

FIXTURES = Path(__file__).resolve().parents[1] / "examples/synthetic_images"


class ImageGenealogyTests(unittest.TestCase):
    def test_image_provenance_survives_reinspection(self):
        manifest = {
            r["inspection_id"]: r
            for r in json.loads((FIXTURES / "image_manifest.json").read_text())
        }
        with tempfile.TemporaryDirectory() as folder:
            result = reconcile(FIXTURES, FIXTURES / "mapping.json", Path(folder))
        self.assertEqual(result["summary"]["linked_inspections"], 3)
        inspected = [
            r["raw"] for r in result["histories"]["PCB-001"] if r["source"] == "camera"
        ]
        self.assertEqual(
            [r["inspection_id"] for r in inspected],
            ["PCB-INSP-001", "PCB-REINSPECT-001"],
        )
        self.assertNotEqual(inspected[0]["image_sha256"], inspected[1]["image_sha256"])
        self.assertEqual(manifest[inspected[0]["inspection_id"]]["state"], "bridge")
        self.assertEqual(manifest[inspected[1]["inspection_id"]]["state"], "normal")
        # Linked events, quarantined events and suppressed retries all retain their original evidence.
        camera = [
            r["raw"]
            for events in result["histories"].values()
            for r in events
            if r["source"] == "camera"
        ]
        camera.extend(
            r["raw"]
            for kind in ("exceptions", "retries")
            for r in result[kind]
            if r["source"] == "camera"
        )
        self.assertEqual(len(camera), 8)
        for row in camera:
            item = manifest[row["inspection_id"]]
            self.assertEqual(row["evidence_ref"], item["file"])
            path = FIXTURES / item["file"]
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(), row["image_sha256"]
            )
            with Image.open(path) as img:
                self.assertEqual(img.size, (600, 420))
                img.verify()


if __name__ == "__main__":
    unittest.main()
