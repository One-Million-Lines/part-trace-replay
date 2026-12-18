"""Render camera evidence for a PCB genealogy, preserving event identity."""

import hashlib
import json
import random
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "synthetic_images"
W, H = 600, 420


def font(size):
    return ImageFont.load_default(size=size)


def board(part, inspection, state, seed):
    rng = random.Random(seed)
    img = Image.new("RGB", (W, H), (39, 44, 48))
    d = ImageDraw.Draw(img)
    # Conveyor fixture, locating rails and inspection nest.
    for y in range(0, H, 22):
        d.line((0, y, W, y), fill=(45, 51, 55), width=2)
    d.rounded_rectangle(
        (35, 35, 565, 385),
        radius=16,
        fill=(55, 62, 64),
        outline=(99, 106, 108),
        width=3,
    )
    d.rounded_rectangle(
        (65, 58, 535, 352), radius=13, fill=(9, 45, 36), outline=(16, 22, 20), width=5
    )
    d.rounded_rectangle(
        (70, 62, 530, 347), radius=10, fill=(30, 94, 65), outline=(77, 143, 96), width=2
    )
    for x, y in ((92, 83), (505, 83), (92, 326), (505, 326)):
        d.ellipse(
            (x - 10, y - 10, x + 10, y + 10),
            fill=(190, 163, 97),
            outline=(236, 209, 145),
            width=2,
        )
        d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(24, 29, 30))
    for _ in range(34):
        x, y = rng.randrange(107, 483), rng.randrange(100, 310)
        d.line((x, y, x + 22, y, x + 38, y + 16), fill=(51, 127, 81), width=2)
    # Connector pins and copper pads; a bridge exists only on failed first inspection.
    d.rounded_rectangle(
        (125, 145, 240, 220), radius=4, fill=(27, 32, 36), outline=(12, 15, 15), width=3
    )
    for j in range(6):
        y = 155 + j * 11
        d.rectangle((240, y, 270, y + 6), fill=(181, 184, 179), outline=(218, 221, 211))
        d.rectangle((270, y, 300, y + 7), fill=(218, 184, 91))
    if state == "bridge":
        d.rounded_rectangle(
            (249, 174, 274, 191),
            radius=4,
            fill=(224, 225, 212),
            outline=(250, 246, 227),
            width=2,
        )
    # Surface mount packages.
    for x, y in ((334, 125), (395, 170), (338, 245)):
        d.rectangle(
            (x, y, x + 45, y + 29), fill=(30, 34, 37), outline=(13, 21, 19), width=2
        )
        for j in range(4):
            d.rectangle(
                (x - 7, y + 3 + j * 6, x + 2, y + 6 + j * 6), fill=(188, 193, 189)
            )
            d.rectangle(
                (x + 43, y + 3 + j * 6, x + 52, y + 6 + j * 6), fill=(188, 193, 189)
            )
    label = part or "UNREADABLE ID"
    d.rounded_rectangle(
        (320, 284, 497, 324), radius=3, fill=(226, 222, 198), outline=(103, 107, 93)
    )
    d.text((329, 291), label, font=font(18), fill=(23, 27, 27))
    # Capture metadata belongs on the camera frame overlay, not on its physical label.
    d.rectangle((0, 0, W, 29), fill=(16, 22, 25))
    d.text(
        (14, 4), f"STATION VIEW    {inspection}", font=font(16), fill=(183, 213, 204)
    )
    return img


def generate():
    (DEST / "images").mkdir(parents=True, exist_ok=True)
    for name in ("mes.csv", "quality.csv", "mapping.json"):
        shutil.copyfile(ROOT / name, DEST / name)
    records = [
        json.loads(line)
        for line in (ROOT / "camera.jsonl").read_text().splitlines()
        if line
    ]
    manifest = {}
    for row in records:
        inspection = row["inspection_id"]
        if inspection not in manifest:
            state = "bridge" if inspection == "PCB-INSP-001" else "normal"
            name = inspection.lower() + ".png"
            path = DEST / "images" / name
            board(row.get("part_id"), inspection, state, len(manifest) + 1).save(path)
            manifest[inspection] = {
                "inspection_id": inspection,
                "file": "images/" + name,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "state": state,
            }
        evidence = manifest[inspection]
        row["evidence_ref"] = evidence["file"]
        row["image_sha256"] = evidence["sha256"]
    (DEST / "camera.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in records)
    )
    (DEST / "image_manifest.json").write_text(
        json.dumps(list(manifest.values()), indent=2) + "\n"
    )


if __name__ == "__main__":
    generate()
