"""Concise BTP deck: chest X-ray summaries for doctors and patients. Style follows the evaluation deck
(Cambria titles, Calibri body, dark teal title slide, teal/coral callout cards, dark table headers).

Needs analysis/results/summaries/tables.json (python -m analysis.summary_tables) and python-pptx:
  .venv/bin/python docs/build_phase3_deck.py . docs/BTP_Phase3_Summaries.pptx
"""
import json, sys, re
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

ROOT = Path(sys.argv[1]); OUT = Path(sys.argv[2])
RES = ROOT / "analysis" / "results" / "summaries"
T = json.loads((RES / "tables.json").read_text())
sys.path.insert(0, str(ROOT))
from analysis.prompts import summary_prompts as SP  # final prompts (sum-v2)

C = dict(navy="0B3A4A", title="123F4D", teal="0E7C7B", teal_l="E3F1F0", coral="C8553D", coral_l="FBEAE5",
         slate="5C6B7A", grey="8D99AE", line="D5DCE2", head="153B4D", band="EEF3F5", white="FFFFFF", text="1F2D36",
         gold="B7791F", gold_l="FBF3E4")
rgb = lambda h: RGBColor.from_string(h)
HF, BF = "Cambria", "Calibri"

prs = Presentation(); prs.slide_width, prs.slide_height = Inches(10), Inches(5.625)
BLANK = prs.slide_layouts[6]
FOOT = "Lay language conversion  ·  BTP evaluation"
state = {"n": 0}


def box(s, x, y, w, h, fill=None, line=None, shape=MSO_SHAPE.RECTANGLE, name=None):
    sh = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE: sh.adjustments[0] = 0.06
    if fill: sh.fill.solid(); sh.fill.fore_color.rgb = rgb(fill)
    else: sh.fill.background()
    if line: sh.line.color.rgb = rgb(line); sh.line.width = Pt(0.75)
    else: sh.line.fill.background()
    sh.shadow.inherit = False
    if name: sh.name = name
    return sh


def text(s, x, y, w, h, runs, size=12, color="text", font=BF, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         margin=0.04, spacing=None, name=None):
    """runs: str, or list of paragraphs; a paragraph is str or list of (text, {bold, color, size, italic})."""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name: tb.name = name
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"): setattr(tf, f"margin_{side}", Inches(margin))
    paras = runs if isinstance(runs, list) else [runs]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        if spacing: para.space_after = Pt(spacing)
        for t, o in ([(p, {})] if isinstance(p, str) else p):
            r = para.add_run(); r.text = t
            f = r.font; f.name = o.get("font", font); f.size = Pt(o.get("size", size)); f.bold = o.get("bold", bold)
            f.italic = o.get("italic", False); f.color.rgb = rgb(C.get(o.get("color", color), o.get("color", color)))
    return tb


def slide(title, dark=False):
    s = prs.slides.add_slide(BLANK); state["n"] += 1
    if dark:
        box(s, 0, 0, 10, 5.625, fill=C["navy"])
        return s
    text(s, 0.5, 0.28, 9, 0.6, title, size=28, color="title", font=HF, name="Title")
    text(s, 0.5, 5.2, 6, 0.3, FOOT, size=9, color="grey")
    text(s, 9.0, 5.2, 0.5, 0.3, str(state["n"]), size=9, color="grey", align=PP_ALIGN.RIGHT)
    return s


def card(s, x, y, w, h, big, small, tone="teal"):
    box(s, x, y, w, h, fill=C[tone + "_l"], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 0.15, y + 0.1, w - 0.3, 0.55, big, size=24, color=tone, font=HF)
    text(s, x + 0.15, y + 0.62, w - 0.3, h - 0.7, small, size=11, color="text")


def note(s, y, runs, tone="teal", h=0.5):
    box(s, 0.5, y, 9, h, fill=C[tone + "_l"], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, 0.65, y + 0.04, 8.7, h - 0.08, runs, size=11, anchor=MSO_ANCHOR.MIDDLE)


