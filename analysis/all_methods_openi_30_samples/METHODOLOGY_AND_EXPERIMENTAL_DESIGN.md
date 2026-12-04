# Methodology & Experimental Design Specification

> Complete task formulation, dataset provenance, 9-model specification, 10-strategy architecture (6 core + 3 Experiment 3 negation-scoped GLiNER ablations + Experiment 4 deterministic clinical guardrail), full BioLaySumm clinical metric suite (`CheXbert F1` + `RadGraph F1`), and statistical protocol implemented in [`pipeline.py`](./pipeline.py), [`clinical_guardrail.py`](./clinical_guardrail.py), [`analysis/prompts/radiology_prompts.py`](../prompts/radiology_prompts.py), [`analysis/metrics/clinical.py`](../metrics/clinical.py), and [`statistical_analysis.py`](./statistical_analysis.py).

---

## 1. Task Formulation

Given a technical diagnostic chest X-ray (CXR) radiology report $x = (s_1, \dots, s_m)$, **patient-oriented radiology report simplification** maps $x \mapsto \hat{y} = f_\theta(x)$ to simultaneously:
1. **Maximize lay readability** ($\text{FKGL} \le 6.0$ per AMA/NIH patient-education standards);
2. **Preserve clinical fidelity**—retaining all normal structures, abnormal findings, negated ("absent") findings without polarity inversion, anatomical laterality (`left`/`right`/`bilateral`), numeric measurements, devices, and temporal comparisons (`stable`, `unchanged`, `interval`, `increased`);
3. **Avoid ungrounded additions** (no fabricated etiologies, follow-up advice, or reassurance absent from $x$); and
4. **Follow plain-prose, sentence-by-sentence formatting** (no headings, bullets, markdown, or explanatory brackets).

---

## 2. Dataset Provenance, Splits & Corpus Profile

- **Benchmark Corpus:** Open-i Indiana University Chest X-Ray Collection (NLMCXR; Demner-Fushman et al., 2016) paired with human-curated lay references from **LaymanRRG** (`openi_lay_pairs.csv`, validation split, `random_state = 42`, $N = 30$ reports; verified **30/30 exact `sample_id` and `(source_text, reference_text)` identity** across all merged sources).
- **Zero Train–Validation Leakage:** All 3 simplification exemplars (`3242.xml`, `3697.xml`, `3694.xml`) and the findings-extraction exemplar (`3242.xml`) come exclusively from the Open-i **train** split (`train_exemplar_overlap = []`).
- **Clinical Complexity Split:** **$14/30$ (46.7%)** normal-only/negative reports and **$16/30$ (53.3%)** abnormal-present reports.
- **Corpus Profile ($N = 30$):**
  - *Source CXR Reports:* $34.93 \pm 14.29$ words (median $33.0$, range $16\text{--}72$), $6.30 \pm 2.05$ sentences, $6.14 \pm 0.71$ chars/word, **$7.97 \pm 3.34$ clinical jargon terms/report**, $9/30$ containing `XXXX` de-identification tokens, $0/30$ containing numeric measurements, $1/30$ (`2072.xml`) containing a duplicated 4-sentence source block.
  - *LaymanRRG Gold References:* $60.53 \pm 21.57$ words ($1.73\times$ lexical expansion), $5.63 \pm 1.65$ sentences, $4.23 \pm 0.16$ chars/word, **$0.13 \pm 0.35$ jargon terms/report**, FRE $83.00 \pm 7.08$, FKGL $4.43 \pm 1.67$, SMOG $8.07$, Gunning Fog $7.30$, CLI $5.76$, Dale-Chall $8.96$, gold AlignScore vs. source $61.32 \pm 16.01$ (min $16.14$), $0/30$ `XXXX` tokens.

---

## 3. Experimental Design: Three Nested Evaluation Cohorts ($N = 1,350$ Generations, $100\%$ Complete)

