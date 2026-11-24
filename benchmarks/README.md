# PII Benchmark Suite — Anonymia Project

This module brings together two evaluation benchmarks for **Anonymia**'s personally identifiable information (PII) detection and anonymization performance:
1. **The Instructor Corpus (68 short documents)**: real ENSAI use cases (emails, forms, CVs, letters, payslips). **Recommended locally** for lightweight models (2B–3B) due to its compact document size (~863 characters per document).
2. **The REDACT Benchmark (FR)**: international state-of-the-art benchmark (*Robust Evaluation of Detection and Anonymization of Critical Text*, EMNLP 2026, arXiv 2606.19881) covering 543 long synthetic documents.

---

## 1. Quick Start: Simplified Unified Command

To run any benchmark with an interactive menu:

```bash
uv run --project backend python -m benchmarks
```

### Interactive Workflow:
1. **Benchmark selection**: `1` for the Instructor Corpus (recommended locally), `2` for REDACT, or `3` for both.
2. **Detection method**: `1` for Regex only (instantaneous), `2` for Regex + NER (local spaCy), `3` for Regex + LLM (sovereign LLM without NER), or `4` for Hybrid (Regex + LLM + NER).
3. **LLM model selection**: the script queries the configured sovereign provider (local Ollama via `http://localhost:11434/v1` or SSP Cloud via `https://llm.lab.sspcloud.fr/api`) to list available models (e.g. `gemma4:e4b`, `qwen3-8-27b`) and displays the currently remembered model.
4. **Automatic persistence in `.env`**: once you select a model, it is automatically written to the `LLM_MODEL` variable in your `.env` file and reused in subsequent runs without re-prompting.

---

## 2. Direct Command-Line Execution (One-liners)

For automated scripts, CI pipelines, or quick non-interactive testing:

```bash
# 1. Evaluate the Instructor Corpus (68 short documents) in Hybrid mode using the model saved in .env:
uv run --project backend python -m benchmarks --benchmark prof --method hybrid

# 2. Evaluate in Regex-only mode (high speed, < 1s):
uv run --project backend python -m benchmarks --benchmark prof --method regex

# 3. Change the LLM model, save it to .env, and run the benchmark:
uv run --project backend python -m benchmarks --benchmark prof --method hybrid --model gemma4:e4b

# 4. Modular Instructor Corpus CLI (checkpointing, automatic resume, multi-model/method comparison):
uv run --project backend python -m benchmarks.prof run --method regex
uv run --project backend python -m benchmarks.prof run --method ner
uv run --project backend python -m benchmarks.prof run --method hybrid --workers 2
uv run --project backend python -m benchmarks.prof list
uv run --project backend python -m benchmarks.prof report

# 5. Evaluate the REDACT benchmark (sample of 40 FR documents):
uv run --project backend python -m benchmarks --benchmark redact --split sample

# 6. Modular REDACT CLI (checkpointing, automatic resume, multi-model/method comparison):
uv run --project backend python -m benchmarks.redact run --split sample --method regex
uv run --project backend python -m benchmarks.redact run --split sample --method ner
uv run --project backend python -m benchmarks.redact run --split full --method hybrid --workers 2
uv run --project backend python -m benchmarks.redact list --split full
uv run --project backend python -m benchmarks.redact report --split full

# 7. Resume / retry only failed documents, or reset a run:
uv run --project backend python -m benchmarks.redact run --split full --method hybrid --retry-failed
uv run --project backend python -m benchmarks.redact run --split full --method hybrid --force

# 8. Recalculate scores without calling the LLM (e.g. after updating redact_mapping.yaml):
uv run --project backend python -m benchmarks.redact score --split full

# 9. Evaluate REDACT using the LLM configuration saved in the frontend UI:
uv run --project backend python -m benchmarks.redact run --split sample --method hybrid --from-ui

# 10. Enable or disable model reasoning (--reasoning-effort: none [default], default, low, medium, high):
uv run --project backend python -m benchmarks.prof run --method hybrid --reasoning-effort default
uv run --project backend python -m benchmarks.redact run --split sample --method hybrid --reasoning-effort default
uv run --project backend python -m benchmarks.redact run --split sample --method hybrid --reasoning-effort none

# 11. Quickly test on a restricted sample (e.g., 2 documents):
uv run --project backend python -m benchmarks.redact run --split sample --method hybrid --limit 2
```

---

## 3. Automated Markdown Reports in `doc/`

Upon benchmark completion, a clean, structured Markdown report is automatically written to the `doc/` directory:

* **[doc/rapport_benchmark_prof.md](../doc/rapport_benchmark_prof.md)**: Report for the Instructor Corpus, including:
  - Overall comparative scores (Precision, Recall, F1, F2).
  - Breakdown by Sensitivity Tier (Tier 1 mandatory, Tier 2, Tier 3).
  - Purity analysis on negative control documents (false positive rate).
  - Resilience against adversarial prompt injection attacks.
* **[doc/rapport_benchmark_redact.md](../doc/rapport_benchmark_redact.md)**: Report for REDACT, including:
  - Multi-model comparison table (Exact, Partial, Fuzzy).
  - Breakdown by PII entity type.
  - Quality/latency trade-off synthesis and hardware sizing recommendations.

Raw, timestamped JSON exports are also archived in `benchmarks/reports/`.

---

## 4. Comparison of the Two Corpora

| Criterion | Instructor Corpus (`prof`) | REDACT Benchmark (`redact`) |
| :--- | :--- | :--- |
| **Number of documents** | 68 real-world documents | 543 synthetic FR documents (sample: 40) |
| **Average document size** | **~863 characters** (69 bytes to 6.3 KB) | ~4,000 to 15,000 characters |
| **Recommended usage** | **Ideal for local inference** (CPU / lightweight GPU) | In-depth evaluation / Server GPU (SSPCloud) |
| **Organization** | 3 Sensitivity Tiers (Tier 1: strict, Tier 2, Tier 3) | 51 REDACT entity categories |
| **Specialized tests** | PII-free documents (purity) + Injection attacks | Standard PII metrics (F1, F2) |
| **Exclusive entity types** | `IBAN`, `NUMERO_ETUDIANT`, `CARTE_IDENTITE`, `PLAQUE_IMMATRICULATION` | Generalist international taxonomy |

---

## 5. Context Window, Reasoning Control, and Model Handling

* To ensure system stability during local or sovereign API execution, the maximum context window is set to **8,192 tokens (8k)** and the per-document timeout is capped at **10 minutes (600s)**.
* **Reasoning control in benchmarks (`--reasoning-effort`)**:
  - In the main application (`LlmClient`), `reasoning_effort` is **not set by default** so models use their full native reasoning for maximum accuracy.
  - In the benchmarks (`benchmarks.redact` and `benchmarks.prof`), `--reasoning-effort` defaults to `none` (disabling thinking tokens for fast benchmarking) and can be set to `default` (native reasoning), `low`, `medium`, or `high` to compare both modes side by side in the generated report.
* If a document exceeds these physical limits (oversized content or prolonged reasoning loop), an explicit warning is reported:
  > *“Truncated response: the document is likely too large for this local model”*
  and the pipeline falls back automatically to degraded mode (Regex / NER) for that specific document without aborting the entire run.

---

## 6. Directory Structure

```text
benchmarks/
├── __main__.py               # Unified CLI & interactive entry point
├── env_helper.py             # Automatic variable persistence in .env
├── markdown_reporter.py      # Markdown report generator in doc/
├── run_prof_benchmark.py     # Instructor Corpus evaluation runner
├── run_redact_benchmark.py   # Legacy REDACT runner (kept for backward compatibility)
├── scorer.py                 # Pivot metric evaluator (Exact, Partial, Fuzzy)
├── prof/                     # Modular Instructor Corpus suite (checkpointing & multi-run comparison)
│   ├── __main__.py           # Subcommands: run, score, report, list
│   └── reporter.py           # Cercles 1-2/3, purity & adversarial multi-run reporter
├── redact/                   # Modular REDACT suite (checkpointing & multi-run comparison)
│   ├── __main__.py           # Subcommands: run, score, report, list
│   ├── store.py              # Incremental JSONL checkpoint store per (split, method, model)
│   ├── runner.py             # Resume-capable execution engine with ETA & workers
│   └── reporter.py           # Decoupled scorer & multi-run comparative Markdown generator
├── adapters/
│   ├── base_adapter.py       # BenchmarkDocument & BenchmarkEntity pivot classes
│   ├── prof_adapter.py       # Instructor Corpus adapter
│   └── redact_adapter.py     # REDACT adapter
├── config/
│   ├── prof_mapping.yaml     # Instructor corpus entity mapping
│   └── redact_mapping.yaml   # REDACT 51-entity mapping
├── tests/                    # Benchmark unit tests
├── results/                  # Incremental REDACT checkpoints & cached scores (ignored by Git)
└── reports/                  # Generated raw JSON reports (ignored by Git)
```
