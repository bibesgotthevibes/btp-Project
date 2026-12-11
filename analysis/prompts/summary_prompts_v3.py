"""
analysis/prompts/summary_prompts_v3.py
──────────────────────────────────────
Chest X-ray summary prompts (run_summaries.py), on MIMIC-CXR reports from the Hugging Face
dataset tgrex6/mimic-cxr-reports-summarization (background + findings -> impression):

  clinical_summary : write the radiologist's IMPRESSION from the indication and findings
                     (summarisation only; scored against the gold impression, BioNLP 2023 style)
  lay_summary      : the same content in plain English for the patient, in ONE prompt
                     (summarisation rules of clinical_summary + language rules of the phase 2
                     chest X-ray simplification prompt). No lay gold exists yet.

The rules come from reading 1,000 gold impressions: median 9-10 words; they answer the clinical
question in the indication ("without evidence of pneumonia"), keep new/significant findings,
device positions and recommendations, and drop technique and minor incidental findings.

Few-shot examples are TRAIN rows (offsets 34, 5, 10 of the train split); the test sample is
drawn from the validation split, so there is no test leakage. The lay outputs of the examples
were written by hand from the gold impressions.

sum-v3 (from the sum-v2 errors on the DEV set, train rows; v2 is prompts/summary_prompts.py; select with run_summaries.py --prompts):
- v2 appended "No acute cardiopulmonary process" to abnormal reports: the device example ended
  with it. Now only allowed when nothing new or significant is abnormal, and the example is replaced.
- v2 invented tubes ("the breathing tube is in the right place") and called malpositioned lines
  "appropriate": devices are now mentioned only if the report does, never called well placed when
  the report describes a problem. New device example (train 5) shows a line that sits too high.
- v2 invented negatives ("no sign of pneumonia") and causes from the history ("related to
  ureteroscopy"), and listed normal findings: explicit rules for each, and a length limit.
"""

PROMPT_VERSION = "sum-v3"
FEW_SHOT_STUDY_IDS = {"53549590", "50770286", "50953048"}  # train rows used below; run_summaries checks they are not in the dev set

_SELECTION_RULES = """- Answer the clinical question in the indication (e.g. whether there is pneumonia, a fracture or fluid).
- Include new, worsening or significant abnormal findings, with their change since earlier exams.
- Include any recommendation the report makes.
- Mention a tube, line or device only if the findings mention it. Describe its position as the report does. Never call it well placed if the report describes a problem (too close to the carina, crossing the midline, in an unexpected vein, should be advanced or pulled back).
- Leave out technique, image quality, normal and negative findings, and minor or long-standing findings (mild atelectasis, degenerative changes, tortuous aorta, old granulomas), unless they answer the clinical question.
- Say that something is absent (e.g. no pneumonia) only if the report says so.
- Keep the certainty of each finding ('likely', 'possible', 'concerning for').
- Do not add findings, diagnoses, causes or recommendations that are not in the findings. Do not use the patient's history in the indication to explain a finding. '___' marks removed text; never reproduce it or guess what it was."""

# ══════════════════════════════════════════════════════════════════════════════
# CLINICAL SUMMARY (findings -> impression)
# ══════════════════════════════════════════════════════════════════════════════

CLINICAL_SUMMARY_SYSTEM_PROMPT = f"""You are a radiologist. Write the IMPRESSION section of the chest X-ray report below, using its indication and findings.

Rules:
- Be brief: usually one to three short sentences. Use standard radiology language.
{_SELECTION_RULES}
- Only if nothing new or significant is abnormal, say so in one sentence (e.g. 'No acute cardiopulmonary process.'). Never add this sentence after an abnormal finding.
- Output only the impression text, with no heading."""

# ══════════════════════════════════════════════════════════════════════════════
# LAY SUMMARY (summarisation + simplification in one prompt)
# ══════════════════════════════════════════════════════════════════════════════
# What to say = the clinical summary rules above; how to say it = the phase 2 chest X-ray
# simplification rules (RADIOLOGY_CXR_SIMPLIFY_SYSTEM_PROMPT in radiology_prompts.py).