[`results.json`](./results.json) contains **1,350 complete generations ($0$ errors)** across **9 models** and **10 strategies**, with **100.0% metric coverage across all 25 metrics** (including `AlignScore`, `CB-Ref`, `CB-Src`, `RG-Ref`, `RG-Src`):

| Cohort | Models Included | Strategies Included | Records | Metric Coverage |
|---|---|---|---:|---|
| **Cohort A: Core Balanced $3 \times 10$ Factorial** | `ollama/medgemma:4b` (4B local medical), `qwen/qwen3.8-27b` (27B cloud), `openai/gpt-oss-120b` (120B cloud) | **6 core strategies** (`zero-shot`, `few-shot`, `ner-guided`, `ner-repair-fewshot`, `gliner-guided`, `gliner-repair-fewshot`) **+ 3 Experiment 3 ablations** (`gliner-negscope-guided`, `gliner-negscope-fewshot`, `gliner-negscope-repair`) **+ Experiment 4 guardrail** (`guarded-selective-repair`) | **$900$** | **100% complete** across all 25 metrics |
| **Cohort B: 7-Model Scaling & Domain-Specialization Matrix** | Cohort A (3 models) + `ollama/qwen3:8b`, `ollama/llama3.1:8b`, `ollama/gemma4:12b`, `ollama/medgemma:27b` *(+ `gemma4:12b` `ner-repair-fewshot`)* | Core 3 strategies (`zero-shot`, `few-shot`, `ner-guided`) across all 7 models (+ 4-model `ner-repair-fewshot`) | **$630$** (+30 repair) | **100% complete** across all 25 metrics |
| **Cohort C: 5-Model Edge-to-Cloud GLiNER Scaling (2B → 120B)** | `ollama/gemma4:e2b` (2B), `ollama/llama3.2:3b` (3B) + Cohort A (4B, 27B, 120B) | `gliner-guided` | **$150$** (60 new) | **100% complete** across all 25 metrics |

---

## 4. Ten Simplification Strategies & Experiments 3–4 Constructive Architectures

```mermaid
flowchart LR
    X["Source CXR Report (x)"]

    subgraph Direct["1. Direct Prompting (1 Call)"]
        S1["zero-shot\n(Rules Only)"]
        S2["few-shot\n(Rules + 3 Train Exemplars)"]
    end

    subgraph NaiveNER["2. Naive Entity-Guided & Repair (Baseline)"]
        E1["LLM NER JSON"] --> G1["ner-guided"]
        E2["Raw GLiNER Spans\n(59% neg mislabeled,\n35% dropped)"] --> G2["gliner-guided"]
        E2 --> R2["gliner-repair-fewshot"]
        C1["LLM Plain Findings"] --> R1["ner-repair-fewshot"]
    end

    subgraph NegScope["3. Experiment 3: Negation-Scoped, Schema-Complete GLiNER"]
        E2 --> NS["NegEx Scope Filter +\nNumeric Meas. Filter +\nComplete Schema"]
        NS --> N1["gliner-negscope-guided\n(Zero-Shot + Anti-Jargon Rule 8)"]
        NS --> N2["gliner-negscope-fewshot\n(3-Shot + Anti-Jargon Rule 8)"]
        NS --> N3["gliner-negscope-repair\n(Few-Shot Draft + Plain-Language Repair)"]
    end

    subgraph Guardrail["4. Experiment 4: Deterministic Guardrail (GLiNER-Free)"]
        V["0.63 ms CPU Verifier\n(8 Clinical Invariants)"] --> |"0 deficits (88.9%)"| FP["Fast Path\n(Skip Repair LLM)"]
        V --> |"≥1 deficit (11.1%)"| TR["Deficit-Targeted\nPlain-Language Repair"]
        TR --> AG["Hard Non-Regression\nAcceptance Gate"]
    end

    S2 -. "Draft Reuse" .-> R1
    S2 -. "Draft Reuse" .-> R2
    S2 -. "Draft Reuse" .-> N3
    S2 -. "Draft Reuse" .-> V
    X --> S1
    X --> S2
    X --> E1
    X --> E2
    X --> C1
```

