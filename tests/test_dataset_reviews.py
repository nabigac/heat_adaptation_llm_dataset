"""Exercise draft/review products with fictional, fully validated saved runs.

These checks establish preservation and format/issue boundaries, not factual
accuracy, reference completeness, or expert review quality.
"""

from saved_json import read_json_file, write_json_file

from copy import deepcopy
import json

import pytest

import cli
from collaboration_contracts import CollaborationContractError, validate_collaboration_response
import dataset_reviews as reviews
import storage
from test_agent_loop import PLAN_ID, SOURCE, project
from test_assessment_creation import issue, publish, snapshot, study, template_directory
from test_collaboration_contracts import configured
from test_dataset_building import dataset_outputs, membership
from test_saved_collaboration import ready, run as run_c
from test_saved_extractor import facts


@pytest.fixture
def building(study):
    dataset_outputs(study)
    return study


def create(root, workflow="E", **options):
    return reviews.create_dataset_for_review(root, PLAN_ID, workflow=workflow, **options)


def read(root, folder):
    return read_json_file(root / folder / "dataset_for_review.json")


def write(root, folder, draft):
    write_json_file(root / folder / "dataset_for_review.json", draft)


def finish(root, folder):
    draft = read(root, folder)
    for item in draft["plan_issues"]["issues"]:
        if item["issue_status"] == "open":
            item.update(issue_status="resolved", resolved_by="expert", resolution="Checked the PDF and corrected the recorded detail.")
    write(root, folder, draft)
    return draft


def create_c_review(ready, origin="worker_1"):
    """Exercise review through a saved C run with a controlled open concern."""
    ready.http.answer["plan_issues"]["issues"] = [issue("issue_0001", origin=origin)]
    saved = run_c(ready, purpose="dataset_building")
    assert saved.record["status"] == "succeeded", saved.record["error"]
    return create(ready.root, "C")


@pytest.mark.parametrize("origin", ["worker_1", "worker_2", "coordinator"])
def test_saved_c_issues_support_expert_review_without_becoming_model_claims(ready, origin):
    folder = create_c_review(ready, origin)
    source = ready.root / f"runs/{PLAN_ID}/run_collaboration_0001/extracted_dataset.json"
    original = source.read_bytes()
    report = reviews.validate_dataset_for_review(ready.root, PLAN_ID, "review_0001")
    assert report.valid and report.pending_issue_ids == ("issue_0001",)

    draft = finish(ready.root, folder)
    assert draft["plan_issues"]["issues"][0]["issue_origin"] == origin
    assert reviews.validate_dataset_for_review(ready.root, PLAN_ID, "review_0001").complete
    # Expert decisions belong in the review, and remain forbidden in model data.
    answer = {key: draft[key] for key in ("plan_data", "plan_issues")}
    with pytest.raises(CollaborationContractError):
        validate_collaboration_response(answer, page_count=3, source_metadata=answer["plan_data"]["metadata"])

    reviews.finalize_reviewed_dataset(ready.root, PLAN_ID, "review_0001")
    clean, record = reviews.load_expert_reviewed_dataset(ready.root, PLAN_ID, "review_0001")
    assert set(clean) == {"metadata", "actions"}
    assert record["expert_addressed_issue_ids"] == ["issue_0001"]
    assert record["issues"][0]["issue_origin"] == origin
    assert source.read_bytes() == original


@pytest.mark.parametrize("damage", [
    "unknown_origin", "foreign_resolver", "open_resolution", "missing_resolver",
    "missing_resolution", "blank_resolution", "extra_field", "unknown_action",
    "duplicate_issue", "bad_page", "empty_evidence", "empty_type",
])
def test_saved_c_review_retains_issue_and_evidence_guards(ready, damage):
    folder = create_c_review(ready)
    draft = read(ready.root, folder)
    concern = draft["plan_issues"]["issues"][0]
    action = draft["plan_data"]["actions"][0]
    if damage == "unknown_origin":
        concern["issue_origin"] = "worker_3"
    elif damage == "foreign_resolver":
        concern.update(issue_status="resolved", resolved_by="verifier", resolution="Checked.")
    elif damage == "open_resolution":
        concern.update(resolved_by="expert", resolution="Checked.")
    elif damage in {"missing_resolver", "missing_resolution"}:
        del concern["resolved_by" if damage == "missing_resolver" else "resolution"]
    elif damage == "blank_resolution":
        concern.update(issue_status="resolved", resolved_by="expert", resolution=" ")
    elif damage == "extra_field":
        concern["approved"] = True
    elif damage == "unknown_action":
        concern["related_action_id"] = "missing"
    elif damage == "duplicate_issue":
        draft["plan_issues"]["issues"].append(deepcopy(concern))
    elif damage == "bad_page":
        action["evidence"][0]["page_numbers"] = [4]
    else:
        action["evidence" if damage == "empty_evidence" else "action_type"] = []
    write(ready.root, folder, draft)
    before = snapshot(ready.root)
    assert not reviews.validate_dataset_for_review(ready.root, PLAN_ID, "review_0001").valid
    with pytest.raises(ValueError):
        reviews.finalize_reviewed_dataset(ready.root, PLAN_ID, "review_0001")
    assert snapshot(ready.root) == before


