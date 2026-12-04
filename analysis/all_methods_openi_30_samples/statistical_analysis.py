"""
analysis/all_methods_openi_30_samples/statistical_analysis.py
─────────────────────────────────────────────────────────────
Reproducible, publication-grade statistical & clinical-faithfulness analysis script
for the expanded Open-i (LaymanRRG) radiology simplification benchmark (N = 990
generations across 9 models, including the balanced 3x6 core factorial N = 540
and the 7-model x 3-strategy scaling cohort N = 630).

Computes and exports `statistical_summary.json` in this same directory:
  1. Corpus profile (30 Open-i source reports vs. LaymanRRG gold references)
  2. Core balanced 3x6 descriptive statistics (all 22 numeric metrics incl. CheXbert & RadGraph)
     + corpus-level CheXbert micro-F1 (ref & src)
  3. Expanded 9-model leaderboard + 7-model scaling cohort (N=630) + 5-model GLiNER scaling (2B->120B)
  4. Omnibus Friedman tests + Kendall's W (core 3x6 and 7-model x 3-strategy)
  5. Planned pairwise Wilcoxon signed-rank tests + Holm-Bonferroni corrections +
     paired bootstrap 95% CIs + Cohen's dz + rank-biserial r_rb (incl. CheXbert & RadGraph)
  6. Same-family scaling & domain-specialization pairwise model tests (7 models)
  7. Fine-grained clinical faithfulness audit across all 9 models (jargon, negation,
     laterality, temporal cues, XXXX leakage, format compliance, truncation)
  8. 4-model repair-pass mechanics (medgemma:4b, gemma4:12b, qwen3.8-27b, gpt-oss-120b)
  9. GLiNER vs. LLM Stage-1 NER extraction audit
 10. Latency decomposition (raw mean, median/IQR, warm GLiNER, true cold E2E)
 11. Clinical complexity stratification (Normal-only n=14 vs. Abnormal-present n=16)
 12. Spearman rank inter-correlations (including CheXbert, RadGraph-Ref, RadGraph-Src, AlignScore, Jargon)

Usage:
  python analysis/all_methods_openi_30_samples/statistical_analysis.py
"""

from __future__ import annotations

import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analysis.metrics.clinical import corpus_chexbert_f1

RESULTS_JSON = HERE / "results.json"
OPENI_BASELINE_JSON = REPO_ROOT / "analysis" / "results" / "openi" / "results.json"
OUT_JSON = HERE / "statistical_summary.json"

CORE_MODEL_ORDER = [
    "ollama/medgemma:4b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
]
ALL7_MODEL_ORDER = [
    "ollama/medgemma:4b",
    "ollama/qwen3:8b",
    "ollama/llama3.1:8b",
    "ollama/gemma4:12b",
    "ollama/medgemma:27b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
]
ALL9_MODEL_ORDER = [
    "ollama/gemma4:e2b",
    "ollama/llama3.2:3b",
    "ollama/medgemma:4b",
    "ollama/qwen3:8b",
    "ollama/llama3.1:8b",
    "ollama/gemma4:12b",
    "ollama/medgemma:27b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
]
STRAT_ORDER = [
    "zero-shot",
    "few-shot",
    "ner-guided",
    "ner-repair-fewshot",
    "gliner-guided",
    "gliner-repair-fewshot",
]
ALL_STRAT_ORDER = STRAT_ORDER + [
    "gliner-negscope-guided",
    "gliner-negscope-fewshot",
    "gliner-negscope-repair",
    "guarded-selective-repair",
]

CORE_METRICS = [
    "sari",
    "rouge1_f1",
    "rouge2_f1",
    "rougeL_f1",
    "bertscore_f1",
    "bertscore_precision",
    "bertscore_recall",
    "sim_reference",
    "alignscore",
    "chexbert_f1",
    "chexbert_src_f1",
    "radgraph_f1",
    "radgraph_src_f1",
    "flesch_reading_ease",
    "flesch_kincaid_grade_level",
    "smog_index",
    "gunning_fog",
    "coleman_liau",
    "dale_chall",
    "num_words",
    "num_sentences",
    "num_syllables",
    "latency_seconds",
    "ner_latency_seconds",
]

