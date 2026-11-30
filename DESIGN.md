# Design Doc: Heat Adaptation LLM Dataset

**Research design · updated 2026-11-30**

## 1. Context and problem

Heat adaptation actions are spread across government plans, with varied terminology, layouts, and evidence. Extracting them into consistent records could support comparison across jurisdictions, but requires careful grouping, source interpretation, and review.

This study pairs heat adaptation experts with open-weight large language models (LLMs) to explore how expert-LLM approaches can enable data extraction and dataset building.

The study compares three ways of organizing LLMs and document tools, referred to as agent workflows. Here, an agent is an LLM given a task and access to document tools:

| Agent workflow | How it works |
| --- | --- |
| **Extractor (E)** | Single-agent extraction of actions and supporting evidence from the prepared plan. |
| **Extractor + Verifier (E+V)** | Sequential two-agent workflow: a verifier (V) checks and revises the exact saved E dataset against the same plan. |
| **Collaboration (C)** | Coordinator-led multi-agent collaboration: one coordinator directs two workers to investigate the plan and assemble one answer, independently of E/E+V. |

Each plan is processed through all three workflows. Experts compare the resulting datasets with an expert reference dataset that they create directly from the plan's PDF. The comparison informs the choice of one workflow for building a larger heat adaptation action dataset.

## 2. Research aim and objectives

The study aims to develop and evaluate three agentic extraction workflows with heat adaptation experts and build a heat adaptation action dataset using the selected workflow.

The first objective is to understand how experts and LLMs develop the study process, including problems, revisions, and practical lessons. The second is to compare E, E+V, and C for accurate and complete action records, supporting evidence, unresolved issues, processing time, and token use. This comparison examines whether adding verification or coordinated collaboration improves extraction.

The workflows are agentic because models can request document tools while working. E+V and C both use multiple agents. E+V follows a fixed sequence, while C can change how work is assigned between its workers. Dataset building follows the comparison study. Preparing training examples and fine-tuning models are deferred.

## 3. Methods

### Eligible plans

Eligible plans are:

- Final, publicly available English documents issued by governments or public agencies, published or updated in 2010 or later.
- Explicitly about heat, or contain a dedicated heat section with at least one action.
- Available as PDFs with a fixed page order and content readable by a person, including scanned documents.

Experts select eligible plans with varied lengths, layouts, and plan types, excluding near-duplicates. Recent versions and city plans are preferred. Plans covering other geographic or administrative scales are also eligible.

### Study sample

The ten-plan comparison sample includes the two plans used for initial development and testing, plus eight additional plans. Each saved execution attempt is called a run and has a unique ID. Study runs use `purpose: comparison`. Their versions and IDs identify the datasets included in the final comparison.

| Stage | Plans | Use |
| --- | --- | --- |
| Initial refinement | 2 | Development of the study process, prompt/tool refinement, and execution checks. |
| Additional sample | 8 | Extended execution after initial refinement, with further revisions documented. |
| Final comparison | All 10 | Execution and assessment of E, E+V, and C under the final settings. |

