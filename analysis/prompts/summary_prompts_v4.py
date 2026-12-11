"""
analysis/prompts/summary_prompts_v4.py
──────────────────────────────────────
Chest X-ray summary prompts (run_summaries.py), on MIMIC-CXR reports from the Hugging Face
dataset tgrex6/mimic-cxr-reports-summarization (background + findings -> impression):

  clinical_summary : write the radiologist's IMPRESSION from the indication and findings
                     (summarisation only; scored against the gold impression, BioNLP 2023 style)
  lay_summary      : the same content in plain English for the patient, in ONE prompt
                     (summarisation rules of clinical_summary + language rules of the phase 2
                     chest X-ray simplification prompt). No gold exists, so it is not scored yet.

The rules come from reading 1,000 gold impressions: median 9-10 words; they answer the clinical
question in the indication ("without evidence of pneumonia"), keep new/significant findings,
device positions and recommendations, and drop technique and minor incidental findings.

Few-shot examples are TRAIN rows (offsets 34, 69, 72, 10 of the train split); the test sample is
drawn from the validation split, so there is no test leakage. The lay outputs of the examples
were written by hand from the gold impressions.

sum-v4 = sum-v2 + three short rules + one example (tuned on the DEV set with Qwen3 8B):
- v2 appended "No acute cardiopulmonary process" after abnormal lung findings and listed negatives.
- v3 (summary_prompts_v3.py) fixed this with a long rule list, but the 8B model then listed
  negatives instead and still misjudged devices: small models follow examples better than rules.
- v4 keeps v2's short rules, adds the three rules below, and adds train 72, whose findings list
  many negatives that the gold impression leaves out ("Cardiomegaly with mild hilar congestion.").
"""

PROMPT_VERSION = "sum-v4"
FEW_SHOT_STUDY_IDS = {"53549590", "57745168", "50953048", "56470409"}  # train rows used below; run_summaries checks they are not in the dev set

_SELECTION_RULES = """- Answer the clinical question in the indication (e.g. whether there is pneumonia, a fracture or fluid).
- Include new, worsening or significant abnormal findings, with their change since earlier exams.
- Include the position of tubes, lines and devices when the report comments on it, and whether they need to be moved.
- Include any recommendation the report makes.
- Leave out technique, image quality, lists of normal structures, and minor or long-standing findings (mild atelectasis, degenerative changes, tortuous aorta, old granulomas), unless they answer the clinical question.
- Keep the certainty of each finding ('likely', 'possible', 'concerning for').
- Do not list negative findings ('no pneumothorax', 'lungs are clear') unless they answer the clinical question.
- Mention a tube or line only if the report does. A breathing tube tip less than 3 cm above the carina is too low; never call a tube or line well placed if the report describes a problem with it.
- Do not add findings, diagnoses, causes or recommendations that are not in the report. '___' marks removed text; never reproduce it or guess what it was."""

# ══════════════════════════════════════════════════════════════════════════════
# CLINICAL SUMMARY (findings -> impression)
# ══════════════════════════════════════════════════════════════════════════════

CLINICAL_SUMMARY_SYSTEM_PROMPT = f"""You are a radiologist. Write the IMPRESSION section of the chest X-ray report below, using its indication and findings.

Rules:
- Be brief: usually one to three short sentences. Use standard radiology language.
{_SELECTION_RULES}
- Only if there is no new or significant heart or lung abnormality, say so in one sentence (e.g. 'No acute cardiopulmonary process.').
- Output only the impression text, with no heading."""

# ══════════════════════════════════════════════════════════════════════════════
# LAY SUMMARY (summarisation + simplification in one prompt)
# ══════════════════════════════════════════════════════════════════════════════
# What to say = the clinical summary rules above; how to say it = the phase 2 chest X-ray
# simplification rules (RADIOLOGY_CXR_SIMPLIFY_SYSTEM_PROMPT in radiology_prompts.py).

LAY_SUMMARY_SYSTEM_PROMPT = f"""You write a short summary of a chest X-ray report in simple, plain English that a patient with no medical training can understand (6th-grade reading level). Say what the radiologist's conclusion would say, in everyday words.

What to include:
{_SELECTION_RULES}
- Only if there is no new or significant heart or lung abnormality, say so in one sentence.

How to write:
- Use one to four short sentences.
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

_EX_DEVICES = """INDICATION: ___M with h/o GBM with new type of seizure and status epilepticus. intubated in the field TECHNIQUE: Single portable view of the chest. COMPARISON: ___.
FINDINGS: Endotracheal tube tip is approximately 4.5 cm from the carina. Enteric tube seen with tip in the region just proximal to the gastroesophageal junction and should be advanced. Right chest wall port catheter tip in the right atrium. Low lung volumes are noted however the lungs are grossly clear. The cardiomediastinal silhouette is within normal limits. No acute osseous abnormalities."""

_EX_NEGATIVES = """EXAMINATION: CHEST (AP AND LAT) INDICATION: ___M with chest pain // eval heart and lungs COMPARISON: ___ PA
FINDINGS: AP upright and lateral views of the chest provided. Cardiomegaly is again noted with a coronary stent projecting over the left heart border. No focal consolidation, large effusion or pneumothorax. Mild hilar congestion is noted. No frank edema. Mediastinal contours unremarkable. Imaged osseous structures are intact. No free air below the right hemidiaphragm is seen."""

_EX_ABNORMAL = """INDICATION: ___-year-old female with hypoxia and concern for consolidation or volume overload. COMPARISON: Comparison is made with chest radiographs from ___.
FINDINGS: Opacity at the right lung base has improved since prior exam. There is a new left lower lobe opacity in the retrocardiac area which is concerning for pneumonia or aspiration. There are small bilateral pleural effusions. Cardiomediastinal silhouette appears unchanged in size."""

CLINICAL_SUMMARY_FEW_SHOT_EXAMPLES = [
    {"input": _EX_NORMAL, "output": "No acute cardiopulmonary process."},          # train offset 34 (gold)
    {"input": _EX_DEVICES,                                                          # train offset 69 (gold)
     "output": "ET tube in appropriate position. Enteric tube tip just proximal to the GE junction and should be advanced. No acute cardiopulmonary process."},
    {"input": _EX_NEGATIVES, "output": "Cardiomegaly with mild hilar congestion."},     # train offset 72 (gold)
    {"input": _EX_ABNORMAL,  # train offset 10 (gold, minus a note on how results were communicated)
     "output": "New left lower lobe opacity concerning for pneumonia or aspiration pneumonia. Improving right basal opacity. Bilateral pleural effusions."},
]

LAY_SUMMARY_FEW_SHOT_EXAMPLES = [
    {"input": _EX_NORMAL,
     "output": "There is no sign of pneumonia or any other sudden heart or lung problem."},
    {"input": _EX_DEVICES,
     "output": "The breathing tube is in the right place. The feeding tube stops just before the stomach and should be pushed in further. There is no sudden heart or lung problem."},
    {"input": _EX_NEGATIVES,
     "output": "The heart is enlarged, and the blood vessels near the center of the lungs are slightly overfilled."},
    {"input": _EX_ABNORMAL,
     "output": "There is a new cloudy area at the bottom of the left lung that may be pneumonia, possibly from food or liquid going into the lungs. A cloudy area at the bottom of the right lung is getting better. There is some fluid around both lungs."},
]
