"""
analysis/run_summaries.py
─────────────────────────
Chest X-ray summaries on MIMIC-CXR reports from the Hugging Face dataset
tgrex6/mimic-cxr-reports-summarization (columns background, findings, impression):

  clinical_summary : write the impression from background + findings; scored against the gold
                     impression (ROUGE, BERTScore, F1-CheXbert, F1-RadGraph; AlignScore vs findings)
  lay_summary      : plain-English summary for the patient. No lay gold yet, so scored against the
                     findings only (AlignScore, key-finding recall, readability, jargon) and on CheXbert
                     agreement with the gold impression.
                     few-shot / zero-shot = one prompt doing summarisation + simplification;
                     chained = clinical_summary (few-shot) -> phase 2 chest X-ray simplification
                     prompt (few-shot), for comparison with the single prompt.
Prompts: prompts/summary_prompts.py.

Data: the validation split is fetched once from the datasets-server API into
datasets/mimic_cxr_summ/validation.json (not in git: MIMIC-CXR text). The test sample is
drawn from it (seed 42); few-shot examples come from the train split.

Usage:
  python -m analysis.run_summaries                                  # 30 reports, all models, both tasks
  python -m analysis.run_summaries --models cerebras/gptoss --tasks clinical_summary --no-score
  python -m analysis.run_summaries --dry-run                        # print the prompts for one report, write nothing
  python -m analysis.run_summaries --summary | --rescore
"""

import sys
import json
import time
import itertools
import argparse
import importlib
import urllib.request
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.config import MODELS, RESULTS_DIR, DATASETS_DIR
from analysis.prompts import build_prompt, PROMPT_REGISTRY
from analysis.prompts.summary_prompts import PROMPT_VERSION

# Prompt versions: sum-v2 = prompts/summary_prompts.py (registered in builder.py), sum-v3 / sum-v4 = summary_prompts_v3.py / _v4.py
PROMPT_MODULES = {"sum-v2": "analysis.prompts.summary_prompts", "sum-v3": "analysis.prompts.summary_prompts_v3",
                  "sum-v4": "analysis.prompts.summary_prompts_v4"}
V2_FEW_SHOT_STUDY_IDS = {"53549590", "57745168", "50953048"}


def use_prompts(version: str):
    """Point the summary entries of the prompt registry at the chosen prompt version."""
    global PROMPT_VERSION, FEW_SHOT_STUDY_IDS
    mod = importlib.import_module(PROMPT_MODULES[version])
    PROMPT_REGISTRY[("radiology_cxr", "clinical_summary")].update(system=mod.CLINICAL_SUMMARY_SYSTEM_PROMPT, few_shot=mod.CLINICAL_SUMMARY_FEW_SHOT_EXAMPLES)
    PROMPT_REGISTRY[("radiology_cxr", "lay_summary")].update(system=mod.LAY_SUMMARY_SYSTEM_PROMPT, few_shot=mod.LAY_SUMMARY_FEW_SHOT_EXAMPLES)
    PROMPT_VERSION = mod.PROMPT_VERSION
    FEW_SHOT_STUDY_IDS = getattr(mod, "FEW_SHOT_STUDY_IDS", V2_FEW_SHOT_STUDY_IDS)


FEW_SHOT_STUDY_IDS = V2_FEW_SHOT_STUDY_IDS
from analysis.providers import ModelRouter, GenerationResult

HF_DATASET = "tgrex6/mimic-cxr-reports-summarization"
DATA_DIR = DATASETS_DIR / "mimic_cxr_summ"
OUT_DIR = RESULTS_DIR / "summaries"  # --out-dir switches these (e.g. per prompt version or dev runs)
OUT_JSON = OUT_DIR / "results.json"
OUT_CSV = OUT_DIR / "results.csv"
RADEVAL_JSON = OUT_DIR / "radeval_scores.json"


def set_out_dir(name: str):
    global OUT_DIR, OUT_JSON, OUT_CSV, RADEVAL_JSON
    OUT_DIR = RESULTS_DIR / name
    OUT_JSON, OUT_CSV, RADEVAL_JSON = OUT_DIR / "results.json", OUT_DIR / "results.csv", OUT_DIR / "radeval_scores.json"

TASKS = ["clinical_summary", "lay_summary"]
STRATEGIES = ["zero-shot", "few-shot", "chained"]  # chained: lay_summary only