def grid(s, x, y, w, rows, widths, size=10, head_fill="head", row_h=0.27, bold_rows=(), tint_rows=(), align_from=1):
    tbl = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(row_h * len(rows))).table
    for j, cw in enumerate(widths): tbl.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            cell = tbl.cell(i, j); cell.margin_left = cell.margin_right = Inches(0.05)
            cell.margin_top = cell.margin_bottom = Inches(0.02); cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(C[head_fill] if i == 0 else (C["teal_l"] if i in tint_rows else (C["white"] if i % 2 else C["band"])))
            tf = cell.text_frame; tf.word_wrap = True; p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j < align_from else PP_ALIGN.CENTER
            r = p.add_run(); r.text = str(val); f = r.font; f.name = BF; f.size = Pt(size)
            f.bold = i == 0 or i in bold_rows; f.color.rgb = rgb(C["white"] if i == 0 else C["text"])
    return tbl


fmt = lambda v, d=1: "–" if v is None or (isinstance(v, float) and v != v) else f"{v:.{d}f}"

B = {"bold": True, "color": "teal"}
RESULT_NOTE_CLIN = [[("Few-shot beats zero-shot for every model ", B), ("(+1.6 to +13.0 ROUGE-L, all p < 0.01). ", {})],
                    [("Best: MedGemma 4B ", B), ("— the smallest, medical, local model — top on ROUGE, RadGraph, CheXbert and GREEN. ", {}),
                     ("Models stick to the written findings at least as closely as the radiologist (AlignScore 56–68 vs 53), who also adds their own interpretation.", {})]]
RESULT_NOTE_LAY = [[("Easy to read: ", B), ("every patient summary reads at school grade 3–7, while the radiologist's text needs grade 18. ", {})],
                   [("Two steps read easier ", B), ("than one prompt for every model (p < 0.05), with no loss of accuracy.", {})]]

# ── 1. Title ──────────────────────────────────────────────────────────────────
s = slide("", dark=True)
text(s, 0.6, 1.55, 7.2, 1.5, "Lay Language Conversion of Medical Reports", size=36, color="white", font=HF)
text(s, 0.6, 2.95, 8, 0.4, "Summarising chest X-ray reports for doctors and patients", size=16, color="white", bold=True)
text(s, 0.6, 3.4, 8.6, 0.4, "BTP Team 4:  Sanyam Agrawal  ·  Bibek Dhody  ·  Arnav Deshmukh  ·  Raghav Grover", size=13, color="white")
text(s, 0.6, 3.8, 4, 0.4, "October 2026", size=13, color="grey")

# ── 4. The two tasks ──────────────────────────────────────────────────────────
s = slide("Two summaries of the same report")
rows = [["", "Summary (for the doctor)", "Simplified summary (for the patient)"],
        ["What it is", "The radiologist's conclusion (IMPRESSION)", "The same message in everyday words"],
        ["Language", "Standard radiology terms", "No medical terms, about 6th-grade reading level"],
        ["Length", "1 to 3 short sentences", "1 to 4 short sentences"],
        ["Keeps", "Answer to the clinical question, new or significant findings, tube positions, recommendations", "Same content as the doctor's summary"],
        ["Drops", "Technique, normal structures, minor or old findings", "Same, and all jargon"],
        ["Correct answer to compare with", "Yes: the real radiologist impression", "None exists: a doctor needs to verify ours"]]
grid(s, 0.5, 1.1, 9, rows, [2.1, 3.45, 3.45], size=11, row_h=0.42, align_from=9)

# ── 5. Data and models ────────────────────────────────────────────────────────
s = slide("Data and models")
card(s, 0.5, 1.1, 2.1, 1.4, "200", "test reports for the doctor summary (MIMIC-CXR)")
card(s, 2.75, 1.1, 2.1, 1.4, "30", "test reports for the patient summary")
card(s, 0.5, 2.65, 2.1, 1.4, "30", "separate practice reports, only for improving prompts", "coral")
card(s, 2.75, 2.65, 2.1, 1.4, "12 words", "average length of the radiologist's conclusion (middle value: 9)", "coral")
rows = [["Model", "Size", "Runs"], ["GPT-OSS 120B", "very large", "cloud API (Cerebras / Groq)"], ["Qwen 3.8 27B", "large", "cloud API (Cerebras / Groq)"],
        ["MedGemma 4B", "small, medical", "local (laptop, Ollama)"], ["Qwen3 8B", "small", "local (laptop, Ollama)"], ["Llama 3.1 8B", "small", "local (laptop, Ollama)"]]