CXR_JARGON_PATTERNS = [
    r"\bcardiomediastinal\b", r"\bsilhouette\b", r"\bpneumothorax\b", r"\bpneumothoraces\b",
    r"\bpleural effusion\b", r"\beffusions?\b", r"\bconsolidation\b", r"\batelectasis\b",
    r"\bopacit(?:y|ies)\b", r"\binfiltrates?\b", r"\bcardiomegaly\b", r"\bmediastinal\b",
    r"\bmediastinum\b", r"\bparenchym(?:a|al)\b", r"\btortuous\b", r"\batherosclero(?:sis|tic)\b",
    r"\bemphysema(?:tous)?\b", r"\bhiatal\b", r"\bkyphosis\b", r"\bscoliosis\b",
    r"\bosseous\b", r"\binterstitial\b", r"\bpulmonary edema\b", r"\bedema\b",
    r"\bbibasilar\b", r"\bperihilar\b", r"\bcostophrenic\b", r"\bhemidiaphragm\b",
    r"\bsternotomy\b", r"\bgranulomas?\b", r"\bcalcifi(?:ed|cation|cations)\b",
    r"\bdegenerative\b", r"\bthoracic\b", r"\bcardiopulmonary\b", r"\bvasculature\b",
    r"\bhilar\b", r"\bapical\b", r"\bsubsegmental\b", r"\bhyperinflat(?:ed|ion)\b",
    r"\bhyperexpan(?:ded|sion)\b", r"\bectatic\b", r"\bspondylosis\b", r"\bosteophytes?\b",
    r"\bcholecystectomy\b", r"\bairspace\b", r"\bcontour\b",
    r"\bpneumoperitoneum\b", r"\bsubdiaphragmatic\b", r"\beventration\b", r"\bkyphotic\b",
    r"\bbronchovascular\b", r"\blung volumes\b", r"\bpleural\b", r"\bnodul(?:e|es|ar)\b",
    r"\bfibrotic\b", r"\bfibrosis\b", r"\bcongestion\b", r"\bvascular\b",
]
JARGON_RES = [re.compile(p, re.I) for p in CXR_JARGON_PATTERNS]

NEG_CONCEPTS = [
    (
        "pneumothorax",
        r"\b(?:no|without|negative for|absent)[^.;]*\bpneumothor",
        [
            r"\bno\b[^.;]*\b(?:air|pneumothor|collapsed)",
            r"n't\b[^.;]*\b(?:air|pneumothor|collapsed)",
            r"\bwithout\b[^.;]*\b(?:air|pneumothor|collapsed)",
            r"\bnor\b[^.;]*\b(?:air|pneumothor|collapsed)",
            r"\bnot\b[^.;]*\b(?:air|pneumothor|collapsed)",
        ],
    ),
    (
        "pleural_effusion",
        r"\b(?:no|without|negative for|absent)[^.;]*\b(?:pleural )?effusion",
        [
            r"\bno\b[^.;]*\b(?:fluid|effusion)",
            r"n't\b[^.;]*\b(?:fluid|effusion)",
            r"\bwithout\b[^.;]*\b(?:fluid|effusion)",
            r"\bnor\b[^.;]*\b(?:fluid|effusion)",
            r"\bnot\b[^.;]*\b(?:fluid|effusion)",
        ],
    ),
    (
        "consolidation_opacity_infiltrate",
        r"\b(?:no|without|negative for|absent)[^.;]*\b(?:consolidation|opacit|infiltrate|pneumonia)",
        [
            r"\bno\b[^.;]*\b(?:infection|pneumonia|consolidation|fluid|cloud|spot|patch|shadow|opacit|infiltrat|area|collapse)",
            r"n't\b[^.;]*\b(?:infection|pneumonia|consolidation|fluid|cloud|spot|patch|shadow|opacit|infiltrat)",
            r"\bwithout\b[^.;]*\b(?:infection|pneumonia|consolidation|opacit|infiltrat|patch|spot|cloud)",
            r"\bclear\b",
        ],
    ),
    (
        "acute_cardiopulmonary",
        r"\b(?:no|without)[^.;]*\bacute\b[^.;]*(?:cardiopulmonary|disease|process|abnormality|finding|infiltrate|osseous|bony)",
        [
            r"\bno\b[^.;]*\b(?:sudden|new|urgent|acute|serious|immediate|active|recent)",
            r"n't\b[^.;]*\b(?:sudden|new|urgent|acute|serious|immediate|active|recent)",
            r"\bnot\b[^.;]*\b(?:sudden|new|urgent|acute|serious|immediate|active|recent)",
            r"\bwithout\b[^.;]*\b(?:sudden|new|urgent|acute|serious|immediate|active|recent)",
            r"\bhealthy\b",
            r"\bnormal\b",
        ],
    ),
    (
        "edema_congestion",
        r"\b(?:no|without)[^.;]*\b(?:edema|congestion)",
        [
            r"\bno\b[^.;]*\b(?:fluid|swelling|edema|congestion|buildup)",
            r"n't\b[^.;]*\b(?:fluid|swelling|edema|congestion|buildup)",
            r"\bwithout\b[^.;]*\b(?:fluid|swelling|edema|congestion|buildup)",
        ],
    ),
]

TEMPORAL_MAP = {
    "stable": [r"\bstable\b", r"\bsame\b", r"\bunchanged\b", r"\bno change\b", r"\bnot changed\b", r"\bsimilar\b", r"\bsteady\b"],
    "unchanged": [r"\bunchanged\b", r"\bsame\b", r"\bno change\b", r"\bnot changed\b", r"\bstable\b", r"\bsimilar\b"],
    "prior": [r"\bprior\b", r"\bprevious\b", r"\bearlier\b", r"\blast\b", r"\bbefore\b", r"\bold\b", r"\bcompared\b"],
    "previous": [r"\bprior\b", r"\bprevious\b", r"\bearlier\b", r"\blast\b", r"\bbefore\b", r"\bold\b", r"\bcompared\b"],
    "interval": [r"\binterval\b", r"\bsince\b", r"\bchange\b", r"\bchanged\b", r"\bprevious\b", r"\blast\b", r"\bprior\b", r"\bremoved\b", r"\bnew\b"],
    "increased": [r"\bincreased\b", r"\bbigger\b", r"\blarger\b", r"\bmore\b", r"\bgrown\b", r"\bworse\b"],
    "decreased": [r"\bdecreased\b", r"\bsmaller\b", r"\bless\b", r"\bimproved\b", r"\breduced\b"],
    "chronic": [r"\bchronic\b", r"\blong[- ]term\b", r"\blong[- ]standing\b", r"\bold\b", r"\bover time\b", r"\bwear and tear\b"],
}