@pytest.mark.parametrize("workflow", ["E", "E+V", "C"])
@pytest.mark.parametrize("study_set", ["comparison", "expansion"])
def test_create_review_finalize_and_load_keep_clean_data_and_separate_history(building, workflow, study_set):
    # Use a separate expansion project before publication; old comparison runs
    # become ineligible but are neither selected nor rewritten.
    membership(building, study_set)
    before = snapshot(building)
    folder = create(building, workflow)
    draft = read(building, folder)
    source_path = building / draft["source"]["run_details_path"]
    baseline = read_json_file(source_path)
    assert draft["source"]["run_id"].endswith("0002")
    assert draft["plan_data"] == baseline["plan_data"]
    assert draft["plan_issues"] == baseline["plan_issues"]
    assert draft["review_scope"] == "open_issues_only"
    assert (building / folder / "inputs/run_details.json").read_bytes() == source_path.read_bytes()
    draft = finish(building, folder)
    report = reviews.validate_dataset_for_review(building, PLAN_ID, "review_0001")
    assert report.valid and report.complete
    target = reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    clean, record = reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001")
    assert clean == draft["plan_data"] and set(clean) == {"metadata", "actions"}
    assert "issues" not in clean and "plan_issues" not in clean
    assert record["issues"] == draft["plan_issues"]["issues"]
    assert record["workflow"] == workflow and record["review_scope"] == "open_issues_only"
    assert (building / target / "inputs/dataset_for_review.json").read_bytes() == (building / folder / "dataset_for_review.json").read_bytes()
    assert all((building / name).read_bytes() == raw for name, raw in before.items())
    assert not {"prepared_by", "frozen_by", "reviewers"} & record.keys()
    with pytest.raises(FileExistsError, match="already finalized"):
        reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")


@pytest.mark.parametrize("workflow,identifier", [("E", "run_extract_0001"), ("E+V", "run_verify_0001"), ("C", "run_collaboration_0001")])
def test_comparison_runs_cannot_supply_drafts_even_explicitly(building, workflow, identifier):
    before = snapshot(building)
    with pytest.raises(ValueError, match="dataset_building"):
        create(building, workflow, run_id=identifier)
    assert snapshot(building) == before


@pytest.mark.parametrize("workflow", ["E", "E+V", "C"])
def test_no_dataset_runs_does_not_fall_back_to_comparison(study, workflow):
    before = snapshot(study)
    with pytest.raises(ValueError, match="No validated, successful dataset_building"):
        create(study, workflow)
    assert snapshot(study) == before


@pytest.mark.parametrize("workflow,identifier", [("E", "run_verify_0002"), ("E+V", "run_verify_9999"), ("C", "../run_details.json"), ("other", None)])
def test_wrong_explicit_selection_never_falls_back(building, workflow, identifier):
    before = snapshot(building)
    with pytest.raises((OSError, ValueError)):
        create(building, workflow, run_id=identifier)
    assert snapshot(building) == before


def test_default_skips_newer_damaged_dataset_run_but_explicit_fails(building):
    (building / f"runs/{PLAN_ID}/run_extract_9999").mkdir()
    (building / f"runs/{PLAN_ID}/run_extract_9999/run_details.json").write_text('{"broken":')
    assert read(building, create(building))["source"]["run_id"] == "run_extract_0002"
    with pytest.raises(ValueError):
        create(building, run_id="run_extract_9999")


