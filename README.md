# heat adaptation LLM dataset

a research study pairing heat adaptation experts with large language models (LLMs) to compare single-agent and multi-agent workflows for extracting data from heat adaptation plans and building a heat adaptation action dataset.

| agent workflow | how it works |
| --- | --- |
| **extractor (E)** | single-agent extraction: inkling 2 small extracts actions and evidence. |
| **extractor + verifier (E+V)** | sequential two-agent workflow: deepseek v4.1 flash 1017 checks and revises that exact saved E. |
| **collaboration (C)** | coordinator-led multi-agent collaboration: glm-5.3-flash coordinates inkling and deepseek as two flexible workers, independently of E/E+V. |

LLM inference uses hugging face with deepinfra as the fixed host. PDF preparation, optical character recognition (OCR), and document tools run locally through a Python pipeline.

[design doc](DESIGN.md) · [implementation doc](IMPLEMENTATION.MD) · [changelog](CHANGELOG.md)

## study design

1. develop and refine the study process on two plans.
2. add eight plans (10 plans total, including the initial 2 plans) and establish the final code, prompts, settings, and preparations.
3. run all ten plans through 3 agentic workflows (E, E+V, and C) under the final settings to receive **30 extracted datasets from successful runs**.
4. experts compare the three extracted datasets for each plan against its expert reference dataset.

## study process

this diagram shows the extraction and assessment process for one plan. repeat it for each of the 10 plans in the study sample.

```mermaid
flowchart TD
    pdf["register plan PDF"] --> prepare["prepare text and OCR via Python"]
    prepare --> extraction["run E workflow"]
    extraction --> verification["run E+V workflow<br/>(run V on saved E)"]
    prepare --> collaboration["run C workflow independently"]
    pdf --> reference["create and freeze<br/>expert reference dataset"]
    extraction --> selection["pull 3 extracted datasets<br/>(one per workflow)"]
    verification --> selection
    collaboration --> selection
    selection --> assessment["compare extracted datasets<br/>to expert reference dataset"]
    reference --> assessment
    assessment --> review["fill out assessment CSVs<br/>comparing datasets"]
    review --> validation["validate assessment"]
    validation --> metrics["calculate metrics"]
```

after all 10 plans have been run, compared, and their metrics calculated, results are summarized and one agentic workflow is chosen to build a comprehensive heat adaptation action dataset.

## getting started

### environment and OCR

install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run from the project directory:

```bash
uv sync --locked
uv run --locked python -c "from document_tools import EasyOcrReader; EasyOcrReader(download_models=True)"
```

the second command initializes english OCR models in `.cache/easyocr/`. registration, preparation, and expert review tools need no API token.

### existing data layout

| data location | contents |
| --- | --- |
| `data/source_pdfs/`, `data/prepared_plans/` | shared original PDFs and prepared text/OCR/images. |
| `data/comparison/` | expert reference datasets, assessment CSVs/metrics, and cross-plan reports. |
| `data/dataset_building/datasets_for_review/` | editable plan data and issue decisions. |
| `data/dataset_building/expert_reviewed_datasets/` | expert-reviewed datasets and separate review evidence. |
| `data/dataset_building/heat_action_datasets/dataset_NNNN/` | heat adaptation action dataset versions. |

### API access

create a hugging face token with inference providers permission and account credits/billing. in bash or zsh, enter the token without displaying it:

```bash
read -r -s HF_TOKEN
export HF_TOKEN
```

run model commands in that terminal. the program reads the environment. it does not load `.env` automatically or save authentication headers.

