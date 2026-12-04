# All Methods, Negation-Scoped GLiNER & Deterministic Guardrail Benchmark (`analysis/all_methods_openi_30_samples/`)

Unified benchmark pipeline and publication-grade research package comparing **10 simplification strategies** (6 core + 3 negation-scoped GLiNER ablations + deterministic clinical guardrail) across **9 models (2B–120B)** on [`datasets/radiology_reports/openi_30_samples/openi_30_samples.csv`](../../datasets/radiology_reports/openi_30_samples/openi_30_samples.csv) ($N = 1,350$ complete generations; $0$ errors; $100\%$ scored on SARI, ROUGE, BERTScore, SBERT, AlignScore, CheXbert-Ref/Src, RadGraph-Ref/Src, and Readability).

---

## 1. Supported Methods

### Core 6 Strategies (Default)
| # | Strategy | Description |
|---|---|---|
| 1 | `zero-shot` | Direct CXR simplification using system prompt rules only |
| 2 | `few-shot` | Direct CXR simplification with 3 curated Open-i train exemplars |
| 3 | `ner-guided` | 2-stage LLM NER JSON extraction → entity-constrained CXR simplification |
| 4 | `ner-repair-fewshot` | Few-shot draft → LLM plain-English findings checklist → check & repair pass *(renamed from `ner-repair`)* |
| 5 | `gliner-guided` | 2-stage local GLiNER (`Ihor/gliner-biomed-large-v1.0`) extraction → entity-constrained CXR simplification |
| 6 | `gliner-repair-fewshot` | Few-shot draft → local GLiNER checklist → check & repair pass |

### Experiment 3 Constructive Ablations (Negation-Scoped, Schema-Complete GLiNER)
| # | Strategy | Description |
|---|---|---|
| 7 | `gliner-negscope-guided` | NegEx-style negation-scoped & schema-complete GLiNER (relabels negated abnormal/uncertain spans $\to$ `absent finding`, filters non-numeric measurements, retains absent/device/temporal spans) + anti-jargon Rule 8 + zero-shot Stage 2 |
| 8 | `gliner-negscope-fewshot` | Same negation-scoped, schema-complete GLiNER block + anti-jargon Rule 8 + 3-shot Stage-2 lay exemplars |
| 9 | `gliner-negscope-repair` | Few-shot draft + negation-scoped, schema-complete GLiNER checklist + plain-language-preserving repair prompt (`RADIOLOGY_CXR_PLAIN_REPAIR_SYSTEM_PROMPT`, forbidding jargon reversion) |

### Experiment 4 Deterministic Clinical Guardrail (GLiNER-Free, `0.63 ms` Verifier)
| # | Strategy | Description |
|---|---|---|
| 10 | `guarded-selective-repair` | Few-shot draft $\to$ `clinical_guardrail.py` 8-invariant deterministic verifier (truncation, block duplication, negation, laterality, temporal, numeric measurements, high-severity jargon, `XXXX`/brackets) $\to$ **fast-path skip if 0 deficits (`88.9%` skipped)**, else deficit-targeted plain-language repair (`RADIOLOGY_CXR_GUARDED_REPAIR_SYSTEM_PROMPT`) + **hard deterministic non-regression acceptance gate** |

> **Draft Reuse:** When `few-shot` has already completed for a `(sample_id, model)`, `ner-repair-fewshot`, `gliner-repair-fewshot`, `gliner-negscope-repair`, and `guarded-selective-repair` reuse that saved draft automatically (disable with `--no-reuse-draft`).

---

## 2. Models & Setup

