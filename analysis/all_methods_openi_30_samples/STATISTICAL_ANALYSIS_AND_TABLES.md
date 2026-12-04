# Statistical Analysis & Publication-Ready Tables (9 Models × 10 Strategies, $N = 1,350$, 100% Complete)

> All numbers are deterministically computed (`seed=42`) from [`results.json`](./results.json) ($N = 1,350$ complete records; $0$ errors; $100\%$ metric coverage across all 25 metrics including BioLaySumm CheXbert-Ref/Src and RadGraph-Ref/Src) and saved in [`statistical_summary.json`](./statistical_summary.json) via [`statistical_analysis.py`](./statistical_analysis.py).  
> Holm-Bonferroni significance: `***` $p_{\text{Holm}} < 0.001$, `**` $p_{\text{Holm}} < 0.01$, `*` $p_{\text{Holm}} < 0.05$, `ns` not significant.

---

## Table 1: Core Balanced $3 \times 10$ Factorial Leaderboard ($N = 900$, 6 Core + 3 Exp 3 + Exp 4 Guardrail)

Bold marks the best cell **within each model**; underlined marks the **global best across all 30 balanced cells**.

| Model | Strategy | SARI $\uparrow$ | R-L $\uparrow$ | BS-F1 $\uparrow$ | Align $\uparrow$ | CB-Ref (µ) $\uparrow$ | CB-Src (µ) $\uparrow$ | RG-Ref $\uparrow$ | RG-Src | FRE $\uparrow$ | FKGL $\downarrow$ | Jarg/Rep |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| *Gold Ref* | *LaymanRRG ($N=30$)* | *—* | *—* | *—* | *$61.32$* | *—* | *—* | *—* | *—* | *$83.00$* | *$4.43$* | *$0.13$* |
| **`medgemma:4b`** | `zero-shot` | $59.50$ | $59.58$ | $93.75$ | $53.38$ | $61.94$ ($67.74$) | $65.19$ ($74.19$) | $47.09$ | $22.47$ | $87.75$ | $3.00$ | $0.43$ |
| | `few-shot` | $65.34$ | $63.95$ | $94.44$ | $59.86$ | $71.56$ ($74.58$) | $69.57$ ($71.19$) | $56.48$ | $21.60$ | $87.83$ | $3.31$ | $0.27$ |
| | `ner-guided` | $57.66$ | $55.90$ | $93.13$ | $58.61$ | $58.89$ ($66.67$) | $63.02$ ($73.33$) | $45.16$ | $31.56$ | $82.90$ | $3.64$ | $1.27$ |
| | `ner-repair-fewshot` | **$65.44$** | **$64.24$** | **$94.58$** | $59.86$ | $71.56$ ($74.58$) | $69.57$ ($71.19$) | **$56.52$** | $21.62$ | $87.83$ | $3.31$ | **$0.20$** |
| | `gliner-guided` | $56.50$ | $54.45$ | $93.03$ | **$59.96$** | $62.67$ ($68.97$) | $68.46$ ($72.41$) | $45.50$ | <u>**$33.12$**</u>* | $77.84$ | $4.42$ | $1.43$ |
| | `gliner-repair-fewshot` | $65.34$ | $63.95$ | $94.44$ | $59.86$ | $71.56$ ($74.58$) | $69.57$ ($71.19$) | $56.48$ | $21.60$ | $87.83$ | $3.31$ | $0.27$ |
| | **`gliner-negscope-guided`** | $58.58$ | $56.39$ | $93.50$ | $55.83$ | $61.33$ ($66.67$) | $70.00$ ($73.33$) | $48.22$ | $21.30$ | **$89.22$** | **$2.90$** | $0.23$ |
| | **`gliner-negscope-fewshot`** | $63.62$ | $62.61$ | $94.38$ | $58.71$ | **$71.75$ ($78.57$)** | <u>**$80.83$ ($78.57$)**</u> | $55.74$ | $20.15$ | $87.52$ | $3.44$ | $0.33$ |
| | **`gliner-negscope-repair`** | **$65.44$** | **$64.23$** | **$94.58$** | $59.86$ | $71.56$ ($74.58$) | $69.57$ ($71.19$) | **$56.52$** | $21.62$ | $87.83$ | $3.31$ | **$0.20$** |
| | **`guarded-selective-repair`** | **$65.44$** | $64.06$ | $94.47$ | $59.39$ | $71.56$ ($74.58$) | $69.57$ ($71.19$) | $56.45$ | $21.48$ | $87.96$ | $3.29$ | **$0.20$** |
| **`qwen3.8-27b`** | `zero-shot` | $61.74$ | $61.54$ | $94.08$ | $52.50$ | $65.44$ ($69.09$) | $67.85$ (**$69.09$**) | $54.65$ | $20.02$ | <u>**$91.20$**</u> | <u>**$2.88$**</u> | **$0.00$** |
| | `few-shot` | $65.95$ | $66.01$ | $94.88$ | $58.09$ | $66.50$ ($70.00$) | $68.22$ ($63.33$) | $59.18$ | $19.32$ | $86.97$ | $3.75$ | **$0.00$** |
| | `ner-guided` | $56.62$ | $54.34$ | $93.28$ | $50.39$ | $63.46$ ($66.67$) | $62.67$ ($63.16$) | $52.41$ | $21.86$ | $89.39$ | $3.25$ | $0.07$ |
| | `ner-repair-fewshot` | $64.54$ | $65.42$ | $94.84$ | $56.42$ | $73.63$ (**$76.67$**) | $68.67$ ($66.67$) | $58.22$ | $19.93$ | $86.17$ | $3.95$ | **$0.00$** |
| | `gliner-guided` | $58.15$ | $58.05$ | $93.52$ | $52.58$ | <u>**$82.06$**</u> (**$76.67$**) | $67.11$ ($63.33$) | $51.26$ | **$24.30$** | $89.79$ | $3.08$ | $0.03$ |
| | `gliner-repair-fewshot` | $65.90$ | $65.97$ | $94.84$ | **$58.75$** | $66.96$ ($70.00$) | $68.67$ ($63.33$) | $58.83$ | $20.16$ | $86.99$ | $3.76$ | $0.07$ |
| | **`gliner-negscope-guided`** | $59.22$ | $57.97$ | $93.68$ | $52.40$ | $73.50$ ($73.68$) | $63.22$ ($59.65$) | $51.74$ | $20.93$ | $90.35$ | $3.20$ | $0.07$ |
| | **`gliner-negscope-fewshot`** | $63.21$ | $64.30$ | $94.61$ | $56.48$ | $74.61$ ($73.68$) | **$69.89$** ($63.16$) | $56.90$ | $20.81$ | $86.81$ | $3.74$ | **$0.00$** |
| | **`gliner-negscope-repair`** | <u>**$66.03$**</u> | <u>**$66.51$**</u> | <u>**$95.02$**</u> | $58.09$ | $66.83$ ($71.19$) | $68.22$ ($64.41$) | <u>**$59.31$**</u> | $19.23$ | $86.97$ | $3.75$ | **$0.00$** |
| | **`guarded-selective-repair`** | <u>**$66.03$**</u> | <u>**$66.51$**</u> | <u>**$95.02$**</u> | $58.09$ | $66.83$ ($71.19$) | $68.22$ ($64.41$) | <u>**$59.31$**</u> | <u>**$19.23$**</u> | $86.97$ | $3.75$ | **$0.00$** |
| **`gpt-oss-120b`** | `zero-shot` | $60.65$ | $63.35$ | $93.28$ | $55.53$ | $74.02$ ($72.73$) | $69.89$ ($61.82$) | $55.09$ | $21.78$ | **$89.42$** | $3.27$ | **$0.07$** |
| | `few-shot` | **$62.59$** | **$65.69$** | **$94.61$** | $57.05$ | $70.06$ ($73.68$) | $68.44$ ($66.67$) | **$55.96$** | $21.31$ | $86.66$ | $3.69$ | **$0.07$** |
| | `ner-guided` | $57.73$ | $57.00$ | $91.76$ | $52.66$ | $58.35$ ($64.29$) | $62.33$ ($64.29$) | $52.24$ | $25.05$ | $87.68$ | $3.35$ | $0.40$ |
| | `ner-repair-fewshot` | $57.59$ | $62.10$ | $93.78$ | <u>**$63.81$**</u>* | **$74.06$** (<u>**$80.00$**</u>) | **$75.78$ ($72.73$)** | $51.80$ | **$30.87$*** | $81.20$ | $4.37$ | $1.27$ |
| | `gliner-guided` | $59.32$ | $60.64$ | $92.76$ | $54.54$ | $65.68$ ($66.67$) | $61.56$ ($56.14$) | $53.29$ | $22.05$ | $89.40$ | **$3.10$** | $0.10$ |
| | `gliner-repair-fewshot` | $58.98$ | $61.91$ | $93.80$ | $58.50$ | $70.72$ ($73.08$) | $73.78$ ($69.23$) | $52.18$ | $25.39$ | $83.73$ | $4.11$ | $0.37$ |
| | **`gliner-negscope-guided`** | $59.16$ | $61.12$ | $93.06$ | $53.21$ | $71.68$ ($72.73$) | $67.89$ ($61.82$) | $53.81$ | $21.12$ | $88.94$ | $3.29$ | **$0.07$** |
| | **`gliner-negscope-fewshot`** | $61.08$ | $62.23$ | $93.61$ | $55.56$ | $64.33$ ($69.09$) | $63.46$ ($58.18$) | $53.40$ | $21.46$ | $87.70$ | $3.50$ | **$0.07$** |
| | **`gliner-negscope-repair`** | $62.44$ | $65.49$ | $94.54$ | $56.61$ | $70.06$ ($73.68$) | $68.44$ ($66.67$) | $55.75$ | $21.40$ | $86.44$ | $3.74$ | $0.13$ |
| | **`guarded-selective-repair`** | $62.42$ | **$66.21$** | **$94.80$** | $55.92$ | $70.72$ ($75.00$) | $68.78$ ($67.86$) | **$56.15$** | $20.59$ | $86.53$ | $3.73$ | **$0.03$** |

