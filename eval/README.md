# Agent Benchmark Evaluation

This folder contains a lightweight benchmark runner for the current multi-Agent
delivery pipeline. It is intended to produce a baseline before adding Memory,
RAG, persistent checkpoints, or async execution.

## Files

- `eval_cases.json`: fixed benchmark cases.
- `run_eval.py`: runs the Agent pipeline directly.
- `metrics.py`: rule-based quality metrics.
- `report.py`: JSON and Markdown report generation.
- `compare_reports.py`: compares baseline and optimized JSON reports.
- `reports/`: generated report output.

## Run A Small Baseline

```powershell
& 'D:/anaconda1/envs/multi_agent_v1/python.exe' eval/run_eval.py --run-name baseline --limit 2
```

## Run The Full Baseline

```powershell
& 'D:/anaconda1/envs/multi_agent_v1/python.exe' eval/run_eval.py --run-name baseline
```

## Compare Baseline And Optimized Reports

```powershell
& 'D:/anaconda1/envs/multi_agent_v1/python.exe' eval/compare_reports.py --baseline eval/reports/baseline.json --optimized eval/reports/optimized.json
```

## Metrics

Markdown reports group summary metrics into five layers:

- Core Metrics: primary quality and optimization targets.
- Memory Metrics: RAG/Memory retrieval and context usage indicators.
- Runtime And Reliability Metrics: checkpoint, async, and observability indicators.
- Diagnostic Metrics: supporting metrics for debugging and interpretation.
- Artifact Richness: generated artifact size and richness indicators.

- `schema_valid_rate`: all core artifacts pass Pydantic schema validation.
- `avg_prd_completeness_score`: PRD required sections are present.
- `avg_tech_design_completeness_score`: technical design required sections are present.
- `avg_prd_tech_coverage_rate`: technical design appears to cover PRD feature modules.
- `avg_api_feature_coverage_rate`: PRD feature modules appear in API endpoint design.
- `avg_db_feature_coverage_rate`: PRD feature modules appear in DB schema design.
- `avg_nfr_coverage_score`: common non-functional dimensions are covered.
- `avg_risk_mitigation_score`: technical risks include mitigation plans.
- `avg_review_score`: average Reviewer Agent score.
- `avg_reflow_count`: average simulated reflow count.
- `success_rate` / `error_rate`: reliability of the run.
- `clarification_rate`: how often Planner required clarification.
- `avg_duration_seconds`: average case runtime.
- `avg_feature_count`, `avg_api_count`, `avg_db_table_count`, `avg_risk_count`: artifact richness indicators.
- `memory_hit_rate`, `avg_memory_hits`, `memory_context_used_rate`: Memory/RAG retrieval metrics.
- `task_submit_latency_ms`, `api_timeout_rate`: async API runtime metrics.
- `checkpoint_recovery_rate`, `resume_success_rate`: checkpoint and resume reliability metrics.
- `node_latency_seconds`, `llm_call_count`: observability metrics.

After Memory/RAG optimization, run the same cases with `--mode optimized` and
compare the generated reports.

Generated report filenames use this format:

```text
{mode}_{run_name}_{case_count}cases_{memory_flag}_{timestamp}.md
```

Example:

```text
baseline_baseline_sample_3cases_nomemory_20260416_161530.md
```

The timestamp uses Beijing time (`Asia/Shanghai`, UTC+8).