# Phase 2 simplification set (evaluation deck / BioLaySumm 2025); chexbert_f1 is added as corpus micro-F1
PHASE2_METRICS = ["sari", "rouge1_f1", "rouge2_f1", "rougeL_f1", "bertscore_f1", "sim_reference", "alignscore", "radgraph_f1",
                  "flesch_reading_ease", "flesch_kincaid_grade_level", "dale_chall", "coleman_liau"]
CLINICAL_METRICS = PHASE2_METRICS + ["green", "ratescore", "key_finding_recall", "num_words", "compression"]
LAY_METRICS = PHASE2_METRICS + ["key_finding_recall", "num_words", "compression"]

# Ground truth scored like a model output (as the "reference" row in phase 2): the gold impression.
GOLD_IMPRESSION = "ground-truth: gold impression"


# ── Data ──────────────────────────────────────────────────────────────────────

def fetch_split(split: str) -> list:
    """Download a split once through the Hugging Face datasets-server rows API (100 rows per call)."""
    path = DATA_DIR / f"{split}.json"
    if path.exists():
        return json.loads(path.read_text())
    base = f"https://datasets-server.huggingface.co/rows?dataset={HF_DATASET}&config=default&split={split}"
    total = json.load(urllib.request.urlopen(f"{base}&offset=0&length=1", timeout=120))["num_rows_total"]
    rows = []
    for off in range(0, total, 100):
        for attempt in range(6):
            try:
                rows += [r["row"] for r in json.load(urllib.request.urlopen(f"{base}&offset={off}&length=100", timeout=120))["rows"]]
                break
            except Exception as e:  # the API returns occasional 502s
                if attempt == 5:
                    raise
                print(f"  retry {split} offset {off}: {e}")
                time.sleep(5 * (attempt + 1))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows))
    return rows


# Train-split rows used as few-shot examples in summary_prompts.py; never in the dev set.
FEW_SHOT_TRAIN_OFFSETS = {10, 34, 69}


def load_reports(n: int, seed: int, split: str = "validation") -> pd.DataFrame:
    """validation = the test set. dev = rows from the first 500 train rows (minus the few-shot
    examples), for prompt tuning without looking at test results."""
    if split == "dev":
        rows = json.loads((DATA_DIR / "train_sample.json").read_text())
        df = pd.DataFrame([r for i, r in enumerate(rows) if i not in FEW_SHOT_TRAIN_OFFSETS])
    else:
        df = pd.DataFrame(fetch_split("validation"))
    df = df[df.findings.str.strip().astype(bool) & df.impression.str.strip().astype(bool)]
    df = df.sample(n=min(n, len(df)), random_state=seed)
    leaked = FEW_SHOT_STUDY_IDS & set(df.study_id)
    assert not leaked, f"few-shot examples in the {split} sample: {leaked}"
    df["source"] = df.background.str.strip() + "\nFINDINGS: " + df.findings.str.strip()
    return df.rename(columns={"study_id": "sample_id"})[["sample_id", "source", "findings", "impression"]].reset_index(drop=True)


# ── Generation ────────────────────────────────────────────────────────────────

def generate(router, model, task, strategy, src, clinical_draft=None):
    """Returns (GenerationResult, extra fields for the record)."""
    if strategy != "chained":
        system_prompt, user_prompt, _ = build_prompt(task, "radiology_cxr", strategy, src)
        return router.generate(model, system_prompt, user_prompt), {}

    # chained lay summary: few-shot clinical summary, then the phase 2 simplification prompt on it
    latency = 0.0
    if clinical_draft is None:
        sp, up, _ = build_prompt("clinical_summary", "radiology_cxr", "few-shot", src)
        d = router.generate(model, sp, up)
        if d.status != "success":
            return GenerationResult(status="error", error=f"summary stage: {d.error}", provider=d.provider,
                                    model=d.model, latency_seconds=d.latency_seconds), {}
        clinical_draft, latency = d.text, d.latency_seconds
    sp, up, _ = build_prompt("simplification", "radiology_cxr", "few-shot", clinical_draft)
    res = router.generate(model, sp, up)
    res.latency_seconds += latency
    return res, {"clinical_draft": clinical_draft}


# ── Results ───────────────────────────────────────────────────────────────────

def load_results():
    return json.loads(OUT_JSON.read_text()) if OUT_JSON.exists() else []


def save_results(records):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = OUT_JSON.with_suffix(".tmp")
    tmp.write_text(json.dumps(records, indent=2, ensure_ascii=False))
    tmp.replace(OUT_JSON)
    flat = [{**{k: v for k, v in r.items() if k != "metrics"}, **(r.get("metrics") or {})} for r in records]
    pd.DataFrame(flat).to_csv(OUT_CSV, index=False)