---

## Table 2: Pooled Strategy Leaderboard Across Core 3 Models ($N = 90$/Strategy, All 10 Strategies)

| Strategy | Category | SARI $\uparrow$ | R-L $\uparrow$ | BS-F1 $\uparrow$ | Align $\uparrow$ | CB-Ref (µ) $\uparrow$ | CB-Src (µ) $\uparrow$ | RG-Ref $\uparrow$ | RG-Src | FRE $\uparrow$ | FKGL $\downarrow$ | Jarg/Rep |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`guarded-selective-repair`** | **Exp 4 Guardrail** | $64.63$ | **$65.59$** | **$94.76$** | $57.80$ | $69.70$ ($73.56$) | $68.86$ ($67.82$) | **$57.31$** | **$20.43$** | $87.15$ | $3.59$ | **$0.08$** |
| **`gliner-negscope-repair`** | **Exp 3 Repair** | **$64.64$** | $65.41$ | $94.71$ | $58.19$ | $69.48$ ($73.14$) | $68.75$ ($67.43$) | $57.19$ | $20.75$ | $87.08$ | $3.60$ | $0.11$ |
| **`few-shot`** | Direct | $64.63$ | $65.21$ | $94.64$ | $58.33$ | $69.37$ ($72.73$) | $68.75$ ($67.05$) | **$57.21$** | $20.74$ | $87.15$ | $3.58$ | **$0.11$** |
| `gliner-repair-fewshot` | Naive Repair | $63.40$ | $63.94$ | $94.36$ | $59.04$ | $69.75$ ($72.51$) | $70.67$ ($67.84$) | $55.83$ | $22.39$ | $86.18$ | $3.73$ | $0.23$ |
| **`gliner-negscope-fewshot`** | **Exp 3 Guided** | $62.64$ | $63.05$ | $94.20$ | $56.92$ | $70.23$ ($73.81$) | **$71.39$** ($66.67$) | $55.35$ | $20.81$ | $87.34$ | $3.56$ | $0.13$ |
| `ner-repair-fewshot` | Naive Repair | $62.52$ | $63.92$ | $94.40$ | **$60.03$*** | **$73.08$ ($77.01$)** | $71.34$ (**$70.11$**) | $55.51$ | $24.14$ | $85.07$ | $3.88$ | $0.49$ |
| `zero-shot` | Direct | $60.63$ | $61.49$ | $93.70$ | $53.80$ | $67.14$ ($69.77$) | $67.64$ ($68.60$) | $52.28$ | $21.43$ | $89.45$ | **$3.05$** | $0.17$ |
| **`gliner-negscope-guided`** | **Exp 3 Guided** | $58.99$ | $58.49$ | $93.41$ | $53.82$ | $68.84$ ($70.93$) | $67.04$ ($65.12$) | $51.26$ | $21.12$ | **$89.50$** | $3.13$ | $0.12$ |
| `gliner-guided` | Naive Guided | $57.99$ | $57.71$ | $93.10$ | $55.69$ | $70.14$ ($70.86$) | $65.71$ ($64.00$) | $50.02$ | **$26.49$*** | $85.68$ | $3.53$ | $0.52$ |
| `ner-guided` | Naive Guided | $57.34$ | $55.75$ | $92.72$ | $53.89$ | $60.23$ ($65.90$) | $62.67$ ($67.05$) | $49.94$ | $26.16$ | $86.66$ | $3.41$ | $0.58$ |