### 4.1 Experiment 3 Negation-Scoped GLiNER Pipeline (`GLiNERExtractor.extract_negscope_json`)

Directly targeting the three empirically diagnosed failure modes of baseline GLiNER:
1. **NegEx-Style Intra-Sentence, Clause-Bounded Negation-Scope Disambiguation (`_is_span_negated`):** Scans the clause preceding each predicted `abnormal finding` / `uncertain finding` span (bounded by `.`, `;`, `\n`, and contrast terminators `but`, `however`, `except`, `whereas`, `otherwise`) for clinical pre-negation triggers (`no`, `without`, `negative for`, `free of`, `neither`, `nor`, `no evidence of`, etc.) and post-negation triggers (`not seen`, `absent`, `ruled out`, `excluded`). Relabels **69/122** negated abnormal/uncertain spans across the 30 reports to `absent finding` with **0 negated leaks** remaining among all 53 kept positive/uncertain spans.
2. **Schema Completion & Spurious-Span Filtering:** Filters pure `XXXX` de-identification spans and **29/29 (100%)** non-numeric false-positive `measurement` spans (requiring `\d`), deduplicates repeated spans, and emits **all clinical slots** (`Normal`, `Present Abnormal`, `Possible/Uncertain`, `Absent [No ...]`, `Numeric Measurements`, `Medical Devices`, `Changes Over Time`).
3. **Anti-Jargon Lay-Translation & Plain-Language-Preserving Repair Prompts:**
   - `gliner-negscope-guided` (zero-shot Stage 2) and `gliner-negscope-fewshot` (3-shot Stage 2) use `RADIOLOGY_CXR_NEGSCOPE_SIMPLIFY_SYSTEM_PROMPT`, instructing the model to express every verified concept in everyday English without copying technical jargon verbatim.
   - `gliner-negscope-repair` uses `RADIOLOGY_CXR_PLAIN_REPAIR_SYSTEM_PROMPT`, explicitly forbidding replacing everyday-English explanations in the few-shot draft with clinical jargon from the source or checklist.

### 4.2 Experiment 4 Deterministic Clinical Guardrail (`clinical_guardrail.py` — `guarded-selective-repair`)

A zero-neural-weight (`0.63 ms/report` on CPU), model-agnostic selective repair architecture:
1. **8-Invariant Deterministic Verifier (`verify_draft`):** Audits each `few-shot` draft against the source report for: (i) truncation / incomplete sentences, (ii) verbatim multi-sentence block duplication, (iii) critical ruled-out clinical concept omissions (`missing_negation`), (iv) anatomical laterality drops (`left`/`right`/`bilateral`), (v) comparative/temporal cue omissions (disambiguated from static imaging modifiers like *"increased opacity"*), (vi) numeric measurement preservation (`mm`, `cm`, `mL`, `%`, `mg`, etc., for generalization to CT/MRI/discharge scaling), (vii) high-severity residual technical jargon, and (viii) `XXXX` redaction leakage, parenthetical brackets, markdown/bullets, and medical advice.
2. **Selective Fast Path & Deficit-Targeted Repair:** Drafts with `0` flagged deficits skip Stage-3 LLM inference completely (`80/90 = 88.9%` skipped). Only flagged drafts (`10/90`) invoke `RADIOLOGY_CXR_GUARDED_REPAIR_SYSTEM_PROMPT` with the exact numbered deficit list and explicit plain-language + `XXXX` redaction-safety rules.
3. **Hard Deterministic Non-Regression Acceptance Gate (`evaluate_repair_candidate`):** Rejects any repaired candidate and deterministically falls back to the original draft if it truncates, increases negation/laterality/measurement omissions, increases total clinical jargon, drops readability by $> 10$ FRE points, or fails to strictly reduce total violation severity.

---

