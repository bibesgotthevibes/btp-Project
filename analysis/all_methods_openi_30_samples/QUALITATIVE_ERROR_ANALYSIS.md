# Qualitative Error Analysis & Annotated Case Studies

> Every quote, sample ID, span confidence score, and metric value in this document is verified verbatim against [`results.json`](./results.json) and [`statistical_summary.json`](./statistical_summary.json).

---

## 1. Seven-Category Clinical & NLP Error Taxonomy

Programmatic auditing across the baseline $3 \times 6$ core matrix ($N = 540$ outputs), followed by before-vs.-after remediation verification across all $270$ Experiment 3 outputs (Case Study 7) and $90$ Experiment 4 guardrail outputs (Case Study 8), yields a structured 7-category error taxonomy ranked by clinical severity and baseline empirical prevalence:

| # | Error Category | Clinical Severity | Empirical Prevalence & Concentration | Primary Root Cause |
|---|---|---|---|---|
| **E1** | **Negation Omission & Mid-Sentence Truncation** | **Critical** (patient safety) | $7/1656$ tracked negated concepts missed ($0.4\%$ overall), concentrated in `medgemma:4b` (`ner-guided` 2, `gliner-guided` 3) and `gpt-oss-120b` (`gliner-repair-fewshot` 2 via truncation) | Formatter dropping `absent finding` spans in `gliner-guided`; reasoning-token budget exhaustion in `gpt-oss-120b` (`1894.xml`) |
| **E2** | **Clinical Mistranslation & Hedging Loss** | **High** | Observed in `medgemma:4b` on complex abnormal studies (`2072.xml`, `2532.xml`) and `qwen3.8-27b | ner-guided` (`2532.xml`) | 4B semantic capacity limits (`interstitial opacities` $\to$ `spaces between the lungs`); NER retention forcing over-certainty or inferred anatomy |
| **E3** | **Laterality & Comparative Cue Dropping** | **Moderate–High** | `medgemma:4b`: misses $6.7\%\text{--}20.0\%$ laterality (`bilateral`, `right`) and $35.7\%\text{--}50.0\%$ temporal cues (`stable`, `interval`); Qwen/GPT-OSS: $0\%\text{--}6.7\%$ laterality, $7.1\%\text{--}21.4\%$ temporal | Concise generation bias in 4B model ($0.89\text{--}0.94\times$ ref length) |
| **E4** | **Jargon Re-Injection / De-Simplification** | **Moderate** (defeats simplification) | `medgemma:4b` `ner-guided` ($1.33$/rep) & `gliner-guided` ($1.43$/rep); `gpt-oss-120b` `ner-repair-fewshot` ($1.30$/rep; jargon added in **$20/24 = 83.3\%$** of edits!) | Raw technical retention blocks in `*-guided`; repair prompt treating lay paraphrases as "inaccurate" relative to raw source |
| **E5** | **GLiNER Negation-Blind Misclassification & Span Loss** | **Moderate** (upstream pipeline defect) | **$58/98$ ($59.2\%$)** GLiNER `abnormal finding` spans are negated; **$29/29$ ($100\%$)** `measurement` spans are non-numeric; **$104/294$ ($35.4\%$)** spans dropped by `to_retention_block()` | DeBERTa span encoder lacks sentence-level negation scope; formatter omits `absent finding`, `medical device`, `change over time` |
| **E6** | **De-Identification Token (`XXXX`) Leakage** | **Low–Moderate** (patient confusion) | Across 9 sources with `XXXX`: `gpt-oss-120b` leaks in **$22/54$ ($40.7\%$)** outputs (peaking at $6/9$ in `ner-repair`), vs. $5/54$ ($9.3\%$) Qwen and $2/54$ ($3.7\%$) MedGemma | Over-literal faithfulness bias in `gpt-oss-120b` copying redaction placeholders verbatim |
| **E7** | **Schema-Driven Robotic Repetition & Formatting Violations** | **Low** (readability/UX) | Brackets/parentheses in $13/540$ ($2.4\%$) outputs (concentrated in `gpt-oss-120b`, $3.3\%\text{--}10.0\%$); repetitive chronicity clauses in `ner-guided` (`695.xml`); source-duplication echoed verbatim (`2072.xml`) | MRI NER JSON `chronicity`/`severity` attributes leaking into CXR prose; rule-6 bracket drift on `(COPD)`/`(the aorta)` |