---

## Table 3: Experiment 3 Constructive Ablation Planned Contrasts (Pooled $N = 90$, Holm-Bonferroni)

| Ablation Contrast ($A - B$) | $\Delta$ SARI ($p_{\text{Holm}}, d_z$) | $\Delta$ ROUGE-L ($p_{\text{Holm}}, d_z$) | $\Delta$ RG-Ref ($p_{\text{Holm}}, d_z$) | $\Delta$ RG-Src ($p_{\text{Holm}}$) | $\Delta$ FRE ($p_{\text{Holm}}$) | $\Delta$ Jargon ($p_{\text{Holm}}$) |
|---|---|---|---|---|---|---|
| `gliner-negscope-guided` $-$ `gliner-guided` *(Fix A+B)* | $+1.00$ ($0.594$ `ns`, $+0.13$) | $+0.78$ ($0.169$ `ns`, $+0.11$) | $+1.24$ ($0.803$ `ns`, $+0.13$) | **$-5.37$** ($5.8\times 10^{-4}$ `***`) | $+3.83$ ($0.094$ `ns`) | **$-0.40$** ($0.031$ `*`) |
| `gliner-negscope-fewshot` $-$ `gliner-negscope-guided` *(+3-Shot)* | **$+3.65$** ($2.0\times 10^{-5}$ `***`, $+0.55$) | **$+4.55$** ($2.6\times 10^{-6}$ `***`, $+0.62$) | **$+4.09$** ($3.3\times 10^{-4}$ `***`, $+0.43$) | $-0.31$ ($1.00$ `ns`) | **$-2.16$** ($9.5\times 10^{-3}$ `**`) | $+0.01$ ($1.00$ `ns`) |
| `gliner-negscope-fewshot` $-$ `gliner-guided` *(Total Guided Fix)* | **$+4.65$** ($4.9\times 10^{-6}$ `***`, $+0.56$) | **$+5.34$** ($3.1\times 10^{-6}$ `***`, $+0.60$) | **$+5.33$** ($7.3\times 10^{-5}$ `***`, $+0.50$) | **$-5.68$** ($8.2\times 10^{-4}$ `***`) | $+1.66$ ($1.00$ `ns`) | **$-0.39$** ($9.5\times 10^{-3}$ `**`) |
| `gliner-negscope-fewshot` $-$ `few-shot` *(Residual Front-Load Cost)* | **$-1.99$** ($1.7\times 10^{-3}$ `**`, $-0.35$) | **$-2.17$** ($5.5\times 10^{-4}$ `***`, $-0.41$) | $-1.86$ ($0.104$ `ns`, $-0.25$) | $+0.06$ ($1.00$ `ns`) | $+0.19$ ($1.00$ `ns`) | $+0.02$ ($1.00$ `ns`) |
| `gliner-negscope-repair` $-$ `gliner-repair-fewshot` *(Plain Repair Fix)* | **$+1.23$** ($0.024$ `*`, $+0.31$) | **$+1.47$** ($0.011$ `*`, $+0.30$) | $+1.36$ ($0.104$ `ns`, $+0.25$) | $-1.63$ ($0.305$ `ns`) | $+0.90$ ($0.214$ `ns`) | $-0.12$ ($0.308$ `ns`) |
| `gliner-negscope-repair` $-$ `ner-repair-fewshot` *(vs. LLM Repair)* | **$+2.11$** ($1.8\times 10^{-3}$ `**`, $+0.37$) | **$+1.49$** ($8.0\times 10^{-3}$ `**`, $+0.33$) | $+1.68$ ($0.064$ `ns`, $+0.23$) | **$-3.39$** ($1.8\times 10^{-3}$ `**`) | **$+2.01$** ($0.028$ `*`) | **$-0.38$** ($3.8\times 10^{-3}$ `**`) |
| `gliner-negscope-repair` $-$ `few-shot` *(Safe Ceiling)* | $+0.01$ ($0.735$ `ns`, $+0.02$) | $+0.20$ ($0.866$ `ns`, $+0.10$) | $-0.01$ ($0.893$ `ns`, $-0.02$) | $+0.01$ ($1.00$ `ns`) | $-0.07$ ($1.00$ `ns`) | $+0.00$ ($1.00$ `ns`) |

