"""Fixture access to joined state while testing the new physical file layout.

Most existing behavioral tests edit a complete in-memory run/review state. These
helpers distribute those edits across the actual data/details files. Dedicated
contract tests use ordinary JSON reads to inspect and damage individual files.
"""

import hashlib
import json
from pathlib import Path

import run_files


def read_json_file(file):
    file = Path(file)
    if file.name == "run_details.json":
        details = json.loads(file.read_text())
        data = file.parent / "extracted_dataset.json"
        return {**{key: value for key, value in details.items() if key not in run_files.LINK_FIELDS},
                **(json.loads(data.read_text()) if details.get("status") == "succeeded" and data.exists()
                   else {"plan_data": None, "plan_issues": None})}
    if file.name == "dataset_for_review.json" and (file.parent / "review_setup.json").exists():
        return {**json.loads((file.parent / "review_setup.json").read_text()), **json.loads(file.read_text())}
    return json.loads(file.read_text())


def write_json_file(file, data, **options):
    file = Path(file)
    if file.name == "run_details.json" and isinstance(data, dict) and "plan_data" in data:
        details = {key: value for key, value in data.items() if key not in run_files.DATA_FIELDS}
        path, digest = None, None
        if data.get("status") == "succeeded":
            payload = {key: data.get(key) for key in run_files.DATA_FIELDS}
            raw = (json.dumps(payload, **options) + "\n").encode()
            (file.parent / "extracted_dataset.json").write_bytes(raw)
            path = f"runs/{data['plan_id']}/{data['run_id']}/extracted_dataset.json"
            digest = hashlib.sha256(raw).hexdigest()
        details.update(extracted_dataset_path=path, extracted_dataset_sha256=digest)
        return file.write_text(json.dumps(details, **options))
    if file.name == "dataset_for_review.json" and isinstance(data, dict) and "review_id" in data:
        setup = {key: value for key, value in data.items() if key not in run_files.DATA_FIELDS}
        (file.parent / "review_setup.json").write_text(json.dumps(setup, **options))
        data = {key: data.get(key) for key in run_files.DATA_FIELDS}
    return file.write_text(json.dumps(data, **options))


def verifier_snapshot(path):
    path = Path(path)
    return run_files.verifier_snapshot(path.parents[3], read_json_file(path))
