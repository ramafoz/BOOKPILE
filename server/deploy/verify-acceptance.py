"""Check a reviewed staging record offline. Never authorize deployment."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

# Install this reviewed verifier independently of any supplied record.
PINS = {
    "2027.01.01-8bde8d98da09": "8d40d99247248c7fdcbfcf764ba26df8ae95f65647cf8765b573e222bcffc2cf",
    "2026.12.30-d174b5cb6c2a": "eccfdd3ebdddeb4ec995af0346dd03a5d2d0d5a93df9dc2592adc8c45b0250b7",
}
SERVICES = {"api", "web", "backup"}


def verify(version, data):
    raw = data.replace(b"\r\n", b"\n")
    if version not in PINS or hashlib.sha256(raw).hexdigest() != PINS[version]:
        raise ValueError("unrecognized acceptance record")
    record = json.loads(raw)
    if not (
        record["schema"] == 1
        and record["version"] == version
        and record["staging"] == "functionally_accepted"
        and record["production_approval"] == "separate_operator_decision_required"
        and set(record["images"]) == SERVICES
        and all(re.fullmatch(r"sha256:[0-9a-f]{64}", d)
                for d in [record["evidence"], *record["images"].values()])
    ):
        raise ValueError("invalid acceptance record")
    return record


def match_candidate(version, data, identity, images, repository):
    """Compare with the candidate tuple and validated images from fetch-release."""
    record = verify(version, data)
    expected = (record["commit"], record["evidence"], record["migration"])
    refs = {name: repository + "@" + digest for name, digest in record["images"].items()}
    if identity != expected or {k: v["reference"] for k, v in images.items()} != refs:
        raise ValueError("candidate differs from staging acceptance")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, choices=PINS)
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    path = args.record or Path(__file__).parent / "acceptance" / (args.version + ".json")
    try:
        with path.open("rb") as source:
            record = verify(args.version, source.read(16385))
    except (OSError, ValueError, KeyError, TypeError):
        sys.exit("Cannot verify staging acceptance.")
    print("Verified staging record:", args.version, record["accepted_on"])
    print("Rollback compatibility:", record["rollback_compatibility"])
    print("Production requires separate operator approval.")


if __name__ == "__main__":
    main()