when changing models, hosting, or generation schemas, use the [compatibility diagnostics](IMPLEMENTATION.MD#compatibility-diagnostics). the separate [coordination diagnostic](IMPLEMENTATION.MD#coordination-diagnostic) checks GLM with controlled workers. both make paid requests and are separate from study runs.

## command line interface

use `--help` on any command for its full flags.

### 1. register and prepare

[screen eligibility](DESIGN.md#eligible-plans), then replace the example details:

```bash
uv run --locked heat-adaptation-llm-dataset add_plan \
  "$HOME/Downloads/your-plan.pdf" \
  --title "your plan title" \
  --source-url "https://example.org/your-plan.pdf" \
  --date-accessed "YYYY-MM-DD" \
  --study-set comparison

uv run --locked heat-adaptation-llm-dataset prepare_plan plan_0001
uv run --locked heat-adaptation-llm-dataset list_plans
```

keep the supplied PDF outside `data/source_pdfs/`. registration preserves a copy and assigns its ID. identical PDFs reuse the same ID. the `--study-set` flag defaults to `comparison` for new plans. use `expansion` for later dataset building beyond the ten plans.

preparation uses native text and selective OCR. `--no-ocr` skips recognition. check the PDF when status is `ready_with_gaps`, and investigate `failed` before extraction. `ready` means automatic checks passed, with source accuracy still requiring review.

### 2. run E, E+V, and C workflows

copy the exact preparation path from `list_plans`:

```bash
uv run --locked heat-adaptation-llm-dataset run_extraction_workflow plan_0001 \
  --source-path data/prepared_plans/plan_0001/preparation_01/preparation.json \
  --profile inkling2_small_hf_extractor \
  --purpose comparison

uv run --locked heat-adaptation-llm-dataset run_verification_workflow plan_0001 \
  --profile deepseek_v4_1_flash_1017_hf_verifier \
  --input-run-id run_extract_0001 \
  --purpose comparison

uv run --locked heat-adaptation-llm-dataset run_collaboration_workflow plan_0001 \
  --source-path data/prepared_plans/plan_0001/preparation_01/preparation.json \
  --profile glm5_3_flash_hf_collaboration \
  --purpose comparison
```

replace example run IDs with those printed by your commands. V uses the selected E and its preparation. C reads the prepared plan independently. `list_profiles` shows available model profiles and settings.

each run gets a new folder. `extracted_dataset.json` contains accepted plan metadata, actions, and issues. `run_details.json` records execution settings, status, measurements, and source links. failed attempts retain run details and available evidence without an accepted dataset. to retry a failed run, add `--retry-of-run-id <failed_run_id>` and keep the same `--purpose`.

the `--purpose` flag defaults to `comparison`. change it to `dataset_building` when building the final heat adaptation dataset. E and V must use the same purpose.

each workflow has a 90-minute ceiling with 30 minutes reserved for the final answer. E+V shares its allowance between E and V. see the [settings table](IMPLEMENTATION.MD#current-configuration-settings) for request, tool, token, and time limits.

### 3. create, validate, and freeze the expert reference dataset

```bash
uv run --locked heat-adaptation-llm-dataset create_expert_reference plan_0001
```

edit `data/comparison/expert_references/plan_0001/expert_reference.json` from the PDF. replace `TODO:` guidance and remove unused blanks.

choose the edit commands you need. add a guided blank action or issue:

```bash
uv run --locked heat-adaptation-llm-dataset edit_expert_reference \
  --plan-id plan_0001 --add-action

uv run --locked heat-adaptation-llm-dataset edit_expert_reference \
  --plan-id plan_0001 --add-issue
```

remove the highest-ID untouched blank action or issue:

```bash
uv run --locked heat-adaptation-llm-dataset edit_expert_reference \
  --plan-id plan_0001 --remove-action

uv run --locked heat-adaptation-llm-dataset edit_expert_reference \
  --plan-id plan_0001 --remove-issue
```

or remove a specific record by ID, replacing these example IDs with yours:

```bash
uv run --locked heat-adaptation-llm-dataset edit_expert_reference \
  --plan-id plan_0001 --remove-action action_0002

uv run --locked heat-adaptation-llm-dataset edit_expert_reference \
  --plan-id plan_0001 --remove-issue issue_0002
```

use one edit operation per command. the editor preserves stable IDs and rejects frozen forms. when the reference is complete, validate and freeze it:

```bash
uv run --locked heat-adaptation-llm-dataset validate_expert_reference plan_0001

uv run --locked heat-adaptation-llm-dataset freeze_expert_reference plan_0001
```

freezing records exact reference/PDF fingerprints, time, and readiness confirmation. experts establish accuracy and completeness. see [reference tools](IMPLEMENTATION.MD#expert-reference-creation).

### 4. create, compare, and fill the assessment

```bash
uv run --locked heat-adaptation-llm-dataset create_assessment plan_0001 \
  --extractor-run-id run_extract_0001 \
  --verifier-run-id run_verify_0001 \
  --collaboration-run-id run_collaboration_0001
```

requires a frozen expert reference dataset and compatible extracted datasets from successful comparison runs. omitted IDs select the latest eligible E, linked V, and same-preparation C. for final study selections, follow the [run selection rules](DESIGN.md#study-settings-and-run-selection).

a new `data/comparison/assessments/<plan_id>/assessment_NNNN/` contains:

| file | what to do |
| --- | --- |
| `metadata.json` | generated selections, fingerprints, notes, and instructions. read before editing CSVs. |
| `action_scores.csv` | match reference actions to extracted record IDs. enter 0/0.5/1 scores and reasons. |
| `extracted_action_review.csv` | confirm action groups using `action_group_id` and their original `extracted_action_ids`. enter support/evidence judgments and reasons. |
| `verifier_resolutions.csv` | confirm whether V resolved every concern in each eligible E issue. |

judgment cells start blank. combine split/duplicate extracted records and separate bundled actions before judging them. IDs are local to each dataset. grouping and judgments remain expert work.

### 5. validate and calculate

```bash
uv run --locked heat-adaptation-llm-dataset validate_assessment plan_0001 \
  --assessment-id assessment_0001 --require-complete
uv run --locked heat-adaptation-llm-dataset calculate_metrics plan_0001 \
  --assessment-id assessment_0001 --require-complete
```

validation checks inputs, CSV fields/links, copied context, and coverage. `--require-complete` requires settled manual review. omit it to inspect valid partial assessments. pending judgments produce `null` metric values, missing measurements are unavailable, and zero-denominator percentages are not applicable.

calculation saves a new `metrics_NNNN/` containing `results.json`, `summary.csv`, exact assessment inputs, and code snapshots. it preserves earlier calculations and makes no model/OCR calls.

### 6. summarize selected plans

```bash
uv run --locked heat-adaptation-llm-dataset summarize_metrics \
  --result data/comparison/assessments/plan_0001/assessment_0001/metrics_0001 \
  --result data/comparison/assessments/plan_0002/assessment_0001/metrics_0001
```

this two-plan example shows the selection syntax. repeat `--result` once for each of the ten final plans, selecting exact calculations from the recorded final run set. check sample completeness manually.

reports go to `data/comparison/reports/summary_NNNN/`. they contain JSON/CSV, selected result copies, and code snapshots. current software averages percentages and reports counts, time, and tokens as totals. the agreed study presentation uses per-workflow averages for those measures too, with V confirmations as optional supporting information. that summary update is pending. see [reporting details](IMPLEMENTATION.MD#summaries-across-plans).

### 7. build the full heat adaptation action dataset

after the study, choose one workflow (E, E+V, or C). rerun the original ten plans and run later additions with `--purpose dataset_building`, using the commands above. register additional plans with `--study-set expansion`.

create a dataset for review from a successful dataset-building run. this example uses the E+V dataset from its saved V run:

```bash
uv run --locked heat-adaptation-llm-dataset create_dataset_for_review plan_0001 \
  --workflow E+V --run-id run_verify_0007
```

`--workflow` selects `E`, `E+V`, or `C`. replace the example run ID with yours. omit `--run-id` to use the latest eligible successful run.

read the generated `review_setup.json`, then edit `data/dataset_building/datasets_for_review/plan_0001/review_0001/dataset_for_review.json`. source copies are preserved under `inputs/`. review remaining open issues against the PDF and correct `plan_data`. record `issue_status: resolved`, `resolved_by: expert`, and a `resolution` explaining each decision. preserve original issue IDs and model-resolved decisions. address any new expert concerns before finalization. then validate and finalize:

```bash
uv run --locked heat-adaptation-llm-dataset validate_dataset_for_review plan_0001 \
  --review-id review_0001 --require-complete
uv run --locked heat-adaptation-llm-dataset finalize_reviewed_dataset plan_0001 \
  --review-id review_0001
uv run --locked heat-adaptation-llm-dataset validate_reviewed_dataset plan_0001 \
  --review-id review_0001
```

finalization saves `expert_reviewed_dataset.json` with plan metadata and actions only. separate `completed_review_details.json` retains issue history and review decisions. both live under `data/dataset_building/expert_reviewed_datasets/`. review covers remaining open issues only. repeat for each plan using the same workflow and settings/code version, then combine the expert-reviewed datasets with one `--review` folder per plan:

```bash
uv run --locked heat-adaptation-llm-dataset build_heat_action_dataset \
  --review data/dataset_building/expert_reviewed_datasets/plan_0001/review_0001 \
  --review data/dataset_building/expert_reviewed_datasets/plan_0011/review_0001

uv run --locked heat-adaptation-llm-dataset validate_heat_action_dataset dataset_0001
```

each build saves a new `dataset_NNNN/` under `data/dataset_building/heat_action_datasets/`. its `heat_action_dataset.json` contains plan metadata and actions without issue objects. `dataset_build_details.json` identifies the reviewed versions, shared workflow definition, and build evidence. use the review and dataset IDs printed by your commands. see [review and assembly details](IMPLEMENTATION.MD#dataset-review-and-finalization).

## other commands

show options for correcting collection metadata:

```bash
uv run --locked heat-adaptation-llm-dataset update_plan_data plan_0001 --help
```

list available model profiles and settings:

```bash
uv run --locked heat-adaptation-llm-dataset list_profiles
```
