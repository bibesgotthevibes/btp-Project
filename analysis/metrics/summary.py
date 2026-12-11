"""
analysis/metrics/summary.py
───────────────────────────
Metrics for the chest X-ray summaries (run_summaries.py). Both tasks get the full phase 2
simplification set (evaluate_generation: the BioLaySumm 2025 set used in the evaluation deck), with
the report FINDINGS as source and the gold impression as reference:
- Relevance: SARI, ROUGE-1/2/L, BERTScore, SIM (vs the gold impression)
- Readability: FKGL, FRE, Dale-Chall, Coleman-Liau (plus SMOG, Gunning Fog)
- Factuality: AlignScore vs the findings (nothing invented)
- Clinical: F1-CheXbert (corpus micro-F1 in the summary table) and F1-RadGraph vs the gold impression
plus, for summaries:
- key_finding_recall: share of the findings' abnormal CheXbert labels also positive in the summary
  (concept level, so lay wording counts). None when the findings have no abnormal label.
- num_words and compression (summary words / findings words)
- has_jargon (lay summary): a clinical term left in the text
GREEN and RaTEScore (clinical summary) come from analysis/radeval_scores.py (own venv) and are
merged in the summary table.

Caveats: SARI is a simplification metric (secondary for summaries). For the lay summary the only
gold is the clinical impression, so overlap scores there measure content agreement and are lowered by
lay wording.
"""

import re
from typing import Dict, Any

from .evaluator import evaluate_generation
from .readability import tokenize_words
from .clinical import chexbert_positives

# Clinical terms a lay summary should not contain (checked as word prefixes).
LAY_JARGON = re.compile(
    r"\b(effusion|pneumothora|opacit|consolidat|atelecta|cardiomegal|edema|oedema|carina|silhouette|"
    r"mediastin|hilar|hila\b|interstitial|bibasilar|perihilar|retrocardiac|parenchym|costophrenic|"
    r"pleural|infiltrat|granulom|osseous|SVC\b|PICC|endotracheal|enteric|catheter|ET tube|NG tube|"
    r"pulmonary|cardiopulmonary|hemidiaphragm|vascular congestion|cephalization)", re.I)


def abnormal_labels(text: str) -> set:
    """CheXbert positive labels except 'No Finding' (Support Devices counts: devices are key findings)."""
    return set(chexbert_positives(text)) - {"No Finding"}


def summary_extras(findings: str, summary: str) -> Dict[str, Any]:
    src, out = abnormal_labels(findings), abnormal_labels(summary)
    n_out, n_src = len(tokenize_words(summary)), len(tokenize_words(findings)) or 1
    return {
        "num_words": n_out,
        "compression": round(n_out / n_src, 3),
        "key_finding_recall": round(100.0 * len(src & out) / len(src), 2) if src else None,
        "has_jargon": bool(LAY_JARGON.search(summary)),
    }


def evaluate_summary(findings: str, summary: str, reference: str) -> Dict[str, Any]:
    scores = evaluate_generation(findings, summary, reference_text=reference)  # phase 2 metric set
    scores.update(summary_extras(findings, summary))
    return scores


if __name__ == "__main__":
    f = "Small left pleural effusion. Heart is enlarged. No pneumothorax."
    good = "There is a little fluid around the left lung, and the heart is enlarged."
    bad = "The lungs look healthy. There is air outside the lung."
    g, b = summary_extras(f, good), summary_extras(f, bad)
    assert g["key_finding_recall"] == 100.0 and b["key_finding_recall"] < 100.0, (g, b)
    assert LAY_JARGON.search("small pleural effusion") and not g["has_jargon"]
    print("summary metrics self-check passed", g, b)