---

## 2. Verbatim Annotated Case Studies

### Case Study 1: The AlignScore De-Simplification Paradox (`1030.xml` & `3652.xml` — `openai/gpt-oss-120b | ner-repair-fewshot`)

This case is the single clearest demonstration of **why AlignScore cannot be used in isolation** to evaluate medical simplification, and why unconstrained check-and-repair backfires on strong reasoning models.

**Sample `1030.xml` — Source Report:**
> *"Normal cardiomediastinal silhouette. There is no focal consolidation. There are no XXXX of a large pleural effusion. There is no pneumothorax. There is no acute bony abnormality seen. Mild degenerative changes of the spine. There is no radiographic evidence of acute cardiopulmonary disease."*

**LaymanRRG Gold Reference:**
> *"The heart and the area around it look normal. There's no sign of a specific lung problem. There's no indication of a large fluid buildup around the lungs. There's no collapsed lung. There are no sudden bone issues visible. The spine shows some mild wear and tear. There's no sign of an immediate heart or lung problem that shows up on the x-ray."*

**`gpt-oss-120b` Few-Shot Draft (Reused into Repair — SARI $= 56.11$, ROUGE-L $= 67.65$, AlignScore $= 33.16$, FRE $= 93.29$, FKGL $= 2.55$):**
> *"The heart and the area around it look normal. There is no sign of a specific lung infection. There are no signs of a large fluid around the lungs. There is no air outside the lungs. There is no new bone problem seen. There are mild wear-and-tear changes in the spine. There is no sign of a sudden heart or lung disease on the X-ray."*

**`gpt-oss-120b` After `ner-repair-fewshot` Pass (SARI $= 26.46$ [$\mathbf{-29.65}$], ROUGE-L $= 42.02$ [$\mathbf{-25.63}$], AlignScore $= 82.91$ [$\mathbf{+49.75}$], FRE $= 50.15$ [$\mathbf{-43.14}$], FKGL $= 8.07$ [$\mathbf{+5.52}$]):**
> *"The heart and the area around it look normal. There is no **focal consolidation**. There are no signs of a large **pleural effusion**. There is no **pneumothorax**. There is no **acute bony abnormality** seen. There are mild **degenerative changes** of the spine. There is no **radiographic evidence of acute cardiopulmonary disease**."*

**Diagnostic Analysis:** The few-shot draft was already clinically complete, 100% faithful, and highly readable. Because `RADIOLOGY_CXR_REPAIR_SYSTEM_PROMPT` supplies the raw original report and instructs the model to *"fix only what is missing or wrong... with the correct meaning"*, `gpt-oss-120b` systematically replaced **every plain-English translation** (*"specific lung infection"*, *"fluid around the lungs"*, *"air outside the lungs"*, *"wear-and-tear"*) with the original medical jargon (*"focal consolidation"*, *"pleural effusion"*, *"pneumothorax"*, *"degenerative changes"*). AlignScore rewarded this de-simplification with a **$+49.75$-point surge** ($33.16 \to 82.91$), whereas SARI ($-29.65$) and FRE ($-43.14$; grade level jumping from 2.6 to 8.1) correctly flagged catastrophic simplification failure. Identical behavior recurs in **`3652.xml`** (*"small calcium deposits on the right side of the lung area"* $\to$ *"calcified granulomas in the right hilum"*, AlignScore $53.07 \to 74.96$ [$+21.9$], $\Delta\text{SARI} = -9.0$) and **`872.xml`** (*"old scar from a past infection"* $\to$ *"evidence of an old granulomatous disease"*, AlignScore $49.42 \to 67.20$ [$+17.8$], $\Delta\text{SARI} = -7.9, \Delta\text{FRE} = -14.6$).

---

### Case Study 2: GLiNER Negation Blindness Triggering Verbatim Clinical Copying (`505.xml` & `3982.xml` — `ollama/medgemma:4b | gliner-guided`)