def score(rec):
    from analysis.metrics import evaluate_summary  # heavy (torch); imported only when scoring
    return evaluate_summary(rec["findings"], rec["output_text"], rec["reference_text"])


def add_ground_truth_rows(records):
    """Add the gold impression (both tasks) as a pseudo-model row, scored with the same metrics."""
    have = {_key(r) for r in records}
    base = {}
    for r in records:
        if r["status"] == "success" and not r["model"].startswith("ground-truth"):
            base.setdefault((r["sample_id"], r["task"]), r)
    for (sid, task), r in base.items():
        for model, text in [(GOLD_IMPRESSION, r["reference_text"])]:
            if (sid, task, model, "-") not in have:
                records.append({"sample_id": sid, "task": task, "model": model, "strategy": "-", "prompt_version": "-",
                                "status": "success", "source_text": r["source_text"], "findings": r["findings"],
                                "reference_text": r["reference_text"], "output_text": text, "metrics": None})
    return records


def _key(r):
    return r["sample_id"], r["task"], r["model"], r["strategy"]


def load_radeval():
    """GREEN / RaTEScore per output, computed by analysis/radeval_scores.py in its own venv."""
    return json.loads(RADEVAL_JSON.read_text()) if RADEVAL_JSON.exists() else {}


def _wilcoxon(d, metric, a, b):
    """Paired Wilcoxon signed-rank test of strategy a vs b on the same reports; returns (mean diff, p)."""
    from scipy.stats import wilcoxon
    x = d[d.strategy == a].set_index("sample_id")[metric]
    y = d[d.strategy == b].set_index("sample_id")[metric]
    pair = pd.concat([x, y], axis=1, join="inner").dropna()
    if len(pair) < 6 or (pair.iloc[:, 0] == pair.iloc[:, 1]).all():
        return None, None
    return round((pair.iloc[:, 0] - pair.iloc[:, 1]).mean(), 2), wilcoxon(pair.iloc[:, 0], pair.iloc[:, 1]).pvalue


