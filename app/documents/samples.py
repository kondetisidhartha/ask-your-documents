"""The sample documents and their example questions."""

import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).parents[2]
PDF_FOLDER = ROOT / "app" / "static" / "samples"

SAMPLES = [
    # The ID comes from the name, so it is the same in every database.
    {**sample, "id": uuid5(NAMESPACE_URL, f"ask-your-documents/{sample['file']}")}
    for sample in json.loads((ROOT / "samples" / "samples.json").read_text())
]
EXAMPLE_QUESTIONS = {(sample["id"], text) for sample in SAMPLES for text in sample["questions"]}
