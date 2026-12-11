# Summary guideline for chest X-ray reports (DRAFT, for the doctor to approve)

Version `sum-v2` · BTP Team 4 · October 2026 · Status: **draft, not yet reviewed by a doctor**

This page defines the two summaries we generate for each chest X-ray report. The prompts in [summary_prompts.py](../../analysis/prompts/summary_prompts.py) follow it, and the doctor checks drafts against it. **Doctor: please mark anything you disagree with; the prompts change to match.**

## The two outputs

| | Clinical summary | Lay summary |
|---|---|---|
| What it is | The radiologist's IMPRESSION, written from the indication and findings | The same content in everyday words, for the patient |
| Reader | A doctor | The patient or family |
| Language | Standard radiology terms | No medical terms (6th-grade reading level) |
| Length | Usually 1 to 3 short sentences (real impressions: median 9 words) | 1 to 4 short sentences |
| Gold reference | The report's own impression (MIMIC-CXR, Hugging Face `tgrex6/mimic-cxr-reports-summarization`) | **None exists**; to be written and verified with the doctor |

## What to include (both summaries)

- The answer to the clinical question in the indication (pneumonia? fracture? fluid?).
- New, worsening or significant abnormal findings, with their change since earlier exams.
- The position of tubes, lines and devices when the report comments on it, and whether they need to be moved.
- Any recommendation the report makes.
- If there is no acute abnormality, one sentence saying so.

## What to leave out

- Technique, views and image quality.
- Lists of normal structures.
- Minor or long-standing findings that need no action (mild atelectasis, degenerative changes, tortuous aorta, old granulomas), unless they answer the clinical question.
- `___` gaps (anonymised text). Never guess what was removed.

## Writing rules for the lay summary

1. Replace medical terms with everyday words (pleural effusion → fluid around the lungs; pneumothorax → air outside the lungs; opacity/consolidation → a cloudy area; atelectasis → part of the lung is not fully inflated; cardiomegaly → enlarged heart; endotracheal tube → breathing tube).
2. Keep every "no" as a "no". Keep sides, sizes and change over time.
3. Keep the report's certainty ("may be", "likely", "concerning for").
4. **Add nothing that is not in the report**: no causes, advice or reassurance. Facts from the indication (e.g. "known heart failure") must not be presented as the cause of a finding.
5. Plain sentences only: no headings, bullet points or brackets.

## Open questions for the doctor

1. Is the "include / leave out" list right for patients, or should the lay summary mention minor findings the clinical impression drops?
2. Should the lay summary mention tube and line positions at all (mostly ICU patients who may not read it)?
3. Is a reading level of grade 6 right for our patients?