Selection reasons, document characteristics, and the plans informing refinements are documented. Earlier runs and extracted datasets are preserved as history. All ten plans are rerun under the [final selection rules](#final-versions-and-dataset-selection).

### Extracted dataset and action records

Each workflow produces one extracted dataset per plan. An action record is one entry describing an action, its details, and the evidence supporting it. The data are saved as JSON, a text format that organizes information into named fields and lists. The dataset contains:

| Component | Contents |
| --- | --- |
| `plan_data.metadata` | Plan title, location, publication year, and other plan information. |
| `plan_data.actions` | One record per specific heat adaptation action across the plan. |
| `plan_issues.issues` | Grouped concerns, source gaps, conflicts, and possible omissions. |

Repeated mentions of the same action are grouped while retaining quantities, implementers, locations, phases, timing, costs, benefits, and evidence. Actions with different main tasks or deliverables have separate records, even under one programme. For instance, tree planting and drinking fountains are separate actions, but differing tree planting locations alone do not create separate records.

The [appendix](#appendix-dataset-coding-rules-and-evaluation) defines all fields, categories, missing values, and coding rules. A fictional JSON example of an extracted dataset from a plan is included below:

```json
{
  "plan_data": {
    "metadata": {
      "plan_title": "Example City Heat Action Plan",
      "jurisdiction_name": "Example City",
      "country": "Example Country",
      "plan_scale": "city",
      "plan_type": "heat_specific_plan",
      "publication_year": 2026,
      "lead_agencies": ["Example City Council"],
      "source_url": "https://example.org/heat-plan.pdf",
      "date_accessed": "2026-11-18",
      "language": "English"
    },
    "actions": [{
      "action_id": "action_0001",
      "action": "Example City Council plans to plant 100 street trees in North Ward and 200 in South Ward.",
      "action_type": ["nature-based"],
      "action_status": "planned",
      "action_location": "North Ward; South Ward",
      "action_recipient": null,
      "action_cost": null,
      "action_benefit": "Expected reduction in heat.",
      "evidence": [{
        "quote": "Example City Council plans to plant 100 street trees in North Ward and 200 in South Ward to reduce heat.",
        "page_numbers": [4]
      }]
    }]
  },
  "plan_issues": {
    "issues": [{
      "issue_id": "issue_0001",
      "related_action_id": "action_0001",
      "issue_description": "Planting costs in the table on PDF page 5 could not be recovered from prepared text or OCR.",
      "issue_type": "source_issue",
      "issue_origin": "extractor",
      "issue_status": "open",
      "resolved_by": null,
      "resolution": null
    }]
  }
}
```

This example groups tree planting across two wards, with a linked issue for costs that could not be recovered from a table. It represents `extracted_dataset.json`. Execution details are stored separately in `run_details.json`.

### Evidence and issues

Evidence comes from heat adaptation plans and documents. It consists of exact quotations from continuous source passages. Each quotation cites every PDF page containing its words, counting from 1 rather than using printed page labels. Separate passages have separate evidence entries. Wording, punctuation, and line breaks are preserved. When optical character recognition (OCR), which reads text from images, is unreliable, identifiable excerpts are used and unresolved gaps are recorded.

Concerns about one action are grouped into one issue. The E+V workflow keeps issue IDs and origins from the E workflow so that changes can be followed, and records V's explanations of its fixes. The C workflow uses separate action and issue IDs because it runs independently. Expert corrections follow the comparison in separate datasets prepared for expert review.

### Agent workflows and comparison

| Agent workflow | Models and task | Input |
| --- | --- | --- |
| **Extractor (E)** | Inkling 2 Small (`thinkingmachines/Inkling-2-Small`) extracts actions. | Whole prepared plan. |
| **Extractor + Verifier (E+V)** | DeepSeek V4.1 Flash 1017 (`deepseek-ai/DeepSeek-V4.1-Flash-1017`) checks and revises E. | That exact saved E dataset and its prepared plan. |
| **Collaboration (C)** | GLM-5.3-Flash (`zai-org/GLM-5.3-Flash`) coordinates Inkling and DeepSeek as flexible workers. | Same prepared plan, independently of E/E+V datasets and expert reference datasets. |

LLM requests are sent through Hugging Face with DeepInfra as the host. PDF preparation, EasyOCR, and document tools run locally through Python. Preparation extracts text from PDF pages, using OCR where needed. MCP is the interface through which the models request those local document tools.

The C coordinator can assign work to its two workers, run independent tasks at the same time, compare findings, and revise a shared draft. Both workers contribute. The models keep their coordinator or worker roles, but the tasks assigned to workers can change.

During assessment, experts compare extracted datasets with the PDFs and revise prompts, rules for describing and classifying actions, tools, and review procedures. Examples of problems, revisions, and observed outcomes are preserved. Current results and implementation limits are described in [IMPLEMENTATION.MD](IMPLEMENTATION.MD#current-checkpoint).

#### Final versions and dataset selection

The final study setup fixes the code version, models and hosting services, prompts and model settings, tools and their limits, timeouts, automatic checks and repairs, each plan's PDF and prepared-text version, and the rules for describing and scoring actions. Versions and selected run IDs are recorded manually.

All ten plans are run under the final settings with `purpose: comparison`. For each plan, the selected datasets come from the first successful E that passes validation, its first successful linked V, and the first successful independent C. Retrying V uses the same E dataset. The purpose label alone does not identify the final selections.

Execution failures are retried with unchanged settings. **Any change to the study process requires rerunning all three agent workflows across all ten plans**, including earlier successes. Earlier runs and extracted datasets remain available as history.

#### Budgets, processing, and preservation

Each workflow has a 90-minute time limit, with 30 minutes reserved for producing the final answer. E+V shares the first 60 minutes between E's complete execution and V's investigation. E must finish within that allowance to leave time for V. C shares its limits across the coordinator and workers. Equal time limits do not mean equal amounts of model work. [Implementation settings](IMPLEMENTATION.MD#current-configuration-settings) define the other limits.

Successful execution means the program's format and execution checks have passed. Experts still judge whether the extracted data are accurate and complete.

The same quotation-location checks apply to all extracted datasets. A single-page citation is corrected only if the full quotation is absent from the cited readable page and appears on exactly one other available page. Differences in spacing are allowed when locating a quotation, but its wording and punctuation are unchanged. Uncertain locations and unmatched quotations remain flagged.

When saving a successful run or reading it later, Python checks that the extracted dataset matches the saved final answer and that the code files saved with the run have not changed. For C, it also checks that the saved inputs match the recorded plan and settings. These checks confirm that the saved files agree, whereas experts assess the accuracy of the extracted data.

## 4. Evaluation

### Expert reference dataset and scoring

For each plan, experts create an expert reference dataset directly from the original PDF, using the same rules for describing and classifying actions. When experts have not already seen the model datasets, they complete the reference before viewing them. The completed reference is reviewed, validated, and frozen before all three extracted datasets are scored against it.

Freezing fixes the version of the reference used for assessment. The saved record identifies the exact reference and PDF files and records when the reference was confirmed ready.

Actions are matched by meaning rather than exact wording. Records that split or repeat the same action are assessed together, with all claims retained. If one record combines different actions, those actions are assessed separately. Each reference action receives one score:

| Score | Judgment |
| --- | --- |
| 1 | The action and all required details are correct. Any additional claims have source support. |
| 0.5 | Some information about what the action involves is correct, but a required detail is wrong, missing, or unsupported. |
| 0 | The action is missing, or the matched record contains no correct information about what the action involves. |

Required details include the action's description, type, status, places, recipients, costs/benefits, quantities, implementers, timing, and conditions. The defined missing values are correct when the PDF provides no information. Evidence is assessed separately, so an action with all required details correct can receive full content credit even when its citations are inadequate.

### Evaluation outcomes

| Outcome | Measure |
| --- | --- |
| Accuracy and completeness | Percentage score across the reference actions, using 0/0.5/1 scores. |
| Unsupported actions | Unsupported/ineligible action count alongside total distinct extracted actions. |
| Evidence quality | Percentage of extracted actions with faithful, correctly cited evidence supporting all substantive details. |
| Review issues | Open issues in E, E+V, and C, plus confirmed and claimed V resolutions of initially open E issues. |
| Resources | Processing time and provider-reported input/output tokens for selected successful runs. Tokens are the units of text processed and generated by the models. |

Actions absent from the reference are checked against the PDF before being judged unsupported. A V resolution is confirmed only when every grouped concern is addressed. C issue handling and agent disagreements are described in review notes, without matching its issue IDs to E's.

Experts record their judgments in assessment CSV tables that can be opened in spreadsheet software. The tables are prefilled with the actions, evidence, and issues to review.

Comparison assessments use only datasets from successful runs marked `purpose: comparison`, whether selected manually or automatically. Experts judge the content and confirm that the selected runs match the study settings and sample. Software checks the assessment files for missing or inconsistent entries and calculates metrics from the expert judgments. The [calculation rules](#g-evaluation-measures-and-calculations) and the [worked scoring example](IMPLEMENTATION.MD#worked-scoring-example) explain these calculations.

### Analysis and limitations

For each plan, the analysis subtracts E's measure from E+V's, and E+V's from C's. Per-plan percentages and these differences are then averaged across plans, with each plan given equal weight. A comparison uses only plans with both required measures available. Reports cover all ten plans, include the counts and totals used in the calculations, and identify which plans contribute to each measure or are excluded.

Unfinished judgments and missing measurements are recorded as `null`, rather than zero. A percentage is not calculated when the total it would divide by is zero. Processing-time and token totals cover only selected successful runs, excluding retries, replaced runs, PDF preparation, and expert review. Failed attempts remain part of the run history and are not included in the reported metrics.

Interpretation will account for:

- The small, selected sample and any plans used for refinement. Results describe the final workflows on these documents.
- C's extra model, resource limits, and coordination process. Differences in results cannot be attributed to coordination alone.
- PDF layout or OCR errors, and incomplete information about the hosted models and services.
- Differences in how experts group and score actions, and possible errors or omissions in the reference dataset.
- The limited scoring scale, differences in how much detail actions contain, and issue counts that depend on what each model notices.

## 5. Post-study dataset building

Following comparison, one workflow is selected for dataset building. The original ten plans are rerun with `purpose: dataset_building`, and additional plans are processed through the same workflow.

A plan's study set identifies the group it belongs to. The original ten retain `study_set: comparison`, while additional plans use `study_set: expansion`. Run purpose identifies why a particular execution was made. V requires an E with the same purpose, and retries retain their purpose. These labels determine which runs can be used at each stage without changing the extraction rules. Comparison assessments accept only comparison-purpose runs.

Expert review covers **remaining open issues only**. Experts check the relevant PDF passages, correct action data where needed, and explain how each concern was addressed. Every original issue is retained in the review history. Open concerns and newly raised expert concerns require expert resolutions before finalization. Issues already resolved by models keep their statuses and resolutions. When actions are merged or removed, issue links are updated without losing the original concerns. Reviews use `review_scope: open_issues_only`. A full check for missing actions and a recheck of model-resolved issues are outside this review's scope.

| Stage | Saved product |
| --- | --- |
| Dataset for review | Editable `dataset_for_review.json`, generated `review_setup.json`, and exact source dataset/run-details copies under `inputs/`. |
| Expert-reviewed dataset | Clean `metadata`/`actions`, a separate `completed_review_details.json`, and exact draft/run copies. |
| Heat adaptation action dataset | `heat_action_dataset.json` with one entry per plan. `dataset_build_details.json` and preserved review copies identify its inputs and workflow. |

`finalize_reviewed_dataset` confirms that all issues have been addressed before saving the clean expert-reviewed dataset. Issue history is kept separately. `build_heat_action_dataset` combines explicitly selected, completed reviewed datasets. It rejects repeated plan IDs or duplicate PDFs and checks that all included datasets were produced with the same workflow, model/provider settings, prompts, tools, limits, recorded software versions, and saved code. E+V includes both its linked E and V runs, and C includes its workers. These records cannot verify model or hosting details that the provider does not disclose.

Expert-reviewed datasets and the combined heat adaptation action dataset contain **no issue objects**. Separate review records retain the decisions and any limits in the source information. Further edits start a new draft, and each combined build saves a new version. The commands `validate_reviewed_dataset` and `validate_heat_action_dataset` check saved datasets and supporting files without changing them or supplying expert judgments.

Comparison work uses `data/comparison/`. Drafts, expert-reviewed datasets, and combined versions use `data/dataset_building/`. PDFs, preparations, and model runs are shared across stages. The core software path is implemented. Real-plan pilots and study execution remain. Instruction export and fine-tuning are deferred. The [dataset-building commands](README.md#7-build-the-full-heat-adaptation-action-dataset) describe the implementation.

## Appendix: dataset, coding rules, and evaluation

A **schema** defines fields, types, and permitted values. An **object** groups named fields, a **list** holds items, and an **enum** limits a value to named choices. `null` represents unavailable information.

Sections A–D define the target plan dataset, E defines category options, F gives coding rules, and G defines evaluation. [IMPLEMENTATION.MD](IMPLEMENTATION.MD#appendix-supporting-json-files) specifies the supporting study files.

All fields are required unless marked optional. Text is nonblank unless stated otherwise. Dates use `YYYY-MM-DD`. Record links refer to items within the same plan dataset, and cited page numbers fall within the original PDF's page range.

<details>
<summary>Dataset fields and category definitions (A–E)</summary>

### A. Extracted dataset and plan data

The model returns an extracted dataset containing `plan_data` and `plan_issues`. Plan metadata stays inside `plan_data.metadata`. `run_details.json` stores execution details, described in the implementation document's [saved run specification](IMPLEMENTATION.MD#saved-run).

| Field | Type | Meaning |
| --- | --- | --- |
| `plan_data` | object | Plan information and action records, defined below. |
| `plan_issues` | object | Contains the `issues` list defined in section D. |

Within `plan_data`:

| Field | Type | Meaning |
| --- | --- | --- |
| `metadata` | object | One plan's metadata, defined in section B. |
| `actions` | list of action objects | One object per specific heat adaptation action throughout the plan. An empty list follows a completed search, with unresolved source gaps recorded as issues. |

### B. Plan information

| Field | Type | Meaning |
| --- | --- | --- |
| `plan_title` | string or null | Title stated in the plan. |
| `jurisdiction_name` | string or null | Named jurisdiction covered by the plan. |
| `country` | string or null | Country identified by the source. |
| `plan_scale` | enum or null | Administrative level covered by the plan: `city`, `county`, `region`, `state`, or `country`. The value `country` denotes a national plan. |
| `plan_type` | enum or null | `heat_specific_plan` or `broader_climate_plan`. |
| `publication_year` | integer or null | Publication or update year of this document version. |
| `lead_agencies` | list of strings | Stated plan-level lead agencies, empty if unknown. Individual implementers require action-specific evidence. |
| `source_url` | string | Official source URL from the selected preparation's collection metadata. |
| `date_accessed` | date string | Collection access date from the selected preparation. |
| `language` | string | `English` for the present study. |

### C. Action and evidence

| Field | Type | Meaning |
| --- | --- | --- |
| `action_id` | string | Stable local ID, such as `action_0001`. |
| `action` | string | Description of one specific action across the plan, retaining implementers, quantities, dates, conditions, and statuses associated with each phase or location. |
| `action_type` | list of unique enum values | Categories defined in [appendix E](#action-types). An empty list (`[]`) indicates that no type could be justified and is accompanied by an issue describing the classification uncertainty. |
| `action_status` | enum | Overall status of the grouped action, using the values in [appendix E](#action-status). Coding across phases and locations follows appendix F. |
| `action_location` | string or null | All stated places or geographic coverage, retaining their associations with phases or quantities where needed. |
| `action_recipient` | string or null | All stated intended populations or affected groups, retaining relevant local or phase-specific distinctions. |
| `action_cost` | string or null | Amounts, currency/units, periods, cost character, and qualifications, with each amount linked in the description to its action, location, or phase. Shared amounts are identified. |
| `action_benefit` | string or null | Outcomes, quantities, affected groups, comparisons, timing, and qualifications, including local or phase-specific differences and whether expected, modelled, or observed. |
| `evidence` | list of evidence objects | Quotations supporting the action and its details. An empty list requires a linked issue. Any remaining source limitation is retained in the completed review record. |

Each evidence object:

| Field | Type | Meaning |
| --- | --- | --- |
| `quote` | string | Exact continuous source passage, preserving wording and punctuation without rewriting or silent omissions. Separate passages are represented by separate objects. |
| `page_numbers` | nonempty list of unique positive integers | Every physical PDF position containing quoted words, starting at 1. A continuous passage may span pages. |

### D. Plan issues

Within `plan_issues`:

| Field | Type | Meaning |
| --- | --- | --- |
| `issues` | list of issue objects | Problems and uncertainties retained for review. The list is `[]` when none are identified. |

Each issue object:

| Field | Type | Meaning |
| --- | --- | --- |
| `issue_id` | string | Stable issue ID retained through revisions and review within its workflow. C IDs are independent of E/E+V. |
| `related_action_id` | string or null | Affected action ID. Null for an omission, a problem affecting the plan or its source, or a removed action. |
| `issue_description` | string | Grouped concerns, including relevant pages and any affected actions not linked directly. |
| `issue_type` | enum or null (optional) | Classification of the concern, using the values in [appendix E](#issue-types). |
| `issue_origin` | enum | Agent that first raised the issue: `extractor` or `verifier` in E/E+V. C uses `worker_1` (Inkling), `worker_2` (DeepSeek), or `coordinator` (GLM). New expert-added review issues use `expert`. Original origins remain unchanged. |
| `issue_status` | enum | `open` when concerns still require attention, or `resolved` when a resolution has been recorded. Model resolutions remain claims for expert assessment. |
| `resolved_by` | enum or null | Agent that resolved the issue, using the same workflow-specific identities as `issue_origin`, or `expert` for a resolution in a dataset-building review draft. Null while open. |
| `resolution` | string or null | Explanation addressing every concern when resolved. Null while open. |

An open issue has null `resolved_by` and `resolution`. A resolved issue records the resolving role and explains how all grouped concerns were addressed. Model verification may reopen an issue while retaining its ID/origin. Plan review preserves model-resolved statuses and resolutions. Expert assessment of V's claimed resolutions is recorded in the assessment. Later expert fixes belong in review drafts from separate dataset-building runs. Independent expert-reference issues are defined in the [reference form](IMPLEMENTATION.MD#expert-reference-dataset-form).

### E. Category definitions

The following tables define the options for `action_type`, `action_status`, and `issue_type` in the JSON fields above.

#### Action types

The four categories describe the mechanisms used by an action. One action may have more than one type.

| Action type | Working definition |
| --- | --- |
| `infrastructural` | Changes to built assets, equipment, or physical services, such as cool roofs or drinking water infrastructure. |
| `institutional` | Policies, governance, planning, financing arrangements, coordination, or formal service and monitoring systems. |
| `behavioral/cultural` | Actions intended to change knowledge, practices, routines, or cultural and social norms, such as outreach on heat safety. |
| `nature-based` | Actions using vegetation, ecosystems, or ecological processes to address heat, such as tree canopy or wetland restoration explicitly linked to heat. |

#### Action status

Status describes what the selected document reports about the grouped action. The default is `unspecified`. Another value requires an explicit statement or unambiguous source evidence of the overall status. The current date does not advance an action's reported status.

| Action status | Working definition |
| --- | --- |
| `planned` | Clearly proposed or committed, with no source evidence that work has begun. |
| `underway` | Clearly reported as in progress or operating. |
| `completed` | The grouped action is explicitly reported as finished. |
| `unspecified` | Default when the overall status is not clearly established, including when only differing phase or location statuses are available. |

#### Issue types

An issue type describes the concern requiring review. Several concerns about the same action are explained together in `issue_description`, with the most relevant type selected when a classification is useful.

| Issue type | Working definition |
| --- | --- |
| `unclear_meaning` | Source wording or context supports more than one interpretation, affecting how an action or detail should be coded. |
| `conflicting_evidence` | Source passages give incompatible accounts of the same action or detail that require reconciliation. |
| `source_issue` | Missing, unreadable, or unreliable source text limits extraction or evidence checking. This includes errors in optical character recognition (OCR) or problems reading tables. |
| `extraction_process_issue` | A problem during extraction, tool use, or application of the coding rules raises concern about the extracted dataset's accuracy or completeness. |
| `no_records_found` | No eligible heat adaptation actions were identified, and review is needed to confirm that finding or investigate possible omissions. |

</details>

### F. Action coding rules

Coding means describing and classifying actions consistently across plans. These rules define how models and experts interpret the source and organize action records.

| Coding question | Coding rule |
| --- | --- |
| Which actions qualify as heat adaptation actions? | Eligible actions are explicitly connected to reducing heat risk or enabling adaptation through their description or a heat-specific heading. General climate, greening, or health measures require this source connection. |
| How should actions be grouped? | Specific actions are identified before repeated mentions are combined. The same action is grouped across neighborhoods, programmes, and phases. One object for tree planting retains all stated locations, quantities, dates, implementers, statuses, costs, benefits, and evidence. Differences in those details alone do not create separate objects. |
| When should actions have separate records? | Actions with different primary tasks or deliverables have separate objects, even within one heading, pathway, or programme. A cooling innovation competition and an ambassador training programme are distinct, as are heat mapping and an awareness campaign. Shared goals, recipients, implementers, or broad action types do not establish one action. Routine implementation steps remain within their action. Borderline cases will be piloted before comparison. |
| How should details and conflicting statements be handled? | Each detail retains its association with the stated location or phase. Repeated totals are counted once. Conflicting source statements are recorded as issues. |
| When should goals be included? | A concrete action retains its stated targets or deadlines. A broad aspiration alone falls outside the action records. |
| How should monitoring and evaluation be recorded? | Concrete heat-related actions, such as operating heat-health surveillance, are actions. The description preserves the source's distinction between monitoring and demonstrated outcomes. |
| How should locations, recipients, and implementers be recorded? | Locations and intended populations use their dedicated fields. Implementers appear in `action`, supported by evidence identifying their responsibility for the action. |
| How should action types be assigned? | Every category supported by the action's described mechanism is recorded. Possible wider effects alone do not justify a type. Multiple types describe aspects of the same action. |
| How should action status be coded? | The default is `unspecified`. Another value requires an explicit statement or unambiguous source evidence of the grouped action's overall status, using appendix E. Presence in a plan or a deadline alone does not establish status. Coding reflects the selected document's account, without inference from the current date. |
| How should differing phase or location statuses be handled? | When the source provides no overall status, `action_status` is `unspecified` and each phase or location status is retained in `action`. A completed pilot or past event alone does not establish the status of a broader grouped action. Mixed reporting alone requires no issue. |
| How should other reported states be handled? | States outside the four values, such as withdrawal, are retained in `action`, with `action_status` set to `unspecified` and the coding limitation identified in an issue. |
| How should costs be recorded? | Amounts retain their original currency or units, periods, qualifications, and whether estimated, allocated, spent, or needed. Each amount retains its association with the relevant phase or location. |
| How should benefits be recorded? | Outcomes retain quantities, affected groups, comparisons, timing, and qualifications, including stated adverse effects and whether expected, modelled, or observed. |
| When should shared budgets or outcomes be attached to an action? | Shared budgets or outcomes are attached when the source establishes an action link. Their scope is retained, and repeated amounts are counted once. General plan-wide statements without an action link fall outside the action dataset. |
| How should missing details be recorded? | Unavailable descriptive fields are represented by `null`, and unstated overall status by `unspecified`. When no action type can be justified, the type list is empty (`[]`) and an issue explains the uncertainty. Missing details alone cannot establish zero cost, no benefit, or absence of an action. |
| How should supporting evidence be recorded? | Exact continuous quotations preserve wording, punctuation, and parenthetical text without rewriting or silent omissions. Every physical PDF page containing quoted words is cited, counted from 1. Separate passages, including nonadjacent headings or footnotes, have separate evidence entries. When continuity across pages is unclear, separate excerpts are used. Together, the evidence supports the action and its recorded details. |

### G. Evaluation measures and calculations

The final comparison uses the manually selected E, linked E+V, and independent C datasets for all ten plans. Quality is assessed after automatic processing and before expert corrections. E+V includes the shared extractor and verifier. C includes its own coordinator and all worker execution.

#### Before expert assessment

| Measure | Calculation | Comparison |
| --- | --- | --- |
| Open issues | Number of issues whose `issue_status` is `open` in each extracted dataset. | Reported for E, E+V, and C. Independently generated C issues are not matched to E IDs. |
| Successful processing runtime | Measured processing duration, in seconds. | E uses extractor duration. E+V adds verifier duration. C uses its complete elapsed duration, without summing overlapping worker durations. |
| Tokens used | Sum of provider-reported input and output tokens across generation calls, with the two components retained. | E uses extractor calls. E+V adds verifier calls. C includes every coordinator and worker call once. |

Runtime covers setup/loading, requests, tools, saving, validation, permitted repairs, and cleanup. C uses its own elapsed duration, counting overlapping work once. Totals cover selected successful runs. Failed/superseded attempts remain history. Failure counts, preparation, human review, and gaps between attempts are outside the reported measures.

#### After expert assessment

Experts manually compare each selected extracted dataset with the frozen expert reference dataset identified in their judgments. Extracted records are grouped by specific action, with split or duplicate records combined and their IDs and all substantive claims retained. Bundled actions are assessed separately. In `extracted_action_review.csv`, `action_group_id` identifies each assessed group and `extracted_action_ids` links its original records. `assessed_action_count` counts actions after grouping. `extracted_record_count` counts the model records. Each reference action receives one score under section 4.

| Measure | Calculation | Interpretation |
| --- | --- | --- |
| Action score percentage | Sum of reference action scores ÷ number of reference actions × 100. | Main quality measure, combining correctness and completeness with partial credit. |
| Unsupported action count | Number of distinct extracted actions judged unsupported or ineligible under the coding rules, alongside the total number of distinct extracted actions. | Counts invented or ineligible actions separately from reference-action scores. Wrong details within a supported action affect its action score. |
| Actions with adequate evidence | Number of extracted actions with adequate evidence ÷ total distinct extracted actions × 100. | Evidence is adequate when it collectively supports all recorded substantive details and every supplied quotation faithfully reproduces the PDF and cites its correct physical pages. Missing evidence and unsupported actions fail this judgment. |
| Expert-confirmed verifier resolutions | Number of initially open E issues with `issue_status` set to `resolved` and `resolved_by` set to `verifier` in E+V that experts judge justifiably resolved, reported as confirmed / claimed resolutions. | Applies only to E+V, which revises E. The count of open issues in E supplies the initial issue total. C's independent issue handling is described in review notes. |

For example, six scores of 1, two of 0.5, and two omissions among ten reference actions yield an action score of 70%. Two additional invented actions would contribute to the unsupported action count. The score distribution is recorded in the manual review.

An action can receive full content credit while its supplied evidence is inadequate, for example when its description is correct but its page citation is wrong. Experts check all supplied evidence, recording one adequacy judgment and explanation per extracted action. The explanation identifies important quotation, citation, or coverage failures.

For issue assessment, only initially open E issues that V marks resolved require a resolution judgment. A claimed resolution is confirmed when source review shows that every grouped concern was addressed. Comparisons use extracted datasets after automatic processing and before expert corrections. Later expert fixes are recorded in dataset-building review drafts. Python citation repairs are logged separately and do not create a model-claimed issue resolution. More open issues can reflect improved detection, so counts are interpreted alongside quality scores and examples.

#### Paired comparisons and reporting conventions

| Report | Rule |
| --- | --- |
| Per-plan results | Counts/denominators and one exact saved calculation are retained per plan. All 30 selected extracted datasets are checked manually against the final settings. |
| Percentages | Equal-weight mean of valid per-plan percentages across the ten-plan sample. |
| Paired changes | E+V minus E and C minus E+V within plans, then mean over eligible pairs. Percentage changes use percentage points. |
| Counts/resources | Labelled totals by workflow. Confirmed/claimed V resolutions use the same contributing plans. |
| Missing values | `null` for pending/unavailable observations. Missing required usage/duration makes its total unavailable. Zero-denominator percentages are not applicable. |

Each measure identifies the plans included and those excluded. If experts have not determined whether an action is supported, measures that depend on that judgment remain pending. Actions absent from the reference are checked against the PDF, and omissions in the reference are documented. Absence from the reference alone does not make an extracted action unsupported. Review notes retain examples of quotation and citation problems, added actions, issues, and C collaboration.