### Table 3B: Within-Model Experiment 3 Highlights ($N = 30$)

| Model | Contrast | $\Delta$ SARI | $\Delta$ ROUGE-L | $\Delta$ RG-Ref | $\Delta$ RG-Src | $\Delta$ FRE | $\Delta$ Jargon |
|---|---|---:|---:|---:|---:|---:|---:|
| **`medgemma:4b`** | `gliner-negscope-guided` $-$ `gliner-guided` | $+2.08$ ($p=0.325$) | $+1.94$ ($p=0.163$) | $+2.72$ ($p=0.236$) | **$-11.82$ ($p=0.003$)** | **$+11.38$ ($p<0.001$)** | **$-1.20$ ($p=0.002$)** |
| | `gliner-negscope-fewshot` $-$ `gliner-guided` | **$+7.12$ ($p<0.001$)** | **$+8.17$ ($p<0.001$)** | **$+10.25$ ($p<0.001$)** | **$-12.97$ ($p=0.001$)** | **$+9.68$ ($p=0.013$)** | **$-1.10$ ($p=0.003$)** |
| **`qwen3.8-27b`** | `gliner-negscope-fewshot` $-$ `gliner-guided` | **$+5.07$ ($p<0.001$)** | **$+6.25$ ($p<0.001$)** | **$+5.64$ ($p=0.002$)** | **$-3.49$ ($p=0.004$)** | $-2.98$ ($p=0.005$) | $-0.03$ ($p=0.317$) |
| **`gpt-oss-120b`** | `gliner-negscope-repair` $-$ `gliner-repair-fewshot` | **$+3.46$ ($p=0.007$)** | **$+3.58$ ($p=0.007$)** | **$+3.57$ ($p=0.013$)** | $-3.98$ ($p=0.107$) | **$+2.71$ ($p=0.028$)** | $-0.23$ ($p=0.167$) |

