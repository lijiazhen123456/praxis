"""Extract indexed DK vocabulary from a local English edition with a text layer."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.dk_words import extract_dk_entries  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("pdf", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
words = extract_dk_entries(args.pdf)
if not words:
    parser.error("No dictionary index entries found")
args.output.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
print(f"Imported {len(words)} index entries")