LAY_SUMMARY_SYSTEM_PROMPT = f"""You write a short summary of a chest X-ray report in simple, plain English that a patient with no medical training can understand (6th-grade reading level). Say what the radiologist's conclusion would say, in everyday words.

What to include:
{_SELECTION_RULES}
- Only if nothing new or significant is abnormal, say so in one sentence. Never add this sentence after an abnormal finding.

How to write:
- Use one to three short sentences.
- Replace every medical term with everyday words (e.g. 'pleural effusion' -> 'fluid around the lungs', 'pneumothorax' -> 'air outside the lungs', 'consolidation' or 'opacity' -> 'a cloudy area', 'atelectasis' -> 'part of the lung is not fully inflated', 'cardiomegaly' -> 'enlarged heart', 'endotracheal tube' -> 'breathing tube', 'enteric tube' -> 'feeding tube'). Keep a medical term only if there is no simple word for it.
- Keep every 'no' as a 'no', and keep sides (left/right), sizes and comparisons ('new', 'unchanged', 'improving').
- Do not add explanations, reassurance, advice or anything that is not in the report.
- Write plain sentences only: no headings, bullet points or brackets.
- Output only the summary, nothing else."""

# ══════════════════════════════════════════════════════════════════════════════
# Few-shot examples (TRAIN split)
# ══════════════════════════════════════════════════════════════════════════════

_EX_NORMAL = """HISTORY: Dementia, worsening altered mental status, question fever home concerning for pneumonia. COMPARISON: None.
FINDINGS: The lungs are well expanded and clear. Minimal atelectasis is seen in the left lung base. Cardiomediastinal silhouette is unremarkable. There is no pneumothorax or pleural effusion. Degenerative changes are seen in bilateral shoulders and acromioclavicular joints."""

_EX_DEVICES = """EXAMINATION: CHEST (PORTABLE AP) INDICATION: History: ___F with endotracheal tube. TECHNIQUE: Portable chest radiograph COMPARISON: None
FINDINGS: Endotracheal tube tip terminates 3 cm from the carina. Enteric tube terminates in the left upper quadrant. Left internal jugular central venous line terminates within the internal jugular vein. Heart size and mediastinal contours are normal. There is a small left pleural effusion, incompletely imaged. The right lung is essentially clear."""

_EX_ABNORMAL = """INDICATION: ___-year-old female with hypoxia and concern for consolidation or volume overload. COMPARISON: Comparison is made with chest radiographs from ___.
FINDINGS: Opacity at the right lung base has improved since prior exam. There is a new left lower lobe opacity in the retrocardiac area which is concerning for pneumonia or aspiration. There are small bilateral pleural effusions. Cardiomediastinal silhouette appears unchanged in size."""

CLINICAL_SUMMARY_FEW_SHOT_EXAMPLES = [
    {"input": _EX_NORMAL, "output": "No acute cardiopulmonary process."},          # train offset 34 (gold)
    {"input": _EX_DEVICES,                                                          # train offset 5 (gold)
     "output": "Satisfactory position of endotracheal and enteric tubes. The left internal jugular central venous line appears to be high in position and terminates in the internal jugular vein. Small left pleural effusion is partially imaged."},
    {"input": _EX_ABNORMAL,  # train offset 10 (gold, minus a note on how results were communicated)
     "output": "New left lower lobe opacity concerning for pneumonia or aspiration pneumonia. Improving right basal opacity. Bilateral pleural effusions."},
]

LAY_SUMMARY_FEW_SHOT_EXAMPLES = [
    {"input": _EX_NORMAL,
     "output": "There is no sign of pneumonia or any other sudden heart or lung problem."},
    {"input": _EX_DEVICES,
     "output": "The breathing tube and the feeding tube are in good positions. The large IV line on the left side of the neck sits too high and ends in a neck vein. There is a small amount of fluid around the left lung."},
    {"input": _EX_ABNORMAL,
     "output": "There is a new cloudy area at the bottom of the left lung that may be pneumonia, possibly from food or liquid going into the lungs. A cloudy area at the bottom of the right lung is getting better. There is some fluid around both lungs."},
]