### Table 3C: Experiment 4 Deterministic Guardrail (`guarded-selective-repair`) Planned Contrasts (Pooled $N = 90$, Holm-Bonferroni)

| Guardrail Contrast ($A - B$) | $\Delta$ SARI ($p_{\text{Holm}}, d_z$) | $\Delta$ ROUGE-L ($p_{\text{Holm}}, d_z$) | $\Delta$ BERTScore ($p_{\text{Holm}}, d_z$) | $\Delta$ RG-Ref ($p_{\text{Holm}}, d_z$) | $\Delta$ RG-Src ($p_{\text{Holm}}$) | $\Delta$ Jargon ($p_{\text{Holm}}$) |
|---|---|---|---|---|---|---|
| `guarded-selective-repair` $-$ `few-shot` | $+0.01$ ($1.00$ `ns`, $+0.01$) | $+0.37$ ($0.796$ `ns`, $+0.15$) | **$+0.11$** ($0.023$ `*`, $+0.19$) | $+0.10$ ($0.621$ `ns`, $+0.10$) | $-0.31$ ($0.085$ `ns`) | $-0.03$ ($0.359$ `ns`) |
| `guarded-selective-repair` $-$ `gliner-negscope-repair` | $-0.01$ ($1.00$ `ns`, $-0.01$) | $+0.18$ ($0.796$ `ns`, $+0.08$) | $+0.05$ ($0.074$ `ns`, $+0.08$) | $+0.11$ ($0.621$ `ns`, $+0.13$) | $-0.32$ ($0.107$ `ns`) | $-0.03$ ($0.408$ `ns`) |
| `guarded-selective-repair` $-$ `gliner-repair-fewshot` | **$+1.23$** ($0.032$ `*`, $+0.31$) | **$+1.65$** ($0.012$ `*`, $+0.31$) | **$+0.40$** ($5.3\times 10^{-5}$ `***`, $+0.39$) | **$+1.48$** ($0.038$ `*`, $+0.26$) | **$-1.95$** ($0.040$ `*`) | **$-0.16$** ($0.048$ `*`) |
| `guarded-selective-repair` $-$ `ner-repair-fewshot` | **$+2.11$** ($3.1\times 10^{-3}$ `**`, $+0.36$) | **$+1.67$** ($8.4\times 10^{-3}$ `**`, $+0.33$) | **$+0.36$** ($6.0\times 10^{-3}$ `**`, $+0.30$) | **$+1.80$** ($0.021$ `*`, $+0.25$) | **$-3.71$** ($6.9\times 10^{-4}$ `***`) | **$-0.41$** ($4.8\times 10^{-3}$ `**`) |

---

## Table 4: Expanded 7-Model Scaling & 5-Model Edge-to-Cloud GLiNER Cohort (100% Scored on CB-Ref/Src & RG-Ref/Src)

### 4A. 7-Model `few-shot` Comparison ($N = 30$/model)

