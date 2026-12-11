"""
analysis/summary_tables.py
──────────────────────────
Final tables for the chest X-ray summaries (run_summaries.py results, prompt sum-v2), for the deck
and the write-up. Writes analysis/results/summaries/tables.json and one CSV per table.

  python -m analysis.summary_tables

- clinical: per model x strategy on the 200 test reports, RadSum23 + phase 2 metrics; GREEN and
  RaTEScore on the first 50 reports (few-shot only: GREEN takes ~20 s per output on a Mac);
  the gold impression scored the same way as a ground-truth row.
- lay: per model x strategy on 30 test reports; ground-truth row: the gold impression.
- tests: paired Wilcoxon few-shot vs zero-shot (clinical, ROUGE-L) and single prompt vs chained (lay).
Gemini is left out: its free tier returned quota / high-demand errors (2 outputs).
"""

import json
from pathlib import Path

import pandas as pd
from scipy.stats import wilcoxon

from analysis.metrics.clinical import corpus_chexbert_f1

OUT = Path(__file__).resolve().parent / "results" / "summaries"
EXCLUDE = {"gemini/3.8flash"}
NAMES = {"cerebras/gptoss": "GPT-OSS 120B", "cerebras/qwen3.8": "Qwen 3.8 27B", "ollama/medgemma:4b": "MedGemma 4B",
         "ollama/qwen3:8b": "Qwen3 8B", "ollama/llama3.1:8b": "Llama 3.1 8B",
         "ground-truth: gold impression": "Gold impression (radiologist)"}
SOURCE = {"cerebras/gptoss": "cloud API", "cerebras/qwen3.8": "cloud API", "ollama/medgemma:4b": "local",
          "ollama/qwen3:8b": "local", "ollama/llama3.1:8b": "local"}

CLIN = ["rouge1_f1", "rouge2_f1", "rougeL_f1", "bertscore_f1", "sim_reference", "sari", "radgraph_f1", "alignscore",
        "key_finding_recall", "flesch_kincaid_grade_level", "flesch_reading_ease", "num_words", "compression"]
LAY = ["alignscore", "key_finding_recall", "rougeL_f1", "bertscore_f1", "sim_reference", "sari",
       "flesch_kincaid_grade_level", "flesch_reading_ease", "dale_chall", "coleman_liau", "num_words", "compression"]


def frame():
    recs = json.loads((OUT / "results.json").read_text())
    green = json.loads((OUT / "radeval_scores.json").read_text()) if (OUT / "radeval_scores.json").exists() else {}
    rows = []
    for r in recs:
        if not r.get("metrics") or r["model"] in EXCLUDE:
            continue
        key = "|".join([r["sample_id"], r["task"], r["model"], r["strategy"]])
        g = green.get(key, {})
        rows.append({"sample_id": r["sample_id"], "task": r["task"], "model": r["model"], "strategy": r["strategy"],
                     **r["metrics"], "green": g.get("green"), "ratescore": g.get("ratescore"),
                     "green_sig_errors": g.get("green_sig_errors")})
    df = pd.DataFrame(rows)
    for c in ("key_finding_recall", "green", "ratescore", "green_sig_errors"):
        df[c] = pd.to_numeric(df[c])
    df["jargon_pct"] = df.has_jargon.astype(float) * 100.0
    return df


def table(d, cols):
    g = d.groupby(["model", "strategy"], sort=False)
    t = g[cols].mean().round(2)
    t.insert(0, "n", g.size())
    t["chexbert_f1"] = g.apply(lambda z: corpus_chexbert_f1(zip(z.chexbert_out, z.chexbert_ref)))
    t = t.reset_index()
    t.insert(1, "name", t.model.map(NAMES).fillna(t.model))
    t.insert(2, "where", t.model.map(SOURCE).fillna("ground truth"))
    return t


def paired(d, metric, a, b):
    x = d[d.strategy == a].set_index("sample_id")[metric]
    y = d[d.strategy == b].set_index("sample_id")[metric]
    p = pd.concat([x, y], axis=1, join="inner").dropna()
    if len(p) < 6 or (p.iloc[:, 0] == p.iloc[:, 1]).all():
        return None
    return {"n": len(p), "diff": round(float((p.iloc[:, 0] - p.iloc[:, 1]).mean()), 2), "p": float(wilcoxon(p.iloc[:, 0], p.iloc[:, 1]).pvalue)}


def main():
    df = frame()
    clin, lay = df[df.task == "clinical_summary"], df[df.task == "lay_summary"]
    out = {"clinical": table(clin, CLIN), "lay": table(lay, LAY + ["jargon_pct"])}
    sub = clin[clin.green.notna()]  # GREEN subset: first 50 reports, few-shot
    ids = set(sub.sample_id)
    gs = clin[clin.sample_id.isin(ids) & (clin.strategy == "few-shot")]
    t = gs.groupby("model", sort=False)[["green", "ratescore", "green_sig_errors", "rougeL_f1", "alignscore"]].mean().round(2)
    t.insert(0, "n", gs.groupby("model", sort=False).green.count())
    t = t.reset_index(); t.insert(1, "name", t.model.map(NAMES))
    out["green_subset"] = t
    tests = []
    for m, d in clin.groupby("model"):
        if m in SOURCE:
            tests.append({"task": "clinical", "model": NAMES[m], "compare": "few-shot vs zero-shot", "metric": "rougeL_f1", **(paired(d, "rougeL_f1", "few-shot", "zero-shot") or {})})
    for m, d in lay.groupby("model"):
        if m in SOURCE:
            for metric in ("alignscore", "num_words", "flesch_kincaid_grade_level"):
                tests.append({"task": "lay", "model": NAMES[m], "compare": "single prompt (few-shot) vs chained", "metric": metric, **(paired(d, metric, "few-shot", "chained") or {})})
    out["tests"] = pd.DataFrame(tests)
    for k, t in out.items():
        t.to_csv(OUT / f"table_{k}.csv", index=False)
    (OUT / "tables.json").write_text(json.dumps({k: t.to_dict(orient="records") for k, t in out.items()}, indent=1))
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    for k, t in out.items():
        print(f"\n=== {k} ===\n{(t.drop(columns=['model']) if 'name' in t else t).to_string(index=False)}")


if __name__ == "__main__":
    main()