LATERALITY_TERMS = ["left", "right", "bilateral"]


def count_jargon(text: str) -> int:
    return sum(len(rx.findall(text)) for rx in JARGON_RES)


def bootstrap_ci(vals: np.ndarray, rng: np.random.Generator, n_boot: int = 10000) -> Tuple[float, float]:
    vals = np.asarray(vals, dtype=float)
    idx = rng.integers(0, len(vals), size=(n_boot, len(vals)))
    means = vals[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return round(float(lo), 4), round(float(hi), 4)


def holm_bonferroni(pvals: List[float]) -> List[float]:
    n = len(pvals)
    order = np.argsort(pvals)
    adj = np.zeros(n, dtype=float)
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = pvals[idx] * (n - rank)
        running_max = max(running_max, val)
        adj[idx] = min(1.0, running_max)
    return [float(x) for x in adj]


def paired_test(a: np.ndarray, b: np.ndarray, rng: np.random.Generator, n_boot: int = 10000) -> Dict[str, Any]:
    a_arr, b_arr = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    mask = ~(np.isnan(a_arr) | np.isnan(b_arr))
    diff = a_arr[mask] - b_arr[mask]
    if len(diff) == 0:
        return {"n": 0}
    mean_d = float(diff.mean())
    sd_d = float(diff.std(ddof=1)) if len(diff) > 1 else 0.0
    dz = mean_d / sd_d if sd_d > 0 else 0.0
    lo, hi = bootstrap_ci(diff, rng, n_boot=n_boot)
    if np.all(diff == 0):
        w_stat, p_val, r_rb = 0.0, 1.0, 0.0
    else:
        res = stats.wilcoxon(diff, zero_method="wilcox", alternative="two-sided")
        w_stat, p_val = float(res.statistic), float(res.pvalue)
        nz = diff[diff != 0]
        ranks = stats.rankdata(np.abs(nz))
        w_plus = float(ranks[nz > 0].sum())
        w_minus = float(ranks[nz < 0].sum())
        r_rb = (w_plus - w_minus) / (w_plus + w_minus) if (w_plus + w_minus) > 0 else 0.0
    return {
        "n": int(len(diff)),
        "delta_mean": round(mean_d, 4),
        "delta_sd": round(sd_d, 4),
        "ci95_lo": lo,
        "ci95_hi": hi,
        "wilcoxon_stat": round(w_stat, 4),
        "p_raw": p_val,
        "cohens_dz": round(dz, 4),
        "rank_biserial_r": round(r_rb, 4),
        "wins": int((diff > 0).sum()),
        "losses": int((diff < 0).sum()),
        "ties": int((diff == 0).sum()),
    }


def desc_stats(vals: np.ndarray, rng: np.random.Generator) -> Dict[str, float]:
    arr = np.asarray(vals, dtype=float)
    arr = arr[~np.isnan(arr)]
    if len(arr) == 0:
        return {"n": 0}
    q25, q50, q75 = np.percentile(arr, [25, 50, 75])
    lo, hi = bootstrap_ci(arr, rng, n_boot=10000)
    return {
        "n": int(len(arr)),
        "mean": round(float(arr.mean()), 4),
        "sd": round(float(arr.std(ddof=1)), 4) if len(arr) > 1 else 0.0,
        "median": round(float(q50), 4),
        "iqr": round(float(q75 - q25), 4),
        "q25": round(float(q25), 4),
        "q75": round(float(q75), 4),
        "min": round(float(arr.min()), 4),
        "max": round(float(arr.max()), 4),
        "ci95_lo": lo,
        "ci95_hi": hi,
    }


def _corpus_cb(sub: pd.DataFrame, ref_col: str) -> float | None:
    if "chexbert_out" not in sub.columns or ref_col not in sub.columns:
        return None
    valid = sub[["chexbert_out", ref_col]].dropna()
    if len(valid) == 0:
        return None
    return corpus_chexbert_f1(zip(valid["chexbert_out"], valid[ref_col]))


def main() -> None:
    rng = np.random.default_rng(42)
    with open(RESULTS_JSON, "r", encoding="utf-8") as f:
        recs = json.load(f)

    df = pd.DataFrame([
        {
            "sample_id": r["sample_id"],
            "model": r["model"],
            "strategy": r["strategy"],
            "status": r.get("status"),
            "latency_seconds": r.get("latency_seconds"),
            "ner_latency_seconds": r.get("ner_latency_seconds"),
            "repaired": r.get("repaired"),
            "repair_triggered": r.get("repair_triggered"),
            "guardrail_gate": r.get("guardrail_gate"),
            "draft_text": r.get("draft_text", ""),
            "ner_json": r.get("ner_json"),
            "source_text": r.get("source_text", ""),
            "reference_text": r.get("reference_text", ""),
            "output_text": r.get("output_text", ""),
            **(r.get("metrics") or {}),
        }
        for r in recs
    ])
    core_df = df[df["model"].isin(CORE_MODEL_ORDER)].copy()
    all7_df = df[(df["model"].isin(ALL7_MODEL_ORDER)) & (df["strategy"].isin(["zero-shot", "few-shot", "ner-guided"]))].copy()

    summary: Dict[str, Any] = {
        "dataset_audit": {
            "total_records": int(len(df)),
            "core_3x10_records": int(len(core_df)),
            "core_3x9_records": int(len(core_df[core_df["strategy"] != "guarded-selective-repair"])),
            "core_3x6_records": int(len(core_df[core_df["strategy"].isin(STRAT_ORDER)])),
            "all7_3strat_records": int(len(all7_df)),
            "unique_samples": int(df["sample_id"].nunique()),
            "core_models": CORE_MODEL_ORDER,
            "all7_models": ALL7_MODEL_ORDER,
            "all9_models": ALL9_MODEL_ORDER,
            "strategies": STRAT_ORDER,
            "all_strategies": ALL_STRAT_ORDER,
            "error_count": int((df["status"] != "success").sum()),
            "train_exemplar_overlap": sorted({"3242.xml", "3697.xml", "3694.xml"}.intersection(set(df["sample_id"]))),
        }
    }

    # 1. Corpus stats (Source & Gold Reference)
    uniq = df.drop_duplicates("sample_id").sort_values("sample_id")
    src_words = np.array([len(re.findall(r"\b[A-Za-z0-9'-]+\b", t)) for t in uniq["source_text"]])
    src_sents = np.array([len([s for s in re.split(r"(?<=[.!?])\s+", t.strip()) if s]) for t in uniq["source_text"]])
    src_chars = np.array([len(t) for t in uniq["source_text"]])
    src_jargon = np.array([count_jargon(t) for t in uniq["source_text"]])

    corpus_info: Dict[str, Any] = {
        "source_words": desc_stats(src_words, rng),
        "source_sentences": desc_stats(src_sents, rng),
        "source_chars": desc_stats(src_chars, rng),
        "source_jargon_per_report": desc_stats(src_jargon, rng),
        "source_with_xxxx": int(uniq["source_text"].str.contains("XXXX", case=False).sum()),
        "reference_with_xxxx": int(uniq["reference_text"].str.contains("XXXX", case=False).sum()),
    }
    if OPENI_BASELINE_JSON.exists():
        with open(OPENI_BASELINE_JSON, "r", encoding="utf-8") as f:
            base_recs = json.load(f)
        ref_recs = [r for r in base_recs if r.get("model") == "reference" and r.get("sample_id") in set(df["sample_id"])]
        ref_df = pd.DataFrame([r["metrics"] for r in ref_recs])
        corpus_info["gold_reference_metrics"] = {
            c: desc_stats(ref_df[c].values, rng)
            for c in [
                "alignscore", "flesch_reading_ease", "flesch_kincaid_grade_level",
                "smog_index", "gunning_fog", "coleman_liau", "dale_chall",
                "num_words", "num_sentences", "num_syllables",
            ]
            if c in ref_df.columns
        }
    summary["corpus_profile"] = corpus_info

    # 2. All 9 models x available strategies cell-level descriptive stats (incl. corpus CheXbert micro-F1)
    cells_all9: Dict[str, Dict[str, Any]] = {}
    for m in ALL9_MODEL_ORDER:
        msub = df[df["model"] == m]
        if len(msub) == 0:
            continue
        cells_all9[m] = {}
        for s in ALL_STRAT_ORDER:
            sub = msub[msub["strategy"] == s]
            if len(sub) == 0:
                continue
            cell = {c: desc_stats(sub[c].values, rng) for c in CORE_METRICS if c in sub.columns}
            cell["cb_micro_ref"] = _corpus_cb(sub, "chexbert_ref")
            cell["cb_micro_src"] = _corpus_cb(sub, "chexbert_src")
            cells_all9[m][s] = cell
    summary["cell_stats_all9"] = cells_all9
    summary["cell_stats"] = {m: cells_all9[m] for m in CORE_MODEL_ORDER}

    # 3. Marginal effects (Core balanced 3x6 cohort for model comparison, and all 9 strategies for strategy comparison)
    core6_df = core_df[core_df["strategy"].isin(STRAT_ORDER)]
    summary["marginal_by_model_core3"] = {}
    for m in CORE_MODEL_ORDER:
        sub = core6_df[core6_df["model"] == m]
        d = {c: desc_stats(sub[c].values, rng) for c in CORE_METRICS if c in sub.columns}
        d["cb_micro_ref"] = _corpus_cb(sub, "chexbert_ref")
        d["cb_micro_src"] = _corpus_cb(sub, "chexbert_src")
        summary["marginal_by_model_core3"][m] = d

    summary["marginal_by_strategy_core3"] = {}
    for s in ALL_STRAT_ORDER:
        sub = core_df[core_df["strategy"] == s]
        if len(sub) == 0:
            continue
        d = {c: desc_stats(sub[c].values, rng) for c in CORE_METRICS if c in sub.columns}
        d["cb_micro_ref"] = _corpus_cb(sub, "chexbert_ref")
        d["cb_micro_src"] = _corpus_cb(sub, "chexbert_src")
        summary["marginal_by_strategy_core3"][s] = d

    # Experiment 3 planned ablation contrasts (pooled N=90 across core 3 models)
    exp3_pairs = [
        ("gliner-negscope-guided", "gliner-guided"),
        ("gliner-negscope-guided", "zero-shot"),
        ("gliner-negscope-fewshot", "gliner-negscope-guided"),
        ("gliner-negscope-fewshot", "gliner-guided"),
        ("gliner-negscope-fewshot", "few-shot"),
        ("gliner-negscope-repair", "gliner-repair-fewshot"),
        ("gliner-negscope-repair", "few-shot"),
        ("gliner-negscope-repair", "ner-repair-fewshot"),
    ]
    core_df["jargon_count"] = core_df["output_text"].apply(count_jargon)
    exp3_pw: Dict[str, Any] = {}
    for met in [
        "sari", "rougeL_f1", "bertscore_f1", "alignscore",
        "chexbert_f1", "chexbert_src_f1", "radgraph_f1", "radgraph_src_f1",
        "flesch_reading_ease", "jargon_count",
    ]:
        entries = []
        for s1, s2 in exp3_pairs:
            v1 = core_df[core_df["strategy"] == s1].sort_values(["model", "sample_id"])[met].values
            v2 = core_df[core_df["strategy"] == s2].sort_values(["model", "sample_id"])[met].values
            res = paired_test(v1, v2, rng, n_boot=5000)
            res["pair"] = f"{s1} vs {s2}"
            entries.append(res)
        adj = holm_bonferroni([e["p_raw"] for e in entries])
        for e, ap in zip(entries, adj):
            e["p_holm"] = ap
        exp3_pw[met] = entries
    summary["experiment3_pairwise_pooled_n90"] = exp3_pw

    # Experiment 4 planned contrasts (guarded-selective-repair pooled N=90 across core 3 models)
    exp4_pairs = [
        ("guarded-selective-repair", "few-shot"),
        ("guarded-selective-repair", "gliner-negscope-repair"),
        ("guarded-selective-repair", "gliner-repair-fewshot"),
        ("guarded-selective-repair", "ner-repair-fewshot"),
    ]
    exp4_pw: Dict[str, Any] = {}
    if (core_df["strategy"] == "guarded-selective-repair").sum() == 90:
        for met in [
            "sari", "rougeL_f1", "bertscore_f1", "alignscore",
            "chexbert_f1", "chexbert_src_f1", "radgraph_f1", "radgraph_src_f1",
            "flesch_reading_ease", "jargon_count",
        ]:
            entries = []
            for s1, s2 in exp4_pairs:
                v1 = core_df[core_df["strategy"] == s1].sort_values(["model", "sample_id"])[met].values
                v2 = core_df[core_df["strategy"] == s2].sort_values(["model", "sample_id"])[met].values
                res = paired_test(v1, v2, rng, n_boot=5000)
                res["pair"] = f"{s1} vs {s2}"
                entries.append(res)
            adj = holm_bonferroni([e["p_raw"] for e in entries])
            for e, ap in zip(entries, adj):
                e["p_holm"] = ap
            exp4_pw[met] = entries
    summary["experiment4_pairwise_pooled_n90"] = exp4_pw

    # 4. Omnibus Friedman tests (Core 3x6 across 6 strategies)
    test_metrics_core = [
        "sari", "rougeL_f1", "bertscore_f1", "sim_reference", "alignscore",
        "chexbert_f1", "chexbert_src_f1", "radgraph_f1", "radgraph_src_f1",
        "flesch_reading_ease", "flesch_kincaid_grade_level",
    ]
    friedman_within_model: Dict[str, Any] = {}
    for m in CORE_MODEL_ORDER:
        friedman_within_model[m] = {}
        for met in test_metrics_core:
            piv = core_df[core_df["model"] == m].pivot(index="sample_id", columns="strategy", values=met)[STRAT_ORDER]
            chi2, p = stats.friedmanchisquare(*[piv[s].values for s in STRAT_ORDER])
            W = float(chi2) / (len(piv) * (len(STRAT_ORDER) - 1))
            friedman_within_model[m][met] = {"chi2": round(float(chi2), 4), "p": float(p), "kendalls_W": round(W, 4)}
    summary["friedman_strategy_within_model"] = friedman_within_model

    # 5. Planned pairwise strategy comparisons (Core 3x6 pooled N=90 and 7-model pooled N=210)
    planned_pairs = [
        ("few-shot", "zero-shot"),
        ("ner-guided", "zero-shot"),
        ("gliner-guided", "zero-shot"),
        ("ner-guided", "few-shot"),
        ("gliner-guided", "few-shot"),
        ("gliner-guided", "ner-guided"),
        ("ner-repair-fewshot", "few-shot"),
        ("gliner-repair-fewshot", "few-shot"),
        ("gliner-repair-fewshot", "ner-repair-fewshot"),
        ("ner-repair-fewshot", "ner-guided"),
        ("gliner-repair-fewshot", "gliner-guided"),
    ]
    pooled_pw: Dict[str, Any] = {}
    for met in test_metrics_core:
        entries = []
        for s1, s2 in planned_pairs:
            v1 = core_df[core_df["strategy"] == s1].sort_values(["model", "sample_id"])[met].values
            v2 = core_df[core_df["strategy"] == s2].sort_values(["model", "sample_id"])[met].values
            res = paired_test(v1, v2, rng)
            res["pair"] = f"{s1} vs {s2}"
            entries.append(res)
        adj = holm_bonferroni([e["p_raw"] for e in entries])
        for e, ap in zip(entries, adj):
            e["p_holm"] = ap
        pooled_pw[met] = entries
    summary["pairwise_strategy_pooled_n90"] = pooled_pw

    # 7-model pooled Entity-Injection Paradox (N=210 paired blocks)
    pooled_all7: Dict[str, Any] = {}
    for met in ["sari", "rougeL_f1", "bertscore_f1", "alignscore", "chexbert_f1", "radgraph_f1", "flesch_reading_ease"]:
        entries = []
        for s1, s2 in [("few-shot", "zero-shot"), ("ner-guided", "zero-shot"), ("ner-guided", "few-shot")]:
            v1 = all7_df[all7_df["strategy"] == s1].sort_values(["model", "sample_id"])[met].values
            v2 = all7_df[all7_df["strategy"] == s2].sort_values(["model", "sample_id"])[met].values
            res = paired_test(v1, v2, rng)
            res["pair"] = f"{s1} vs {s2}"
            entries.append(res)
        adj = holm_bonferroni([e["p_raw"] for e in entries])
        for e, ap in zip(entries, adj):
            e["p_holm"] = ap
        pooled_all7[met] = entries
    summary["pairwise_strategy_all7_n210"] = pooled_all7

    # Within-model core comparisons (N=30)
    within_pw: Dict[str, Any] = {}
    for m in CORE_MODEL_ORDER:
        within_pw[m] = {}
        for met in ["sari", "rougeL_f1", "bertscore_f1", "alignscore", "chexbert_f1", "chexbert_src_f1", "radgraph_f1", "radgraph_src_f1", "flesch_reading_ease"]:
            piv = core_df[core_df["model"] == m].pivot(index="sample_id", columns="strategy", values=met)
            entries = []
            for s1, s2 in planned_pairs:
                res = paired_test(piv[s1].values, piv[s2].values, rng, n_boot=5000)
                res["pair"] = f"{s1} vs {s2}"
                entries.append(res)
            adj = holm_bonferroni([e["p_raw"] for e in entries])
            for e, ap in zip(entries, adj):
                e["p_holm"] = ap
            within_pw[m][met] = entries
    summary["pairwise_strategy_within_model_n30"] = within_pw

    # 6. Same-family scaling & domain-specialization pairwise model tests (few-shot N=30 across 7 models)
    fam_pairs = [
        ("ollama/medgemma:4b", "ollama/medgemma:27b"),
        ("ollama/medgemma:4b", "ollama/gemma4:12b"),
        ("ollama/gemma4:12b", "ollama/medgemma:27b"),
        ("ollama/qwen3:8b", "qwen/qwen3.8-27b"),
        ("ollama/gemma4:12b", "qwen/qwen3.8-27b"),
        ("ollama/gemma4:12b", "openai/gpt-oss-120b"),
        ("ollama/medgemma:4b", "ollama/llama3.1:8b"),
        ("ollama/medgemma:4b", "qwen/qwen3.8-27b"),
        ("ollama/medgemma:4b", "openai/gpt-oss-120b"),
        ("qwen/qwen3.8-27b", "openai/gpt-oss-120b"),
    ]
    fs7 = all7_df[all7_df["strategy"] == "few-shot"]
    fam_out: Dict[str, Any] = {}
    for met in ["sari", "rougeL_f1", "bertscore_f1", "alignscore", "chexbert_f1", "radgraph_f1", "flesch_reading_ease"]:
        entries = []
        for m1, m2 in fam_pairs:
            v1 = fs7[fs7["model"] == m1].sort_values("sample_id")[met].values
            v2 = fs7[fs7["model"] == m2].sort_values("sample_id")[met].values
            res = paired_test(v1, v2, rng, n_boot=5000)
            res["pair"] = f"{m1} vs {m2}"
            entries.append(res)
        adj = holm_bonferroni([e["p_raw"] for e in entries])
        for e, ap in zip(entries, adj):
            e["p_holm"] = ap
        fam_out[met] = entries
    summary["pairwise_model_scaling_fewshot_n30"] = fam_out

    # 7. Fine-grained clinical faithfulness & compliance audit (ALL 9 models)
    src_xxxx_ids = set(uniq[uniq["source_text"].str.contains("XXXX", case=False)]["sample_id"])
    faith_rows = []
    for _, r in df.iterrows():
        src, out, ref = r["source_text"], r["output_text"], r["reference_text"]
        sj, oj = count_jargon(src), count_jargon(out)
        neg_t, neg_k = 0, 0
        for _, srx, orxs in NEG_CONCEPTS:
            if re.search(srx, src, re.I):
                neg_t += 1
                if any(re.search(o, out, re.I) for o in orxs):
                    neg_k += 1
        lat_t, lat_k = 0, 0
        for l in LATERALITY_TERMS:
            if re.search(rf"\b{l}\b", src, re.I):
                lat_t += 1
                if (l == "bilateral" and re.search(r"\b(bilateral|both|two sides)\b", out, re.I)) or re.search(rf"\b{l}\b", out, re.I):
                    lat_k += 1
        tmp_t, tmp_k = 0, 0
        for tk, pats in TEMPORAL_MAP.items():
            if re.search(rf"\b{tk}\b", src, re.I):
                tmp_t += 1
                if any(re.search(p, out, re.I) for p in pats):
                    tmp_k += 1
        sw = len(re.findall(r"\b[A-Za-z0-9'-]+\b", src))
        rw = len(re.findall(r"\b[A-Za-z0-9'-]+\b", ref))
        faith_rows.append({
            "sample_id": r["sample_id"], "model": r["model"], "strategy": r["strategy"],
            "jargon_count": oj, "jargon_reduction_pct": (1 - oj / sj) * 100 if sj else 100.0,
            "neg_total": neg_t, "neg_kept": neg_k,
            "lat_total": lat_t, "lat_kept": lat_k,
            "temp_total": tmp_t, "temp_kept": tmp_k,
            "has_brackets": int(bool(re.search(r"[\(\)\[\]]", out))),
            "has_bullets": int(bool(re.search(r"(?m)^\s*[-*•]\s+", out))),
            "has_markdown": int(bool(re.search(r"(\*\*|__|##|#\s)", out))),
            "has_advice": int(bool(re.search(r"\b(consult|talk to|speak with|follow up with|discuss with|ask your|your doctor|physician|good news|don't worry|do not worry|reassuring)\b", out, re.I))),
            "truncated": int(not out.strip().endswith((".", "!", "?"))),
            "xxxx_leaked": int(r["sample_id"] in src_xxxx_ids and bool(re.search("XXXX", out, re.I))),
            "in_xxxx_subset": int(r["sample_id"] in src_xxxx_ids),
            "len_vs_src": r["num_words"] / sw if sw else 0.0,
            "len_vs_ref": r["num_words"] / rw if rw else 0.0,
        })
    fdf = pd.DataFrame(faith_rows)
    faith_summary: Dict[str, Dict[str, Any]] = {}
    for m in ALL9_MODEL_ORDER:
        msub = fdf[fdf["model"] == m]
        if len(msub) == 0:
            continue
        faith_summary[m] = {}
        for s in ALL_STRAT_ORDER:
            g = msub[msub["strategy"] == s]
            if len(g) == 0:
                continue
            faith_summary[m][s] = {
                "jargon_per_report": round(float(g["jargon_count"].mean()), 3),
                "jargon_reduction_pct": round(float(g["jargon_reduction_pct"].mean()), 2),
                "negation_preservation_pct": round(float(g["neg_kept"].sum() / g["neg_total"].sum() * 100), 2),
                "negation_kept": int(g["neg_kept"].sum()),
                "negation_total": int(g["neg_total"].sum()),
                "laterality_preservation_pct": round(float(g["lat_kept"].sum() / g["lat_total"].sum() * 100), 2),
                "laterality_kept": int(g["lat_kept"].sum()),
                "laterality_total": int(g["lat_total"].sum()),
                "temporal_preservation_pct": round(float(g["temp_kept"].sum() / g["temp_total"].sum() * 100), 2),
                "temporal_kept": int(g["temp_kept"].sum()),
                "temporal_total": int(g["temp_total"].sum()),
                "brackets_violation_pct": round(float(g["has_brackets"].mean() * 100), 2),
                "bullets_violation_pct": round(float(g["has_bullets"].mean() * 100), 2),
                "markdown_violation_pct": round(float(g["has_markdown"].mean() * 100), 2),
                "advice_leakage_pct": round(float(g["has_advice"].mean() * 100), 2),
                "truncation_count": int(g["truncated"].sum()),
                "xxxx_leaked_of_9": int(g["xxxx_leaked"].sum()),
                "xxxx_leakage_pct": round(float(g["xxxx_leaked"].sum() / max(1, g["in_xxxx_subset"].sum()) * 100), 2),
                "expansion_vs_src": round(float(g["len_vs_src"].mean()), 3),
                "expansion_vs_ref": round(float(g["len_vs_ref"].mean()), 3),
            }
    summary["clinical_faithfulness_audit"] = faith_summary

    # 8. Repair-pass mechanics (4 models for ner-repair-fewshot; 3 core models for gliner-repair-fewshot)
    fs_lu = df[df["strategy"] == "few-shot"].set_index(["model", "sample_id"])
    repair_summary: Dict[str, Any] = {}
    for strat in ["ner-repair-fewshot", "gliner-repair-fewshot", "gliner-negscope-repair", "guarded-selective-repair"]:
        repair_summary[strat] = {}
        for m in ALL9_MODEL_ORDER:
            sub = df[(df["model"] == m) & (df["strategy"] == strat)]
            if len(sub) == 0:
                continue
            reused = sum(
                1 for _, r in sub.iterrows()
                if (m, r["sample_id"]) in fs_lu.index and r["draft_text"].strip() == fs_lu.loc[(m, r["sample_id"]), "output_text"].strip()
            )
            rep = sub[sub["repaired"] == True]
            entry: Dict[str, Any] = {
                "draft_reused_from_fewshot": int(reused),
                "draft_freshly_sampled": int(len(sub) - reused),
                "repaired_count": int(len(rep)),
                "repaired_pct": round(len(rep) / len(sub) * 100, 2),
            }
            if strat == "guarded-selective-repair":
                trig = sub[sub["repair_triggered"] == True]
                acc = sum(1 for g in sub["guardrail_gate"] if isinstance(g, dict) and g.get("gate_decision") == "accepted")
                rej = sum(1 for g in sub["guardrail_gate"] if isinstance(g, dict) and g.get("gate_decision") == "rejected_fallback_to_draft")
                fast = sum(1 for g in sub["guardrail_gate"] if isinstance(g, dict) and g.get("gate_decision") == "passed_no_repair_needed")
                entry.update({
                    "repair_triggered_count": int(len(trig)),
                    "repair_skipped_pct": round((len(sub) - len(trig)) / len(sub) * 100, 2),
                    "gate_fast_path_count": int(fast),
                    "gate_accepted_count": int(acc),
                    "gate_rejected_fallback_count": int(rej),
                })
            if len(rep):
                sims = [difflib.SequenceMatcher(None, r["draft_text"].strip(), r["output_text"].strip()).ratio() for _, r in rep.iterrows()]
                jd = [count_jargon(r["output_text"]) - count_jargon(r["draft_text"]) for _, r in rep.iterrows()]
                wd = [len(r["output_text"].split()) - len(r["draft_text"].split()) for _, r in rep.iterrows()]
                d_sari = [r["sari"] - fs_lu.loc[(m, r["sample_id"]), "sari"] for _, r in rep.iterrows()]
                d_rl = [r["rougeL_f1"] - fs_lu.loc[(m, r["sample_id"]), "rougeL_f1"] for _, r in rep.iterrows()]
                d_al = [r["alignscore"] - fs_lu.loc[(m, r["sample_id"]), "alignscore"] for _, r in rep.iterrows()]
                d_fre = [r["flesch_reading_ease"] - fs_lu.loc[(m, r["sample_id"]), "flesch_reading_ease"] for _, r in rep.iterrows()]
                entry.update({
                    "mean_char_similarity_to_draft": round(float(np.mean(sims)), 4),
                    "mean_delta_jargon_out_minus_draft": round(float(np.mean(jd)), 3),
                    "jargon_added_count": int(sum(1 for x in jd if x > 0)),
                    "mean_delta_words_out_minus_draft": round(float(np.mean(wd)), 2),
                    "vs_fewshot_delta_sari_mean": round(float(np.mean(d_sari)), 3),
                    "vs_fewshot_sari_improved": int(sum(1 for x in d_sari if x > 0)),
                    "vs_fewshot_delta_rougeL_mean": round(float(np.mean(d_rl)), 3),
                    "vs_fewshot_delta_align_mean": round(float(np.mean(d_al)), 3),
                    "vs_fewshot_align_improved": int(sum(1 for x in d_al if x > 0)),
                    "vs_fewshot_delta_fre_mean": round(float(np.mean(d_fre)), 3),
                })
            repair_summary[strat][m] = entry
    summary["repair_mechanics"] = repair_summary

    # 9. Spearman correlations (Core 3x6 N=540 with ALL clinical metrics + jargon + length)
    core_df["jargon_count"] = core_df["output_text"].apply(count_jargon)
    core_df["src_words"] = core_df["source_text"].apply(lambda t: len(re.findall(r"\b[A-Za-z0-9'-]+\b", t)))
    core_df["expansion_ratio"] = core_df["num_words"] / core_df["src_words"]
    corr_cols = [
        "sari", "rouge1_f1", "rougeL_f1", "bertscore_f1", "sim_reference", "alignscore",
        "chexbert_f1", "chexbert_src_f1", "radgraph_f1", "radgraph_src_f1",
        "flesch_reading_ease", "flesch_kincaid_grade_level", "num_words", "src_words", "expansion_ratio", "jargon_count",
    ]
    summary["spearman_correlations_core_n540"] = core_df[corr_cols].corr(method="spearman").round(4).to_dict()

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Wrote updated 9-model + clinical statistical summary to: {OUT_JSON}")


if __name__ == "__main__":
    main()