| Model | Params / Type | SARI $\uparrow$ | R-L $\uparrow$ | BS-F1 $\uparrow$ | Align $\uparrow$ | CB-Ref (µ) $\uparrow$ | CB-Src (µ) $\uparrow$ | RG-Ref $\uparrow$ | RG-Src | FRE $\uparrow$ | Jarg/Rep |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ollama/medgemma:4b` | 4B Local Med | $65.34$ | $63.95$ | $94.44$ | **$59.86$** | $71.56$ ($74.58$) | $69.57$ (**$71.19$**) | $56.48$ | $21.60$ | $87.83$ | $0.27$ |
| `ollama/qwen3:8b` | 8B Local Gen | $64.75$ | $64.86$ | $94.68$ | $58.09$ | **$75.68$** ($72.73$) | $63.22$ ($58.18$) | $58.52$ | $19.88$ | $85.47$ | $0.17$ |
| `ollama/llama3.1:8b` | 8B Local Gen | $62.75$ | $60.20$ | $94.20$ | $53.61$ | $59.33$ ($59.65$) | $61.24$ ($59.65$) | $55.84$ | $18.96$ | $87.95$ | $0.17$ |
| `ollama/gemma4:12b` | 12B Local Gen | $65.91$ | **$66.55$** | **$94.90$** | $58.68$ | $73.11$ (**$77.97$**) | **$70.30$ ($71.19$)** | $55.79$ | $20.05$ | $86.45$ | $0.03$ |
| `ollama/medgemma:27b` | 27B Local Med | $63.85$ | $63.67$ | $94.55$ | $58.60$ | $61.30$ ($65.57$) | $56.83$ ($59.02$) | $56.05$ | $19.83$ | **$87.96$** | $0.03$ |
| `qwen/qwen3.8-27b` | 27B Cloud Gen | **$65.95$** | $66.01$ | $94.88$ | $58.09$ | $66.50$ ($70.00$) | $68.22$ ($63.33$) | **$59.18$** | $19.32$ | $86.97$ | **$0.00$** |
| `openai/gpt-oss-120b` | 120B Cloud Gen | $62.59$ | $65.69$ | $94.61$ | $57.05$ | $70.06$ ($73.68$) | $68.44$ ($66.67$) | $55.96$ | $21.31$ | $86.66$ | $0.07$ |
| *`gemma4:12b` (`ner-repair`)* | *12B Local Gen* | *$65.74$* | *<u>**$67.31$**</u>* | *<u>**$95.03$**</u>* | *$59.60$* | *$69.97$ ($75.86$)* | *$66.83$ ($68.97$)* | *$55.34$* | *$20.90$* | *$86.31$* | *$0.13$* |

*7-Model Pooled Entity-Injection Paradox ($N = 210$ paired blocks):* `ner-guided` vs. `few-shot` drops SARI **$-6.60$ ($p = 2.5\times 10^{-21}, d_z = -0.81$)**, ROUGE-L **$-8.63$ ($p = 1.5\times 10^{-24}$)**, BERTScore **$-1.62$ ($p = 8.6\times 10^{-27}$)**, AlignScore **$-4.15$ ($p = 1.2\times 10^{-6}$)**, and RadGraph-Ref **$-7.28$ ($p = 4.3\times 10^{-17}, d_z = -0.70$)**; `few-shot` vs. `zero-shot` lifts SARI **$+3.44$ ($p = 7.8\times 10^{-13}$)**, AlignScore **$+4.29$ ($p = 9.3\times 10^{-8}$)**, and RadGraph-Ref **$+4.82$ ($p = 4.2\times 10^{-10}$)**.

### 4B. 5-Model Edge-to-Cloud `gliner-guided` Scaling Curve (2B → 120B, 100% Scored)

| Model | Params | SARI $\uparrow$ | R-L $\uparrow$ | Align $\uparrow$ | CB-Ref (µ) $\uparrow$ | CB-Src (µ) $\uparrow$ | RG-Ref $\uparrow$ | RG-Src | FRE $\uparrow$ | Neg. Pres. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ollama/gemma4:e2b` | 2B | $58.78$ | $57.01$ | $53.05$ | $71.74$ ($72.13$) | **$68.67$ ($68.85$)** | $49.63$ | $21.17$ | **$91.53$** | $96.7\%$ |
| `ollama/llama3.2:3b` | 3B | $57.29$ | $50.43$ | $46.78$ | $46.91$ ($54.24$) | $54.17$ ($61.02$) | $45.97$ | $20.49$ | $85.22$ | $95.7\%$ |
| `ollama/medgemma:4b` | 4B Med | $56.50$ | $54.45$ | **$59.96$** | $62.67$ ($68.97$) | $68.46$ (**$72.41$**) | $45.50$ | $33.12$ | $77.84$ | $96.7\%$ |
| `qwen/qwen3.8-27b` | 27B | $58.15$ | $58.05$ | $52.58$ | **$82.06$ ($76.67$)** | $67.11$ ($63.33$) | $51.26$ | $24.30$ | $89.79$ | **$100.0\%$** |
| `openai/gpt-oss-120b` | 120B | **$59.32$** | **$60.64$** | $54.54$ | $65.68$ ($66.67$) | $61.56$ ($56.14$) | **$53.29$** | $22.05$ | $89.40$ | **$100.0\%$** |