def test_open_issue_is_valid_pending_but_blocks_finalization_without_writes(building):
    folder = create(building)
    before = snapshot(building)
    report = reviews.validate_dataset_for_review(building, PLAN_ID, "review_0001")
    assert report.valid and not report.complete and report.pending_issue_ids == ("issue_0001",)
    with pytest.raises(ValueError, match="every open issue"):
        reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    assert snapshot(building) == before
    assert read(building, folder)["plan_issues"]["issues"][0]["issue_status"] == "open"


@pytest.mark.parametrize("damage", ["delete_issue", "origin", "description", "type", "model_resolution", "model_reopened", "resolver", "blank_resolution", "dangling_link", "duplicate_issue", "duplicate_action", "page", "source_url", "source", "workflow", "review_id", "todo", "new_model_issue"])
def test_invalid_edits_cannot_be_finalized(building, damage):
    folder = create(building)
    draft = finish(building, folder)
    items = draft["plan_issues"]["issues"]
    first = items[0]
    if damage == "delete_issue": items.pop(0)
    elif damage == "origin": first["issue_origin"] = "expert"
    elif damage == "description": first["issue_description"] = "Hidden original concern."
    elif damage == "type": first["issue_type"] = "unclear_meaning"
    elif damage == "model_resolution": items[1]["resolution"] = "Rewritten claim."
    elif damage == "model_reopened": items[1].update(issue_status="open", resolved_by=None, resolution=None)
    elif damage == "resolver": first["resolved_by"] = "extractor"
    elif damage == "blank_resolution": first["resolution"] = " "
    elif damage == "dangling_link": first["related_action_id"] = "action_9999"
    elif damage == "duplicate_issue": items.append(deepcopy(first))
    elif damage == "duplicate_action": draft["plan_data"]["actions"].append(deepcopy(draft["plan_data"]["actions"][0]))
    elif damage == "page": draft["plan_data"]["actions"][0]["evidence"][0]["page_numbers"] = [99999]
    elif damage == "source_url": draft["plan_data"]["metadata"]["source_url"] = "https://example.org/other.pdf"
    elif damage == "source": draft["source"]["run_details_sha256"] = "0" * 64
    elif damage == "workflow": draft["workflow"] = "C"
    elif damage == "review_id": draft["review_id"] = "review_9999"
    elif damage == "todo": first["resolution"] = "TODO: Finish the source check."
    else: items.append(issue("issue_9999", status="resolved", resolver="extractor"))
    write(building, folder, draft)
    before = snapshot(building)
    report = reviews.validate_dataset_for_review(building, PLAN_ID, "review_0001")
    assert not report.valid, damage
    with pytest.raises(ValueError):
        reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    assert snapshot(building) == before


@pytest.mark.parametrize("workflow", ["E", "E+V", "C"])
def test_additional_expert_issue_must_also_be_addressed(building, workflow):
    folder = create(building, workflow)
    original = read(building, folder)["plan_issues"]["issues"]
    draft = finish(building, folder)
    draft["plan_issues"]["issues"].append(issue("issue_9999", origin="expert"))
    write(building, folder, draft)
    assert reviews.validate_dataset_for_review(building, PLAN_ID, "review_0001").pending_issue_ids == ("issue_9999",)
    finish(building, folder)
    reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    _, record = reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001")
    assert record["expert_addressed_issue_ids"] == [item["issue_id"] for item in original if item["issue_status"] == "open"] + ["issue_9999"]
    assert record["model_resolved_issue_ids"] == [item["issue_id"] for item in original if item["issue_status"] == "resolved"]