def print_summary(records):
    from analysis.metrics import corpus_chexbert_f1
    radeval = load_radeval()
    rows = [{"sample_id": r["sample_id"], "task": r["task"], "model": r["model"], "strategy": r["strategy"],
             **r["metrics"], **radeval.get("|".join(_key(r)), {})}
            for r in records if r.get("metrics")]
    if not rows:
        print("No scored results yet.")
        return
    df = pd.DataFrame(rows)
    df["key_finding_recall"] = pd.to_numeric(df.key_finding_recall)  # None (no abnormal finding) is skipped by mean()
    groups = ["model", "strategy"]
    for task, d in df.groupby("task"):
        cols = [c for c in (CLINICAL_METRICS if task == "clinical_summary" else LAY_METRICS) if c in d]
        if "has_jargon" in d:
            d = d.assign(jargon_pct=d.has_jargon.astype(float) * 100.0)
            cols.append("jargon_pct")
        table = d.groupby(groups)[cols].mean().round(2)
        table.insert(0, "n", d.groupby(groups).size())
        # corpus micro-F1 over the 14 CheXpert classes vs the gold impression (for lay: does it keep the radiologist's findings)
        table["chexbert_f1"] = d.groupby(groups).apply(lambda g: corpus_chexbert_f1(zip(g.chexbert_out, g.chexbert_ref)))
        print(f"\n=== {task} ===\n" + table.to_string())

        tests = ([("few-shot", "zero-shot", m) for m in ("rougeL_f1", "green", "alignscore")] if task == "clinical_summary" else
                 [(a, b, m) for a, b in (("few-shot", "zero-shot"), ("few-shot", "chained"))
                  for m in ("alignscore", "key_finding_recall", "num_words")])
        lines = []
        for model, dm in d.groupby("model"):
            for a, b, m in tests:
                if m in dm:
                    diff, p = _wilcoxon(dm, m, a, b)
                    if p is not None:
                        lines.append(f"  {model:20s} {a} vs {b:9s} {m:20s} diff={diff:+7.2f}  p={p:.3f}{' *' if p < 0.05 else ''}")
        print("\nPaired Wilcoxon tests (* = p < 0.05):\n" + "\n".join(lines))
    gold = {r["sample_id"]: r["reference_text"] for r in records}
    print(f"\nGold impressions: {len(gold)} reports, median {pd.Series([len(t.split()) for t in gold.values()]).median():.1f} words. "
          "key_finding_recall: % of the findings' abnormal CheXbert labels kept (reports with any).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30, help="Number of reports to run.")
    ap.add_argument("--tasks", nargs="+", default=TASKS, choices=TASKS)
    ap.add_argument("--models", nargs="+", default=MODELS, choices=MODELS)
    ap.add_argument("--strategies", nargs="+", default=STRATEGIES, choices=STRATEGIES)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--split", default="validation", choices=["validation", "dev"], help="dev = train rows, for prompt tuning.")
    ap.add_argument("--out-dir", default="summaries", help="Results folder under analysis/results/.")
    ap.add_argument("--prompts", default="sum-v2", choices=list(PROMPT_MODULES), help="Prompt version.")
    ap.add_argument("--no-score", action="store_true", help="Generate only; score later with --rescore.")
    ap.add_argument("--summary", action="store_true", help="Only print the summary of saved results.")
    ap.add_argument("--rescore", action="store_true", help="Score every saved output (no generation).")
    ap.add_argument("--dry-run", action="store_true", help="Print the prompts for the first report; call no model, write nothing.")
    args = ap.parse_args()
    set_out_dir(args.out_dir)
    use_prompts(args.prompts)

    if args.summary:
        print_summary(load_results())
        return
    if args.rescore:
        records = add_ground_truth_rows(load_results())
        for i, r in enumerate(records):
            if r["status"] == "success":
                r["metrics"] = score(r)
            if i % 50 == 0:
                save_results(records)  # checkpoint: scoring 750 outputs takes a while
                print(f"rescored {i}/{len(records)}", flush=True)
        save_results(records)
        print_summary(records)
        return

    reports = load_reports(args.n, args.seed, args.split)
    combos = [(t, s) for t, s in itertools.product(args.tasks, args.strategies)
              if not (s == "chained" and t != "lay_summary")]
    if args.dry_run:
        row = reports.iloc[0]
        for task, strategy in combos:
            if strategy == "chained":
                sp, up, _ = build_prompt("simplification", "radiology_cxr", "few-shot", "<few-shot clinical summary output>")
                print(f"\n##### lay_summary / chained: step 1 = clinical_summary few-shot; step 2:\n[system]\n{sp}\n\n[user]\n{up}")
                continue
            sp, up, _ = build_prompt(task, "radiology_cxr", strategy, row.source)
            print(f"\n##### {task} / {strategy}\n[system]\n{sp}\n\n[user]\n{up}")
        print(f"\n##### gold impression: {row.impression}")
        return

    records = load_results()
    done = {_key(r) for r in records if r["status"] == "success"}
    records = [r for r in records if _key(r) in done]  # drop failed, retry them
    router = ModelRouter(allow_substitute=False)  # never relabel another model's output
    print(f"{len(reports)} reports × {len(args.models)} models × {len(combos)} task/strategy pairs")

    for row in reports.itertuples():
        for model, (task, strategy) in itertools.product(args.models, combos):
            if (row.sample_id, task, model, strategy) in done:
                continue
            draft = next((r["output_text"] for r in records if r["status"] == "success" and
                          _key(r) == (row.sample_id, "clinical_summary", model, "few-shot")), None) if strategy == "chained" else None
            res, extra = generate(router, model, task, strategy, row.source, clinical_draft=draft)
            rec = {"sample_id": row.sample_id, "task": task, "model": model, "strategy": strategy,
                   "prompt_version": PROMPT_VERSION, "status": res.status, "error": res.error, "provider": res.provider,
                   "actual_model": res.model, "latency_seconds": round(res.latency_seconds, 2),
                   "source_text": row.source, "findings": row.findings, "reference_text": row.impression,
                   "output_text": res.text, "metrics": None, **extra}
            if res.status == "success":
                if not args.no_score:
                    rec["metrics"] = score(rec)
                print(f"✓ {row.sample_id} {task} {model} {strategy} ({res.latency_seconds:.1f}s): {res.text.strip()[:90]!r}")
            else:
                print(f"✗ {row.sample_id} {task} {model} {strategy}: {res.status} — {res.error}")
            records.append(rec)
            save_results(records)  # checkpoint after every trial

    save_results(records)
    if not args.no_score:
        print_summary(records)
    failed = sum(1 for r in records if r["status"] != "success")
    if failed:
        print(f"\n{failed} trials failed (not saved as done; rerun to retry)")
    print(f"\nSaved: {OUT_JSON}\n       {OUT_CSV}")


if __name__ == "__main__":
    main()