---

## Table 5: Experiment 3 & 4 Repair Mechanics, Guardrail Efficiency & Clinical Safety Audit

| Model | Strategy | Triggered (Skipped) | Accepted / Rejected | Mean Repair Lat. | Neg. Pres. (92) | Lat. Pres. (15) | Temp. Pres. (14) | `XXXX` Leak (9) | Brackets (30) | Trunc. |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`medgemma:4b`** | `gliner-negscope-repair` | $30/30$ ($0\%$) | $1$ edited | $19.65\text{ s}$ | **$100.0\%$** | $86.7\%$ | $57.1\%$ | $0/9$ | $0$ | $0$ |
| | **`guarded-selective-repair`** | **$4/30$ ($86.7\%$)** | **$2$ acc / $2$ rej** | **$5.55\text{ s}$** | **$100.0\%$** | **$93.3\%$** | $57.1\%$ | **$0/9$** | **$0$** | **$0$** |
| **`qwen3.8-27b`** | `gliner-negscope-repair` | $30/30$ ($0\%$) | $1$ edited | $3.61\text{ s}$ | **$100.0\%$** | **$100.0\%$** | **$92.9\%$** | $0/9$ | $0$ | $0$ |
| | **`guarded-selective-repair`** | **$1/30$ ($96.7\%$)** | **$1$ acc / $0$ rej** | **$0.03\text{ s}$** | **$100.0\%$** | **$100.0\%$** | **$92.9\%$** | **$0/9$** | **$0$** | **$0$** |
| **`gpt-oss-120b`** | `gliner-repair-fewshot` | $30/30$ ($0\%$) | $10$ edited | $10.68\text{ s}$ | $97.8\%$ | $93.3\%$ | $92.9\%$ | $4/9$ | $1$ | **$1$** |
| | `gliner-negscope-repair` | $30/30$ ($0\%$) | $5$ edited | $5.38\text{ s}$ | **$100.0\%$** | **$100.0\%$** | **$92.9\%$** | $3/9$ | $3$ | **$0$** |
| | **`guarded-selective-repair`** | **$5/30$ ($83.3\%$)** | **$5$ acc / $0$ rej** | **$0.36\text{ s}$** | **$100.0\%$** | **$100.0\%$** | **$92.9\%$** | **$0/9$** | **$0$** | **$0$** |
| **Pooled ($N=90$)** | `gliner-negscope-repair` | $90/90$ ($0\%$) | $7$ edited | $9.55\text{ s}$ | **$100.0\%$** | $95.6\%$ | $81.0\%$ | $3/9$ | $3/90$ | **$0$** |
| | **`guarded-selective-repair`** | **$10/90$ ($88.9\%$)** | **$8$ acc / $2$ rej** | **$1.98\text{ s}$** | **$100.0\%$** | **$97.8\%$** | $81.0\%$ | **$0/9$** | **$0/90$** | **$0$** |

---

## Ready-to-Paste ACL / EMNLP `booktabs` LaTeX Table: Experiment 3 Constructive Ablation