def test_review_ledger_keeps_multiple_issues_after_an_action_merge(building):
    source = storage.load_run_record(building, f"runs/{PLAN_ID}/run_extract_0002/run_details.json")
    other = deepcopy(source["plan_data"]["actions"][0])
    other.update(action_id="action_0002", action="A duplicate record for the same planting activity.")
    source["plan_data"]["actions"].append(other)
    source["plan_issues"]["issues"][0]["related_action_id"] = "action_0001"
    source["plan_issues"]["issues"][1]["related_action_id"] = "action_0002"
    publish(building, source, "extractor", 3)
    folder = create(building)
    draft = finish(building, folder)
    draft["plan_data"]["actions"].pop()
    for item in draft["plan_issues"]["issues"]:
        item["related_action_id"] = "action_0001"
    write(building, folder, draft)
    assert reviews.validate_dataset_for_review(building, PLAN_ID, "review_0001").complete
    reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    assert len(reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001")[1]["issues"]) == 2


def test_interrupted_draft_publication_keeps_evidence_and_reserves_its_id(building, monkeypatch):
    original = storage._publish_new_bytes
    def fail(file, raw):
        if file.name == "dataset_for_review.json":
            raise OSError("Controlled draft failure")
        return original(file, raw)
    monkeypatch.setattr(storage, "_publish_new_bytes", fail)
    with pytest.raises(OSError, match="Controlled"):
        create(building)
    folder = building / f"data/dataset_building/datasets_for_review/{PLAN_ID}/review_0001"
    assert (folder / "inputs/run_details.json").is_file() and not (folder / "dataset_for_review.json").exists()
    before = snapshot(building)
    monkeypatch.setattr(storage, "_publish_new_bytes", original)
    assert create(building).endswith("review_0002")
    assert all((building / name).read_bytes() == raw for name, raw in before.items())


@pytest.mark.parametrize("field", ["action_type", "evidence"])
def test_missing_values_require_review_issue_before_clean_product_is_created(building, field):
    folder = create(building)
    draft = finish(building, folder)
    draft["plan_data"]["actions"][0][field] = []
    write(building, folder, draft)
    assert not reviews.validate_dataset_for_review(building, PLAN_ID, "review_0001").valid
    draft["plan_issues"]["issues"][0]["related_action_id"] = "action_0001"
    write(building, folder, draft)
    reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    clean, record = reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001")
    assert clean["actions"][0][field] == [] and record["issues"][0]["resolution"]


@pytest.mark.parametrize("damage", ["source_copy", "source_run", "raw_json", "duplicate_json_keys", "name_field"])
def test_draft_integrity_errors_are_read_only(building, damage):
    folder = create(building)
    draft = read(building, folder)
    if damage == "source_copy": (building / folder / "inputs/run_details.json").write_text('{}')
    elif damage == "source_run": (building / draft["source"]["run_details_path"]).write_text('{}')
    elif damage == "raw_json": (building / folder / "dataset_for_review.json").write_text('{broken')
    elif damage == "duplicate_json_keys":
        file = building / folder / "dataset_for_review.json"
        file.write_text(file.read_text().replace('"plan_data":', '"plan_data": {}, "plan_data":', 1))
    else:
        draft["reviewers"] = ["obsolete"]
        write(building, folder, draft)
    before = snapshot(building)
    assert not reviews.validate_dataset_for_review(building, PLAN_ID, "review_0001").valid
    assert snapshot(building) == before


@pytest.mark.parametrize("target", ["expert_reviewed_dataset.json", "inputs/dataset_for_review.json", "inputs/inputs/run_details.json", "completed_review_details.json"])
def test_partial_finalization_never_publishes_completion_and_can_resume_matching_bytes(building, monkeypatch, target):
    folder = create(building)
    finish(building, folder)
    original = storage._publish_new_bytes
    def fail(file, raw):
        if file.as_posix().endswith("/" + target):
            raise OSError("Controlled publication failure")
        return original(file, raw)
    monkeypatch.setattr(storage, "_publish_new_bytes", fail)
    with pytest.raises(OSError, match="Controlled"):
        reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    with pytest.raises(OSError):
        reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001")
    monkeypatch.setattr(storage, "_publish_new_bytes", original)
    reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    assert reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001")[0] == read(building, folder)["plan_data"]


@pytest.mark.parametrize("changed", ["draft", "source", "clean"])
def test_intervening_changes_stop_completion_without_overwriting_partial_evidence(building, monkeypatch, changed):
    folder = create(building)
    draft = finish(building, folder)
    original = storage._publish_new_bytes
    def change_after_write(file, raw):
        original(file, raw)
        if file.name == "expert_reviewed_dataset.json":
            if changed == "draft":
                draft["plan_data"]["actions"][0]["action"] = "An intervening expert edit."
                write(building, folder, draft)
            elif changed == "source":
                source = building / draft["source"]["run_details_path"]
                source.write_bytes(source.read_bytes() + b"\n")
            else:
                data = json.loads(raw)
                data["actions"][0]["action"] = "Intervening data-product edit."
                write_json_file(file, data)
    monkeypatch.setattr(storage, "_publish_new_bytes", change_after_write)
    with pytest.raises(ValueError):
        reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    final = building / f"data/dataset_building/expert_reviewed_datasets/{PLAN_ID}/review_0001"
    assert (final / "expert_reviewed_dataset.json").exists() and not (final / "completed_review_details.json").exists()
    with pytest.raises(OSError):
        reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001")


@pytest.mark.parametrize("target", ["expert_reviewed_dataset.json", "inputs/dataset_for_review.json", "inputs/inputs/run_details.json", "completed_review_details.json"])
def test_completed_snapshot_tampering_is_rejected(building, target):
    folder = create(building)
    finish(building, folder)
    final = reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    file = building / final / target
    data = read_json_file(file)
    if target == "expert_reviewed_dataset.json": data["actions"][0]["action"] = "Changed data product."
    elif target == "completed_review_details.json": data["expert_addressed_issue_ids"] = []
    elif target == "inputs/dataset_for_review.json": data["plan_issues"]["issues"][0]["resolution"] = "Changed resolution."
    else: data["purpose"] = "comparison"
    write_json_file(file, data)
    before = snapshot(building)
    with pytest.raises(ValueError):
        reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001")
    assert snapshot(building) == before


def test_finalized_snapshot_survives_later_original_draft_edits(building):
    folder = create(building)
    finish(building, folder)
    reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
    expected = reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001")
    draft = read(building, folder)
    draft["plan_data"]["actions"][0]["action"] = "Later unsaved-for-approval change."
    write(building, folder, draft)
    assert reviews.load_expert_reviewed_dataset(building, PLAN_ID, "review_0001") == expected
    assert not reviews.validate_dataset_for_review(building, PLAN_ID, "review_0001").valid


def test_interrupted_and_completed_folders_reserve_review_numbers(building):
    parent = building / f"data/dataset_building/datasets_for_review/{PLAN_ID}"
    parent.mkdir(parents=True)
    (parent / "review_0001").mkdir()
    final = building / f"data/dataset_building/expert_reviewed_datasets/{PLAN_ID}"
    final.mkdir(parents=True)
    (final / "review_0002").write_text("Occupied evidence")
    assert create(building).endswith("review_0003")


def test_cli_lifecycle_needs_no_names_and_reports_pending_issues(building, capsys):
    base = [PLAN_ID, "--project-root", str(building)]
    assert cli.main(["create_dataset_for_review", *base, "--workflow", "E"]) == 0
    folder = f"data/dataset_building/datasets_for_review/{PLAN_ID}/review_0001"
    assert "dataset_for_review.json" in capsys.readouterr().out
    flags = [*base, "--review-id", "review_0001"]
    assert cli.main(["validate_dataset_for_review", *flags]) == 0
    assert "Open issues: 1" in capsys.readouterr().out
    assert cli.main(["validate_dataset_for_review", *flags, "--require-complete"]) == 1
    assert cli.main(["finalize_reviewed_dataset", *flags]) == 1
    finish(building, folder)
    assert cli.main(["validate_dataset_for_review", *flags, "--require-complete"]) == 0
    assert cli.main(["finalize_reviewed_dataset", *flags]) == 0
    assert "completed_review_details.json" in capsys.readouterr().out


@pytest.mark.parametrize("path", ["draft_root", "source_copy", "final_root"])
def test_review_paths_do_not_follow_symlinks(building, tmp_path, path):
    if path == "draft_root":
        outside = tmp_path / "outside"
        outside.mkdir()
        (building / "data/dataset_building").mkdir(exist_ok=True)
        (building / "data/dataset_building/datasets_for_review").symlink_to(outside, target_is_directory=True)
        with pytest.raises(ValueError, match="symbolic|outside"):
            create(building)
    else:
        folder = create(building)
        finish(building, folder)
        if path == "source_copy":
            file = building / folder / "inputs/run_details.json"
            copy = tmp_path / "source.json"
            copy.write_bytes(file.read_bytes())
            file.unlink()
            file.symlink_to(copy)
            assert not reviews.validate_dataset_for_review(building, PLAN_ID, "review_0001").valid
        else:
            outside = tmp_path / "outside"
            outside.mkdir()
            (building / "data/dataset_building/expert_reviewed_datasets").symlink_to(outside, target_is_directory=True)
            with pytest.raises(ValueError, match="symbolic|outside"):
                reviews.finalize_reviewed_dataset(building, PLAN_ID, "review_0001")