- **Groq Cloud API:** `qwen/qwen3.8-27b` *(default)*, `openai/gpt-oss-120b` (reads `GROQ_API_KEY` from local `.env`, `gliner_ner/.env`, `analysis/.env`, repo `.env`, or process env).
- **Local Ollama:** `ollama/medgemma:4b`, `ollama/medgemma:27b`, `ollama/gemma4:12b`, `ollama/gemma4:e2b`, `ollama/qwen3:8b`, `ollama/llama3.1:8b`, `ollama/llama3.2:3b` (calls `$OLLAMA_URL/api/chat`, default `http://localhost:11434`).
- **Local GLiNER:** `Ihor/gliner-biomed-large-v1.0` (loaded lazily only when a `gliner-*` strategy is requested).
- **Clinical Ontology Scorers:** `f1chexbert` (`chexbert_f1`, `chexbert_src_f1`, corpus micro-F1) + `radgraph` (`radgraph_f1`, `radgraph_src_f1`) + `AlignScore`.

---

## 3. Usage

```bash
# Run core 6 strategies on a model
python -m analysis.all_methods_openi_30_samples.pipeline --models ollama/medgemma:4b

# Run Experiment 3 negation-scoped GLiNER ablations (one variant at a time)
python -m analysis.all_methods_openi_30_samples.pipeline --models ollama/medgemma:4b --strategies gliner-negscope-guided
python -m analysis.all_methods_openi_30_samples.pipeline --models ollama/medgemma:4b --strategies gliner-negscope-fewshot
python -m analysis.all_methods_openi_30_samples.pipeline --models ollama/medgemma:4b --strategies gliner-negscope-repair

# Run Experiment 4 deterministic clinical guardrail + selective targeted repair (GLiNER-free)
python -m analysis.all_methods_openi_30_samples.pipeline --models qwen/qwen3.8-27b --strategies guarded-selective-repair

# Check completion and Clinical(CB+RG) coverage per (model, strategy)
python -m analysis.all_methods_openi_30_samples.pipeline --status

# Backfill missing metrics (AlignScore, CheXbert, RadGraph) without re-running LLMs
python -m analysis.all_methods_openi_30_samples.pipeline --rescore --models ollama/medgemma:4b --strategies few-shot

# Display leaderboard summary & regenerate statistical summary JSON
python -m analysis.all_methods_openi_30_samples.pipeline --summary
python analysis/all_methods_openi_30_samples/statistical_analysis.py
```

---

## 4. Research Documentation Package

- [`RESEARCH_FINDINGS.md`](./RESEARCH_FINDINGS.md) — Publication-grade synthesis of all findings (RQ1–RQ8) and clinical deployment matrix.
- [`METHODOLOGY_AND_EXPERIMENTAL_DESIGN.md`](./METHODOLOGY_AND_EXPERIMENTAL_DESIGN.md) — Task formulation, corpus provenance, 9-model & 10-strategy architecture, evaluation suite, and statistical protocol.
- [`STATISTICAL_ANALYSIS_AND_TABLES.md`](./STATISTICAL_ANALYSIS_AND_TABLES.md) — Complete statistical tables (Friedman, Wilcoxon, Holm-Bonferroni, bootstrap CIs, clinical ontology metrics, Experiments 3 & 4 ablations) + ACL/EMNLP LaTeX tables.
- [`QUALITATIVE_ERROR_ANALYSIS.md`](./QUALITATIVE_ERROR_ANALYSIS.md) — 7-category clinical/NLP error taxonomy, 9-model behavioral profiles, and verbatim case studies (incl. Case Study 8 guardrail verification).
- [`PAPER_OUTLINE_AND_DISCUSSION.md`](./PAPER_OUTLINE_AND_DISCUSSION.md) — Conference paper blueprint, abstract draft, Limitations & Ethics (ACL checklist), and submission roadmap.
- [`clinical_guardrail.py`](./clinical_guardrail.py) — Reusable 8-invariant deterministic clinical verifier & hard non-regression acceptance gate (`0.63 ms/report`).
- [`statistical_analysis.py`](./statistical_analysis.py) & [`statistical_summary.json`](./statistical_summary.json) — Deterministic (`seed=42`) statistical analysis script and machine-readable output.
