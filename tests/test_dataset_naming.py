"""Check the new disk contracts and a real staged migration on fictional runs."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path

import pytest

import cli
import storage
from test_run_storage import complete, project, running


def success(project, run_record):
    path = storage.create_run_record(project, running(run_record))
    complete(project, path, run_record)
    return project / path


def test_success_separates_plan_data_from_run_details(project, run_record):
    file = success(project, run_record)
    details = json.loads(file.read_text())
    dataset = json.loads(file.with_name("extracted_dataset.json").read_text())
    assert set(dataset) == {"plan_data", "plan_issues"}
    assert dataset["plan_data"] == run_record["plan_data"]
    assert not {"plan_data", "plan_issues"} & details.keys()
    assert details["extracted_dataset_path"].endswith("/extracted_dataset.json")
    assert not file.with_name("output.json").exists()


@pytest.mark.parametrize("damage", ["old_embedded_data", "changed_dataset", "old_path"])
def test_disk_reader_rejects_old_contract_and_changed_data(project, run_record, damage):
    file = success(project, run_record)
    selected = file.relative_to(project).as_posix()
    if damage == "old_embedded_data":
        details = json.loads(file.read_text())
        details["plan_data"] = run_record["plan_data"]
        file.write_text(json.dumps(details))
    elif damage == "changed_dataset":
        dataset_file = file.with_name("extracted_dataset.json")
        data = json.loads(dataset_file.read_text())
        data["plan_data"]["actions"][0]["action"] = "A changed claim."
        dataset_file.write_text(json.dumps(data))
    else:
        selected = selected.removesuffix("run_details.json") + "output.json"
    with pytest.raises((ValueError, OSError)):
        storage.load_run_record(project, selected)


@pytest.mark.parametrize("command", ["run_extract_mode", "run_verify_mode", "run_collaboration_mode",
    "create_review_draft", "validate_review_draft", "finalize_reviewed_plan", "validate_reviewed_plan"])
def test_retired_commands_are_not_aliases(command):
    with pytest.raises(SystemExit) as result:
        cli._build_parser().parse_args([command, "plan_0001"])
    assert result.value.code == 2


def test_retired_workflow_flag_is_rejected():
    with pytest.raises(SystemExit) as result:
        cli._build_parser().parse_args(["create_dataset_for_review", "plan_0001", "--workflow", "E", "--configuration", "E"])
    assert result.value.code == 2


def test_staged_migration_preserves_success_failure_and_original_bytes(project, run_record):
    file = success(project, run_record)
    expected = storage.load_run_record(project, file.relative_to(project).as_posix())
    original = file.with_name("output.json")
    original.write_text(json.dumps(expected))
    original_raw = original.read_bytes()
    file.unlink()
    file.with_name("extracted_dataset.json").unlink()

    failed = running(run_record, "run_extract_0002")
    failed.update(status="failed", ended_at=run_record["ended_at"], error="Fictional failure.")
    folder = project / "runs/plan_0099/run_extract_0002"
    folder.mkdir()
    (folder / "output.json").write_text(json.dumps(failed))

    script = Path(__file__).resolve().parents[1] / "scripts/migrate_dataset_naming.py"
    spec = importlib.util.spec_from_file_location("migration", script)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    backup = project / "artifacts/migration-test"
    for old in ("review_drafts", "reviewed_plans"):
        (project / "data/dataset_building" / old).mkdir(parents=True)
    audit = migration.migrate(project, backup)
    assert audit["status"] == "complete" and audit["run_count"] == 2
    assert audit["accepted_dataset_count"] == 1
    assert len(audit["directory_moves"]) == 2
    assert (project / "data/dataset_building/datasets_for_review").is_dir()
    assert (project / "data/dataset_building/expert_reviewed_datasets").is_dir()
    assert storage.load_run_record(project, file.relative_to(project).as_posix()) == expected
    assert storage.load_run_record(project, "runs/plan_0099/run_extract_0002/run_details.json") == failed
    assert (backup / "originals" / original.relative_to(project)).read_bytes() == original_raw
    assert not list((project / "runs").glob("*/*/output.json"))
    assert not (folder / "extracted_dataset.json").exists()
    with pytest.raises(ValueError, match="No original"):
        migration.prepare(project)


def test_checked_schema_cache_detects_changed_and_missing_files(tmp_path):
    import validation
    schema = tmp_path / "rules.json"
    schema.write_text('{"type":"integer"}')
    assert validation._validate_structure(1, schema, "fixture") == []
    schema.write_text('{"type":"string"}')
    assert validation._validate_structure(1, schema, "fixture")
    schema.unlink()
    assert validation._validate_structure("value", schema, "fixture")
