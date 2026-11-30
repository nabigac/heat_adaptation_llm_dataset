"""One-time conversion of pre-split run files; never a compatibility reader.

Preview is the default. --apply stages and validates the entire run graph before
publishing changes. Original bytes and before/after fingerprints remain under
artifacts/migrations. Run this only while no extraction/review process is active.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import run_files
import storage
from validation import _decode_json


DIRECTORY_MOVES = (("review_drafts", "datasets_for_review"),
                   ("reviewed_plans", "expert_reviewed_datasets"))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return storage._serialize_run_json(value).encode("utf-8")


def prepare(root: Path):
    """Build all replacements in memory, refusing mixed or unexpected inputs."""
    # This migration was agreed before first assessment/review creation. Refuse
    # unexpected products rather than strand their references to retired runs.
    for relative in ("data/comparison/assessments", "data/comparison/reports", "data/dataset_building"):
        if any(path.is_file() or path.is_symlink() for path in (root / relative).rglob("*")):
            raise ValueError("This one-time migration must precede first saved assessments, reports, and reviews.")
    for old, new in DIRECTORY_MOVES:
        source = root / "data/dataset_building" / old
        destination = source.with_name(new)
        if source.is_symlink() or (source.exists() and not source.is_dir()):
            raise ValueError("Old review roots must be ordinary empty directories.")
        if source.exists() and destination.exists():
            raise FileExistsError("Review-directory migration must not merge occupied roots.")
    originals, records, replacements = {}, {}, {}
    for file in sorted((root / "runs").glob("*/*/output.json")):
        relative = file.relative_to(root).as_posix()
        raw = file.read_bytes()
        record = _decode_json(raw.decode("utf-8"))
        if record["status"] == "running":
            raise ValueError("Stop and inspect active runs before migration.")
        expected = f"runs/{record['plan_id']}/{record['run_id']}/output.json"
        if expected != relative:
            raise ValueError("Original run identity differs from its directory.")
        originals[relative], records[relative] = raw, record
        details, data = run_files.split(record)
        folder = file.parent.relative_to(root).as_posix()
        replacements[folder + "/run_details.json"] = encode(details)
        if data is not None:
            replacements[folder + "/extracted_dataset.json"] = data
    if not records:
        raise ValueError("No original output.json files to migrate.")
    for file in sorted((root / "runs").glob("*/*/artifacts/verifier_input.json")):
        relative = file.relative_to(root).as_posix()
        raw = file.read_bytes()
        packet = _decode_json(raw.decode("utf-8"))
        baseline = packet.pop("input_run")
        fingerprint = packet.pop("input_run_fingerprint")
        old_path = f"runs/{baseline['plan_id']}/{baseline['run_id']}/output.json"
        if records.get(old_path) != baseline or digest(originals[old_path]) != fingerprint:
            raise ValueError("V input does not match the original E; restore it before migration.")
        folder = str(Path(old_path).parent)
        details_raw, dataset_raw = (replacements[folder + "/" + name]
                                    for name in ("run_details.json", "extracted_dataset.json"))
        packet.update(input_run_details=_decode_json(details_raw.decode()),
                      input_extracted_dataset=_decode_json(dataset_raw.decode()),
                      input_run_details_sha256=digest(details_raw),
                      input_extracted_dataset_sha256=digest(dataset_raw))
        originals[relative], replacements[relative] = raw, encode(packet)
    for relative in replacements:
        file = root / relative
        if file.exists() and relative not in originals:
            raise FileExistsError(f"New destination is occupied: {relative}")
    return originals, records, replacements


def _link_or_copy(source, destination):
    # Staging uses hard links for unchanged evidence. All replacements use
    # os.replace, so writing a staged change cannot modify an original inode.
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)


def _check(root, records):
    for old_path, expected in records.items():
        new_path = old_path.removesuffix("output.json") + "run_details.json"
        actual = storage.load_run_record(root, new_path)
        if encode(actual) != encode(expected):
            # Compare canonical JSON below; key order is not scientific data.
            if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
                raise ValueError(f"Run content changed: {old_path}")


def migrate(root: Path, backup: Path):
    originals, records, replacements = prepare(root)
    moves = [("data/dataset_building/" + old, "data/dataset_building/" + new)
             for old, new in DIRECTORY_MOVES if (root / "data/dataset_building" / old).exists()]
    backup.mkdir(parents=True, exist_ok=True)
    for relative, raw in originals.items():
        target = backup / "originals" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() != raw:
                raise ValueError("Existing backup differs from the active input.")
        else:
            storage._publish_new_bytes(target, raw)
    staging = backup / "staging"
    staging.mkdir(exist_ok=False)
    for name in ("data", "runs"):
        shutil.copytree(root / name, staging / name, copy_function=_link_or_copy)
    for relative, raw in replacements.items():
        target = staging / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        storage._replace_run_json(target, raw.decode("utf-8"))
    for relative in records:
        (staging / relative).unlink()
    for old, new in moves:
        (staging / old).rename(staging / new)
    _check(staging, records)
    audit = {"status": "staged_and_validated", "run_count": len(records),
             "accepted_dataset_count": sum(record["status"] == "succeeded" for record in records.values()),
             "before": {name: digest(raw) for name, raw in originals.items()},
             "after": {name: digest(raw) for name, raw in replacements.items()},
             "directory_moves": [{"from": old, "to": new} for old, new in moves],
             "removed": sorted(records)}
    audit_file = backup / "migration_audit.json"
    storage._replace_run_json(audit_file, encode(audit).decode())
    # Recheck all active inputs immediately before publication.
    if any((root / name).read_bytes() != raw for name, raw in originals.items()):
        raise ValueError("Active files changed during staging; nothing was published.")
    for relative, raw in replacements.items():
        target = root / relative
        if relative in originals:
            storage._replace_run_json(target, raw.decode())
        else:
            storage._publish_new_bytes(target, raw)
    _check(root, records)
    for relative in records:
        (root / relative).unlink()
    for old, new in moves:
        if (root / new).exists():
            raise FileExistsError("Review-directory destination became occupied during migration.")
        (root / old).rename(root / new)
    audit["status"] = "complete"
    storage._replace_run_json(audit_file, encode(audit).decode())
    return audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = args.project_root.resolve()
    if args.apply:
        audit = migrate(root, args.backup.resolve())
        print(f"Migrated {audit['run_count']} runs; preserved {audit['accepted_dataset_count']} accepted datasets.")
    else:
        originals, records, replacements = prepare(root)
        print(f"Preview: {len(records)} runs; {len(replacements)} replacement files; {len(originals)} original files backed up on apply.")
