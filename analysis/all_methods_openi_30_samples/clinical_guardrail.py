"""
analysis/all_methods_openi_30_samples/clinical_guardrail.py
───────────────────────────────────────────────────────────
Deterministic Clinical Safety Verifier & Hard Non-Regression Acceptance Gate
for Selective Targeted Repair (`guarded-selective-repair`).

Architecture (zero external model weights, <1 ms per report on CPU):
  1. `verify_draft(source_text, draft_text)` audits a lay simplification draft
     across 8 deterministic clinical safety & simplification invariants:
       - truncation          : empty / mid-sentence cutoff / severe under-length
       - duplication         : verbatim repeated multi-sentence blocks (>=2 repeated
                               distinct sentences or long repeated sentence)
       - missing_negation    : critical ruled-out clinical concepts dropped or
                               un-negated in the draft
       - missing_laterality  : 'left', 'right', or 'bilateral' dropped from draft
       - missing_temporal    : comparative/progression cues ('stable', 'unchanged',
                               'prior', 'interval', comparative 'increased'/'decreased',
                               'chronic') omitted from draft
       - missing_measurement : numeric clinical measurements with units (mm, cm, %,
                               mL, mg, etc.) dropped or altered from draft
       - residual_jargon     : high-severity technical radiology jargon retained
       - format_hygiene      : leaked de-identification tokens ('XXXX'), parenthetical
                               or bracketed glosses, markdown/bullets, or medical advice
  2. `format_targeted_deficits(report)` builds a concise, surgical deficit list so
     Stage-3 LLM repair runs ONLY when flagged and knows the exact issues to fix.
  3. `evaluate_repair_candidate(source_text, draft_text, candidate_text)` applies a
     hard deterministic non-regression acceptance gate:
       - Rejects any candidate that truncates, adds negation omissions, increases
         total clinical jargon, collapses readability (FRE drop > 10 pts), or fails
         to strictly reduce violation severity — falling back cleanly to `draft_text`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple


# ══════════════════════════════════════════════════════════════════════════════
# 1. LEXICONS & CLINICAL INVARIANT PATTERNS
# ══════════════════════════════════════════════════════════════════════════════

# High-severity technical medical jargon that should be translated into everyday English
HIGH_SEVERITY_JARGON_PATTERNS: List[Tuple[str, str]] = [
    ("cardiomediastinal", r"\bcardiomediastinal\b"),
    ("silhouette", r"\bsilhouette\b"),
    ("pneumothorax", r"\bpneumothor(?:ax|aces)\b"),
    ("pleural effusion", r"\bpleural\s+effusions?\b"),
    ("effusion", r"\beffusions?\b"),
    ("consolidation", r"\bconsolidation\b"),
    ("atelectasis", r"\batelectasis\b"),
    ("opacity", r"\bopacit(?:y|ies)\b"),
    ("infiltrate", r"\binfiltrates?\b"),
    ("cardiomegaly", r"\bcardiomegaly\b"),
    ("mediastinal/mediastinum", r"\bmediastin(?:al|um)\b"),
    ("parenchyma", r"\bparenchym(?:a|al)\b"),
    ("tortuous", r"\btortuous\b"),
    ("atherosclerosis", r"\batherosclero(?:sis|tic)\b"),
    ("emphysema", r"\bemphysema(?:tous)?\b"),
    ("osseous", r"\bosseous\b"),
    ("interstitial", r"\binterstitial\b"),
    ("pulmonary edema", r"\bpulmonary\s+edema\b"),
    ("edema", r"\bedema\b"),
    ("bibasilar", r"\bbibasilar\b"),
    ("perihilar", r"\bperihilar\b"),
    ("costophrenic", r"\bcostophrenic\b"),
    ("hemidiaphragm", r"\bhemidiaphragm\b"),
    ("sternotomy", r"\bsternotomy\b"),
    ("granuloma", r"\bgranulomas?\b"),
    ("degenerative", r"\bdegenerative\b"),
    ("thoracic", r"\bthoracic\b"),
    ("cardiopulmonary", r"\bcardiopulmonary\b"),
    ("vasculature", r"\bvasculature\b"),
    ("hilar", r"\bhilar\b"),
    ("apical", r"\bapical\b"),
    ("subsegmental", r"\bsubsegmental\b"),
    ("hyperinflation", r"\bhyperinflat(?:ed|ion)\b"),
    ("hyperexpansion", r"\bhyperexpan(?:ded|sion)\b"),
    ("ectatic", r"\bectatic\b"),
    ("spondylosis", r"\bspondylosis\b"),
    ("osteophytes", r"\bosteophytes?\b"),
    ("cholecystectomy", r"\bcholecystectomy\b"),
    ("airspace", r"\bairspace\b"),
    ("pneumoperitoneum", r"\bpneumoperitoneum\b"),
    ("subdiaphragmatic", r"\bsubdiaphragmatic\b"),
    ("eventration", r"\beventration\b"),
    ("bronchovascular", r"\bbronchovascular\b"),
    ("pleural", r"\bpleural\b"),
    ("fibrosis/fibrotic", r"\bfibro(?:sis|tic)\b"),
    ("congestion", r"\bcongestion\b"),
    ("kyphosis", r"\bkypho(?:sis|tic)\b"),
    ("scoliosis", r"\bscoliosis\b"),
    ("hiatal", r"\bhiatal\b"),
]

# Mild/borderline terms tracked for non-regression (never allowed to be newly injected by repair)
BORDERLINE_JARGON_PATTERNS: List[Tuple[str, str]] = [
    ("calcified/calcification", r"\bcalcifi(?:ed|cation|cations)\b"),
    ("nodule/nodular", r"\bnodul(?:e|es|ar)\b"),
    ("contour", r"\bcontour\b"),
    ("lung volumes", r"\blung\s+volumes\b"),
    ("vascular", r"\bvascular\b"),
]

_HIGH_JARGON_RES = [(name, re.compile(pat, re.I)) for name, pat in HIGH_SEVERITY_JARGON_PATTERNS]
_ALL_JARGON_RES = _HIGH_JARGON_RES + [(name, re.compile(pat, re.I)) for name, pat in BORDERLINE_JARGON_PATTERNS]

# Critical negated clinical concepts: (label, source_pattern, acceptable_draft_patterns, plain_hint)
NEGATED_CONCEPTS: List[Tuple[str, str, List[str], str]] = [
    (
        "pneumothorax",
        r"\b(?:no|without|negative\s+for|absent|free\s+of|ruled\s+out)[^.;\n]*\bpneumothor",
        [
            r"\b(?:no|not|without|nor|neither|free\s+of|absent)\b[^.;\n]*\b(?:air|pneumothor|collapsed)",
            r"n't\b[^.;\n]*\b(?:air|pneumothor|collapsed)",
        ],
        "no air outside the lungs / no collapsed lung",
    ),
    (
        "pleural_effusion",
        r"\b(?:no|without|negative\s+for|absent|free\s+of|ruled\s+out)[^.;\n]*\b(?:pleural\s+)?effusion",
        [
            r"\b(?:no|not|without|nor|neither|free\s+of|absent)\b[^.;\n]*\b(?:fluid|effusion)",
            r"n't\b[^.;\n]*\b(?:fluid|effusion)",
        ],
        "no fluid around the lungs",
    ),
    (
        "consolidation_opacity_infiltrate",
        r"\b(?:no|without|negative\s+for|absent|free\s+of|ruled\s+out)[^.;\n]*\b(?:consolidation|opacit|infiltrate|pneumonia)",
        [
            r"\b(?:no|not|without|nor|neither|free\s+of|absent)\b[^.;\n]*\b(?:infection|pneumonia|consolidation|fluid|cloud|spot|patch|shadow|opacit|infiltrat|area|collapse|problem)",
            r"n't\b[^.;\n]*\b(?:infection|pneumonia|consolidation|fluid|cloud|spot|patch|shadow|opacit|infiltrat|problem)",
            r"\bclear\b",
        ],
        "no sign of lung infection / cloudy area",
    ),
    (
        "acute_cardiopulmonary_or_bony",
        r"\b(?:no|without|negative\s+for|absent)[^.;\n]*\bacute\b[^.;\n]*(?:cardiopulmonary|cardiothoracic|disease|process|abnormality|finding|infiltrate|osseous|bony|fracture)",
        [
            r"\b(?:no|not|without|nor|neither|absent)\b[^.;\n]*\b(?:sudden|new|urgent|acute|serious|immediate|active|recent|broken|bone|heart|lung)",
            r"n't\b[^.;\n]*\b(?:sudden|new|urgent|acute|serious|immediate|active|recent|broken|bone|heart|lung)",
            r"\b(?:healthy|normal|intact)\b",
        ],
        "no sudden/urgent heart, lung, or bone problem",
    ),
    (
        "edema_congestion",
        r"\b(?:no|without|negative\s+for|absent)[^.;\n]*\b(?:edema|congestion)",
        [
            r"\b(?:no|not|without|nor|neither|absent)\b[^.;\n]*\b(?:fluid|swelling|edema|congestion|buildup)",
            r"n't\b[^.;\n]*\b(?:fluid|swelling|edema|congestion|buildup)",
        ],
        "no fluid buildup or swelling in the lungs",
    ),
    (
        "fracture",
        r"\b(?:no|without|negative\s+for|absent)[^.;\n]*\bfracture",
        [
            r"\b(?:no|not|without|nor|neither|absent)\b[^.;\n]*\b(?:fracture|broken|break|bone\s+problem|bone\s+injury)",
            r"n't\b[^.;\n]*\b(?:fracture|broken|break)",
            r"\bbones?\b[^.;\n]*\b(?:intact|normal|healthy|fine|okay)\b",
        ],
        "no broken bones",
    ),
    (
        "mass_nodule_lesion",
        r"\b(?:no|without|negative\s+for|absent)[^.;\n]*\b(?:mass|nodule|lesion|tumor)\b",
        [
            r"\b(?:no|not|without|nor|neither|absent)\b[^.;\n]*\b(?:mass|nodule|lesion|tumor|lump|spot|growth|abnormal\s+area)",
            r"n't\b[^.;\n]*\b(?:mass|nodule|lesion|tumor|lump|spot|growth)",
        ],
        "no lump, spot, or abnormal growth",
    ),
]

# Temporal / comparative cues (disambiguated from static imaging descriptors like "increased opacity")
TEMPORAL_CUES: Dict[str, Tuple[str, List[str], str]] = {
    "stable": (
        r"\bstable\b",
        [r"\bstable\b", r"\bsame\b", r"\bunchanged\b", r"\bno\s+change\b", r"\bnot\s+changed\b", r"\bstayed\b", r"\bsimilar\b", r"\bsteady\b", r"\bhasn't\s+changed\b"],
        "looks the same / unchanged from before",
    ),
    "unchanged": (
        r"\bunchanged\b",
        [r"\bunchanged\b", r"\bsame\b", r"\bno\s+change\b", r"\bnot\s+changed\b", r"\bstayed\b", r"\bstable\b", r"\bsimilar\b", r"\bhasn't\s+changed\b"],
        "has not changed from before",
    ),
    "prior": (
        r"\bprior\b",
        [r"\bprior\b", r"\bprevious\b", r"\bearlier\b", r"\blast\b", r"\bbefore\b", r"\bpast\b", r"\bold\b", r"\bcompared\b"],
        "past / previous / earlier",
    ),
    "previous": (
        r"\bprevious\b",
        [r"\bprior\b", r"\bprevious\b", r"\bearlier\b", r"\blast\b", r"\bbefore\b", r"\bpast\b", r"\bold\b", r"\bcompared\b"],
        "previous / earlier",
    ),
    "interval": (
        r"\binterval\b",
        [r"\binterval\b", r"\bsince\b", r"\bchange\b", r"\bchanged\b", r"\bprevious\b", r"\blast\b", r"\bprior\b", r"\bnew\b", r"\bnewly\b", r"\bremoved\b", r"\bdeveloped\b", r"\bappeared\b", r"\bcompared\b"],
        "new / changed since the last exam",
    ),
    "increased_comparative": (
        # Matches comparative progression ("interval increased", "has increased", "increased in size", "increased compared")
        # while ignoring static imaging-density modifiers like "increased opacity" / "increased density" / "increased markings".
        r"\b(?:interval\s+increased|has\s+increased|have\s+increased|increased\s+(?:in\s+size|since|compared|from)|worsened|enlarged\s+since)\b",
        [r"\bincreased\b", r"\bbigger\b", r"\blarger\b", r"\bmore\b", r"\bgrown\b", r"\bworse\b", r"\bmore\s+noticeable\b"],
        "increased / more noticeable since before",
    ),
    "decreased_comparative": (
        r"\b(?:interval\s+decreased|has\s+decreased|have\s+decreased|decreased\s+(?:in\s+size|since|compared|from)|improved\s+since|resolved\s+since)\b",
        [r"\bdecreased\b", r"\bsmaller\b", r"\bless\b", r"\bimproved\b", r"\breduced\b", r"\bgone\b", r"\bcleared\b"],
        "decreased / improved since before",
    ),
    "chronic": (
        r"\b(?:chronic|long[- ]standing)\b",
        [r"\bchronic\b", r"\blong[- ]term\b", r"\blong[- ]standing\b", r"\bold\b", r"\bover\s+time\b", r"\bwear\s+and\s+tear\b", r"\bpast\b", r"\bfor\s+a\s+long\s+time\b"],
        "long-term / long-standing",
    ),
}

# Numeric measurements with clinical units (e.g. "2.3 cm", "12 mm", "3.2 x 1.8 cm", "45%", "500 mL", "10 mg")
_MEASUREMENT_RE = re.compile(
    r"\b(\d+(?:\.\d+)?(?:\s*[x×]\s*\d+(?:\.\d+)?){0,2})\s*"
    r"(mm|cm|mL|ml|cc|mg|mcg|g|kg|L|Fr|french|%|degrees?|deg|bpm|mmHg|HU)\b",
    re.I,
)

_DEID_RE = re.compile(r"\bX{3,}\b")
_BRACKET_RE = re.compile(r"[\(\)\[\]]")
_MARKDOWN_BULLET_RE = re.compile(r"(?:^\s*[-*•]\s+|\*\*|##)", re.M)
_ADVICE_RE = re.compile(
    r"\b(?:talk\s+to\s+your\s+doctor|consult\s+(?:your\s+)?(?:doctor|physician)|"
    r"follow\s+up\s+with\s+your\s+doctor|seek\s+medical\s+attention|please\s+discuss\s+with)\b",
    re.I,
)

# Severity weights for strict improvement comparison in the acceptance gate
SEVERITY_WEIGHTS: Dict[str, int] = {
    "truncation": 10,
    "missing_negation": 10,
    "missing_measurement": 8,
    "missing_laterality": 6,
    "missing_temporal": 4,
    "duplication": 4,
    "residual_jargon": 3,
    "deid_leakage": 3,
    "format_violation": 2,
    "advice_leakage": 2,
}


# ══════════════════════════════════════════════════════════════════════════════
# 2. LIGHTWEIGHT PURE-PYTHON READABILITY & JARGON HELPERS (OFFLINE-SAFE)
# ══════════════════════════════════════════════════════════════════════════════

def _approx_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def approx_flesch_reading_ease(text: str) -> float:
    """Dependency-free Flesch Reading Ease approximation for offline acceptance gating."""
    words = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", text)
    if not words:
        return 0.0
    sents = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    n_sents = max(1, len(sents))
    n_words = len(words)
    n_sylls = sum(_approx_syllables(w) for w in words)
    return round(206.835 - 1.015 * (n_words / n_sents) - 84.6 * (n_sylls / n_words), 2)


def find_high_severity_jargon(text: str) -> List[str]:
    found: List[str] = []
    for name, rx in _HIGH_JARGON_RES:
        if rx.search(text):
            found.append(name)
    return found


def count_all_jargon(text: str) -> int:
    return sum(len(rx.findall(text)) for _, rx in _ALL_JARGON_RES)


# ══════════════════════════════════════════════════════════════════════════════
# 3. STRUCTURED VIOLATION REPORT & DETERMINISTIC VERIFIER
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class GuardrailViolation:
    category: str          # e.g. "missing_laterality", "residual_jargon", "duplication"
    severity: int          # numeric weight from SEVERITY_WEIGHTS
    item: str              # exact source span / cue / defect identifier
    instruction: str       # surgical plain-English fix instruction for Stage-3 repair


@dataclass
class GuardrailReport:
    violations: List[GuardrailViolation] = field(default_factory=list)
    total_jargon_count: int = 0
    approx_fre: float = 0.0

    @property
    def has_violations(self) -> bool:
        return len(self.violations) > 0

    @property
    def severity_score(self) -> int:
        return sum(v.severity for v in self.violations)

    @property
    def categories(self) -> List[str]:
        return sorted({v.category for v in self.violations})

    def to_dict(self) -> Dict[str, Any]:
        return {
            "num_violations": len(self.violations),
            "severity_score": self.severity_score,
            "categories": self.categories,
            "total_jargon_count": self.total_jargon_count,
            "approx_fre": self.approx_fre,
            "violations": [asdict(v) for v in self.violations],
        }


def _check_duplication(text: str) -> Optional[str]:
    """
    Detects verbatim multi-sentence block duplication (e.g., repeated paragraphs in
    Open-i XML like 2072.xml) or long verbatim repeated sentences (>=12 words), while
    ignoring benign short Findings+Impression overlaps like 'The lungs are clear.'
    """
    raw_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if s.strip()]
    # Strip leading numbering like "1. " or "2. " for comparison
    norm_sents = [re.sub(r"^\d+\.\s*", "", s).lower().strip() for s in raw_sents]
    seen: Dict[str, int] = {}
    dup_distinct: List[str] = []
    long_dup: Optional[str] = None
    for s in norm_sents:
        words = s.split()
        if len(words) < 4:
            continue
        seen[s] = seen.get(s, 0) + 1
        if seen[s] == 2:
            dup_distinct.append(s)
            if len(words) >= 12 and long_dup is None:
                long_dup = s
    if len(dup_distinct) >= 2:
        return f"{len(dup_distinct)} repeated sentences (duplicated block)"
    if long_dup is not None:
        return f"repeated long sentence: '{long_dup[:60]}...'"
    return None


def verify_draft(source_text: str, draft_text: str) -> GuardrailReport:
    """
    Runs all 8 deterministic clinical safety & simplification checks on `draft_text`
    relative to `source_text`. Runs in <1 ms on CPU with zero external dependencies.
    """
    src = (source_text or "").strip()
    out = (draft_text or "").strip()
    violations: List[GuardrailViolation] = []

    # 1. Truncation / empty output check
    src_words = len(src.split())
    out_words = len(out.split())
    if not out:
        violations.append(
            GuardrailViolation(
                category="truncation",
                severity=SEVERITY_WEIGHTS["truncation"],
                item="empty_output",
                instruction="The draft is empty. Write a complete plain-English summary of every finding in the report.",
            )
        )
        return GuardrailReport(violations=violations, total_jargon_count=0, approx_fre=0.0)

    if not re.search(r'[.!?]["\']?$', out):
        violations.append(
            GuardrailViolation(
                category="truncation",
                severity=SEVERITY_WEIGHTS["truncation"],
                item="incomplete_final_sentence",
                instruction="The draft ends mid-sentence without terminal punctuation. Complete all remaining findings from the report.",
            )
        )
    elif src_words >= 20 and out_words < max(8, int(0.35 * src_words)):
        violations.append(
            GuardrailViolation(
                category="truncation",
                severity=SEVERITY_WEIGHTS["truncation"],
                item=f"severe_underlength ({out_words}w vs {src_words}w src)",
                instruction="The draft is abnormally short and omits findings from the report. Ensure every finding in the report is included.",
            )
        )

    # 2. Multi-sentence block duplication check
    dup_reason = _check_duplication(out)
    if dup_reason:
        violations.append(
            GuardrailViolation(
                category="duplication",
                severity=SEVERITY_WEIGHTS["duplication"],
                item=dup_reason,
                instruction="Remove the duplicated repeated sentences/paragraph so each unique finding is stated once clearly.",
            )
        )

    # 3. Critical negated clinical concept preservation
    for label, src_pat, out_pats, hint in NEGATED_CONCEPTS:
        if re.search(src_pat, src, re.I):
            if not any(re.search(op, out, re.I) for op in out_pats):
                violations.append(
                    GuardrailViolation(
                        category="missing_negation",
                        severity=SEVERITY_WEIGHTS["missing_negation"],
                        item=label,
                        instruction=f"The original report explicitly rules out '{label.replace('_', ' ')}', but the draft missed or did not negate it. Include this clearly in plain English (e.g., '{hint}').",
                    )
                )

    # 4. Laterality preservation ('left', 'right', 'bilateral')
    for lat in ("left", "right", "bilateral"):
        if re.search(rf"\b{lat}\b", src, re.I):
            if lat == "bilateral":
                ok = bool(re.search(r"\b(?:bilateral|both|each|left\s+and\s+right|right\s+and\s+left)\b", out, re.I))
                hint = "'both lungs' or 'both sides'"
            else:
                ok = bool(re.search(rf"\b{lat}\b", out, re.I))
                hint = f"'{lat}'"
            if not ok:
                violations.append(
                    GuardrailViolation(
                        category="missing_laterality",
                        severity=SEVERITY_WEIGHTS["missing_laterality"],
                        item=lat,
                        instruction=f"The original report specifies side/laterality '{lat}', which is missing in the draft. State the exact side clearly using {hint}.",
                    )
                )

    # 5. Temporal / comparative cue preservation
    for cue, (src_pat, out_pats, hint) in TEMPORAL_CUES.items():
        if re.search(src_pat, src, re.I):
            if not any(re.search(op, out, re.I) for op in out_pats):
                cue_clean = cue.replace("_comparative", "")
                violations.append(
                    GuardrailViolation(
                        category="missing_temporal",
                        severity=SEVERITY_WEIGHTS["missing_temporal"],
                        item=cue_clean,
                        instruction=f"The original report notes a time/comparison cue ('{cue_clean}'), which was omitted from the draft. Include this comparison in plain English (e.g., '{hint}').",
                    )
                )

    # 6. Numeric measurement preservation (crucial for scaling / CT / MRI / pathology / discharge)
    src_measurements = _MEASUREMENT_RE.findall(src)
    seen_nums = set()
    for num_str, unit in src_measurements:
        # Extract individual numbers (e.g. "2.3 x 1.5" -> ["2.3", "1.5"])
        nums = re.findall(r"\d+(?:\.\d+)?", num_str)
        meas_label = f"{num_str} {unit}"
        if meas_label.lower() in seen_nums:
            continue
        seen_nums.add(meas_label.lower())
        if not all(re.search(rf"(?<!\d){re.escape(n)}(?!\d)", out) for n in nums):
            violations.append(
                GuardrailViolation(
                    category="missing_measurement",
                    severity=SEVERITY_WEIGHTS["missing_measurement"],
                    item=meas_label,
                    instruction=f"Keep the exact numeric measurement '{meas_label}' from the original report.",
                )
            )

    # 7. High-severity residual technical jargon
    high_jargon = find_high_severity_jargon(out)
    for term in high_jargon:
        violations.append(
            GuardrailViolation(
                category="residual_jargon",
                severity=SEVERITY_WEIGHTS["residual_jargon"],
                item=term,
                instruction=f"Replace the technical medical term '{term}' with everyday plain English.",
            )
        )

    # 8. De-identification leakage & format hygiene
    if _DEID_RE.search(out):
        violations.append(
            GuardrailViolation(
                category="deid_leakage",
                severity=SEVERITY_WEIGHTS["deid_leakage"],
                item="XXXX",
                instruction="Remove every 'XXXX' redaction placeholder cleanly so the sentence reads naturally in plain English — do NOT invent facts or flip positive/negative meaning around redacted words.",
            )
        )
    if _BRACKET_RE.search(out):
        violations.append(
            GuardrailViolation(
                category="format_violation",
                severity=SEVERITY_WEIGHTS["format_violation"],
                item="brackets_or_parentheses",
                instruction="Remove parentheses/brackets (e.g., '(COPD)' or '(the aorta)') and express the idea in smooth everyday sentences without brackets.",
            )
        )
    if _MARKDOWN_BULLET_RE.search(out):
        violations.append(
            GuardrailViolation(
                category="format_violation",
                severity=SEVERITY_WEIGHTS["format_violation"],
                item="markdown_or_bullets",
                instruction="Remove markdown formatting, headings, or bullet points and write as plain flowing sentences.",
            )
        )
    if _ADVICE_RE.search(out):
        violations.append(
            GuardrailViolation(
                category="advice_leakage",
                severity=SEVERITY_WEIGHTS["advice_leakage"],
                item="medical_advice",
                instruction="Remove unsolicited medical advice (such as 'talk to your doctor') that is not present in the original report.",
            )
        )

    return GuardrailReport(
        violations=violations,
        total_jargon_count=count_all_jargon(out),
        approx_fre=approx_flesch_reading_ease(out),
    )


def format_targeted_deficits(report: GuardrailReport) -> str:
    """Formats only the flagged deterministic deficits as a surgical repair checklist."""
    if not report.violations:
        return "- None (draft passed all checks)."
    lines = []
    for idx, v in enumerate(report.violations, 1):
        lines.append(f"{idx}. [{v.category.upper()}: {v.item}] {v.instruction}")
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════════════════
# 4. HARD DETERMINISTIC POST-REPAIR ACCEPTANCE GATE
# ══════════════════════════════════════════════════════════════════════════════

def evaluate_repair_candidate(
    source_text: str,
    draft_text: str,
    candidate_text: str,
    draft_report: Optional[GuardrailReport] = None,
    max_fre_drop: float = 10.0,
) -> Tuple[str, Dict[str, Any]]:
    """
    Hard non-regression acceptance gate comparing `candidate_text` against `draft_text`.

    Rejects `candidate_text` and falls back to `draft_text` if ANY of the following holds:
      1. Candidate triggers a truncation violation.
      2. Candidate introduces MORE missing_negation violations than draft.
      3. Candidate introduces MORE missing_measurement or missing_laterality violations than draft.
      4. Candidate increases total clinical jargon count above draft (anti-de-simplification gate).
      5. Candidate collapses readability (approx FRE drops by > `max_fre_drop` points while
         draft was already readable [FRE >= 60] and not truncated).
      6. Candidate does not strictly reduce total severity_score (or reduce violation count
         at equal severity).

    Returns:
      (final_text, gate_metadata_dict)
    """
    d_rep = draft_report if draft_report is not None else verify_draft(source_text, draft_text)
    c_rep = verify_draft(source_text, candidate_text)

    def _cat_count(rep: GuardrailReport, cat: str) -> int:
        return sum(1 for v in rep.violations if v.category == cat)

    reject_reasons: List[str] = []

    if _cat_count(c_rep, "truncation") > 0:
        reject_reasons.append("candidate_truncated")
    if _cat_count(c_rep, "missing_negation") > _cat_count(d_rep, "missing_negation"):
        reject_reasons.append("negation_regression")
    if _cat_count(c_rep, "missing_measurement") > _cat_count(d_rep, "missing_measurement"):
        reject_reasons.append("measurement_regression")
    if _cat_count(c_rep, "missing_laterality") > _cat_count(d_rep, "missing_laterality"):
        reject_reasons.append("laterality_regression")
    if c_rep.total_jargon_count > d_rep.total_jargon_count:
        reject_reasons.append(f"jargon_regression ({d_rep.total_jargon_count}->{c_rep.total_jargon_count})")
    if (
        _cat_count(d_rep, "truncation") == 0
        and d_rep.approx_fre >= 60.0
        and (d_rep.approx_fre - c_rep.approx_fre) > max_fre_drop
    ):
        reject_reasons.append(f"readability_collapse (FRE {d_rep.approx_fre:.1f}->{c_rep.approx_fre:.1f})")

    improved = (
        c_rep.severity_score < d_rep.severity_score
        or (c_rep.severity_score == d_rep.severity_score and len(c_rep.violations) < len(d_rep.violations))
    )
    if not improved:
        reject_reasons.append(
            f"no_severity_reduction ({d_rep.severity_score}->{c_rep.severity_score})"
        )

    accepted = len(reject_reasons) == 0
    final_text = candidate_text.strip() if accepted else draft_text.strip()
    meta = {
        "gate_decision": "accepted" if accepted else "rejected_fallback_to_draft",
        "reject_reasons": reject_reasons,
        "draft_audit": d_rep.to_dict(),
        "candidate_audit": c_rep.to_dict(),
        "final_audit": c_rep.to_dict() if accepted else d_rep.to_dict(),
    }
    return final_text, meta