## 5. Model Roster (9 Models Spanning $60\times$ Scale: 2B → 120B) & Decoding Settings

| Model ID | Scale | Family & Domain | Serving | Strategies Evaluated ($N=30$/each) |
|---|---:|---|---|---|
| `ollama/gemma4:e2b` | 2B | Gemma-4 Edge | Local Ollama | `gliner-guided` |
| `ollama/llama3.2:3b` | 3B | Llama-3.2 Edge | Local Ollama | `gliner-guided` |
| `ollama/medgemma:4b` | 4B | **MedGemma Medical** | Local Ollama | **All 10 strategies** (6 core + 3 Exp 3 + Exp 4) |
| `ollama/qwen3:8b` | 8B | Qwen-3 General | Local Ollama | `zero-shot`, `few-shot`, `ner-guided` |
| `ollama/llama3.1:8b` | 8B | Llama-3.1 General | Local Ollama | `zero-shot`, `few-shot`, `ner-guided` |
| `ollama/gemma4:12b` | 12B | Gemma-4 General | Local Ollama | `zero-shot`, `few-shot`, `ner-guided`, `ner-repair-fewshot` |
| `ollama/medgemma:27b` | 27B | **MedGemma Medical** | Local Ollama | `zero-shot`, `few-shot`, `ner-guided` |
| `qwen/qwen3.8-27b` | 27B | Qwen-3.8 Reasoning | Cloud (Groq) | **All 10 strategies** (6 core + 3 Exp 3 + Exp 4) |
| `openai/gpt-oss-120b` | 120B | GPT-OSS Reasoning | Cloud (Groq) | **All 10 strategies** (6 core + 3 Exp 3 + Exp 4) |
| `Ihor/gliner-biomed-large-v1.0` | ~340M | Biomedical Span NER | Local PyTorch | Stage-1 extractor ($\tau=0.4$, 8 CXR labels) |

*Hyperparameters:* `temperature=0.2` (simplification/repair), `0.1` (Stage-1 LLM NER); Ollama `num_predict=4096, num_ctx=8192, think=False`; Groq `max_tokens=2048` (`qwen3.8-27b`, `reasoning_format="hidden"`) and `4096` (`gpt-oss-120b`).

---

## 6. Evaluation Suite (25 Metrics) & Statistical Protocol

- **Quality & Semantic Overlap:** SARI (`easse==0.2.4`), ROUGE-1/2/L F1 (`rouge-score==0.1.2`), BERTScore P/R/F1 (`bert-score==0.3.13`, `roberta-large`), SBERT Cosine (`all-MiniLM-L6-v2`).
- **Source NLI Factuality:** AlignScore (`AlignScore-base.ckpt`, `roberta-base`, `nli_sp`).
- **BioLaySumm Clinical Ontology Metrics (100% Complete Across All 1,350 Records):** CheXbert 14-class F1 (`f1chexbert==0.0.2`, per-sample & corpus micro-F1 vs. **both** gold lay reference `CB-Ref` and technical source `CB-Src`) and RadGraph partial F1 (`radgraph==0.1.18`, vs. **both** reference `RG-Ref` and source `RG-Src`).
- **Readability & Programmatic Clinical Safety Audits:** `textstat==0.7.13` (FRE, FKGL, SMOG, Fog, CLI, Dale-Chall), 58-term CXR jargon reduction, 92-instance negation preservation, 15-instance laterality, 14-instance temporal cues, `XXXX` leakage, format violations, truncations, and exact draft-vs.-output edit diffs.
- **Statistical Protocol (`seed=42`, `scipy==1.17.1`):** Non-parametric repeated-measures Friedman $\chi^2$ + Kendall's $W$, two-sided Wilcoxon signed-rank tests with Holm-Bonferroni correction across planned contrasts, 10,000-resample percentile bootstrap 95% CIs, paired Cohen's $d_z$, matched-pairs rank-biserial $r_{rb}$, and Spearman rank correlations ($\rho$).