```latex
\begin{table*}[t]
\centering
\small
\setlength{\tabcolsep}{4.5pt}
\begin{tabular}{llccccccccr}
\toprule
\textbf{Model} & \textbf{Strategy} & \textbf{SARI}$\uparrow$ & \textbf{R-L}$\uparrow$ & \textbf{BS-F1}$\uparrow$ & \textbf{Align}$\uparrow$ & \textbf{CB-$\mu$ (Ref)}$\uparrow$ & \textbf{RG-Ref}$\uparrow$ & \textbf{RG-Src} & \textbf{FRE}$\uparrow$ & \textbf{Jargon}$\downarrow$ \\
\midrule
\multirow{5}{*}{\texttt{medgemma:4b}}
 & \texttt{few-shot} (baseline)        & 65.34 & 63.95 & 94.44 & 59.86 & 74.58 & 56.48 & 21.60 & 87.83 & 0.27 \\
 & \texttt{gliner-guided} (naive)      & 56.50 & 54.45 & 93.03 & \textbf{59.96} & 68.97 & 45.50 & 33.12$^\ddagger$ & 77.84 & 1.43 \\
 & \texttt{gliner-negscope-guided}     & 58.58 & 56.39 & 93.50 & 55.83 & 66.67 & 48.22 & 21.30 & \textbf{89.22} & 0.23 \\
 & \texttt{gliner-negscope-fewshot}    & 63.62 & 62.61 & 94.38 & 58.71 & \textbf{78.57} & 55.74 & 20.15 & 87.52 & 0.33 \\
 & \texttt{gliner-negscope-repair}     & \textbf{65.44} & \textbf{64.23} & \textbf{94.58} & 59.86 & 74.58 & \textbf{56.52} & 21.62 & 87.83 & \textbf{0.20} \\
\midrule
\multirow{5}{*}{\texttt{qwen3.8-27b}}
 & \texttt{few-shot} (baseline)        & 65.95 & 66.01 & 94.88 & \textbf{58.09} & 70.00 & 59.18 & 19.32 & 86.97 & \textbf{0.00} \\
 & \texttt{gliner-guided} (naive)      & 58.15 & 58.05 & 93.52 & 52.58 & \textbf{76.67} & 51.26 & 24.30 & 89.79 & 0.03 \\
 & \texttt{gliner-negscope-guided}     & 59.22 & 57.97 & 93.68 & 52.40 & 73.68 & 51.74 & 20.93 & \textbf{90.35} & 0.07 \\
 & \texttt{gliner-negscope-fewshot}    & 63.21 & 64.30 & 94.61 & 56.48 & 73.68 & 56.90 & 20.81 & 86.81 & \textbf{0.00} \\
 & \texttt{gliner-negscope-repair}     & \underline{\textbf{66.03}} & \underline{\textbf{66.51}} & \underline{\textbf{95.02}} & \textbf{58.09} & 71.19 & \underline{\textbf{59.31}} & 19.23 & 86.97 & \textbf{0.00} \\
\midrule
\multirow{6}{*}{\texttt{gpt-oss-120b}}
 & \texttt{few-shot} (baseline)        & \textbf{62.59} & \textbf{65.69} & \textbf{94.61} & 57.05 & \textbf{73.68} & \textbf{55.96} & 21.31 & 86.66 & \textbf{0.07} \\
 & \texttt{gliner-guided} (naive)      & 59.32 & 60.64 & 92.76 & 54.54 & 66.67 & 53.29 & 22.05 & \textbf{89.40} & 0.10 \\
 & \texttt{gliner-negscope-guided}     & 59.16 & 61.12 & 93.06 & 53.21 & 72.73 & 53.81 & 21.12 & 88.94 & \textbf{0.07} \\
 & \texttt{gliner-negscope-fewshot}    & 61.08 & 62.23 & 93.61 & 55.56 & 69.09 & 53.40 & 21.46 & 87.70 & \textbf{0.07} \\
 & \texttt{gliner-repair-fewshot} (naive) & 58.98 & 61.91 & 93.80 & \textbf{58.50} & 73.08 & 52.18 & 25.39 & 83.73 & 0.37 \\
 & \texttt{gliner-negscope-repair}     & 62.44 & 65.49 & 94.54 & 56.61 & \textbf{73.68} & 55.75 & 21.40 & 86.44 & 0.13 \\
\midrule
\multirow{5}{*}{\textbf{Pooled ($N{=}90$)}}
 & \texttt{gliner-guided} (naive)      & 57.99 & 57.71 & 93.10 & 55.69 & 70.86 & 50.02 & 26.49 & 85.68 & 0.52 \\
 & \texttt{gliner-negscope-guided}     & 58.99 & 58.49 & 93.41 & 53.82 & 70.93 & 51.26 & 21.12 & \textbf{89.50} & 0.12 \\
 & \texttt{gliner-negscope-fewshot}    & 62.64 & 63.05 & 94.20 & 56.92 & \textbf{73.81} & 55.35 & 20.81 & 87.34 & 0.13 \\
 & \texttt{gliner-negscope-repair}     & \textbf{64.64} & 65.41 & 94.71 & \textbf{58.19} & 73.14 & 57.19 & 20.75 & 87.08 & 0.11 \\
 & \texttt{guarded-selective-repair}   & 64.63 & \textbf{65.59} & \textbf{94.76} & 57.80 & 73.56 & \textbf{57.31} & \textbf{20.43} & 87.15 & \textbf{0.08} \\
\bottomrule
\end{tabular}
\caption{Experiments 3 \& 4 constructive ablations: Negation-Scoped GLiNER (\texttt{gliner-negscope-*}) and GLiNER-free Deterministic Guardrail (\texttt{guarded-selective-repair}) vs. naive GLiNER and \texttt{few-shot} baselines ($N{=}30$/cell; pooled $N{=}90$). \texttt{guarded-selective-repair} achieves the highest pooled ROUGE-L, BERTScore ($p_{\text{Holm}}{=}0.023$ vs. \texttt{few-shot}), RadGraph-Ref, and clinical hygiene ($100\%$ negation, $97.8\%$ laterality, $0$ \texttt{XXXX}, $0$ brackets) while skipping $88.9\%$ of Stage-3 repair calls.}
\label{tab:exp3_ablation}
\end{table*}
```
