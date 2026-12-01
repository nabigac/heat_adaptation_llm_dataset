"""Check the provider copy against our authoritative response contract.

These tests exercise conversion and validation without contacting the hosted model. Live
synthetic probes check the serving setup separately; neither proves extraction
accuracy, source support, or completeness on research documents.
"""

import copy
import itertools
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

import models
import huggingface_api as hf
from validation import validate_agent_response, validate_agent_response_structure


ROOT = Path(__file__).resolve().parents[1]
PLAN_DATA_URI = "urn:heat-adaptation:plan-data"
RESPONSE_URI = "urn:heat-adaptation:extracted-dataset"
DIALECT = "https://json-schema.org/draft/2020-12/schema"




@pytest.fixture
def response(run_record: dict) -> dict:
    """Populate action details and both issue states with fictional data."""
    data = copy.deepcopy({key: run_record[key] for key in ("plan_data", "plan_issues")})
    content = data["plan_data"]
    evidence = [{"quote": "Fictional source passage.\nContinued here.", "page_numbers": [1, 2]}]
    content["actions"][0]["evidence"] = copy.deepcopy(evidence)
    content["actions"][0]["action_cost"] = "Estimated £500,000 for shade."
    second = copy.deepcopy(content["actions"][0])
    second.update(action_id="action_0002", action="Run heat outreach.", action_type=["behavioral/cultural"])
    content["actions"].append(second)
    data["plan_issues"]["issues"] = [
        {"issue_id": "issue_0001", "related_action_id": "action_0001",
         "issue_description": "A fictional chart remains unclear.", "issue_type": "source_issue",
         "issue_origin": "extractor", "issue_status": "open", "resolved_by": None, "resolution": None},
        {"issue_id": "issue_0002", "related_action_id": "action_0002",
         "issue_description": "A fictional budget needed clarification.", "issue_type": "conflicting_evidence",
         "issue_origin": "extractor", "issue_status": "resolved", "resolved_by": "extractor",
         "resolution": "The footnote distinguishes the first phase from the total."},
    ]
    assert validate_agent_response(data, page_count=5, stage="extractor") == []
    return data


@pytest.fixture(scope="module")
def prepared_validator():
    return Draft202012Validator(models.prepare_response_schema(), format_checker=FormatChecker())


def assert_agreement(data, prepared_validator, expected: bool) -> None:
    """Compare real acceptance decisions, not just converted dictionary shapes."""
    assert (not validate_agent_response_structure(data)) is expected
    assert prepared_validator.is_valid(data) is expected