**Sample `3982.xml` — Source Report:**
> *"Normal heart size. No focal airspace consolidation, pneumothorax, pleural effusion, or pulmonary edema. No focal bony abnormality. No acute cardiothoracic abnormality."*

**`medgemma:4b | gliner-guided` Output (FRE $= \mathbf{21.5}$, FKGL $= \mathbf{12.1}$, SARI $= \mathbf{24.7}$, AlignScore $= \mathbf{92.2}$!):**
> *"The heart size is normal. There is no area of **consolidation**, **pneumothorax**, **pleural effusion**, or **pulmonary edema**. There is no **focal bony abnormality**. There is no **acute cardiothoracic abnormality**."*

**Sample `505.xml` — `medgemma:4b | gliner-guided` Output (FRE $= \mathbf{19.7}$, FKGL $= \mathbf{11.7}$, SARI $= \mathbf{28.9}$, AlignScore $= \mathbf{74.8}$):**
> *"There is no **focal consolidation**. There is no suspicious **pulmonary opacity**. There is no **pneumothorax**. There is no definite **pleural effusion**. Heart size is normal. **Pulmonary vascularity** is normal. **Osseous structures** appear intact. There is no **acute cardiopulmonary abnormality**."*

**Diagnostic Analysis:** GLiNER labeled the negated clinical entities (`consolidation`, `pneumothorax`, `pleural effusion`, `pulmonary edema`, `acute cardiopulmonary abnormality`) as **`[ABNORMAL]`** findings (with confidences $0.75\text{--}0.98$) and `"heart size"` / `"pulmonary vascularity"` as **`measurement`** spans. When the retention block commanded `medgemma:4b` (*"YOU MUST RETAIN ALL OF THESE"*), the 4B model abandoned lexical simplification altogether and copied the exact technical phrases verbatim—generating 12th-grade clinical text (`FKGL 11.7–12.1`) that nonetheless scored **`74.8–92.2` on AlignScore**! This explains why `medgemma:4b | gliner-guided` simultaneously has the **highest mean AlignScore ($59.97$)** and the **worst mean FRE ($77.84$, SD $19.03$) and SARI ($56.50$)** of any MedGemma configuration.

---

### Case Study 3: Clinical Omissions Under Front-Loaded NER (`2100.xml` & `2165.xml` — `ollama/medgemma:4b`)

**Sample `2100.xml` — Source Report:**
> *"The heart size and mediastinal contours appear within normal limits. Atherosclerotic calcification of the aorta. **No focal airspace consolidation, pleural effusions or pneumothorax.** Questionable thin-walled cavitary lesion in the right lower lobe, only seen on the AP view and may represent artifact. No acute bony abnormalities. 1. No acute cardiopulmonary findings."*

- **`medgemma:4b | few-shot` (SARI $63.0$, RL $55.2$):** Preserves **all three** negated findings (*"There is no sign of pneumonia, fluid around the lungs, or air outside the lungs"*) and laterality (*"right lung"*).
- **`medgemma:4b | ner-guided` (SARI $46.1$, RL $40.5$):** *"There is no sign of infection in the lungs."* — **DROPS both `pleural effusions` and `pneumothorax`**!
- **`medgemma:4b | gliner-guided` (SARI $49.7$, RL $37.7$):** *"There is no sign of infection in the lungs. There is a possible small hole in the lung, but it is unclear if it is real."* — **DROPS `pleural effusions`, `pneumothorax`, AND `"right"` laterality**, and replaces the final impression (*"No acute cardiopulmonary findings"*) with a redundant *"The heart and the area around it look normal"*!
- **`2165.xml` (`medgemma:4b | gliner-guided`):** Source states *"No pneumothorax or pleural effusion is seen."* Output writes only *"There is no air outside the lungs"*, **dropping `"pleural effusion"`** because `to_retention_block()` discarded GLiNER's `absent finding` spans.

---

### Case Study 4: Mid-Sentence Truncation Dropping Negated Findings (`1894.xml` — `openai/gpt-oss-120b | gliner-repair-fewshot`)

**Sample `1894.xml` — Source Report:**
> *"The heart is normal in size. The mediastinum is unremarkable. Subtle increased opacity of right mid hemithorax XXXX related to superimposed soft tissues. The lungs are otherwise clear. There is no pleural effusion or pneumothorax. No acute disease."*

