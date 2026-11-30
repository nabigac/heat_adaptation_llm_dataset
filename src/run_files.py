"""Store accepted data separately from execution details.

Runners use a combined state in memory. Disk readers accept only the two-file
contract: execution details point to the exact accepted dataset bytes. The
details file is published last, so an interrupted save never claims success.
"""

import hashlib
from pathlib import Path

import validation
from legacy_records import validation_view


SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"
DATA_FIELDS = ("plan_data", "plan_issues")
LINK_FIELDS = ("extracted_dataset_path", "extracted_dataset_sha256")


def dataset_path(record: dict) -> str:
    return f"runs/{record['plan_id']}/{record['run_id']}/extracted_dataset.json"


def split(record: dict) -> tuple[dict, bytes | None]:
    """Prepare one disk representation without changing the runner's state."""
    import storage
    details = {key: value for key, value in record.items() if key not in DATA_FIELDS}
    raw = None
    if record["status"] == "succeeded":
        raw = storage._serialize_run_json({key: record[key] for key in DATA_FIELDS}).encode("utf-8")
    elif any(record[key] is not None for key in DATA_FIELDS):
        raise ValueError("Only successful runs may publish an accepted extracted dataset.")
    details.update(extracted_dataset_path=dataset_path(record) if raw is not None else None,
                   extracted_dataset_sha256=hashlib.sha256(raw).hexdigest() if raw is not None else None)
    return details, raw


def read(root, path: str) -> dict:
    """Check the strict disk schema and checksum before joining the two files."""
    import storage
    file = storage._run_record_file(root, path)
    try:
        details = validation._decode_json(file.read_text(encoding="utf-8"))
    except ValueError as error:
        raise storage.RunValidationError([validation.ValidationProblem("syntax", path, str(error))]) from error
    schema = "collaboration_run_details" if storage._is_collaboration_record(path) else "run_details"
    refs = tuple((f"urn:heat-adaptation:{uri}", SCHEMAS / name) for uri, name in (
        ("run", "run.schema.json"), ("collaboration-config", "collaboration_config.schema.json"),
    ))
    problems = validation._validate_structure(validation_view(details, "collaboration" if schema.startswith("collaboration") else "run"), SCHEMAS / f"{schema}.schema.json", schema,
        required_formats=("date", "date-time"), schema_references=refs)
    problems += validation._nonfinite_json_numbers(details)
    if problems:
        raise storage.RunValidationError(problems)
    record = {key: value for key, value in details.items() if key not in LINK_FIELDS}
    record.update(plan_data=None, plan_issues=None)
    if details["status"] == "succeeded":
        expected = dataset_path(record)
        if details["extracted_dataset_path"] != expected:
            raise ValueError("Accepted dataset must be this run's extracted_dataset.json.")
        raw = storage._bound_run_file(root, path, expected).read_bytes()
        if hashlib.sha256(raw).hexdigest() != details["extracted_dataset_sha256"]:
            raise ValueError("Extracted dataset differs from its run details fingerprint.")
        data = validation._decode_json(raw.decode("utf-8"))
        if not isinstance(data, dict) or set(data) != set(DATA_FIELDS):
            raise ValueError("Extracted dataset must contain only plan_data and plan_issues.")
        record.update(data)
    return record


def publish(root, record: dict, *, new: bool = False) -> None:
    """Preserve accepted data once, then publish the execution checkpoint."""
    import storage
    path = f"runs/{record['plan_id']}/{record['run_id']}/run_details.json"
    details, raw = split(record)
    if raw is not None:
        file = storage._bound_run_file(root, path, dataset_path(record))
        if file.exists():
            # An interrupted publication may leave data without its completion
            # marker. Resume only identical bytes, never overwrite another answer.
            if file.read_bytes() != raw:
                raise FileExistsError("An existing extracted dataset has different bytes.")
        else:
            storage._publish_new_bytes(file, raw)
    text = storage._serialize_run_json(details)
    file = storage._run_record_file(root, path)
    (storage._publish_new_json if new else storage._replace_run_json)(file, text)


def identity(root, record: dict) -> dict:
    """Identify both selected files for assessment, review, and V snapshots."""
    import storage
    path = f"runs/{record['plan_id']}/{record['run_id']}/run_details.json"
    raw = storage._run_record_file(root, path).read_bytes()
    details = validation._decode_json(raw.decode("utf-8"))
    return {"run_details_path": path, "run_details_sha256": hashlib.sha256(raw).hexdigest(),
            **{key: details[key] for key in LINK_FIELDS}}


def verifier_snapshot(root, record: dict) -> dict:
    """Preserve explicit E details/data plus the fingerprints of both files."""
    import storage
    selected = identity(root, record)
    details = validation._decode_json(storage.resolve_project_path(root, selected["run_details_path"]).read_text())
    data = validation._decode_json(storage.resolve_project_path(root, selected["extracted_dataset_path"]).read_text())
    return {"input_run_details": details, "input_extracted_dataset": data,
            "input_run_details_sha256": selected["run_details_sha256"],
            "input_extracted_dataset_sha256": selected["extracted_dataset_sha256"]}