grid(s, 5.1, 1.1, 4.4, rows, [1.45, 1.05, 1.9], size=10.5, row_h=0.36, align_from=9)
note(s, 4.4, [[("Data: ", {"bold": True, "color": "teal"}), ("MIMIC-CXR reports with the radiologist's impression (Hugging Face copy). Indication + findings go in; the impression is the gold answer.", {})]], h=0.6)

# ── 6. How we ask the models ──────────────────────────────────────────────────
s = slide("How we ask the models")
steps = [("Zero-shot", "Instructions only", "grey"), ("Few-shot", "Instructions + 3 worked examples from training reports", "teal")]
for i, (h, b, tone) in enumerate(steps):
    x = 0.5 + i * 2.35
    box(s, x, 1.15, 2.2, 1.45, fill=C.get(tone + "_l", "EEF1F4"), shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 0.15, 1.25, 1.9, 0.4, h, size=16, color=tone if tone != "grey" else "slate", font=HF)
    text(s, x + 0.15, 1.7, 1.9, 0.85, b, size=11)
box(s, 5.3, 1.15, 4.2, 1.45, fill=C["coral_l"], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
text(s, 5.45, 1.25, 3.9, 0.4, "Patient summary: 1 call or 2?", size=16, color="coral", font=HF)
text(s, 5.45, 1.7, 3.9, 0.85, [[("Single prompt: ", {"bold": True}), ("summarise and simplify at once", {})],
                               [("Chained (2 calls): ", {"bold": True}), ("doctor summary first, then our earlier simplification prompt", {})]], size=11)
flow = ["Report\n(indication + findings)", "Model + prompt", "Summary", "Score against the\nradiologist impression"]
for i, f in enumerate(flow):
    x = 0.5 + i * 2.3
    box(s, x, 3.05, 1.95, 0.85, fill=C["band"], line=C["line"], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x, 3.05, 1.95, 0.85, f, size=11, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, bold=i in (0, 3))
    if i < 3: text(s, x + 1.95, 3.2, 0.35, 0.5, "→", size=20, color="teal", align=PP_ALIGN.CENTER)
note(s, 4.3, [[("Every output is saved with the exact model ID and prompt version; ", {}), ("examples come from training reports only", {"bold": True}), (", never from the test set.", {})]])


# ── 7–8. Prompts (verbatim) ───────────────────────────────────────────────────
def prompt_slide(title, system, example_out, label, size=8.5, extra=None):
    s = slide(title)
    box(s, 0.5, 1.05, 6.0, 4.0, fill=C["band"], line=C["line"], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, 0.65, 1.1, 5.7, 0.3, "System prompt (verbatim)", size=10, bold=True, color="teal")
    lines = [l for l in system.split("\n") if l.strip()]
    text(s, 0.65, 1.38, 5.7, 3.65, lines, size=size, spacing=1.5 if size < 10 else 1.5)
    box(s, 6.7, 1.05, 2.8, 4.0, fill=C["teal_l"], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, 6.85, 1.15, 2.5, 0.3, "Plus 3 worked examples", size=12, bold=True, color="teal")
    text(s, 6.85, 1.5, 2.5, 3.5, [[("Normal report, one with tubes and lines, one with new findings.", {})], "",
                                   [("Example answer (" + label + "):", {"bold": True})], [(example_out, {"italic": True})]] + (extra or []), size=10.5, spacing=3)
    return s


prompt_slide("Prompt: doctor summary", SP.CLINICAL_SUMMARY_SYSTEM_PROMPT, SP.CLINICAL_SUMMARY_FEW_SHOT_EXAMPLES[2]["output"], "new findings", size=10)
prompt_slide("Prompt: patient summary (single prompt)", SP.LAY_SUMMARY_SYSTEM_PROMPT, SP.LAY_SUMMARY_FEW_SHOT_EXAMPLES[2]["output"], "same report",
             extra=["", [("2-step chain instead: ", {"bold": True}), ("doctor summary first, then our unchanged earlier simplification prompt.", {})]])

# ── Prompt: 2-step chain ───────────────────────────────────────────────────────
from analysis.prompts.radiology_prompts import RADIOLOGY_CXR_SIMPLIFY_SYSTEM_PROMPT
s = slide("Prompt: patient summary (2-step chain)")
for i, (h, b, tone) in enumerate([("Step 1", "Doctor summary prompt (previous slides), few-shot", "teal"),
                                  ("Step 2", "Our earlier simplification prompt (below), few-shot, applied to the step 1 summary", "coral")]):
    x = 0.5 + i * 4.6
    box(s, x, 1.0, 4.4, 0.75, fill=C[tone + "_l"], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 0.15, 1.04, 4.1, 0.67, [[(h + ": ", {"bold": True, "color": tone}), (b, {})]], size=11.5, anchor=MSO_ANCHOR.MIDDLE)
text(s, 4.62, 1.13, 0.4, 0.5, "→", size=20, color="teal", align=PP_ALIGN.CENTER)
box(s, 0.5, 1.95, 9, 3.1, fill=C["band"], line=C["line"], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
text(s, 0.65, 2.0, 8.7, 0.3, "Step 2 system prompt (verbatim, unchanged from our earlier simplification work)", size=10, bold=True, color="teal")
text(s, 0.65, 2.3, 8.7, 2.7, [l for l in RADIOLOGY_CXR_SIMPLIFY_SYSTEM_PROMPT.split("\n") if l.strip()], size=10.5, spacing=2)

# ── Few-shot examples ───────────────────────────────────────────────────────────
s = slide("The 3 worked examples (few-shot)")
heads = ["Normal report", "Tubes and lines", "New findings"]
for i, (ce, le) in enumerate(zip(SP.CLINICAL_SUMMARY_FEW_SHOT_EXAMPLES, SP.LAY_SUMMARY_FEW_SHOT_EXAMPLES)):
    x = 0.5 + i * 3.05
    fnd = ce["input"].split("FINDINGS:")[1].strip()
    box(s, x, 1.0, 2.9, 4.05, fill=C["band"], line=C["line"], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 0.12, 1.04, 2.66, 3.95, [[(heads[i], {"bold": True, "size": 12, "color": "title", "font": HF})],
                                         [("Report findings: ", {"bold": True}), (fnd, {})], "",
                                         [("Doctor summary: ", {"bold": True, "color": "teal"}), (ce["output"], {})], "",
                                         [("Patient summary: ", {"bold": True, "color": "coral"}), (le["output"], {})]], size=9.5, spacing=1)

# ── 9. Metrics ────────────────────────────────────────────────────────────────
s = slide("Evaluation metrics")
rows = [["Question", "Metric", "What it measures", "Compared with"],
        ["Same words / meaning?", "ROUGE-1/2/L, BERTScore, SIM, SARI", "Word and meaning overlap (SARI: simplification edits, from our earlier work)", "radiologist impression"],
        ["Medically correct?", "F1-CheXbert, F1-RadGraph", "Same 14 chest conditions; same findings and locations", "radiologist impression"],
        ["", "GREEN  (new)", "Clinically significant errors, judged by a radiology-trained model", "radiologist impression"],
        ["", "RaTEScore  (new)", "Medical terms, aware of negation and synonyms", "radiologist impression"],
        ["Anything invented?", "AlignScore", "Every sentence supported by the report", "report findings"],
        ["Key findings kept?", "Key-finding recall  (new)", "Share of the report's abnormal findings still in the summary", "report findings"],
        ["Easy to read?", "FKGL, FRE, Dale-Chall, CLI", "Reading grade (lower easier); reading ease 0–100 (higher easier)", "output only"],
        ["Summary-specific  (new)", "Length, compression, jargon %", "Words; summary ÷ report length; medical words left in patient text", "report / output"]]
grid(s, 0.5, 1.0, 9, rows, [1.75, 2.35, 3.35, 1.55], size=9.5, row_h=0.4, align_from=9)
note(s, 4.7, [[("Ground-truth rows: ", {"bold": True, "color": "teal"}), ("the radiologist's own impression is scored like a model, as a reference point.", {})]], h=0.42)

# ── 10. Results: doctor summary ───────────────────────────────────────────────
s = slide("Results: doctor summary (200 reports)")
clin = [r for r in T["clinical"] if r["strategy"] == "few-shot"] + [r for r in T["clinical"] if r["where"] == "ground truth"]
gsub = {r["name"]: r for r in T["green_subset"]}
rows = [["Model (few-shot)", "Runs", "ROUGE-L", "BERTScore", "CheXbert F1", "RadGraph", "GREEN*", "AlignScore", "Avg words"]]
for r in clin:
    g = gsub.get(r["name"], {})
    rows.append([r["name"], r["where"], fmt(r["rougeL_f1"]), fmt(r["bertscore_f1"]), fmt(r["chexbert_f1"]), fmt(r["radgraph_f1"]),
                 fmt(g.get("green")), fmt(r["alignscore"]), fmt(r["num_words"], 0)])
grid(s, 0.5, 1.0, 9, rows, [2.1, 1.0, 0.8, 0.9, 0.95, 0.85, 0.75, 0.9, 0.75], size=10, row_h=0.36, bold_rows=(len(rows) - 1,), tint_rows=(len(rows) - 1,))
best = max([r for r in clin if r["where"] != "ground truth"], key=lambda r: r["rougeL_f1"])
text(s, 0.5, 3.65, 9, 0.3, "* GREEN on the first 50 reports. Avg words = average number of words per summary. Higher is better for all other columns.", size=9, color="slate")
note(s, 4.0, RESULT_NOTE_CLIN if "RESULT_NOTE_CLIN" in globals() else "", h=1.0)

# ── 11. Results: patient summary ──────────────────────────────────────────────
s = slide("Results: patient summary (30 reports)")
lay = [r for r in T["lay"] if r["strategy"] in ("few-shot", "chained")] + [r for r in T["lay"] if r["where"] == "ground truth"]
order = {"few-shot": 0, "chained": 1, "-": 2}
lay.sort(key=lambda r: (r["where"] == "ground truth", r["name"], order[r["strategy"]]))
rows = [["Model", "Prompt", "FKGL ↓", "FRE ↑", "AlignScore ↑", "Key findings ↑", "CheXbert F1 ↑", "Jargon % ↓", "Avg words"]]
for r in lay:
    rows.append([r["name"], {"few-shot": "single", "chained": "2-step", "-": "–"}[r["strategy"]], fmt(r["flesch_kincaid_grade_level"]),
                 fmt(r["flesch_reading_ease"], 0), fmt(r["alignscore"]), fmt(r["key_finding_recall"], 0), fmt(r["chexbert_f1"]),
                 fmt(r["jargon_pct"], 0), fmt(r["num_words"], 0)])
gt_rows = tuple(i for i, r in enumerate(lay, 1) if r["where"] == "ground truth")
grid(s, 0.5, 0.95, 9, rows, [2.15, 0.75, 0.75, 0.7, 1.0, 1.05, 1.05, 0.85, 0.7], size=8.5, row_h=0.255, bold_rows=gt_rows, tint_rows=gt_rows)
note(s, 4.45, RESULT_NOTE_LAY, h=0.6)


# ── 12. Example ───────────────────────────────────────────────────────────────
R = {(x["sample_id"], x["task"], x["model"], x["strategy"]): x for x in json.loads((RES / "results.json").read_text()) if x["status"] == "success"}
SID, M = "54141242", "ollama/medgemma:4b"
ex = R[(SID, "clinical_summary", M, "few-shot")]
s = slide("Example: one report, both summaries")
findings = ex["findings"]
for i, (h, t, tone, y, hh) in enumerate([("Report findings (input)", findings, "band", 1.0, 1.75),
                                         ("Radiologist impression (gold answer)", ex["reference_text"], "gold_l", 2.9, 1.15)]):
    box(s, 0.5, y, 4.3, hh, fill=C[tone], line=C["line"] if tone == "band" else None, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, 0.65, y + 0.05, 4.0, hh - 0.1, [[(h, {"bold": True, "color": "teal" if i == 0 else "gold"})], [(t, {})]], size=10.5, spacing=2)
outs = [("Doctor summary (MedGemma 4B, few-shot)", ex["output_text"], "teal_l", "teal"),
        ("Patient summary: single prompt", R[(SID, "lay_summary", M, "few-shot")]["output_text"], "coral_l", "coral"),
        ("Patient summary: 2-step chain", R[(SID, "lay_summary", M, "chained")]["output_text"], "coral_l", "coral")]
y = 1.0
for h, t, fill, tone in outs:
    hh = 0.85 if "2-step" not in h else 1.25
    box(s, 5.0, y, 4.5, hh, fill=C[fill], shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, 5.15, y + 0.04, 4.2, hh - 0.08, [[(h, {"bold": True, "color": tone})], [(t.strip(), {})]], size=10, spacing=2)
    y += hh + 0.12
note(s, 4.4, [[("Doctor summary ", B), ("matches the radiologist except the follow-up advice, which is not in the findings. ", {}),
               ("Patient versions ", B), ("read at grade 4–5; the 2-step one keeps more detail (\"causing some of the lung to collapse\").", {})]], h=0.62)

# ── Errors ─────────────────────────────────────────────────────────────────────
s = slide("Errors we see")
rows = [["Error", "What the model wrote", "What the report says"],
        ["Contradiction", "MedGemma 4B: \"Likely acute right lateral rib fracture with displacement and associated small right-sided effusion, potentially hemothorax. No acute cardiopulmonary process.\"", "A displaced rib fracture with fluid is an acute finding"],
        ["Invented content", "GPT-OSS 120B: \"Persistent diffuse pulmonary opacities unchanged, consistent with ARDS.\"", "Widespread opacities, unchanged; ARDS is never mentioned"],
        ["Changed certainty", "GPT-OSS 120B: \"…small right pleural effusion, likely hemothorax.\"", "\"potentially hemothorax\""],
        ["Missed tube problem", "Qwen3 8B (practice set): \"The breathing tube is in the right place.\"", "Tube tip 1.1 cm above the carina; radiologist: pull it back at least 3 cm"]]
grid(s, 0.5, 1.0, 9, rows, [1.55, 4.65, 2.8], size=10, row_h=0.62, align_from=9)
note(s, 4.35, [[("Errors are mostly additions, ", B), ("as in our earlier evaluation. No gold patient summary exists yet, so a doctor needs to verify ours; the review should ask about invented content explicitly.", {})]], h=0.6)

# ── Where to find everything ────────────────────────────────────────────────────
s = slide("Where to find all results")
text(s, 0.5, 0.92, 9, 0.3, "Folder: btp-Project/analysis/results/summaries/  (opens in Excel / Numbers)", size=11, bold=True, color="teal")
rows = [["File", "What is in it"],
        ["table_clinical.csv", "Doctor summary: every metric per model × strategy, incl. zero-shot and the radiologist row"],
        ["table_lay.csv", "Patient summary: every metric per model × strategy (zero-shot, single, 2-step) + the radiologist row"],
        ["table_green_subset.csv", "GREEN, RaTEScore and clinically significant errors per summary (first 50 reports)"],
        ["table_tests.csv", "Significance tests: few-shot vs zero-shot; single prompt vs 2-step (difference and p-value)"],
        ["results.csv", "Every single summary (2,680 rows): report, radiologist conclusion, model output, all metrics"],
        ["radeval_scores.json", "GREEN per summary, with its written explanation of each mistake"],
        ["../summaries_dev/sum-v2, v3, v4", "Prompt-variant study on the 30 practice reports"]]
grid(s, 0.5, 1.3, 9, rows, [2.4, 6.6], size=10.5, row_h=0.38, align_from=9)
note(s, 4.45, [[("Only in the files: ", B), ("SARI, ROUGE-1/2, SIM, Dale-Chall, Coleman-Liau, compression and all zero-shot rows. Guide: docs/SUMMARIES_GUIDE.md", {})]], h=0.55)

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
