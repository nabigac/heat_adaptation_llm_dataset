# Implementation: Heat Adaptation LLM Dataset

**Implementation guide · updated 2026-11-30**

Technical reference for code, saved files, contracts, and remaining work. [README.md](README.md) gives commands. [DESIGN.md](DESIGN.md) defines the study. [CHANGELOG.md](CHANGELOG.md) preserves project history.

The agent workflows are Extractor (E), Extractor + Verifier (E+V), and Collaboration (C). V checks a saved E dataset. C uses one coordinator and two workers independently of E/E+V.

The core pipeline stages are implemented. See [Study checkpoint and next steps](#7-study-checkpoint-and-next-steps) for current status and remaining work.

## 1. Repository layout and contracts

<details>
<summary>Repository and generated-data layout</summary>

```text
heat_adaptation_llm_dataset/
├── src/                         # Application modules; see the responsibility map below
├── tests/                       # Automated checks with fictional inputs and controlled HTTP
├── configs/profiles.json         # E/V and C agent routing, limits, prompts, shared tools
├── configs/collaboration.json    # C agent binding and shared limits
├── prompts/
│   ├── shared_coding.md          # Action grouping, inclusion, evidence, and issue rules
│   ├── field_definitions.md      # Meaning of every answer field and missing value
│   ├── extractor.md              # Extractor task and investigation instructions
│   ├── verifier.md               # Approved verification task and issue continuity rules
│   ├── coordinator.md            # C delegation, reconciliation, and completion task
│   └── worker.md                 # Shared task instructions for both C workers
├── schemas/                     # JSON field contracts; see the contract map below
├── data/                        # Tracked registry and separately preserved research inputs
│   ├── registry/plans.json       # Tracked identity, collection metadata, preparation links
│   ├── source_pdfs/<plan_id>.pdf # Preserved original PDF; excluded from Git
│   ├── prepared_plans/<plan_id>/preparation_NN/  # Excluded from Git
│   │   ├── preparation.json    # Settings, source identity, status, and page-file link
│   │   ├── pages.json          # Ordered physical pages, exact text, and review notes
│   │   └── images/             # Preserved page PNGs and candidate-region crops
│   ├── comparison/             # Excluded from Git
│   │   ├── expert_references/<plan_id>/
│   │   │   ├── expert_reference.json # Independent PDF-coded benchmark
│   │   │   └── reference_freeze.json # Fingerprints, time, and readiness confirmation
│   │   ├── assessments/<plan_id>/assessment_NNNN/
│   │   │   ├── metadata.json   # Selected inputs, notes, and instructions
│   │   │   ├── action_scores.csv
│   │   │   ├── extracted_action_review.csv
│   │   │   ├── verifier_resolutions.csv
│   │   │   └── metrics_NNNN/   # Results/CSV, exact assessment inputs, and code
│   │   └── reports/summary_NNNN/ # JSON/CSV, selected results, and code
│   └── dataset_building/
│       ├── datasets_for_review/<plan_id>/review_NNNN/
│       │   ├── dataset_for_review.json # Editable plan data and issues
│       │   ├── review_setup.json # Source selection, scope, and instructions
│       │   └── inputs/         # Exact extracted_dataset.json and run_details.json
│       ├── expert_reviewed_datasets/<plan_id>/review_NNNN/
│       │   ├── expert_reviewed_dataset.json # Clean metadata/actions, without issues
│       │   ├── completed_review_details.json # Completion, provenance, and issue history
│       │   └── inputs/         # Reviewed data/setup and their original inputs/
│       └── heat_action_datasets/dataset_NNNN/
│           ├── heat_action_dataset.json # Clean combined plan data
│           ├── dataset_build_details.json # Completion, selections, workflow, and hashes
│           ├── inputs/<plan_id>/<review_id>/ # Six exact completed-review files
│           └── artifacts/code/  # Assembly source, schemas, and dependency files
├── runs/<plan_id>/
│   ├── run_extract_NNNN/         # Extractor attempts; same file layout as below
│   ├── run_collaboration_NNNN/   # C attempts; see saved C execution
│   └── run_verify_NNNN/          # Verifier attempts linked to an exact extractor input
│       ├── run_details.json    # Execution, source, status, and dataset fingerprint
│       ├── extracted_dataset.json # Accepted plan data/issues; successful runs only
│       ├── responses/           # Requests, responses, capacity reports, repaired candidate
│       ├── artifacts/           # Input/code snapshots, budgets, MCP diagnostics, tools, OCR
│       │   └── quotation_page_report.json # Citation repairs and remaining review flags
│       ├── tool_log.json        # Ordered tool use, when present
│       └── validation_report.json # Final-answer checks, when attempted
├── artifacts/huggingface_checks/ # Explicit compatibility diagnostics, outside study runs
├── artifacts/collaboration_checks/ # Coordinator checks with controlled workers; not study runs
├── .cache/easyocr/               # Cached English OCR models
├── .venv/                       # Installed project environment
├── pyproject.toml / uv.lock      # CLI entry point, dependencies, and locked versions
├── .python-version              # Python selection
├── .gitignore                   # Exclusions for research files, caches, credentials
├── DESIGN.md / IMPLEMENTATION.MD / README.md / CHANGELOG.md
└── AGENTS.md                     # Local working agreements; excluded from Git
```

</details>

Git tracks code, schemas, prompts, profiles, registry metadata, tests, and documents. Back up PDFs, prepared text/images, references, assessments, reports, runs, diagnostics, and OCR models separately. Credentials stay outside saved artifacts.

### Module responsibilities

<details>
<summary>Module responsibility map</summary>

| Module | Owns |
| --- | --- |
| [src/cli.py](src/cli.py) | Arguments, command dispatch, operational feedback, and exit codes. |
| [src/artifact_io.py](src/artifact_io.py) | Shared JSON encoding, hashes, safe paths, version IDs, and code snapshots. |
| [src/documents.py](src/documents.py) | PDF registration, collection metadata, text preparation, and selective OCR. |
| [src/expert_references.py](src/expert_references.py) | Independent reference creation, editing, validation, and freezing against registered PDFs. |
| [src/dataset_assembly.py](src/dataset_assembly.py) | Review selection, common workflow checks, combined datasets, and package validation. |
| [src/dataset_reviews.py](src/dataset_reviews.py) | Editable review datasets, issue history, finalization, and completed review loading. |
| [src/expert_templates.py](src/expert_templates.py) | Guided blank actions/issues, field instructions, and unfinished-guidance detection. |
| [src/assessments.py](src/assessments.py) | Run/reference selection, input fingerprints, and prefilled assessment CSVs. |
| [src/assessment_validation.py](src/assessment_validation.py) | Assessment integrity, parsed judgments, and completeness by table/workflow. |
| [src/metrics.py](src/metrics.py) | Per-plan metrics, paired changes, availability states, and saved result packages. |
| [src/metric_summaries.py](src/metric_summaries.py) | Validated result selection, archived recalculation, aggregation, and reports. |
| [src/document_tools.py](src/document_tools.py) | PDF rendering, image inspection, EasyOCR, page/quotation tools, and local MCP. |
| [src/agents.py](src/agents.py) | Profiles, prompts, E/V inputs, shared execution, and incremental recording. |
| [src/agent_budget.py](src/agent_budget.py) | E/V request limits, shared E+V token estimates, and final-request reserves. |
| [src/collaboration.py](src/collaboration.py) | In-memory C controller: delegation, parallel tasks, drafts, and final answers. |
| [src/collaboration_runner.py](src/collaboration_runner.py) | Saved C execution, model/tool clients, checkpoints, citation processing, and final status. |
| [src/collaboration_storage.py](src/collaboration_storage.py) | C record validation, immutable evidence, checkpoints, and completed-run protection. |
| [src/collaboration_contracts.py](src/collaboration_contracts.py) | C agent selection, source input, tasks, worker results, and final datasets. |
| [src/collaboration_budget.py](src/collaboration_budget.py) | Shared C reservations, tool quotas, usage, and final time reserve. |
| [src/collaboration_check.py](src/collaboration_check.py) | Live coordinator diagnostic with fictional sources and controlled workers. |
| [src/huggingface_api.py](src/huggingface_api.py) | HTTP requests, provider routing, schema adaptation, capacity checks, and replies. |
| [src/models.py](src/models.py) | Model/tool schemas, conversation checks, and response evidence types. No network operations. |
| [src/validation.py](src/validation.py) | Strict JSON, fields, source/record relationships, and permitted-repair coordination. |
| [src/legacy_records.py](src/legacy_records.py) | Read-only compatibility for known historical labels and paths. |
| [src/repair.py](src/repair.py) | Four permitted formatting repairs, separate candidates, and repair evidence. |
| [src/quotation_diagnostics.py](src/quotation_diagnostics.py) | Local quotation matching, conservative page corrections, and review flags. No model calls or file access. |
| [src/run_files.py](src/run_files.py) | Separate dataset/run-details files, checked loading, and publication order. |
| [src/storage.py](src/storage.py) | Paths, identities, atomic writes, run loading, and evidence integrity. |
| [src/huggingface_check.py](src/huggingface_check.py) | Fictional-input serving checks, saved separately from study runs. |

</details>

### JSON contracts

JSON contracts define permitted fields and values. Python adds source, relationship, and filesystem checks. C uses separate model contracts because its agent identities and execution differ from E/V.

<details>
<summary>Schema responsibility map</summary>

| Schema in `schemas/` | Contract |
| --- | --- |
| [registry.schema.json](schemas/registry.schema.json) | Registered document identity, metadata, study set, preparation link. |
| [preparation.schema.json](schemas/preparation.schema.json), [pages.schema.json](schemas/pages.schema.json) | Preparation settings/status, complete ordered pages, text/image routes and region metadata. |
| [profiles.schema.json](schemas/profiles.schema.json) | Editable extractor/verifier/coordinator/worker profiles and shared document tools. Loading does not start execution. |
| [collaboration_config.schema.json](schemas/collaboration_config.schema.json) | Named C bindings and shared request, estimated-token, document-tool, and elapsed-time limits. |
| [collaboration_task.schema.json](schemas/collaboration_task.schema.json) | Assignment identity, objective, page scope, expected findings, draft version, and selected prior task context. |
| [collaboration_result.schema.json](schemas/collaboration_result.schema.json) | Worker/task identity, checked pages, findings, proposed changes, evidence, and uncertainty. |
| [collaboration_extracted_dataset.schema.json](schemas/collaboration_extracted_dataset.schema.json) | C extracted dataset with plan_data/plan_issues and C-only agent identities. It reuses the existing plan data contract. |
| [collaboration_run.schema.json](schemas/collaboration_run.schema.json) | Internal C run state: purpose, profiles/settings, model calls, budget, status, and accepted data. |
| [plan_data.schema.json](schemas/plan_data.schema.json) | `plan_data.metadata`, `plan_data.actions`, evidence, categories, and missing values. |
| [extracted_dataset.schema.json](schemas/extracted_dataset.schema.json) | Complete extracted dataset: `plan_data` and `plan_issues`, including issue-status constraints. |
| [dataset_for_review.schema.json](schemas/dataset_for_review.schema.json) | Editable `plan_data` and `plan_issues` only. Python adds source continuity and completion checks. |
| [review_setup.schema.json](schemas/review_setup.schema.json) | Generated review identity, source selection/fingerprints, scope, and instructions. |
| [completed_review_details.schema.json](schemas/completed_review_details.schema.json) | Completed review, issue decisions, source/draft/product fingerprints, and expert/model resolution groups. |
| [heat_action_dataset.schema.json](schemas/heat_action_dataset.schema.json) | Combined plan identities, metadata, and actions. Issue objects are excluded. |
| [dataset_build_details.schema.json](schemas/dataset_build_details.schema.json) | Dataset identity, review selections/hashes, common workflow definition, counts, and assembly-code fingerprints. |
| [expert_reviewed_dataset.schema.json](schemas/expert_reviewed_dataset.schema.json) | Expert-reviewed dataset using the shared plan-data contract. Issue objects are excluded. |
| [expert_reference.schema.json](schemas/expert_reference.schema.json) | One expert reference dataset with shared plan-data fields and optional instructions, ID counters, and expert-origin issues. Python checks source links, IDs, issue links, page bounds, and unfinished guidance. |
| [expert_reference_freeze.schema.json](schemas/expert_reference_freeze.schema.json) | Exact reference/PDF fingerprints, source context, readiness confirmation, and UTC freeze time. |
| [assessment_metadata.schema.json](schemas/assessment_metadata.schema.json) | Assessment identity, selected E/V/C records, frozen reference/source fingerprints, and editing instructions. |
| [metrics_results.schema.json](schemas/metrics_results.schema.json) | Per-plan measures, counts/denominators, availability states, paired changes, review state, and input/code provenance. |
| [metrics_summary.schema.json](schemas/metrics_summary.schema.json) | Selected package identities/fingerprints, aggregate measures, contributing/excluded plans, and report provenance. |
| [run_details.schema.json](schemas/run_details.schema.json), [collaboration_run_details.schema.json](schemas/collaboration_run_details.schema.json) | On-disk execution details and exact extracted-dataset link/hash. Plan data and issue objects are excluded. |
| [run.schema.json](schemas/run.schema.json), [review_state.schema.json](schemas/review_state.schema.json) | Internal joined run/review states used by validation. These are not additional saved datasets. |
| [tool_log.schema.json](schemas/tool_log.schema.json), [validation_report.schema.json](schemas/validation_report.schema.json) | Tool use and final-response errors/repairs. |

</details>

Dates use `YYYY-MM-DD`, timestamps UTC, durations seconds, and paths project-relative. Registry/profile/extraction formats use version 1. Preparation writes version 3 and reads version 2. Assessment metadata uses version 2.

Current study sets are `comparison` and `expansion`, and run purposes are `comparison` and `dataset_building`. `legacy_records.validation_view()` accepts known historical registry/run labels without changing saved bytes or returned records. Unknown labels remain invalid. Historical local-model records remain readable, but active local profiles are unavailable. Assessments, metrics, and reports use their current schemas directly.

## 2. Execution path and current scope

`cli.main()` parses commands and calls application handlers. Model execution follows `CLI → saved runner → controller → Hugging Face API`. PDF preparation and document tools run locally through Python. Model Context Protocol (MCP) connects agents to those tools. Runners own checkpoints and final status. Models do not write research files directly.

A saved package is a versioned result directory and its supporting files. Each stage below defines its contents and completion marker.

The guides use **agent workflow** for E/E+V/C and **configuration/settings** for models, prompts, tools, and budgets. The CLI flag `--workflow` and saved `workflow` labels use E/E+V/C. `workflow_definition` holds the full shared execution definition in combined-dataset details.

| Commands | Application entry points |
| --- | --- |
| `add_plan`, `update_plan_data`, `prepare_plan` | `documents.register_document()`, `update_document_metadata()`, `prepare_document()` |
| `run_extraction_workflow`, `run_verification_workflow` | `agents.run_extractor()`, `run_verifier()` |
| `run_collaboration_workflow` | `collaboration_runner.run_collaboration()` |
| Reference create/edit/validate/freeze commands | Matching functions in `expert_references.py` |
| `create_assessment`, `validate_assessment` | `assessments.create_assessment()`, `assessment_validation.validate_assessment()` |
| `create_dataset_for_review`, `validate_dataset_for_review`, `finalize_reviewed_dataset` | Matching functions in `dataset_reviews.py` |
| `validate_reviewed_dataset` | `dataset_reviews.load_expert_reviewed_dataset()` |
| `build_heat_action_dataset` | `dataset_assembly.build_heat_action_dataset()` |
| `validate_heat_action_dataset` | `dataset_assembly.load_heat_action_dataset()` |
| `calculate_metrics`, `summarize_metrics` | `metrics.calculate_metrics()`, `metric_summaries.summarize_metrics()` |
| `list_plans`, `list_profiles` | Registry/preparation listing and validated E/V/C profile display |

### Local checks

`uv run --locked pytest -q` runs the suite with fictional projects and controlled model replies. Some tests also exercise local MCP and OCR with cached models. These checks cover execution, contracts, and preservation. Pilots and expert review establish extraction quality.

### Manual tracking for the final comparison

All ten plans belong to one comparison sample, including the two used for initial refinement. The manual log records code/settings versions, preparations, selected run IDs, and prior exposure. Final selections are the first successful E, its first successful linked V, and the first successful independent C under the final settings.

Execution failures can be retried with unchanged settings. Any study-process change requires rerunning all three workflows on all ten plans. The 30 final datasets are checked manually against the intended versions. Earlier runs remain history. There is no study-round creation/freezing command. Expert-reference freezing serves a separate purpose.

| Selection rule | Behavior |
| --- | --- |
| Comparison | Runs default to `--purpose comparison` and require comparison-sample membership. Only comparison datasets enter assessments, metrics, and summaries. |
| Dataset building | `--purpose dataset_building` accepts comparison or expansion plans. |
| Linked V and retries | Input/retry links must retain the same purpose. |
| New and historical records | `require_run_purpose()` restricts new writes. `effective_run_purpose()` recognizes known retired labels on reads. |
| Final assessment | Supply the three run IDs from the manual log. Latest-run defaults support earlier review. Labels alone do not certify final settings or inclusion. |

Eligible archived comparison datasets remain usable for verification/assessment. Assessments have no purpose flag or metadata field.

## 3. Document collection and preparation

Registration preserves the original PDF and assigns a PDF-version ID using a SHA-256 checksum. Identical content reuses the ID. Revised content receives a new one. Experts screen [eligibility](DESIGN.md#eligible-plans) before registration.

`add_plan` defaults to `--study-set comparison`. `expansion` identifies later dataset-building plans outside the ten-plan sample. `update_plan_data` changes title, source URL, access date, or study set in the registry. Omitted fields and saved snapshots remain unchanged. Membership changes require no saved model work, except that archived sample entries may explicitly join comparison. Refinement history stays in the manual log.

### PDF text extraction and OCR

1. Extract native text with pypdf in physical-page order.
2. Detect individual images covering at least 10% of a page with no native text inside their bounds. Preserve full-page PNGs and candidate crops.
3. Use full-page OCR for unavailable/unreliable text. Append labelled regional OCR to usable native text as `mixed`.
4. Save a new `preparation_NN/` and update the registry link, retaining earlier/failed preparations.

EasyOCR uses cached English CPU models at 150 DPI, without downloading models during preparation. `--no-ocr` skips recognition but retains image checks. Every physical page, gap, and warning is preserved. Known blank text is `""`, while unavailable text is null. Image bounds are left/top/right/bottom from the top-left.

| Status | Meaning |
| --- | --- |
| `ready` | No automatic problems or flags. |
| `ready_with_gaps` | A reading route exists for every page, with review notes. |
| `failed` | Counting or a required reading route failed. |

Readiness does not establish accuracy. Screening can miss small charts/partial text layers. OCR can misread tables.

### Source-bound document tools

The runner starts a local MCP server over stdin/stdout. A source fingerprint restricts its tools to the selected preparation, so agents request pages and quotations rather than filesystem paths.

| Tool | Behavior |
| --- | --- |
| `get_page_text(page_number)` | Returns the selected page entry and source notes. It performs no new recognition. |
| `find_quote(quote)` | Exact, case-sensitive, per-page substring search in initial prepared text, preserving spaces and line breaks. No normalization or cross-page joining. |
| `run_ocr(page_number)` | Fresh full-page EasyOCR from checked original bytes, using the active run's frozen settings and saving artifacts to that run. |

Fresh OCR does not replace prepared text or expand the text searched by `find_quote`. Rendering/recognition is sequential with a reused reader. Ordinary source/OCR errors are recoverable. Submitted timeouts, protocol/transport errors, and evidence-saving failures stop execution. Direct image delivery and tool-requested regional OCR are deferred.

### Earlier data layouts

`migrate_data_layout [--dry-run]` checks old directories/runs, moves files without changing their bytes, and updates registry paths. It verifies hashes and exact run records, rejects symlinks, merging, and occupied destinations, and can resume interrupted moves. Old assessment/report directories must be empty.

Readers resolve historical source prefixes through `legacy_records.canonical_data_path()` and bounded lookup. Identity checks use canonical locations while fingerprints retain the original JSON values. Ambiguous old/new locations are rejected. New writes use current paths.

## 4. Hugging Face configuration and requests

`configs/profiles.json` defines each agent's model, prompts, limits, and shared document tools. A binding in `configs/collaboration.json` assigns profiles to C's coordinator/worker roles and sets shared limits. Runs preserve the selected settings and ordered prompt text.

`list_profiles` checks these files without credentials, writes, or model requests. Its `--config-path` selects model profiles, and `--collaboration-config-path` selects C bindings. Coordinator/worker profiles run as components of C. Run purpose changes eligibility and bookkeeping while leaving prompts, budgets, and answer rules unchanged.

### Current configuration settings

These are project limits for new runs, not provider maxima. Historical runs retain their original settings.

| Setting | E | E+V | C |
| --- | --- | --- | --- |
| Selectable profile | `inkling2_small_hf_extractor` | E profile plus `deepseek_v4_1_flash_1017_hf_verifier` | `glm5_3_flash_hf_collaboration` |
| Models | Inkling 2 Small | Inkling 2 Small → DeepSeek V4.1 Flash 1017 | GLM-5.3-Flash coordinates Inkling and DeepSeek as flexible workers |
| Service / fixed host | Hugging Face / DeepInfra | Same | Same |
| Starting input | Whole prepared plan | Exact saved E dataset and its whole prepared plan | Same prepared plan, independently of E/V datasets and expert reference datasets |
| Role prompts in `prompts/` | `extractor.md` | E prompt, then `verifier.md` | `coordinator.md` for the coordinator. Both workers use `worker.md` |
| Context per request, input + output | 1,048,576 tokens | Same | Same |
| Output per request, including reasoning | 131,072 tokens | Same | Same |
| Temperature / top-p / seed | All `null`: provider defaults | Same | Same |
| Model/API requests, including final generation | 25 | 50: 25 per stage | 25 shared across all agents and phases |
| Document-tool submissions | 25 | 50: 25 per stage | 75: 25 per agent across all its tasks |
| Maximum model-request timeout | 1,800 seconds | Same | Same |
| Maximum document-tool timeout | 120 seconds | Same | Same |
| Whole-workflow elapsed ceiling | 5,400 seconds (90 minutes) | Shared by linked E and V. Human waiting is excluded | Shared by all agents. Overlapping work is counted once |
| Protected final-generation window | 1,800 seconds: Inkling's answer | 1,800 seconds: V's revised answer | 1,800 seconds: GLM's combined answer |
| Work before that final window | At most 3,600 seconds of investigation | At most 3,600 seconds for complete E plus V investigation | At most 3,600 seconds for coordinator/worker investigation, including worker results |
| Aggregate estimated-token ceiling | 31,457,280 | 31,457,280 shared by E and V | 31,457,280 shared by all agents |
| Document tools / OCR | Saved page text, exact quotation lookup, fresh EasyOCR. English, CPU, 150 DPI | Same | Same |
| Model input | Text only. Direct image delivery is disabled | Same | Same |
| Final answer validation | `extracted_dataset.schema.json`, Python checks, four permitted format repairs | Same, plus E issue continuity | Strict `collaboration_extracted_dataset.schema.json` and Python checks. No format-repair pass is applied |
| Quotation processing | Shared automatic location diagnostic and qualifying single-page citation corrections | Same, including local access to E's saved OCR readings | Same, using C's own source readings |
| Execution eligibility | Comparison runs use comparison plans. Dataset-building runs accept either set | Same eligibility as E. Requires the exact saved E with matching purpose | Same as E |

The endpoint is `https://router.huggingface.co/v1`. Routing appends `:deepinfra`. Model IDs are `thinkingmachines/Inkling-2-Small`, `deepseek-ai/DeepSeek-V4.1-Flash-1017`, and `zai-org/GLM-5.3-Flash`. Profiles load `shared_coding.md` and `field_definitions.md` before their role prompt.

Null sampling controls use unspecified provider defaults. They establish neither deterministic generation nor identical sampling across models.

### Workflow time allowance

`max_elapsed_seconds: 5400` sets the 90-minute ceiling. `final_generation_seconds: 1800` reserves 30 minutes for the final answer, which can begin earlier if investigation finishes.

V subtracts its linked E duration, excluding human waiting. Missing duration or E exceeding 60 minutes blocks V before allocation. Exactly 60 minutes leaves final generation only. Retries receive a new attempt allowance with the same E debit.

Timing starts before input assembly, and setup/request limits are clipped to the current phase deadline. Exhausted investigation time triggers final handoff. Unsubmitted tools receive explicit non-execution results. Late answers cannot succeed, although cleanup/saving may finish afterward. Evidence is saved in `artifacts/time_budget.json` and `artifacts/final_handoff.json`. Older profiles retain their recorded behavior.

### Workflow request and token allowances

Request limits count submitted calls. Token allowances reserve estimated capacity before dispatch:

- E and V have separate request/tool limits. A 25-request stage reserves one final request, leaving at most 24 for investigation. One reply may batch tools.
- `max_estimated_tokens` sums estimated inputs and maximum output allowances. E/V reserves one full context for final generation.
- V calculates E's charge from exact saved requests. Missing/inconsistent evidence blocks allocation. Requests are not regenerated.
- Small actual usage does not refund the estimated charge. This allowance is not a measured token count or billing ceiling.

The 31,457,280 ceiling may constrain E+V across 50 requests, but cannot further restrict 25 full-context E or C requests. Equal ceilings do not imply equal computation. `artifacts/request_budget.json` and per-request snapshots retain estimates separately from provider-reported usage.

### Input and request preparation

| Step | Behavior |
| --- | --- |
| E input | `build_extractor_input()` checks the PDF/preparation and snapshots settings/prompts. It supplies the whole source with physical-page boundaries. System prompts are shared coding, field definitions, then extractor, separated by two newlines. |
| V input | `build_verifier_input()` supplies the selected E's preparation and complete `plan_data`/`plan_issues`. Its full record and byte fingerprint stay in local evidence. Reasoning, logs, and expert files stay outside the conversation. |
| V selection | `select_verifier_input_run()` resolves explicit `--input-run-id` or the highest-numbered eligible same-purpose E once. Invalid selection or later time/token failure has no fallback. Retries retain the input/purpose. V requires a different model and identical shared tools. |
| Request | `PreparedHuggingFaceRequest` freezes bytes, endpoint, timeout, model, and limits. The saved, measured, and sent bytes are identical. |
| Tool replay | Internal arguments are objects, while API arguments are JSON strings with unique call IDs. Results retain call order. Raw reasoning is preserved but excluded from replay. |

Document/tool text is evidence, not instructions. Input builders make no model/OCR calls or writes.

Investigation exposes tools. Final generation disables them and requests strict `json_schema`. `models.prepare_response_schema()` expands the authoritative schemas. The DeepInfra generation copy omits `uniqueItems` and `if`/`then`/`else`, retaining fields, types, and other constraints. Adaptation affects schema positions only.

The known issue-item `allOf` is merged by applying its resolver enum directly. Unfamiliar compositions remain unchanged. Python enforces the complete original contract, and both schema versions are preserved. All three models passed five interface checks on 2026-11-22. Historical requests remain unchanged.

### Capacity and response checks

Before dispatch:

```text
estimated_input_tokens = len(prepared_request.body_bytes) + 8192
estimated_input_tokens + max_output_tokens <= context_limit
```

Capacity reports retain byte size, margin, limits, and the fit decision using `counting_mode: conservative_estimate`, `input_tokens: null`, and `verified_provider_count: false`. Oversized requests stop without shortening the source or reducing reserved output.

Actual usage comes only from API `prompt_tokens`/`completion_tokens`. Missing values stay null, and reported zeros stay zero. Malformed usage/tools/arguments, changed model identity, unknown finish reasons, truncation, or above-limit usage fail the request while preserving available evidence. HTTP performs no automatic retries, redirects, model switches, or provider fallbacks.

Identity is case-insensitive and permits only these aliases in addition to configured IDs:

| Requested ID | Accepted response name |
| --- | --- |
| `deepseek-ai/DeepSeek-V4.1-Flash-1017` | `deepseek/deepseek-v4.1-flash-1017` |
| `zai-org/GLM-5.3-Flash` | `z-ai/glm-5.3-flash` |

Requests and raw replies retain their respective IDs.

### Compatibility diagnostics

These paid fictional-input checks test the serving interface when models, hosting, or schemas change. They run separately from study executions.

<details>
<summary>Compatibility commands, limits, and saved evidence</summary>

```bash
uv run --locked python -m huggingface_check --check-tools
uv run --locked python -m huggingface_check --model deepseek-ai/DeepSeek-V4.1-Flash-1017 --check-tools
uv run --locked python -m huggingface_check --model zai-org/GLM-5.3-Flash --check-tools
```

Without `--check-tools`, the default Inkling check makes at most three requests. With it, the check makes at most five:

| Check | Requested output cap |
| --- | --- |
| Conflicting-field small strict schema | 2,048 tokens |
| Adapted project schema on a fictional one-page plan | 4,096 tokens |
| Short output-limit probe | 64 tokens |
| Optional forced `get_page_text` call | 2,048 tokens |
| Optional replay and JSON answer | 2,048 tokens |

The tool round trip uses a fresh fictional confirmation code without real MCP/PDF/OCR. `--model` changes identity only. Invalid overrides fail before requests, and standard checks stop at the first failure.

`--isolate-project-schema` replaces standard checks with two variants and cannot combine with `--check-tools`:

| Variant | Change |
| --- | --- |
| `small_schema_full_instructions` | Small schema, full instructions/source. |
| `project_schema_short_instructions` | Full project schema, short instructions/source, shared JSON instruction. |

Both variants use a profile-capped 4,096-token allowance and are attempted after response/validation failures. Saving failure or cancellation stops execution. Reports use `mode: project_schema_isolation`. Success requires both variants and full Python validation, without certifying the original request.

Requests are profile-capped and limited to 300 seconds. Only the 64-token probe permits truncation, with missing output usage making that probe inconclusive. `artifacts/huggingface_checks/` retains settings, exact requests/replies, errors/status, estimates, usage, and results, excluding credentials and study files. These checks do not establish full-plan quality, full output capacity, billing ceilings, or future provider behavior.

</details>

## 5. Model execution and preservation

### Shared execution control

`run_extractor()` and `run_verifier()` share `_run_agent_loop()` and `_run_saved_agent()`. Each attempt follows this sequence:

1. Validate plan/preparation/profile/purpose/authentication, observe environment/Git state, snapshot code/contracts, and allocate a `running` record.
2. Assemble complete input and discover the source-bound MCP catalogue.
3. Reserve final capacity. Refresh investigation budget messages. Prepare/save/send requests.
4. Execute tools in order. Every submission consumes allowance, including errors. Catalogue discovery does not. Denied calls receive explicit non-execution results.
5. After handoff, make one tools-disabled final request, validate it, apply permitted repairs, check source/collection and V issue continuity, and process citations.
6. Close MCP, preserve diagnostics, recheck evidence, and publish final status.

Recorded duration includes setup through cleanup. Failures after allocation retain an attempt even if no generation begins. Request deadlines include response reads and evidence callbacks. Tool deadlines include SDK waiting and decoding.

E/V and C use `agents._bounded_mcp_request()`. A submitted timeout fails the attempt and stops new requests, including when synchronous decoding returns late. Available late replies and already submitted parallel work remain in evidence. Ordinary source/OCR errors remain recoverable.

#### Investigation handoff

`models.is_investigation_handoff()` accepts normally completed, nonempty text without API errors or tool calls. `READY_FOR_FINAL_RESPONSE` is preferred, but prose/drafts also qualify. Tool-bearing replies execute first. Empty, truncated, failed, or unconfirmed replies cannot trigger final generation.

Handoff text stays in evidence. Python then requests a separate strict final answer, which alone can be accepted. Final failure has no model repair loop or draft fallback. Workers follow the same rule. C coordinator completion is described below.

### Automatic quotation/page checks and corrections

Processing order: `JSON/format repair → source checks → citation correction → revalidation → saving`.

- Compare against prepared pages and successful saved OCR. V may read linked E OCR locally. E's logs stay outside its conversation.
- Match whitespace differences while preserving wording, case, punctuation, and hyphens. Multi-page matches cover all cited consecutive pages. Uncertain spans remain unconfirmed.
- Correct only a single-page citation whose readable cited page does not match and whose full quotation matches exactly one other page. Do not rewrite quotations or change ambiguous/unreadable/multi-page citations. No offset is inferred.
- Revalidate a separate candidate. Keep `quotation_page_number` repairs in `validation_report.json` and version 2 `artifacts/quotation_page_report.json` with source fingerprint, summaries, repairs, and remaining findings.

This step makes no OCR/model requests and changes no issue statuses. Flags alone do not fail execution, but invalid candidates or saving failures do. A quotation match establishes location, not source support or evidence adequacy. Earlier records and the selected E remain unchanged. Final study datasets must share the same processing policy.

### Saved run

Each run separates its data from execution details:

| File | Contents |
| --- | --- |
| `run_details.json` | Identity, stage/purpose, selected preparation (`source_path`), input/retry links, UTC timing, settings/environment, measurements, logs, status/error, and accepted-dataset path/hash. E/V uses [run_details.schema.json](schemas/run_details.schema.json). |
| `extracted_dataset.json` | Accepted `plan_data` and `plan_issues`, published only for successful runs. |

Accepted data is published before final details. Failed/running attempts have null dataset links, and unknown measurements stay null. `run_files.py` joins checked files in memory. V preserves separate E details/data snapshots and both hashes.

Each invocation or retry gets a new ID. `--retry-of-run-id` links attempts without resuming or overwriting. V's `input_run_id` identifies its exact E. Input/retry purposes must match and are rechecked on loading. Action/issue IDs persist through verification and review.

Readers accept the current filenames/fields and reread files to detect edits or deletion. Schema syntax checks are cached by exact rule content. `validation.parse_utc_timestamp()` compares actual UTC times, including fractional seconds and equivalent `Z`/`+00:00` forms.

The one-time `scripts/migrate_dataset_naming.py` stages historical conversions, retaining originals and an audit in `artifacts/migrations/`. Archived requests, replies, and code remain unchanged.

### Saved evidence and integrity checks

<details>
<summary>E/V evidence paths</summary>

| Evidence | Location within the run |
| --- | --- |
| Frozen input and tool catalogue | `artifacts/extractor_input.json` for E or `artifacts/verifier_input.json` for V. `artifacts/mcp_catalogue.json` |
| Application code, schemas, setup files, SHA-256 fingerprint map | `artifacts/code/`, `artifacts/code_fingerprints.json` |
| Environment notes | `artifacts/environment/observations.json` |
| Time ceiling, protected final window, linked E duration, remaining investigation/stage time | `artifacts/time_budget.json` for timed E/V runs |
| Observed investigation-to-final transition and reason | `artifacts/final_handoff.json` for E/V with a protected window |
| E/V request counts, E token debit, and charged admission estimates | `artifacts/request_budget.json`. Per-request snapshots in `responses/attempt_NN/request_budget.json` |
| Exact request, capacity reports, headers, received chunks, result summary | `responses/attempt_NN/` |
| Decoded HTTP body and exact assistant text | `responses/response_NN.json`, `responses/response_NN.txt`, when available |
| Normalized assistant message | `responses/attempt_NN/assistant_message.json` |
| Pending/completed tool use | `artifacts/tool_requests/`, `tool_log.json` |
| Fresh OCR request, PNG, text, report with hashes/settings/times/errors | `artifacts/ocr/request_NNNN/` |
| Full conversation and subprocess stderr | `artifacts/conversation.json`, `artifacts/mcp_stderr.log` |
| Validation and separate repaired candidate | `validation_report.json`, `responses/repaired_final.txt` when changed |
| Quotation/page repairs and remaining diagnostic findings | `artifacts/quotation_page_report.json` |

</details>

Loading checks paths, PDF/preparation identity, frozen inputs, source fingerprints, and linked records. V's preserved E data and byte fingerprint must match. Completed records/evidence cannot be overwritten. Active checkpoints/logs use atomic writes to prevent partial JSON, retaining settings and known observations. Use one writer at a time.

Successful E/V/C saving and loading share two checks:

| Check | Required agreement |
| --- | --- |
| `storage._check_accepted_candidate()` | Accepted `plan_data`/`plan_issues` equals the report's repaired candidate, or raw final answer when no repair exists. |
| `storage._check_archived_code()` | Archived files match their startup SHA-256 fingerprint map, independently of today's code. |

Missing, malformed, or inconsistent evidence blocks success/loading. Failed attempts retain available partial evidence. These checks preserve file consistency without certifying source accuracy. Client versions and Git state are recorded. Undisclosed remote revisions, runtime, quantization, hardware, and loaded state stay null.

Checkpoint failure stops execution and attempts to save failure status. Abrupt termination or saving failure may leave `running`, partial evidence, and null end/duration. Confirm that the process has stopped before manual recovery. CLI exit codes are 0 success, 1 failure, 2 invalid arguments, and 130 cancellation. Terminal progress, counts, repairs, and errors supplement the saved evidence.

### Validation and permitted repair

`validation.py` checks strict JSON, fields, unique IDs, links, physical pages, source/collection values, issue identities, and run relationships. Problems use `syntax`, `structure`, `reference`, or `other`. E/V permits only:

| Repair | Boundary |
| --- | --- |
| Whole-response JSON code fence | One complete answer, without surrounding commentary. |
| Trailing comma | Immediately before a closing bracket/brace, outside strings. |
| Missing closing delimiters | Unambiguous nesting after a complete value and confirmed normal completion. |
| Single page number | Positive integer converted to a one-item `page_numbers` list, then range-checked. |

Raw/candidate bytes are preserved separately, and changes are revalidated. Failed/truncated requests receive no repairs. Citation correction is separate. Missing fields, duplicates, unsupported claims, and substantive violations require review or another attempt.

Open issues require null resolver/resolution. Resolved issues require an allowed resolver and explanation. E uses extractor identities. V retains E IDs/origins, may reopen issues, and uses verifier identities for additions/fixes. Model datasets allow one linked issue per action, with explanations for removed/merged links. Expert resolutions belong in separate review datasets.

### Collaboration (C)

C starts from the prepared plan without E/V or expert datasets. Its coordinator delegates work, reconciles findings, and produces one final dataset. The purpose/membership rules in Section 2 apply, and retries retain source and purpose. Purpose does not change model messages.

| Agent | Model/profile | Responsibility |
| --- | --- | --- |
| Coordinator | GLM-5.3-Flash (`glm5_3_flash_hf_coordinator`) | Assign tasks, reconcile findings, maintain the draft, and produce the complete answer. |
| `worker_1` | Inkling 2 Small (`inkling2_small_hf_worker`) | Extract, investigate, or verify according to the assignment. |
| `worker_2` | DeepSeek V4.1 Flash 1017 (`deepseek_v4_1_flash_1017_hf_worker`) | Extract, investigate, or verify according to the assignment. |

Both workers share [worker.md](prompts/worker.md). GLM uses [coordinator.md](prompts/coordinator.md). Tasks/findings may vary within the binding's fixed limits.

#### Input and contracts

`build_collaboration_input()` checks an explicit preparation/PDF and snapshots its source, collection metadata, pages, fingerprint, binding, and profiles. It reads no E/V or expert files and makes no model/OCR calls or writes.

| Contract | Content and checks |
| --- | --- |
| Task | Python assigns `task_id` and `draft_version`. Fields also include `worker_id`, `objective`, `source_pages`, `expected_findings`, `independent`, and `context_task_ids`. Empty pages means the whole plan. Page hints preserve full-source access. Context IDs must name completed tasks. |
| Worker result | Exact task/worker/version, `checked_pages`, and nonempty `findings`. Findings contain `description`, nullable `related_action_id` and `proposed_change`, `evidence`, and `unresolved`. Generation fixes identity/version and permits links only to that task's accepted draft IDs or null. New candidates use null. Python rechecks identity, links, and pages. Coverage/evidence remain claims. |
| Complete C dataset | Shared `plan_data`/`plan_issues`, with origins/resolvers limited to `worker_1`, `worker_2`, or `coordinator`. Checks cover IDs, issue links/statuses, pages, missing-evidence/type issues, and exact collection URL/date. Expert resolutions are excluded. |

Every agent receives full source text. Each task has its own conversation. Independent tasks omit draft answers/prior findings. Others get the current draft and selected completed results. C schema expansion never widens E/V identities.

#### Controller and execution

`run_collaboration_prototype()` is the in-memory controller. Callers supply its async model client and optional tools bound to the source fingerprint. It owns no files or MCP lifecycle and cannot start paid requests by default.

1. `assign_tasks` admits one task per worker, at most two per batch. Validate arguments/context/pages first. Delegation may accompany document tools. Calls run in order. Workers can overlap, with both first/result requests reserved before dispatch.
2. Workers investigate, then return one strict task result with exact task/worker/version and allowed IDs. New candidates use null links. Validate JSON, links, and pages. Prose/drafts cannot replace a failed result. Tool quotas persist across tasks.
3. `submit_draft` supplies a complete answer and `based_on_version`. Increment after acceptance. Reject stale versions, retired action-ID reuse, removed continuing issue IDs, and changed origins.
4. `finish_investigation` requires both contributions and a valid draft. One coordination tool is allowed per turn. Submit/finish stand alone. Document-only batches remain valid.
5. Python disables tools for the reserved final answer. Both workers must have validated findings. Budget handoff may assemble the first complete answer without an intermediate draft. Missing/failed required workers block completion. Record unsubmitted calls, draft version, and tasks.

Required worker/model/API failure, submitted timeout, or invalid results fail C and stop new requests. Parallel evidence and the original cause are preserved. Ordinary source/OCR problems may remain unresolved. There is no automatic retry, fallback, model substitution, or link repair. `CollaborationResult` retains execution evidence and outcome/error. `CollaborationCancelled.result` retains cancellation evidence.

#### Saved C execution

`run_collaboration()` defaults to comparison and requires a prepared plan, C binding, and `HF_TOKEN` before allocation. `--config-path` selects bindings. `--model-config-path` selects agents. Retries link a failed attempt using the same preparation and a new folder.

The wrapper owns MCP, snapshots inputs/code/environment, and checkpoints requests before dispatch plus received chunks, usage/errors, and events. MCP closes before accepted publication. Elapsed time includes setup, overlapping work, cleanup, and checks.

<details>
<summary>C evidence paths</summary>

| Saved path within the C folder | Contents |
| --- | --- |
| `run_details.json` | Active/final status, fixed source/settings, actor/task/phase for each model attempt, observed usage, budget, stopping reason, and accepted-dataset path/hash only on success. |
| `extracted_dataset.json` | Accepted `plan_data`/`plan_issues`, checked against the preserved final candidate. |
| `responses/attempt_NNNN/` | Exact request, capacity estimate, HTTP status, immutable received chunks, raw response, and decoded answer text when available. |
| `artifacts/collaboration_input.json`, `artifacts/code/`, `artifacts/code_fingerprints.json` | Complete startup source/settings and implementation evidence. |
| `artifacts/events/`, `artifacts/controller_result.json` | Incremental events and final controller outcome, tasks, draft versions, and budget. |
| `artifacts/tool_requests/`, `artifacts/tool_results/`, `tool_log.json` | Document-tool use with agent identity. Each request/result is immutable, and the active aggregate log is append-only. |
| `artifacts/mcp_catalogue.json`, `artifacts/mcp_stderr.log`, OCR files | Available document tools, subprocess diagnostics, and fresh source readings when requested. |
| `validation_report.json`, `artifacts/quotation_page_report.json` | Strict C final validation, conservative citation corrections, and remaining review flags. A corrected candidate is preserved separately in `responses/page_corrected_final.json`. |

</details>

C validates internal state with `collaboration_run.schema.json` and saved details with `collaboration_run_details.schema.json`. Dataset validation excludes E/V format repairs. Citation correction may create `responses/page_corrected_final.json`, followed by revalidation. Loading reconstructs the input, preparation, and pages, checking values, types, and list order. Missing/malformed input fails loading. Shared candidate/code and preservation checks also apply.

#### Shared limits and reservations

The budget reserves GLM's full context for final generation. Before parallel dispatch, it atomically reserves each worker's initial input/output estimate and a full-context result request. Further investigation must fit around those reserves.

Submitted requests are charged their prepared UTF-8 estimate plus output allowance. Unused worst-case reservation space is released when a prepared request consumes its reserve. Small/missing actual usage does not refund charges. Delegation never resets request/token/tool/time limits. Timeouts are clipped to phase time, and provider usage is recorded separately.

#### Coordination diagnostic

<details>
<summary>Controlled-worker command, limits, and saved evidence</summary>

`uv run --locked python -m collaboration_check` tests GLM with controlled workers on a fictional two-page source. It checks batched delegation, correction of a fountain count, an unresolved budget conflict, both contributions, complete data, quotations/pages, and unchanged code.

| Allowance | Diagnostic limit |
| --- | --- |
| Profile | `glm5_3_flash_hf_collaboration`. Override with `--profile`. |
| Paid attempts | 8 coordinator requests. Workers make none. |
| Output / request timeout | 16,384 tokens / 300 seconds. |
| Overall / protected final time | 900 / up to 300 seconds. |
| Logical request budget | Inherits the binding's current 25, including controlled-worker steps. |

Overrides preserve base agent settings. Controlled cards follow task order, not fixed specialties, and read no PDFs/OCR, baselines, or expert forms.

`artifacts/collaboration_checks/` retains inputs, base settings/overrides, prompts, code/lockfiles/hashes, requests/replies, events/tasks/drafts, usage, and `report.json`. Controlled replies have no HTTP usage/status and use `generation_started: false`. Saving/cancellation failure stops requests. Abrupt termination may leave a partial report.

This tests interfaces, not live worker or full-plan quality. Historical outcomes remain in [CHANGELOG.md](CHANGELOG.md).

</details>

## 6. Expert review and dataset assembly

These commands handle independent references, comparison judgments, metrics, and expert-reviewed datasets. They make no model/OCR calls and capture no names or study IDs. One expert reference per PDF serves all three workflows.

### Expert reference creation

`create_expert_reference <plan_id>` requires a registered PDF, without preparation or model runs. It copies the checked title/URL/access date, leaving other metadata null/empty except `English`. It reads no model data.

New forms contain instructions, `action_0001`, `issue_0001`, `TODO:` guidance, `unspecified` status, empty type/evidence, an open expert issue, and ID counters at 1.

`storage.save_new_expert_reference()` publishes canonical UTF-8 bytes and rejects occupied/redirected destinations.

### Expert reference editing

`edit_expert_reference --plan-id <plan_id>` requires one operation:

| Flag | Operation |
| --- | --- |
| `--add-action`, `--add-issue` | Append a guided object with the next persistent ID. |
| `--remove-action [ID]`, `--remove-issue [ID]` | Remove the highest-ID untouched blank or an explicit record, including edited content. |

Linked issues block action removal. ID counters never decrease and must survive manual edits. Older forms gain counters from current highest IDs, although previously deleted IDs cannot be recovered.

Editing checks the source, fields, IDs/links, and pages. `allow_templates=True` permits unfinished guidance during editing only. Atomic replacement compares original bytes to detect intervening edits. Missing/malformed forms are not recreated, and frozen forms reject edits. Use one writer because this comparison is not a multi-writer lock.

### Expert reference validation

`validate_expert_reference <plan_id>` checks the reference, registration, and original PDF. It verifies the PDF checksum and uses strict pypdf to count physical pages, rejecting unreadable, encrypted, empty, missing, or changed originals. A two-page spread counts as one physical page.

Checks reject symlinks, invalid JSON/fields, duplicate IDs, invalid links/pages, and unfinished `TODO:` guidance. Issues use expert identities with at most one linked issue per action. Empty types/evidence require a linked issue. Omitted `plan_issues` is treated as empty without rewriting the form.

Validation performs no repairs. Empty action lists can pass, so experts still establish grouping, source support, quotation accuracy, and completeness.

### Expert reference freezing

`freeze_expert_reference <plan_id>` validates, rechecks bytes, and publishes `reference_freeze.json` once. It records exact reference/PDF hashes, source/pages, UTC time, and readiness confirmation.

The freeze blocks edits/recreation even if the reference disappears. Later validation checks the same reference/source bytes. Confirmation records readiness, without certifying accuracy, independence, or final-run settings.

References use `data/comparison/expert_references/`. `migrate_data_layout` moves earlier paths, and `storage.migrate_expert_references()` handles older top-level reference folders. Both preserve bytes and reject symlinks/occupied targets. Readers accept historical same-plan freeze paths. New freezes use current paths, and creation rejects unmigrated folders. Back up the reference and freeze together.

### Assessment creation

`create_assessment <plan_id>` requires a frozen expert reference dataset and compatible extracted datasets from successful comparison E/V/C runs. Flags select `--extractor-run-id`, `--verifier-run-id`, `--collaboration-run-id`, `--notes`, and `--project-root`.

Defaults select the highest-numbered eligible comparison E, its latest linked V, and latest same-preparation C. Explicit V alone supplies E. Dataset-building runs are skipped, while known archived comparison labels remain eligible. Mismatches or latest E without V fail without fallback. Final assessment uses the manual log's three IDs, with settings, first-successful selection, and sample completeness checked manually.

Creation checks source/reference identities and exact hashes, reserves a new `assessment_NNNN/`, then rechecks inputs before publishing metadata last. Interrupted folders remain preserved and reserve their IDs.

| File | Copied context | Manual fields |
| --- | --- | --- |
| `metadata.json` | Input IDs/paths/fingerprints, notes, and instructions | Generated from command choices. Judgments are not entered here. |
| `action_scores.csv` | One reference action per E/V/C dataset, description, and evidence | Matching extracted record ID lists, 0/0.5/1 score, and reason. |
| `extracted_action_review.csv` | One candidate group per extracted record, IDs, description, and evidence | Confirm/regroup actions. Enter support, evidence adequacy, and reasons. |
| `verifier_resolutions.csv` | Initially open E issues that V marks resolved by verifier, with descriptions and claimed resolution | Confirmation and reason. |

ID lists are JSON arrays in CSV cells. Experts combine splits/duplicates or separate bundles. Judgments start blank and are never inferred. No eligible V claims produces a header-only table.

### Assessment validation

`validate_assessment <plan_id> --assessment-id <ID>` loads the IDs fixed in metadata. It checks membership, purpose, reference, source, saved evidence, CSV structure/links, and hashes. The same checks protect metric calculation and archived report loading. Intervening changes require a retry.

| Table | Checks |
| --- | --- |
| Reference scores | Exactly one row per reference action/workflow. Copied context stays intact and extracted record IDs must be known. Scores are 0/0.5/1 only. Omission `[]` requires zero. |
| Extracted dataset review | Group IDs are unique within each workflow. Record lists are nonempty and contain known IDs. Original linked evidence is retained. Completion requires full coverage. One group may combine records, and several groups may link a bundle. |
| V resolutions | Exactly eligible claims, with copied context intact. |
| Consistency | Unsupported actions cannot have adequate evidence. Explanations are required for completion. |

Blank fields, uncovered records, and `undetermined` stay pending. Valid partial review returns 0, while invalid data returns 1. `--require-complete` also rejects pending judgments. Readiness is tracked per table/workflow and does not certify scientific correctness or sample completeness.

Eligible V confirmations remain required for a complete assessment, even when reported only as optional supporting information.

The read-only API returns parsed judgments and four file hashes, withholding usable data on errors. CSVs accept reordered columns, UTF-8 byte-order marks, CRLF, and multiline cells.

### Expert judgment and scoring

Experts create and freeze the reference, select compatible E/V/C datasets, and match actions by meaning. They enter scores/reasons, judge support/evidence against the PDF, and confirm whether eligible V fixes address every concern. C issues and disagreements stay in review notes. Validation and calculation follow the judgments. Final run selections are checked for all ten plans, and earlier judgments are retained.

#### Worked scoring example

A fictional plan reports 100 trees planted in North Ward in 2025 and 200 planned for South Ward in 2027. The reference has one tree-planting action, type `nature-based`, retaining both phases and their associated details. Overall status is `unspecified` because no overall status is given.

| Score | Example extracted record |
| --- | --- |
| 1 | Both phases, wards, quantities, dates, and statuses are correct. Unstated fields use the defined missing values. |
| 0.5 | North Ward is correct but South Ward is omitted, or all 300 trees are described as already planted. |
| 0 | Tree planting is omitted or has no correct substantive description. |

### Per-plan metrics

`calculate_metrics <plan_id> --assessment-id <ID>` validates the assessment before the [appendix G](DESIGN.md#g-evaluation-measures-and-calculations) calculations. `summarize_assessment()` handles arithmetic separately from saving.

| Measure | Calculation |
| --- | --- |
| Action score | Reference scores / reference actions × 100. The score distribution is retained. |
| Unsupported actions | Count with total reviewed extracted actions. |
| Adequate evidence | Extracted actions with adequate evidence / reviewed actions × 100. |
| Issues | Open issue counts for all workflows. Confirmed/claimed eligible V fixes apply to E+V only. |
| Runtime/tokens | E uses the selected successful extractor run. E+V adds the linked verifier. C uses wall time and counts each coordinator/worker call once. |
| Paired changes | E+V minus E and C minus E+V. Percentages use percentage points. |

Provider input/output components remain separate. Missing components or empty call lists cannot establish a total. C time and calls are counted once, and OCR contributes time without LLM tokens.

Measures retain value/status/reason/unit/numerator/denominator. States are `available`, `pending`, `unavailable`, and `not_applicable`. Scores require settled matches/scores/reasons. Action totals require coverage/support, and evidence metrics require adequacy judgments. Zero-denominator percentages and no eligible V claims are not applicable. Known zero counts remain valid.

Each call reserves a new `metrics_NNNN/` with JSON, a 44-row long-form CSV, four exact assessment input copies, and code/schema/dependency snapshots. Inputs/code are rechecked before `results.json` is published last. Hashes, full numeric precision, and interrupted folders are preserved.

Partial review can produce partial metrics. `--require-complete` requires settled judgments while permitting unavailable resource observations. Resource measures cover selected successful runs only. Failure counts are omitted.

### Summaries across plans

`summarize_metrics --result <metrics_folder>` accepts project-relative folders or `results.json`. Repeat the flag once per plan, with at least one selection. There is no latest-result default. Duplicate plans, unsupported records, and incompatible calculation methods are rejected.

`load_metric_snapshot()` checks JSON, paths/identities, required files, and archive/code/CSV hashes. It revalidates archived judgments against source/reference/run evidence and recomputes metrics, review state, and CSV content. Later live CSV edits do not affect the snapshot, and archived code is never executed.

The current implementation calculates these aggregates. The agreed presentation uses per-workflow averages, so averaging counts/time/tokens remains a [pending update](#next-steps).

| Aggregate | Rule |
| --- | --- |
| Percentages | Equal-weight mean of available per-plan percentages. Action denominators stay in per-plan rows. |
| Paired changes | Mean of eligible within-plan changes for each contrast/measure. |
| Counts/resources | Labelled totals by workflow over available plans, with applicable denominators. |
| V confirmations | Sum confirmed/claimed counts over the same eligible plans. No-claim plans contribute known zeros. |

Aggregates record method, unit/status, contributing plans, and excluded plans/statuses/reasons. Availability may differ by measure. Missing values never become zero. Pilots may use subsets, but final reporting selects consistent calculations for all ten plans.

Each new `data/comparison/reports/summary_NNNN/` preserves JSON, per-plan/aggregate CSV, selected results, current code, and package hashes. Source packages remain required. Packages/source/code are rechecked before `summary.json` is published last. Existing and interrupted reports remain preserved.

### Dataset review and finalization

Review uses separate dataset-for-review, completion-record, and expert-reviewed dataset contracts. `dataset_reviews.validate_dataset_for_review()` checks edits against the preserved source and issue history. Model answers retain their E/V or C identities and exclude expert fixes.

After workflow selection, original comparison and later expansion plans use fresh `--purpose dataset_building` runs. Runs remain in `runs/<plan_id>/`, with reviews under `data/dataset_building/`.

`create_dataset_for_review <plan_id> --workflow {E,E+V,C} [--run-id <ID>]` copies one validated dataset-building extraction. The default is the highest-numbered eligible run. Invalid explicit IDs fail without fallback, and E+V checks its linked E. Record the chosen agent workflow and settings/code version manually. Collection-wide consistency is checked during assembly.

Each `review_NNNN/` contains editable `dataset_for_review.json`, generated `review_setup.json`, and exact source dataset/run-details copies under `inputs/`. Source metadata, fingerprints, and original issues are checked against the run. IDs are reserved across editable/completed roots, including interrupted folders.

`validate_dataset_for_review <plan_id> --review-id <ID>` uses `_check_draft()` to check JSON/schema, fixed source, actions/pages, issue history, missing type/evidence explanations, and unfinished guidance. `_validate_issue_history()` enforces these rules:

- Original issue IDs, origins, descriptions, and types remain unchanged.
- Open issues require expert resolutions. Model-resolved decisions stay unchanged.
- Additional issues use expert origin. Links may change after merges/removals, including several concerns linked to one surviving action.

Validation is read-only. A valid draft may remain pending, while `--require-complete` requires every issue addressed.

`finalize_reviewed_dataset <plan_id> --review-id <ID>` requires every issue addressed and records `review_scope: open_issues_only`. It validates before stripping issues, then saves:

| File | Purpose |
| --- | --- |
| `expert_reviewed_dataset.json` | Clean plan metadata/actions without issue objects. |
| `completed_review_details.json` | Expert-addressed/model-resolved issue groups, source/draft/product fingerprints, decisions, and completion time. |
| `inputs/` | Exact reviewed data/setup and their source inputs. |

Empty type/evidence may retain a documented source limitation in the review details. Finalization does not establish a full source or omission audit.

Use one writer. Inputs/files are rechecked before the completion record is published last. Interrupted finalization resumes only with identical reviewed bytes. Missing completion records block assembly. Further edits start a new draft.

`load_completed_review()` verifies the six-file snapshot and rereads bytes to detect edits, returning data/history/source and checked bytes. `load_expert_reviewed_dataset()` exposes data/history through this loader. Later original-draft edits do not affect completed snapshots. Original runs/source evidence remain required.

`validate_reviewed_dataset <plan_id> --review-id <ID>` exposes the loader without editing files or creating a version. It reports pass/failure, workflow, action count, and scope. The same checks run during finalization and assembly.

### Combined dataset assembly

`build_heat_action_dataset --review <completed_review_folder>` accepts a project-relative folder or its `expert_reviewed_dataset.json`. Repeat once per plan. Selections are explicit, with no latest default. Both study sets are eligible through dataset-building runs. Duplicate plan IDs or PDF fingerprints are rejected.

Each review is checked through `load_completed_review()`. Version 1 requires a common agent workflow and recorded execution definition: models/providers, ordered prompts/paths, generation, tools, budgets/timeouts, software versions, and archived execution-code hashes. E+V includes both runs. C includes all profiles/shared limits. Source text, run IDs, timing, usage, Git commit/dirty, hardware, and loaded-state observations are preserved but excluded from compatibility. Unknown hosted revisions remain unverified.

Each build reserves a new `dataset_NNNN/`. `heat_action_dataset.json` contains `schema_version: 1` and `plans`, each with `plan_id`, `metadata`, and `actions`. Action IDs remain local. `dataset_build_details.json` records review/run IDs and paths, six-file fingerprints, `workflow`, `workflow_definition` and its hash, counts, UTC build time, and assembly-code fingerprints. Review copies use `inputs/<plan_id>/<review_id>/`, and assembly code/contracts/dependencies use `artifacts/code/`.

With one writer, inputs, execution definitions, and assembly code are checked before/after copying. Copied reviews, data, counts, and archived code are validated before `dataset_build_details.json` is published last. Failed folders remain incomplete, and new builds never overwrite earlier versions.

`load_heat_action_dataset()` checks identity, archived reviews, compatibility/order, clean data/counts, and code hashes. It regenerates expected data from archived reviews without executing archived code. Later live-review edits do not affect the package. Original runs/source evidence remain required.

`validate_heat_action_dataset <dataset_id>` rechecks an existing version through that loader without editing/rebuilding it. Both dataset validators return 0 on success or 1 on invalid/missing evidence. Scope remains `open_issues_only`. Assembly adds no scientific judgments. Instruction export and fine-tuning remain deferred.

## 7. Study checkpoint and next steps

### Current checkpoint

E, E+V, and C completed early live runs on the two initial plans under earlier settings. Those runs do not validate the current prompts/budgets or establish comparative quality. [CHANGELOG.md](CHANGELOG.md) retains dated runs, diagnostics, failures, and revisions.

The software path through completed-dataset validation is implemented. Current guidance, budgets, timeout handling, and evidence checks passed offline tests. Fresh live pilots remain pending. Both registered plans belong to comparison, the existing reference is an unfrozen guided starter, and eight plans remain to be added. The summary-average adjustment below is the known reporting change still to implement.

### Next steps

Pilots may identify further software or prompt changes.

| Step | Remaining work |
| --- | --- |
| Summary presentation | Add per-workflow averages for counts, time, and tokens. Keep per-plan results and optional supporting V confirmations. |
| Pilot review | Complete/validate/freeze initial references. Test action grouping, scoring, evidence judgments, V resolutions, and disagreements. |
| Complete study | Add/prepare eight plans, pilot current E, E+V, and C on all ten, establish final settings, and complete final runs under the full-rerun rule. Maintain the manual run log. |
| Assess and report | Complete judgments, validate, calculate, and summarize all ten plans. Check sample/versions manually and choose one workflow. |
| Build dataset | Rerun that workflow with dataset-building purpose. Pilot open-issue review, finalization, both dataset validators, and combined assembly on real plans. |
| Later training | Instruction export and fine-tuning follow dataset assembly. |

## Appendix: supporting JSON files

Supporting study fields are defined in the [JSON contract map](#json-contracts). The expert reference dataset format is defined by [expert_reference.schema.json](schemas/expert_reference.schema.json), which reuses the existing plan data schema.

### Expert reference dataset form

`data/comparison/expert_references/<plan_id>/expert_reference.json` holds the PDF-coded benchmark for all three workflows. Initial forms can serve the final comparison after expert review and freezing.

| Field | Type | Meaning |
| --- | --- | --- |
| `schema_version` | integer, fixed at 1 | Reference form format version. |
| `plan_id` | string | Registered document. |
| `id_counters` | object (optional) | Nonnegative integer `action` and `issue` counters retaining the highest numbered IDs allocated or observed by the editor. Removal never lowers them. |
| `plan_data` | object | Plan metadata, grouped actions, and evidence using the existing plan data fields. |
| `instructions` | list of strings (optional) | Editing guidance supplied in new forms, outside coded content. |
| `plan_issues` | object (optional) | Expert concerns in `issues`, using the shared issue fields with `expert` origin and `expert` or null resolver. |

New forms include instructions, issues, and counters. Older version 1 forms retain the same evidence/type checks. Reference issue IDs are independent of model issues. [Reference validation](#expert-reference-validation) checks structure and links. Experts establish source support and completeness.

### Expert reference dataset freeze

`data/comparison/expert_references/<plan_id>/reference_freeze.json` follows [expert_reference_freeze.schema.json](schemas/expert_reference_freeze.schema.json). All fields are required.

| Field | Type | Meaning |
| --- | --- | --- |
| `schema_version` | integer, fixed at 1 | Freeze format version. |
| `plan_id` | string | Selected registered plan. |
| `reference_path` | string | Reference path recorded at freezing. Migration preserves historical paths. |
| `reference_sha256` | SHA-256 string | Fingerprint of the exact completed reference bytes. |
| `document_sha256` | SHA-256 string | Fingerprint of the registered original PDF bytes. |
| `source_url` | string | Registered source URL at freezing. |
| `date_accessed` | date string | Registered collection date at freezing. |
| `page_count` | positive integer | Physical pages counted in the original PDF. |
| `frozen_at` | UTC timestamp string | Time of freezing. |
| `confirmed_complete` | boolean, fixed at true | Recorded readiness confirmation, not a software finding of completeness. |

### Manual assessment

Generated metadata follows [assessment_metadata.schema.json](schemas/assessment_metadata.schema.json). It identifies the frozen reference and selected E/E+V/C inputs. Matches, scores, support/evidence judgments, V confirmations, and reasons stay in CSVs. C collaboration and issue handling stay in review notes.

| Metadata field | Type | Meaning |
| --- | --- | --- |
| `schema_version` | integer, fixed at 2 | Current assessment metadata version. |
| `assessment_id` | string | Numbered assessment folder identity. |
| `plan_id` | string | Registered study plan. |
| `created_at` | UTC timestamp string | Creation time. |
| `notes` | string or null | Optional review context. |
| `reference` | object | Current reference/freeze paths and exact file fingerprints. |
| `source` | object | Preparation path, source fingerprint, original PDF fingerprint, and physical page count. |
| `runs` | object | E, E+V, and C run IDs, record paths/fingerprints, and selection method. |
| `instructions` | list of strings | CSV editing guidance and pending-value rules. |