**`gpt-oss-120b | gliner-repair-fewshot` Output (24 words — ONLY truncation across all 810 core records; completely eliminated in Experiment 3's `gliner-negscope-repair`):**
> *"The heart looks normal in size. The middle part of the chest looks normal. There is a slight extra whiteness in the middle of"*

**Diagnostic Analysis:** Because `openai/gpt-oss-120b` allocates its `max_tokens=4096` budget jointly across hidden chain-of-thought reasoning and final answer tokens (`pipeline.py` line 359), reconciling the draft against a noisy GLiNER checklist exhausted the token budget mid-sentence, silently dropping the remainder of the finding plus all negative assurances (*"lungs are otherwise clear"*, *"no pleural effusion or pneumothorax"*, *"no acute disease"*). In production clinical pipelines, detecting `finish_reason == "length"` or missing sentence-terminal punctuation is mandatory.

---

### Case Study 5: Semantic Mistranslation, Source Duplication Artifact & MedGemma's Lone Successful Repair (`2072.xml`)

**Sample `2072.xml` — Source Report (Duplicated 4-Sentence Block in Open-i XML):**
> *"Stable, nonenlarged cardiomediastinal silhouette. Left upper lobe calcified granuloma noted. Epigastric and right upper quadrant postsurgical changes. Interval increased bilateral interstitial opacities, with probable left lower lobe infiltrate."* **[Repeated verbatim $\times 2$]**

**LaymanRRG Gold Reference (AlignScore $= \mathbf{16.14}$, lowest of all 30 gold references!):**
> *"The heart and middle chest area look the same and are not enlarged. There's a calcified spot in the left upper part of the lung. There are changes in the upper belly and right upper area due to past surgery. There's an increase in haziness in both lungs, possibly due to an infection in the left lower part of the lung."*

**Cross-Model Comparison on `2072.xml`:**
1. **`medgemma:4b | few-shot` (SARI $44.0$, RL $35.6$, Align $15.9$):** Echoed the duplicated paragraph verbatim ($\times 2$), dropped `"bilateral"`, and **mistranslated** `"interstitial opacities"` as *"The spaces between the lungs have increased"* (anatomical error: interstitium is lung tissue scaffolding, not space between the two lungs).
2. **`medgemma:4b | ner-repair-fewshot` (SARI $47.2$, RL $44.2$, Align $15.9$):** The **ONLY 1/30 record** where MedGemma modified its draft—successfully **deduplicating** the repeated paragraph ($-50$ words, $+3.18$ SARI, $+8.67$ ROUGE-L, $+4.21$ BERTScore), though it did not catch the `"spaces between the lungs"` mistranslation.
3. **`qwen/qwen3.8-27b | few-shot` (SARI $45.8$, RL $36.4$, Align $\mathbf{7.3}$):** Accurately translated every clinical concept (*"small, hard spot of old infection in the top part of the left lung"*, *"lines in both lungs have become more noticeable since the last check"*, *"likely an infection in the bottom part of the left lung"*), preserving both laterality and temporal comparison—yet received an **AlignScore of 7.3** (versus **`62.6`** for `medgemma:4b | ner-guided`, which kept raw jargon `"calcified granuloma"`, `"interstitial opacities"`, `"probable infiltrate"`!).

---

### Case Study 6: Hallucinated Laterality & Etiology Under `ner-guided` (`2532.xml`) and Schema-Driven Chronicity Repetition (`695.xml`)

- **Hallucination (`2532.xml`, `qwen/qwen3.8-27b | ner-guided`):**
  - *Source:* `"lateral view interlobar fissural thickening"` and `"Abnormal pulmonary opacities most suggestive of pulmonary edema"`
  - *Output:* `"thickening of the line that separates the upper and lower parts of the **right lung**"` (invented `"right lung"`—unspecified in source!) + `"fluid buildup **from heart issues**"` (fabricated clinical etiology violating Rule 5!).
  - *Contrast with `qwen/qwen3.8-27b | few-shot` (SARI $65.8$, RL $56.7$):* `"The lines between the lung sections are thickened on the side view... most likely caused by fluid buildup, but they could also be caused by an infection or inflammation"` — zero hallucinations, 100% accurate.
- **Schema-Induced Chronicity Repetition (`695.xml`, `openai/gpt-oss-120b | ner-guided`, SARI $55.2$, RL $43.8$):**
  - Because Stage-1 NER JSON tagged every chronic finding with `"chronicity": "chronic"`, `gpt-oss-120b` appended *"**and this has been there for a long time**"* verbatim to **four separate sentences**, dropping ROUGE-L by $-17.5$ points relative to `few-shot` ($61.3$).
- **`XXXX` De-Identification Token Leakage (`695.xml`, `openai/gpt-oss-120b | few-shot` & `ner-repair-fewshot`):**
  - *Output:* `"There are hints of small, patchy cloudy areas in the lower parts of both lungs **XXXX**. This appears **XXXX** and looks similar to the **XXXX** X-ray... lower part of the lung **XXXX**."`
  - Neither `medgemma:4b` ($0/9$) nor `qwen3.8-27b` ($0/9$) leaked `XXXX` under `few-shot`; `gpt-oss-120b` leaked `XXXX` in $3/9$ (`few-shot`) to $6/9$ (`ner-repair-fewshot`) reports, producing jarring, ungrammatical patient text.

---

### Case Study 7: Experiment 3 Before-vs.-After Verification — Fixing Jargon Collapse (`3982.xml`, `505.xml`), Clinical Omissions (`2100.xml`), Surgical Deduplication (`2072.xml`), and Residual `XXXX` Polarity Risk (`1894.xml`)

1. **Eliminating `medgemma:4b` Verbatim Jargon Collapse (`3982.xml` & `505.xml`):**
   - **`3982.xml` — Baseline `gliner-guided`** (SARI $24.7$, FRE $21.5$, FKGL $12.1$, RG-Ref $22.2$): *"The heart size is normal. There is no area of **consolidation, pneumothorax, pleural effusion, or pulmonary edema**. There is no **focal bony abnormality**. There is no **acute cardiothoracic abnormality**."*
   - **`3982.xml` — `gliner-negscope-guided`** (SARI **$47.9$** [$+23.2$], FRE **$88.0$** [$+66.5$], FKGL **$3.7$** [$-8.4$ grades], RG-Ref **$56.0$** [$+33.8$]): *"The heart size is normal. There is no sign of pneumonia, air outside the lungs, fluid around the lungs, or fluid in the lungs. There is no sign of a broken bone in the chest. The heart and the area around it look normal."*
   - **`3982.xml` — `gliner-negscope-fewshot`** (SARI **$60.3$** [$+35.6$], FRE **$90.7$** [$+69.2$], FKGL **$3.0$** [$-9.1$ grades], RG-Ref **$61.5$** [$+39.3$]): *"The heart is normal size. There is no sign of pneumonia, air outside the lungs, fluid around the lungs, or fluid in the lungs. There are no problems with the bones. There are no urgent heart or lung problems."*
   - Identical rescue occurs on **`505.xml`**: FRE surges **$19.7 \to 89.6$ ($+69.9$)**, FKGL drops **$11.7 \to 2.5$ ($-9.2$ grades)**, SARI jumps **$28.9 \to 51.8$ (`guided`) / $53.2$ (`fewshot`)**, and RG-Ref jumps **$22.9 \to 55.2$ / $57.1$**.
2. **Restoring Omitted Negated Findings & Laterality (`2100.xml`, `medgemma:4b`):**
   - Baseline `gliner-guided` (SARI $49.7$, RG-Ref $24.4$) dropped `"pleural effusions"`, `"pneumothorax"`, and `"right"` laterality.
   - `gliner-negscope-fewshot` (SARI **$59.0$**, RG-Ref **$51.1$** [$+26.7$]) restores all three: *"There is no sign of pneumonia, fluid around the lungs, or air outside the lungs. There is a possible small hole in the lung on the right side, only seen on the chest X-ray and might be a mistake."*
3. **Surgical Source Deduplication (`2072.xml`, `gliner-negscope-repair` on BOTH `medgemma:4b` & `qwen3.8-27b`):**
   - Both `medgemma:4b` and `qwen3.8-27b` made **exactly 1 edit across all 30 reports**—and both chose the exact same genuine defect (`2072.xml`, deduplicating the repeated 4-sentence paragraph with **0 jargon added**): MedGemma SARI $44.0 \to 47.2$, RG-Ref $43.9 \to 45.0$; Qwen SARI $45.8 \to 48.1$, RG-Ref $40.0 \to 44.0$ (lifting Qwen to global-best SARI $66.03$ and RG-Ref $59.31$).
4. **Honest Residual Risk Identified (`1894.xml`, `gpt-oss-120b | gliner-negscope-repair`):**
   - While `gliner-negscope-repair` eliminated the `1894.xml` mid-sentence truncation (restoring 100% negation & laterality) and halved GPT-OSS edits ($33.3\% \to 16.7\%$), on `1894.xml` Open-i's de-identification token `XXXX` redacted the word `"likely"` (`"opacity ... XXXX related to superimposed soft tissues"`). In the repair pass, GPT-OSS altered `"caused by overlying soft tissue"` $\to$ `"not caused by any overlying soft tissue"`, illustrating a subtle **redaction-induced polarity hazard** when `XXXX` obscures a hedging/causal word.

---

### Case Study 8: Experiment 4 Deterministic Guardrail (`guarded-selective-repair`) — Surgical Fixes, Hard Gate Rejection (`872.xml`), and Safe Non-Hallucination on `XXXX` (`519.xml`, `3652.xml`)

Across all $90$ core drafts, `clinical_guardrail.py` ran in **$0.63\text{ ms/report}$**, skipped **$80/90$ ($88.9\%$) clean drafts** via the zero-cost fast path (leaving `1894.xml` untouched with **0 polarity slips**), and triggered selective repair on only **$10/90$ verified defects** ($8$ accepted, $2$ safely rejected by the hard non-regression gate):

1. **Closing `medgemma:4b`'s Laterality Gap & Eliminating Residual Jargon (`2532.xml` & `2165.xml`):**
   - **`2532.xml` (Accepted — Laterality Restored):** Flagged `missing_laterality:bilateral` and `missing_temporal:stable`. MedGemma made a surgical two-word fix: *"fluid around **the lungs**"* $\to$ *"fluid around **both lungs**"*, lifting MedGemma laterality preservation from **$86.7\% \to 93.3\%$** ($14/15$) with zero jargon added.
   - **`2165.xml` (Accepted — Residual Jargon Eliminated):** Flagged `residual_jargon:atelectasis`. MedGemma cleanly translated both verbatim occurrences (*"Right base appears to represent **atelectasis**. Left base could be **atelectasis** or pneumonia."*) $\to$ (*"Right base appears to represent **collapsed lung**. Left base could be **collapsed lung** or pneumonia."*), lifting SARI **$58.08 \to 61.21$ ($+3.13$)**, ROUGE-L **$55.50 \to 58.77$ ($+3.27$)**, and FRE **$75.71 \to 79.53$ ($+3.82$)**.
2. **Hard Acceptance Gate in Action — Blocking Readability/Jargon Regression (`872.xml`, `medgemma:4b`):**
   - Flagged `missing_temporal:prior` (MedGemma's draft omitted `"Prior granulomatous disease"`). MedGemma's repair candidate appended *"The patient has a history of **granulomatous** disease."* — re-introducing technical jargon, third-person tone, and dropping approximate FRE **$94.6 \to 81.6$ ($-13.0$ pts)**. The deterministic gate immediately logged **`rejected_fallback_to_draft`** (`readability_collapse`, `no_severity_reduction`), proving the hard gate prevents small-model repair regressions in live inference.
3. **100% Elimination of `XXXX` Leakage & Bracket Violations on `gpt-oss-120b` (`5/5` Accepted, `0.36 s` Mean Overhead):**
   - **`2072.xml`** (`duplication` + `brackets`): Deduplicated the 4-sentence block and rewrote *"(scar)"* $\to$ *"that is a scar"* — surging SARI **$49.02 \to 52.65$ ($+3.63$)**, ROUGE-L **$45.50 \to 64.29$ ($+18.79$)**, and RadGraph-Ref **$53.85 \to 60.87$ ($+7.02$)**.
   - **`695.xml`** (`XXXX` + `brackets`): Removed all 4 `XXXX` tokens and parentheses (`(the aorta)`, `(COPD)`), lifting SARI **$60.68 \to 61.89$ ($+1.21$)** and ROUGE-L **$61.29 \to 61.45$**.
   - **`519.xml` & `3652.xml` (Clinically Safe Refusal to Guess Redacted Anatomy):** In `519.xml` and `3652.xml`, Open-i redacted `"Osseous structures are intact."` as `"XXXX XXXX are intact."`. When asked to remove `XXXX` without inventing facts, `gpt-oss-120b` cleanly omitted the unrecoverable redacted sentence instead of hallucinating `"ribs"` or `"bones"`. While SARI dipped slightly against the reference (which guessed `"bones"`), `519.xml` **RadGraph-Ref increased ($+3.12$)** and overall `gpt-oss-120b` reached **new highs on ROUGE-L ($66.21$), BERTScore ($94.80$), `CB-µ Ref` ($75.00$), and `RG-Ref` ($56.15$)** with **`0/9` `XXXX` and `0/30` brackets**.
4. **96.7% Repair Savings on `qwen/qwen3.8-27b` (`1/30` Triggered, `0.03 s` Mean Overhead):**
   - Skipped `29/30` already-clean drafts and triggered **exclusively on `2072.xml`** (`duplication`), producing the **exact same global-high scores as `gliner-negscope-repair`** (SARI **$66.03$**, ROUGE-L **$66.51$**, BERTScore **$95.02$**, RadGraph-Ref **$59.31$**) at **$120\times$ lower repair latency** (`0.03 s` vs. `3.61 s`) and zero GLiNER model weights.

---

## 3. Summary of Behavioral Profiles Across All 9 Models (2B → 120B)

| Model | Scale & Type | Core Strengths | Core Weaknesses / Error Signatures |
|---|---|---|---|
| **`ollama/gemma4:12b`** | 12B Local Gen | **Co-champion overall:** Global-best few-shot CheXbert micro-F1 ($77.97$), ROUGE-L ($66.55$), BERTScore ($94.90$); **only model showing calibrated conservative repair** ($30\%$ edited, ROUGE-L **$67.31$**, BS **$95.03$**, AlignScore $59.60$, $100\%$ negation preservation, $0.03$ jargon/rep). | Minor `XXXX` leakage ($2/9$ in `few-shot`, $3/9$ in `ner-*`); drops $6.7\%$ laterality and $28.6\%$ temporal cues. |
| **`qwen/qwen3.8-27b`** | 27B Cloud Gen | **Co-champion overall:** Global-best SARI ($65.95$) and RadGraph-Ref F1 ($59.18$); **$100\%$ negation, $100\%$ laterality, $92.9\%$ temporal preservation**; **$0.00$ jargon/rep** under `few-shot`; $0/9$ `XXXX` leakage; fastest latency ($0.93\text{ s}$ median). | More verbose ($1.82\text{--}2.12\times$ expansion), depressing AlignScore ($54.79$ pooled); `ner-repair` paraphrases $66.7\%$ without net SARI gain (though lifting CB-µ $+6.67$); `gliner-repair` edits $0/30$; occasional anatomy/etiology invention under `ner-guided` (`2532.xml`). |
| **`ollama/qwen3:8b`** | 8B Local Gen | Strong compact local performer (`few-shot` SARI $64.75$, CheXbert $75.68$, RadGraph $58.52$, $100\%$ negation & laterality, $0/9$ `XXXX` leak); statistically indistinguishable from 3.4× larger cloud `qwen3.8-27b`. | Higher `zero-shot` jargon ($0.40$/rep); drops $28.6\%$ temporal cues under `few-shot`. |
| **`ollama/medgemma:4b`** | 4B Local Med | Highest AlignScore ($58.59$ pooled, $59.86$ few-shot, $54.94$ abnormal); matches 27B Qwen on SARI ($65.34$) and **beats 6.75× larger `medgemma:27b`** ($63.85$, CB-µ $74.58$ vs. $65.57$) & `llama3.1:8b` ($+6.25$ Align, $p<0.001$); $0/9$ `XXXX` leak under `few-shot`. | **Medical-pretraining jargon anchoring** under entity blocks (`1.27–1.43` jargon/rep, FRE crashes to $19.7$ on `505.xml`, RG-Ref plunges $-10.98$ while RG-Src jumps $+11.52$); $0\text{--}3.3\%$ repair inertia; misses $13.3\%$ laterality & $42.9\%$ temporal cues; fails Stage-1 JSON polarity ($96.9\%$ tagged `present`). |
| **`ollama/medgemma:27b`** | 27B Local Med | $100\%$ negation & $100\%$ laterality across all 3 strategies; highest `zero-shot` FRE ($91.72$, FKGL $2.67$). | Underperforms 4B `medgemma:4b` and 12B `gemma4:12b` on `few-shot` SARI ($63.85$) and CheXbert ($61.30$, CB-µ $65.57$); **worst medical-jargon anchoring of all 9 models under `ner-guided` ($1.83$ jargon/rep, $30\%$ bracket violations!)**. |
| **`ollama/llama3.1:8b`** | 8B Local Gen | Clean formatting ($0\%$ brackets, $0/9$ `XXXX` leak in `few-shot`), strong `few-shot` temporal preservation ($85.7\%$). | Lowest `few-shot` ROUGE-L ($60.20$), AlignScore ($53.61$), and CheXbert micro-F1 ($59.65$) among all 7 core models. |
| **`openai/gpt-oss-120b`** | 120B Cloud Gen | $100\%$ laterality and $92.9\%$ temporal preservation; strong `few-shot` ROUGE-L ($65.69$) and BERTScore ($94.61$). | Lowest SARI ($59.48$ pooled); **severe de-simplification in repair passes** (re-injects jargon in $20/24$ `ner-repair` and $7/10$ `gliner-repair` edits — spiking AlignScore $+6.76$ and RG-Src $+9.56$ while crashing SARI $-5.00$, RG-Ref $-4.16$, FRE $-5.46$); $40.7\%$ `XXXX` leakage ($66.7\%$ in `ner-repair`); 1 mid-sentence truncation (`1894.xml`). |
| **`ollama/gemma4:e2b` & `llama3.2:3b`** | 2B / 3B Local Edge (`gliner-guided`) | `gemma4:e2b` achieves SARI $58.78$, FRE $91.53$ (FKGL $2.54$), and $0.07$ jargon/rep—beating `medgemma:4b` on `gliner-guided` SARI and FRE. | **All models $\le 4\text{B}$ drop negated findings under `gliner-guided`** (`gemma4:e2b` $96.7\%$, `llama3.2:3b` $95.7\%$, `medgemma:4b` $96.7\%$ vs. $100\%$ for 27B/120B); `llama3.2:3b` has lowest ROUGE-L ($50.43$) and AlignScore ($46.78$). |

### Key Clinical-Ontology Verification of Case Studies 1 & 2 (Experiment 1 Proof)
- **Case Study 1 (`gpt-oss-120b | ner-repair-fewshot` vs. `few-shot`):** Re-injecting raw clinical jargon inflates **both source-grounded metrics** (`AlignScore` $+6.76, p = 3.96 \times 10^{-4}$; `RadGraph-Src` $+9.56, p = 1.55 \times 10^{-4}$) while **significantly degrading reference-grounded clinical graph overlap (`RadGraph-Ref` $-4.16, p = 0.012$)**, SARI ($-5.00$), and FRE ($-5.46$). Paired CheXbert gains are statistically non-significant ($p = 0.18$ ref, $p = 0.10$ src).
- **Case Study 2 (`medgemma:4b | gliner-guided` vs. `few-shot`):** Verbatim clinical copying (`505.xml`, `3982.xml`) spikes **`RadGraph-Src` by $+11.52$ ($p = 5.73 \times 10^{-3}$)** while **`RadGraph-Ref` collapses by $-10.98$ ($p = 2.46 \times 10^{-4}$)**, CheXbert drops $-8.89$, and SARI drops $-8.84$. Across all 540 records, `RadGraph-Src` correlates $+0.545$ with AlignScore and $+0.346$ with `jargon_count`—confirming that *both* AlignScore and source-compared RadGraph reward non-simplification!