def nodes(value, path=()):
    """Enumerate instance locations so required-field checks cover every record."""
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from nodes(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from nodes(child, path + (index,))


def at(data, path):
    for part in path:
        data = data[part]
    return data


def test_every_required_field_and_unknown_field_still_rejected(response, prepared_validator):
    assert_agreement(response, prepared_validator, True)
    for path, value in nodes(response):
        if not isinstance(value, dict):
            continue
        # Issue type is the only optional field in this complete fixture.
        for key in value:
            damaged = copy.deepcopy(response)
            del at(damaged, path)[key]
            assert_agreement(damaged, prepared_validator, key == "issue_type")
        damaged = copy.deepcopy(response)
        at(damaged, path)["unexpected"] = "must not be silently accepted"
        assert_agreement(damaged, prepared_validator, False)


@pytest.mark.parametrize("text", [
    "", " ", "\t\r\n", "\u2003", "\u2028", "A", "AB", " a ", "\na\n",
    "Plant 20 trees.", "£500,000", "Line one.\nLine two.", "x\u2003", "\u2028A", "\x00", "😀",
])
def test_nonblank_rule_preserves_multiline_and_unicode_acceptance(response, prepared_validator, text):
    for path in (
        ("plan_data", "actions", 0, "action"),
        ("plan_data", "metadata", "country"),
        ("plan_data", "actions", 0, "action_cost"),
        ("plan_data", "actions", 0, "evidence", 0, "quote"),
        ("plan_issues", "issues", 1, "resolution"),
    ):
        changed = copy.deepcopy(response)
        at(changed, path[:-1])[path[-1]] = text
        assert_agreement(changed, prepared_validator, bool(text.strip()))


@pytest.mark.parametrize("path,value,expected", [
    (("plan_data", "metadata", "country"), None, True),
    (("plan_data", "metadata", "country"), 3, False),
    (("plan_data", "metadata", "plan_scale"), "city", True),
    (("plan_data", "metadata", "plan_scale"), "district", False),
    (("plan_data", "metadata", "plan_type"), "broader_climate_plan", True),
    (("plan_data", "metadata", "plan_type"), "other", False),
    (("plan_data", "metadata", "language"), "French", False),
    (("plan_data", "metadata", "publication_year"), True, False),
    (("plan_data", "metadata", "publication_year"), 2026, True),
    (("plan_data", "metadata", "date_accessed"), "2026-02-30", False),
    (("plan_data", "metadata", "date_accessed"), "2024-02-29", True),
    (("plan_data", "metadata", "lead_agencies"), [""], False),
    (("plan_data", "actions", 0, "action_status"), "unspecified", True),
    (("plan_data", "actions", 0, "action_status"), "unknown", False),
    (("plan_data", "actions", 0, "action_type"), ["nature-based", "infrastructural"], True),
    (("plan_data", "actions", 0, "action_type"), ["national"], False),
    (("plan_data", "actions", 0, "evidence"), [], True),
    (("plan_data", "actions", 0, "evidence", 0, "page_numbers"), [], False),
    (("plan_data", "actions", 0, "evidence", 0, "page_numbers"), [0], False),
    (("plan_data", "actions", 0, "evidence", 0, "page_numbers"), [1, 1], False),
    (("plan_data", "actions", 0, "evidence", 0, "page_numbers"), [True], False),
    (("plan_data", "actions", 0, "evidence", 0, "page_numbers"), 1, False),
    (("plan_issues", "issues", 0, "issue_type"), None, True),
    (("plan_issues", "issues", 0, "issue_type"), "invented_type", False),
    (("plan_issues", "issues", 0, "issue_origin"), "verifier", True),
    (("plan_issues", "issues", 0, "issue_origin"), "expert", False),
])
def test_field_types_values_and_bounds_agree(response, prepared_validator, path, value, expected):
    at(response, path[:-1])[path[-1]] = value
    assert_agreement(response, prepared_validator, expected)


@pytest.mark.parametrize("status,resolver,resolution", list(itertools.product(
    ("open", "resolved"), (None, "extractor", "verifier", "expert"), (None, "", "Clarified by a footnote.")
)))
def test_issue_conditional_rules_are_preserved(response, prepared_validator, status, resolver, resolution):
    response["plan_issues"]["issues"][0].update(issue_status=status, resolved_by=resolver, resolution=resolution)
    expected = ((resolver is None and resolution is None) if status == "open" else
                (resolver in ("extractor", "verifier") and bool(resolution)))
    assert_agreement(response, prepared_validator, expected)


@pytest.mark.parametrize("damage", ["duplicate_ids", "unknown_link", "page_outside_document", "wrong_stage"])
def test_schema_mode_does_not_replace_semantic_validation(response, prepared_validator, damage):
    if damage == "duplicate_ids":
        response["plan_issues"]["issues"][1]["issue_id"] = "issue_0001"
    elif damage == "unknown_link":
        response["plan_issues"]["issues"][0]["related_action_id"] = "missing_action"
    elif damage == "page_outside_document":
        response["plan_data"]["actions"][0]["evidence"][0]["page_numbers"] = [6]
    else:
        response["plan_issues"]["issues"][0]["issue_origin"] = "verifier"
    assert_agreement(response, prepared_validator, True)
    assert validate_agent_response(response, page_count=5, stage="extractor")


def test_prepared_copy_is_self_contained_fresh_and_explicit(run_record):
    sources = {path: path.read_bytes() for path in (ROOT / "schemas").glob("*.schema.json")}
    first = models.prepare_response_schema()
    second = models.prepare_response_schema()
    assert first == second
    assert first["$schema"] == DIALECT
    assert not any(isinstance(value, dict) and {"$id", "$defs", "$ref"} & value.keys()
                   for _, value in nodes(first))
    assert sources == {path: path.read_bytes() for path in sources}
    settings = run_record["settings"]
    messages = [{"role": "user", "content": "Fictional test only."}]
    prepared = hf.build_huggingface_request(settings, messages, response_format=first)
    body = prepared.body
    assert body["response_format"]["json_schema"]["schema"] == hf.prepare_deepinfra_response_schema(first)
    body["response_format"]["json_schema"]["schema"]["properties"].clear()
    first["properties"]["plan_data"]["properties"].clear()
    assert second == models.prepare_response_schema()
    assert "response_format" not in hf.build_huggingface_request(settings, messages).body


@pytest.fixture
def schema_files(tmp_path, monkeypatch):
    """Use tiny local schema files to isolate errors without editing real files."""
    monkeypatch.setattr(models, "_SCHEMA_DIRECTORY", tmp_path)

    def write(content=None, response=None):
        documents = {
            "plan_data.schema.json": {"$schema": DIALECT, "$id": PLAN_DATA_URI, **(content or {})},
            "extracted_dataset.schema.json": {"$schema": DIALECT, "$id": RESPONSE_URI,
                **(response if response is not None else {"type": "object", "properties": {"plan_data": {"$ref": PLAN_DATA_URI}}})},
        }
        for filename, document in documents.items():
            (tmp_path / filename).write_text(json.dumps(document), encoding="utf-8")
        return tmp_path

    return write


@pytest.mark.parametrize("damage", ["missing", "invalid_utf8", "invalid_json", "duplicate", "nan", "invalid_schema", "wrong_id", "wrong_dialect"])
def test_bad_source_files_fail_visibly(schema_files, damage):
    folder = schema_files()
    path = folder / "plan_data.schema.json"
    if damage == "missing":
        path.unlink()
    elif damage == "invalid_utf8":
        path.write_bytes(b"\xff")
    elif damage == "invalid_json":
        path.write_text("{unfinished")
    elif damage == "duplicate":
        path.write_text('{"$id":"' + PLAN_DATA_URI + '","type":"object","type":"string"}')
    elif damage == "nan":
        path.write_text('{"$id":"' + PLAN_DATA_URI + '","default":NaN}')
    elif damage == "invalid_schema":
        schema_files(content={"type": 42})
    elif damage == "wrong_id":
        schema_files(content={"$id": "urn:unknown"})
    else:
        schema_files(content={"$schema": "http://json-schema.org/draft-07/schema#"})
    with pytest.raises(models.ResponseSchemaError):
        models.prepare_response_schema()


@pytest.mark.parametrize("reference", [
    "https://example.org/never-fetch.json", "file:///never-read.json", "urn:unknown",
    "#/$defs/missing", "#anchor", "#/$defs/bad~2escape", "#/$defs/end~", "#/%FF",
    "#/allOf/01", "#/allOf/-1", "#/allOf/9", "#/allOf/x", "#/title",
])
def test_unknown_or_unsupported_references_fail_locally(schema_files, reference):
    schema_files(content={"title": "Literal title, not a schema.", "allOf": [{"type": "object"}],
                          "properties": {"value": {"$ref": reference}}})
    with pytest.raises(models.ResponseSchemaError, match="reference|Pointer|Expected a schema"):
        models.prepare_response_schema()


@pytest.mark.parametrize("cross_document", [False, True])
def test_recursive_references_fail_instead_of_recursing_forever(schema_files, cross_document):
    target = RESPONSE_URI + "#/$defs/back" if cross_document else "#/$defs/loop"
    schema_files(content={"$defs": {"loop": {"$ref": target}},
                          "properties": {"value": {"$ref": "#/$defs/loop"}}},
                 response={"$defs": {"back": {"$ref": PLAN_DATA_URI + "#/$defs/loop"}},
                           "properties": {"plan_data": {"$ref": PLAN_DATA_URI}}})
    with pytest.raises(models.ResponseSchemaError, match="Recursive"):
        models.prepare_response_schema()


@pytest.mark.parametrize("fragment", [
    {"$id": "urn:nested", "type": "string"},
    {"$ref": "#/$defs/text", "minLength": 10},
    {"$ref": "#/$defs/text", "$schema": DIALECT},
    {"$ref": "#/$defs/no", "description": "Boolean annotation not supported."},
    {"pattern": "^other$"}, {"$dynamicRef": "#/$defs/text"},
    {"unevaluatedProperties": False}, {"patternProperties": {"x": {"type": "string"}}},
])
def test_unsupported_rules_are_rejected_rather_than_dropped(schema_files, fragment):
    schema_files(content={"$defs": {"text": {"type": "string"}, "no": False},
                          "properties": {"value": fragment}})
    with pytest.raises(models.ResponseSchemaError):
        models.prepare_response_schema()


def test_pointer_escapes_array_targets_and_repeated_refs(schema_files):
    schema_files(content={
        "$defs": {"slash/name~": {"type": "string", "description": "Original wording."}},
        "allOf": [{"type": "object"}],
        "properties": {
            "first": {"$ref": "#/$defs/slash~1name~0", "description": "Additional guidance."},
            "second": {"$ref": "#/$defs/slash~1name~0"},
            "array_target": {"$ref": "#/allOf/0"},
        },
    })
    properties = models.prepare_response_schema()["properties"]["plan_data"]["properties"]
    assert properties["first"]["description"] == "Original wording.\nAdditional guidance."
    assert properties["second"]["description"] == "Original wording."
    assert properties["array_target"] == {"type": "object"}
    properties["first"]["type"] = "integer"
    assert properties["second"]["type"] == "string"


def test_literal_values_and_property_names_are_never_treated_as_schema_keywords(schema_files):
    literal = {"$ref": "https://example.org/literal", "pattern": "leave exactly as written", "$defs": {}}
    schema_files(content={"type": "object", "properties": {
        name: {"const": literal, "examples": [literal], "default": literal}
        for name in ("$ref", "$id", "$schema", "$defs", "pattern")
    }})
    properties = models.prepare_response_schema()["properties"]["plan_data"]["properties"]
    assert set(properties) == {"$ref", "$id", "$schema", "$defs", "pattern"}
    assert all(value == {"const": literal, "examples": [literal], "default": literal} for value in properties.values())


def test_compositions_and_boolean_schemas_keep_their_constraints(schema_files):
    content = {"type": "array", "prefixItems": [True], "items": {"$ref": "#/$defs/text"},
               "contains": {"$ref": "#/$defs/text"}, "minContains": 1, "maxContains": 2,
               "$defs": {"text": {"type": "string", "pattern": r"\S"}},
               "allOf": [{"not": {"type": "null"}}],
               "anyOf": [{"minItems": 2}, {"maxItems": 0}],
               "oneOf": [{"uniqueItems": True}, False]}
    schema_files(content=content)
    prepared = models.prepare_response_schema()["properties"]["plan_data"]
    original = Draft202012Validator(content)
    converted = Draft202012Validator(prepared)
    for value in ([], ["text"], [1, "text"], [None, "text"], None):
        assert original.is_valid(value) == converted.is_valid(value)
    assert converted.is_valid([1, "text"])
    assert not converted.is_valid([1, "   "])
    assert prepared["prefixItems"] == [True]
    assert prepared["oneOf"][1] is False
