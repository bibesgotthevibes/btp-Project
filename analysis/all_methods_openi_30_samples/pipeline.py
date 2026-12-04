"""
analysis/all_methods_openi_30_samples/pipeline.py
─────────────────────────────────────────────────
Unified Pipeline to run all 6 simplification strategies on the Open-i 30-sample dataset
(datasets/radiology_reports/openi_30_samples/openi_30_samples.csv).

Supported Strategies:
  1. zero-shot             : Direct CXR simplification using system prompt rules only
  2. few-shot              : Direct CXR simplification with 3 curated Open-i train exemplars
  3. ner-guided            : 2-stage LLM NER JSON extraction -> entity-constrained CXR simplification
  4. ner-repair-fewshot    : Few-shot draft -> LLM plain-English findings checklist -> repair pass
  5. gliner-guided         : 2-stage local GLiNER extraction -> entity-constrained CXR simplification
  6. gliner-repair-fewshot : Few-shot draft -> local GLiNER checklist -> repair pass

Supported LLM Providers (same setup as analysis/gliner_ner/pipeline.py):
  - Groq Cloud API:
      • qwen/qwen3.8-27b
      • openai/gpt-oss-120b
  - Ollama Local Models:
      • ollama/medgemma:4b
      • ollama/gemma4:12b
      • ollama/gemma4:e2b
      • ollama/llama3.1:8b
      • ollama/llama3.2:3b
      • ollama/qwen3:8b
      (or any pulled ollama/<tag>)

Outputs are stored in this same directory:
  - analysis/all_methods_openi_30_samples/results.json
  - analysis/all_methods_openi_30_samples/results.csv

Usage:
  # Run all 6 strategies on all 30 samples for a model
  python -m analysis.all_methods_openi_30_samples.pipeline --models ollama/medgemma:4b

  # Run a subset of strategies in batches of 5 (resumes automatically on next run)
  python -m analysis.all_methods_openi_30_samples.pipeline --models qwen/qwen3.8-27b --strategies zero-shot few-shot ner-guided --n 5

  # Run multiple models across all 6 methods
  python -m analysis.all_methods_openi_30_samples.pipeline --models qwen/qwen3.8-27b openai/gpt-oss-120b ollama/medgemma:4b

  # Check progress (completed vs pending per model & strategy)
  python -m analysis.all_methods_openi_30_samples.pipeline --status

  # Backfill missing metrics (e.g. AlignScore) without re-running LLMs
  python -m analysis.all_methods_openi_30_samples.pipeline --rescore

  # Display benchmark summary leaderboard
  python -m analysis.all_methods_openi_30_samples.pipeline --summary
"""

import os
import re
import sys
import time
import json
import argparse
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

import pandas as pd


# ══════════════════════════════════════════════════════════════════════════════
# 1. PATH & ENVIRONMENT RESOLUTION (.env LOADING)
# ══════════════════════════════════════════════════════════════════════════════

def _load_env_file(path: Path):
    if not path.exists():
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip().strip("'\"")
                    if k and k not in os.environ:
                        os.environ[k] = v
    except Exception:
        pass


def _resolve_paths():
    curr = Path(__file__).resolve().parent
    repo_root = curr
    for parent in [curr] + list(curr.parents):
        if (parent / ".git").exists() or (parent / "analysis").exists() or (parent / "datasets").exists():
            repo_root = parent
            break
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    # Load environment files in precedence order:
    # local folder -> gliner_ner/.env -> analysis/.env -> root/.env
    _load_env_file(curr / ".env")
    _load_env_file(repo_root / "analysis" / "gliner_ner" / ".env")
    _load_env_file(repo_root / "analysis" / ".env")
    _load_env_file(repo_root / ".env")

    datasets_dir = repo_root / "datasets"
    results_dir = repo_root / "analysis" / "results"
    if not results_dir.exists():
        results_dir = repo_root / "results"

    # Store outputs directly in this script's directory (analysis/all_methods_openi_30_samples/)
    local_out_dir = curr
    return repo_root, datasets_dir, results_dir, local_out_dir


REPO_ROOT, DATASETS_DIR, RESULTS_DIR, LOCAL_OUT_DIR = _resolve_paths()
OUT_JSON = LOCAL_OUT_DIR / "results.json"
OUT_CSV = LOCAL_OUT_DIR / "results.csv"
OPENI_BASELINE_JSON = RESULTS_DIR / "openi" / "results.json"
OPENI_30_CSV = DATASETS_DIR / "radiology_reports" / "openi_30_samples" / "openi_30_samples.csv"

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

ALL_STRATEGIES = [
    "zero-shot",
    "few-shot",
    "ner-guided",
    "ner-repair-fewshot",
    "gliner-guided",
    "gliner-repair-fewshot",
]

# Experiment 3 constructive ablation strategies (negation-scoped, schema-complete GLiNER
# + anti-jargon lay-translation / plain-language-preserving repair)
NEGSCOPE_ABLATION_STRATEGIES = [
    "gliner-negscope-guided",
    "gliner-negscope-fewshot",
    "gliner-negscope-repair",
]

# Experiment 4: Deterministic Clinical Guardrail + Selective Targeted Repair (GLiNER-free)
GUARDED_REPAIR_STRATEGIES = [
    "guarded-selective-repair",
]

SUPPORTED_STRATEGIES = ALL_STRATEGIES + NEGSCOPE_ABLATION_STRATEGIES + GUARDED_REPAIR_STRATEGIES

GLINER_STRATEGIES = {
    "gliner-guided",
    "gliner-repair-fewshot",
    "gliner-negscope-guided",
    "gliner-negscope-fewshot",
    "gliner-negscope-repair",
}


# ══════════════════════════════════════════════════════════════════════════════
# 2. ENTITY LABELS & GLiNER EXTRACTOR (LAZY-LOADED ONLY FOR GLiNER STRATEGIES)
# ══════════════════════════════════════════════════════════════════════════════

DEFAULT_GLINER_MODEL = os.getenv("GLINER_MODEL_NAME", "Ihor/gliner-biomed-large-v1.0")

RADIOLOGY_ENTITY_LABELS = [
    "anatomical structure",
    "abnormal finding",
    "normal finding",
    "absent finding",
    "uncertain finding",
    "medical device",
    "measurement",
    "change over time",
]

DISCHARGE_ENTITY_LABELS = [
    "diagnosis", "medication", "procedure", "symptom", "vital sign", "lab result", "dosage", "date", "anatomical structure"
]

PATHOLOGY_ENTITY_LABELS = [
    "histological diagnosis", "tumor grade", "surgical margin", "anatomical structure", "biomarker", "measurement"
]


class GLiNERExtractor:
    """Self-contained GLiNER model wrapper for clinical entity extraction."""

    def __init__(self, model_name: str = DEFAULT_GLINER_MODEL, threshold: float = 0.4, device: Optional[str] = None):
        self.model_name = model_name
        self.threshold = threshold
        self.device = device
        self._model = None

    @property
    def model(self):
        if self._model is None:
            try:
                from gliner import GLiNER
            except ImportError:
                raise ImportError("GLiNER is not installed. Install with: pip install gliner")
            print(f"Loading GLiNER checkpoint: {self.model_name}...", flush=True)
            self._model = GLiNER.from_pretrained(self.model_name)
            if self.device:
                self._model = self._model.to(self.device)
        return self._model

    def predict_spans(self, text: str, labels: Optional[List[str]] = None, threshold: Optional[float] = None) -> List[Dict[str, Any]]:
        if not text or not text.strip():
            return []
        target_labels = labels or RADIOLOGY_ENTITY_LABELS
        thresh = threshold if threshold is not None else self.threshold
        return self.model.predict_entities(text, target_labels, threshold=thresh)

    def extract_structured_json(self, text: str, datatype: str = "radiology", labels: Optional[List[str]] = None, threshold: Optional[float] = None) -> Dict[str, Any]:
        if not labels:
            labels = DISCHARGE_ENTITY_LABELS if datatype == "discharge" else PATHOLOGY_ENTITY_LABELS if datatype == "pathology" else RADIOLOGY_ENTITY_LABELS

        spans = self.predict_spans(text, labels=labels, threshold=threshold)
        normal_findings, abnormal_findings, measurements, anatomical_structures, incidental_findings = [], [], [], [], []
        diagnoses, medications, procedures = [], [], []

        for ent in spans:
            lbl = ent["label"].lower().strip()
            val = ent["text"].strip()
            if not val:
                continue

            if lbl == "normal finding":
                if val not in normal_findings:
                    normal_findings.append(val)
            elif lbl in ("abnormal finding", "uncertain finding", "symptom"):
                abnormal_findings.append({
                    "finding": val,
                    "location": "",
                    "severity": "abnormal" if lbl != "uncertain finding" else "uncertain",
                    "confidence": round(ent.get("score", 1.0), 3),
                })
            elif lbl == "measurement":
                measurements.append({"structure": "", "value": val, "unit": ""})
            elif lbl == "anatomical structure":
                if val not in anatomical_structures:
                    anatomical_structures.append(val)
            elif lbl in ("medical device", "change over time"):
                incidental_findings.append(f"{lbl}: {val}")
            elif lbl in ("diagnosis", "histological diagnosis"):
                if val not in diagnoses:
                    diagnoses.append(val)
            elif lbl == "medication":
                medications.append({"name": val, "dosage": ""})
            elif lbl == "procedure":
                if val not in procedures:
                    procedures.append(val)

        return {
            "exam_info": {
                "modality": "Radiology" if datatype == "radiology" else datatype.title(),
                "body_region": "Chest" if datatype == "radiology" else None,
                "anatomical_structures_identified": anatomical_structures,
            },
            "normal_findings": normal_findings,
            "abnormal_findings": abnormal_findings,
            "measurements": measurements,
            "incidental_findings": incidental_findings,
            "diagnoses": diagnoses,
            "medications": medications,
            "procedures": procedures,
            "raw_spans": spans,
        }

    @staticmethod
    def to_retention_block(ner_data: Dict[str, Any]) -> str:
        lines = ["=== EXTRACTED CLINICAL ENTITIES — YOU MUST RETAIN ALL OF THESE ==="]
        exam = ner_data.get("exam_info", {})
        if exam.get("modality"):
            lines.append(f"Exam: {exam.get('modality')} (Region: {exam.get('body_region', 'N/A')})")
        normals = ner_data.get("normal_findings", [])
        if normals:
            lines.append("Normal structures (reassure about these):")
            for nf in normals:
                lines.append(f"  ✓ {nf}")
        abnormals = ner_data.get("abnormal_findings", [])
        if abnormals:
            lines.append("Abnormal findings (MUST explain all of these):")
            for af in abnormals:
                lines.append(f"  [ABNORMAL] {af.get('finding', '')}")
        measurements = ner_data.get("measurements", [])
        if measurements:
            lines.append("Measurements to include:")
            for m in measurements:
                lines.append(f"  • {m.get('value', '')}")
        lines.append("=================================================================")
        return "\n".join(lines)

    # ── Experiment 3: Negation-Scoped & Schema-Complete Extraction / Formatting ──
    _PRE_NEG_RE = re.compile(
        r"\b(?:no|not|without|negative\s+for|free\s+of|absent|absence\s+of|neither|nor|denies|ruled\s+out|"
        r"no\s+evidence\s+of|no\s+sign(?:s)?\s+of|no\s+definite|no\s+suspicious|no\s+focal|no\s+acute|"
        r"no\s+large|no\s+visualized|no\s+radiographic\s+evidence\s+of)\b",
        re.I,
    )
    _POST_NEG_RE = re.compile(
        r"^\s*(?:is\s+|are\s+)?(?:not\s+seen|not\s+identified|not\s+present|not\s+demonstrated|"
        r"absent|ruled\s+out|unlikely|excluded)\b",
        re.I,
    )
    _SCOPE_TERMINATOR_RE = re.compile(
        r"[.;:\n]|\b(?:but|however|although|though|except|aside\s+from|apart\s+from|whereas|while|other\s+than|otherwise)\b",
        re.I,
    )
    _NUMERIC_RE = re.compile(r"\d")
    _DEID_PLACEHOLDER_RE = re.compile(r"^(?:X+\s*)+$", re.I)
    _LEADING_NEG_RE = re.compile(r"^(?:no|without|negative\s+for|absence\s+of|no\s+evidence\s+of|no\s+signs?\s+of)\s+", re.I)

    @classmethod
    def _is_span_negated(cls, source_text: str, start: int, end: int) -> bool:
        """NegEx-style intra-sentence, clause-bounded negation-scope detector."""
        sent_start = max(
            source_text.rfind(".", 0, start),
            source_text.rfind("\n", 0, start),
            source_text.rfind(";", 0, start),
        )
        prefix = source_text[sent_start + 1 : start]
        term_matches = list(cls._SCOPE_TERMINATOR_RE.finditer(prefix))
        if term_matches:
            prefix = prefix[term_matches[-1].end() :]
        if cls._PRE_NEG_RE.search(prefix):
            return True
        sent_end_dot = source_text.find(".", end)
        sent_end = sent_end_dot if sent_end_dot != -1 else len(source_text)
        suffix = source_text[end:sent_end]
        return bool(cls._POST_NEG_RE.search(suffix))

    def extract_negscope_json(
        self,
        text: str,
        datatype: str = "radiology",
        labels: Optional[List[str]] = None,
        threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Negation-scoped, schema-complete GLiNER extraction for Experiment 3:
          1. Filters pure de-identification placeholders ('XXXX').
          2. Filters spurious non-numeric 'measurement' spans (requires a digit).
          3. Relabels 'abnormal finding' / 'uncertain finding' spans inside a negation
             scope to 'absent finding' (fixing GLiNER's 59.2% negation blindness).
          4. Deduplicates spans and preserves absent findings, medical devices, and
             changes over time alongside normal/abnormal/uncertain findings.
        """
        if not labels:
            labels = DISCHARGE_ENTITY_LABELS if datatype == "discharge" else PATHOLOGY_ENTITY_LABELS if datatype == "pathology" else RADIOLOGY_ENTITY_LABELS

        raw_spans = self.predict_spans(text, labels=labels, threshold=threshold)
        normal_findings: List[str] = []
        abnormal_findings: List[str] = []
        uncertain_findings: List[str] = []
        absent_findings: List[str] = []
        measurements: List[str] = []
        medical_devices: List[str] = []
        changes_over_time: List[str] = []
        anatomical_structures: List[str] = []

        seen: Dict[str, set] = {
            k: set() for k in ("normal", "abnormal", "uncertain", "absent", "measurement", "device", "change", "anatomy")
        }
        relabelled_to_absent = 0
        filtered_non_numeric_measurements = 0
        filtered_placeholders = 0

        def _add(bucket_key: str, target_list: List[str], value: str):
            norm = re.sub(r"\s+", " ", value.strip()).lower()
            if norm and norm not in seen[bucket_key]:
                seen[bucket_key].add(norm)
                target_list.append(value.strip())

        for ent in raw_spans:
            lbl = ent["label"].lower().strip()
            val = ent["text"].strip()
            if not val:
                continue
            if self._DEID_PLACEHOLDER_RE.fullmatch(val):
                filtered_placeholders += 1
                continue

            start = int(ent.get("start", 0))
            end = int(ent.get("end", start + len(val)))

            if lbl == "measurement":
                if not self._NUMERIC_RE.search(val):
                    filtered_non_numeric_measurements += 1
                    continue
                _add("measurement", measurements, val)
            elif lbl == "absent finding":
                cleaned_abs = self._LEADING_NEG_RE.sub("", val).strip() or val
                _add("absent", absent_findings, cleaned_abs)
            elif lbl in ("abnormal finding", "uncertain finding", "symptom"):
                if self._is_span_negated(text, start, end) or self._LEADING_NEG_RE.match(val):
                    relabelled_to_absent += 1
                    cleaned_abs = self._LEADING_NEG_RE.sub("", val).strip() or val
                    _add("absent", absent_findings, cleaned_abs)
                elif lbl == "uncertain finding":
                    _add("uncertain", uncertain_findings, val)
                else:
                    _add("abnormal", abnormal_findings, val)
            elif lbl == "normal finding":
                _add("normal", normal_findings, val)
            elif lbl == "medical device":
                _add("device", medical_devices, val)
            elif lbl == "change over time":
                _add("change", changes_over_time, val)
            elif lbl == "anatomical structure":
                _add("anatomy", anatomical_structures, val)

        return {
            "exam_info": {
                "modality": "Radiology" if datatype == "radiology" else datatype.title(),
                "body_region": "Chest" if datatype == "radiology" else None,
                "anatomical_structures_identified": anatomical_structures,
            },
            "normal_findings": normal_findings,
            "abnormal_findings": abnormal_findings,
            "uncertain_findings": uncertain_findings,
            "absent_findings": absent_findings,
            "measurements": measurements,
            "medical_devices": medical_devices,
            "changes_over_time": changes_over_time,
            "negscope_stats": {
                "raw_span_count": len(raw_spans),
                "relabelled_to_absent": relabelled_to_absent,
                "filtered_non_numeric_measurements": filtered_non_numeric_measurements,
                "filtered_placeholders": filtered_placeholders,
            },
            "raw_spans": raw_spans,
        }

    @staticmethod
    def to_negscope_retention_block(ner_data: Dict[str, Any]) -> str:
        """Formats all negation-verified clinical concepts for plain-English simplification."""
        lines = ["=== VERIFIED CLINICAL CONCEPTS (EXPRESS ALL OF THESE IN PLAIN ENGLISH) ==="]
        if ner_data.get("normal_findings"):
            lines.append("Normal findings:")
            for nf in ner_data["normal_findings"]:
                lines.append(f"  - Normal: {nf}")
        if ner_data.get("abnormal_findings"):
            lines.append("Present abnormal findings (explain clearly in everyday words):")
            for af in ner_data["abnormal_findings"]:
                lines.append(f"  - Present: {af}")
        if ner_data.get("uncertain_findings"):
            lines.append("Uncertain / possible findings (keep hedged as 'possible' or 'might be'):")
            for uf in ner_data["uncertain_findings"]:
                lines.append(f"  - Possible: {uf}")
        if ner_data.get("absent_findings"):
            lines.append("Absent / ruled-out findings (MUST stay clearly negated with 'no'):")
            for ab in ner_data["absent_findings"]:
                lines.append(f"  - Absent: No {ab}")
        if ner_data.get("measurements"):
            lines.append("Numeric measurements to keep exact:")
            for m in ner_data["measurements"]:
                lines.append(f"  - Measurement: {m}")
        if ner_data.get("medical_devices"):
            lines.append("Medical devices / lines / tubes:")
            for dev in ner_data["medical_devices"]:
                lines.append(f"  - Device: {dev}")
        if ner_data.get("changes_over_time"):
            lines.append("Comparisons / changes over time:")
            for ch in ner_data["changes_over_time"]:
                lines.append(f"  - Comparison: {ch}")
        lines.append("==========================================================================")
        return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════════════════
# 3. PROMPTS & SIMPLIFICATION LOGIC (ALL 6 STRATEGIES)
# ══════════════════════════════════════════════════════════════════════════════

from analysis.prompts.builder import build_prompt, build_ner_extraction_prompt
from analysis.prompts.json_parser import parse_json_from_llm_response, ner_json_to_retention_block
from analysis.prompts.radiology_prompts import (
    RADIOLOGY_CXR_SIMPLIFY_SYSTEM_PROMPT,
    RADIOLOGY_CXR_NER_GUIDED_SIMPLIFY_SYSTEM_PROMPT,
    RADIOLOGY_CXR_FINDINGS_EXTRACTION_PROMPT,
    RADIOLOGY_CXR_FINDINGS_EXAMPLE,
    RADIOLOGY_CXR_REPAIR_SYSTEM_PROMPT,
    RADIOLOGY_CXR_NEGSCOPE_SIMPLIFY_SYSTEM_PROMPT,
    RADIOLOGY_CXR_PLAIN_REPAIR_SYSTEM_PROMPT,
    RADIOLOGY_CXR_GUARDED_REPAIR_SYSTEM_PROMPT,
)
from analysis.all_methods_openi_30_samples.clinical_guardrail import (
    verify_draft,
    format_targeted_deficits,
    evaluate_repair_candidate,
)


def format_gliner_checklist(gliner_data: Dict[str, Any]) -> str:
    lines = []
    for nf in gliner_data.get("normal_findings", []):
        lines.append(f"- Normal: {nf}")
    for af in gliner_data.get("abnormal_findings", []):
        lines.append(f"- Abnormal: {af.get('finding', '')}")
    for raw in gliner_data.get("raw_spans", []):
        if raw.get("label") == "absent finding":
            lines.append(f"- Absent: No {raw.get('text', '')}")
    for m in gliner_data.get("measurements", []):
        lines.append(f"- Measurement: {m.get('value', '')}")
    return "\n".join(lines) if lines else "- All findings within normal limits."


def format_negscope_checklist(gliner_data: Dict[str, Any]) -> str:
    """Formats the negation-verified, schema-complete GLiNER checklist for gliner-negscope-repair."""
    lines = []
    for nf in gliner_data.get("normal_findings", []):
        lines.append(f"- Normal: {nf}")
    for af in gliner_data.get("abnormal_findings", []):
        lines.append(f"- Present finding: {af}")
    for uf in gliner_data.get("uncertain_findings", []):
        lines.append(f"- Possible/uncertain finding: {uf}")
    for ab in gliner_data.get("absent_findings", []):
        lines.append(f"- Absent finding: No {ab}")
    for m in gliner_data.get("measurements", []):
        lines.append(f"- Measurement: {m}")
    for dev in gliner_data.get("medical_devices", []):
        lines.append(f"- Medical device: {dev}")
    for ch in gliner_data.get("changes_over_time", []):
        lines.append(f"- Comparison/change over time: {ch}")
    return "\n".join(lines) if lines else "- All findings within normal limits."


def normalize_model_name(model_id: str) -> str:
    """Normalizes various model aliases to canonical IDs (matching analysis/gliner_ner/pipeline.py)."""
    m = model_id.strip()
    m_clean = m.lower().replace("-", "").replace(" ", "").replace("_", "").replace("/", "")
    if "gptoss" in m_clean or "gpt120" in m_clean or m.lower() in ("openai/gpt-oss-120b", "cerebras/gptoss", "gpt-oss"):
        return "openai/gpt-oss-120b"
    elif "qwen27" in m_clean or "qwen3.8" in m_clean or m.lower() in ("qwen/qwen3.8-27b", "cerebras/qwen3.8", "qwen"):
        return "qwen/qwen3.8-27b"
    elif "medgemma" in m_clean or "medgemma:4b" in m_clean or m.lower() in ("ollama/medgemma:4b", "medgemma4b"):
        return "ollama/medgemma:4b"
    return m


def normalize_strategy_name(strategy: str) -> str:
    """Normalizes strategy name aliases to canonical strategy identifiers."""
    s = strategy.strip().lower().replace("_", "-")
    aliases = {
        "zero-shot": "zero-shot",
        "zeroshot": "zero-shot",
        "few-shot": "few-shot",
        "fewshot": "few-shot",
        "ner-guided": "ner-guided",
        "nerguided": "ner-guided",
        "ner-repair-fewshot": "ner-repair-fewshot",
        "ner-repair+fewshot": "ner-repair-fewshot",
        "ner-repair": "ner-repair-fewshot",
        "gliner-guided": "gliner-guided",
        "glinerguided": "gliner-guided",
        "gliner-repair-fewshot": "gliner-repair-fewshot",
        "gliner-repair+fewshot": "gliner-repair-fewshot",
        "gliner-repair": "gliner-repair-fewshot",
        # Experiment 3: Negation-Scoped GLiNER constructive ablations
        "gliner-negscope-guided": "gliner-negscope-guided",
        "gliner-negscope-zeroshot": "gliner-negscope-guided",
        "gliner-negscope-fewshot": "gliner-negscope-fewshot",
        "gliner-negscope-repair": "gliner-negscope-repair",
        "gliner-negscope-repair-fewshot": "gliner-negscope-repair",
        # Experiment 4: Deterministic Clinical Guardrail + Selective Targeted Repair
        "guarded-selective-repair": "guarded-selective-repair",
        "guarded-repair": "guarded-selective-repair",
        "selective-repair": "guarded-selective-repair",
        "deterministic-guardrail": "guarded-selective-repair",
    }
    if s not in aliases:
        raise ValueError(f"Unknown strategy '{strategy}'. Supported strategies: {', '.join(SUPPORTED_STRATEGIES)}")
    return aliases[s]


# ══════════════════════════════════════════════════════════════════════════════
# 4. LLM INFERENCE (GROQ CLOUD & OLLAMA LOCAL — SAME SETUP AS GLiNER PIPELINE)
# ══════════════════════════════════════════════════════════════════════════════

def call_groq(model_id: str, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> Tuple[str, float]:
    """Sends a chat completion request to Groq Cloud API."""
    key = (os.getenv("GROQ_API_KEY") or GROQ_API_KEY).strip()
    if not key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Configure it in analysis/all_methods_openi_30_samples/.env, "
            "analysis/gliner_ner/.env, analysis/.env, or your environment."
        )

    normalized_model = normalize_model_name(model_id)

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_prompt})

    payload = {
        "model": normalized_model,
        "messages": messages,
        "temperature": temperature,
        # gpt-oss spends part of max_tokens on internal reasoning (1024 often truncates JSON or yields empty content).
        # Qwen stays at 2048 to respect Groq's free-tier limits while fitting Stage 1 NER JSON.
        "max_tokens": 2048 if "qwen" in normalized_model.lower() else 4096,
    }
    if "qwen" in normalized_model.lower():
        payload["reasoning_format"] = "hidden"

    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": "Mozilla/5.0",  # Required to prevent Cloudflare 403 Forbidden
        },
        method="POST",
    )
    t0 = time.time()
    max_retries = 5
    for attempt in range(max_retries):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                choice = data.get("choices", [{}])[0]
                finish_reason = choice.get("finish_reason")
                text = (choice.get("message", {}).get("content") or "").strip()
                time.sleep(0.5)  # Courteous pause to avoid bursts
                if not text:
                    raise RuntimeError(
                        f"Groq returned empty content for '{normalized_model}' (finish_reason={finish_reason})"
                    )
                return text, time.time() - t0
        except urllib.error.HTTPError as e:
            err_msg = e.read().decode("utf-8", "ignore")
            if e.code == 429 and attempt < max_retries - 1:
                wait_sec = 2.0 * (attempt + 1)
                retry_hdr = e.headers.get("retry-after") if e.headers else None
                if retry_hdr:
                    try:
                        wait_sec = max(wait_sec, float(retry_hdr) + 1.0)
                    except ValueError:
                        pass
                match = re.search(r"try again in (?:(\d+)m)?([\d\.]+)s", err_msg)
                if match:
                    try:
                        mins = int(match.group(1) or 0)
                        secs = float(match.group(2))
                        wait_sec = max(wait_sec, mins * 60 + secs + 1.0)
                    except ValueError:
                        pass
                print(f"[Groq rate limit: waiting {wait_sec:.1f}s before retry {attempt+1}/{max_retries}...]", flush=True)
                time.sleep(wait_sec)
                continue
            raise RuntimeError(f"Groq API HTTP {e.code} for '{normalized_model}': {err_msg[:300]}")
        except Exception as e:
            if attempt < max_retries - 1 and "finish_reason=length" not in str(e):
                time.sleep(2.0)
                continue
            raise RuntimeError(f"Groq API error for '{normalized_model}': {e}")


def call_ollama(model_id: str, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> Tuple[str, float]:
    """Sends a local chat completion request to the Ollama daemon."""
    ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    payload = {
        "model": model_id.replace("ollama/", ""),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "think": False,
        "options": {"temperature": temperature, "num_predict": 4096, "num_ctx": 8192},
    }
    req = urllib.request.Request(
        f"{ollama_url}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = (data.get("message", {}).get("content") or "").strip()
            return text, time.time() - t0
    except Exception as e:
        raise RuntimeError(f"Ollama call to '{model_id}' failed: {e}")


def call_llm(model: str, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> Tuple[str, float]:
    """Routes generation request to Groq Cloud or Local Ollama."""
    m_lower = model.lower()
    if m_lower.startswith("ollama/") or any(k in m_lower for k in ("medgemma", "gemma", "llama", "deepseek", "qwen3:8b")):
        return call_ollama(model, system_prompt, user_prompt, temperature=temperature)
    return call_groq(model, system_prompt, user_prompt, temperature=temperature)


# ══════════════════════════════════════════════════════════════════════════════
# 5. STRATEGY EXECUTION
# ══════════════════════════════════════════════════════════════════════════════

def _extract_llm_findings(model: str, src: str) -> Tuple[List[Dict[str, Any]], float]:
    """Stage 1 for ner-repair-fewshot: extract every finding as a plain-English sentence via LLM."""
    ex = RADIOLOGY_CXR_FINDINGS_EXAMPLE
    user = (
        f"Example report:\n{ex['input']}\n\n"
        f"Example JSON:\n{ex['output']}\n\n"
        f"Extract the findings from this report:\n{src.strip()}"
    )
    raw_text, latency = call_llm(model, RADIOLOGY_CXR_FINDINGS_EXTRACTION_PROMPT, user, temperature=0.1)
    data = parse_json_from_llm_response(raw_text)
    findings = [f for f in (data or {}).get("findings", []) if isinstance(f, dict) and f.get("plain")]
    if not findings:
        raise RuntimeError("findings stage: could not parse findings JSON from LLM response")
    return findings, latency


def execute_strategy(
    model: str,
    strategy: str,
    src: str,
    datatype: str = "radiology",
    gliner_extractor: Optional[GLiNERExtractor] = None,
    saved_fewshot_draft: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Executes one of the 6 strategies on a single report and returns:
      output_text, total_latency, ner_latency, extra (ner_json, draft_text, repaired, etc.)
    """
    extra: Dict[str, Any] = {}
    ner_latency = 0.0

    if strategy == "zero-shot":
        sys_prompt, user_prompt, _ = build_prompt("simplification", "radiology_cxr", "zero-shot", src)
        output_text, total_latency = call_llm(model, sys_prompt, user_prompt)
        return {
            "output_text": output_text,
            "total_latency": total_latency,
            "ner_latency": 0.0,
            "extra": extra,
        }

    if strategy == "few-shot":
        sys_prompt, user_prompt, _ = build_prompt("simplification", "radiology_cxr", "few-shot", src)
        output_text, total_latency = call_llm(model, sys_prompt, user_prompt)
        return {
            "output_text": output_text,
            "total_latency": total_latency,
            "ner_latency": 0.0,
            "extra": extra,
        }

    if strategy == "ner-guided":
        # Stage 1: LLM-based structured entity JSON extraction (matching analysis/run_openi.py)
        ner_sys, _, msgs = build_ner_extraction_prompt("radiology", src)
        ner_user = "\n\n".join(
            [
                f"Example request:\n{m['content']}" if m["role"] == "user" else f"Example JSON answer:\n{m['content']}"
                for m in msgs[1:-1]
            ]
            + [msgs[-1]["content"]]
        )
        ner_raw, ner_latency = call_llm(model, ner_sys, ner_user, temperature=0.1)
        ner_json = parse_json_from_llm_response(ner_raw)
        if not ner_json:
            raise RuntimeError("NER stage: could not parse entity JSON from LLM response")

        # Omit exam_info so small extractors don't force mislabeled modalities ("Chest CT") into output
        block = ner_json_to_retention_block({k: v for k, v in ner_json.items() if k != "exam_info"}, "radiology")
        sys_prompt = RADIOLOGY_CXR_NER_GUIDED_SIMPLIFY_SYSTEM_PROMPT.replace("{ner_retention_block}", block)
        _, user_prompt, _ = build_prompt("simplification", "radiology_cxr", "zero-shot", src)
        output_text, llm_latency = call_llm(model, sys_prompt, user_prompt)
        extra["ner_json"] = ner_json
        return {
            "output_text": output_text,
            "total_latency": ner_latency + llm_latency,
            "ner_latency": ner_latency,
            "extra": extra,
        }

    if strategy == "ner-repair-fewshot":
        # Step 1: Plain-English findings checklist via LLM
        findings, ner_latency = _extract_llm_findings(model, src)
        checklist = "\n".join(f"- {f['plain']}" for f in findings)
        extra["ner_json"] = findings

        # Step 2: Few-shot draft (reuse saved few-shot output if available)
        draft_latency = 0.0
        if saved_fewshot_draft:
            draft = saved_fewshot_draft
        else:
            draft_sys, draft_user, _ = build_prompt("simplification", "radiology_cxr", "few-shot", src)
            draft, draft_latency = call_llm(model, draft_sys, draft_user)

        # Step 3: Repair pass checking draft against checklist
        repair_user = (
            f"Original report:\n{src.strip()}\n\n"
            f"Checklist:\n{checklist}\n\n"
            f"Draft rewrite:\n{draft.strip()}\n\n"
            f"Final text:"
        )
        output_text, repair_latency = call_llm(model, RADIOLOGY_CXR_REPAIR_SYSTEM_PROMPT, repair_user)
        extra["draft_text"] = draft
        extra["repaired"] = output_text.strip() != draft.strip()
        return {
            "output_text": output_text,
            "total_latency": ner_latency + draft_latency + repair_latency,
            "ner_latency": ner_latency,
            "extra": extra,
        }

    if strategy == "gliner-guided":
        if gliner_extractor is None:
            raise RuntimeError("GLiNERExtractor was not initialized for gliner-guided strategy.")
        # Stage 1: Local GLiNER extraction
        t0 = time.time()
        gliner_json = gliner_extractor.extract_structured_json(src, datatype=datatype)
        ner_latency = time.time() - t0
        extra["ner_json"] = gliner_json

        # Stage 2: Entity-constrained CXR simplification
        block = GLiNERExtractor.to_retention_block(gliner_json)
        sys_prompt = RADIOLOGY_CXR_NER_GUIDED_SIMPLIFY_SYSTEM_PROMPT.replace("{ner_retention_block}", block)
        user_prompt = f"Rewrite the following chest X-ray report in plain English for the patient:\n\n{src.strip()}"
        output_text, llm_latency = call_llm(model, sys_prompt, user_prompt)
        return {
            "output_text": output_text,
            "total_latency": ner_latency + llm_latency,
            "ner_latency": ner_latency,
            "extra": extra,
        }

    if strategy == "gliner-repair-fewshot":
        if gliner_extractor is None:
            raise RuntimeError("GLiNERExtractor was not initialized for gliner-repair-fewshot strategy.")
        # Step 1: Local GLiNER checklist extraction
        t0 = time.time()
        gliner_json = gliner_extractor.extract_structured_json(src, datatype=datatype)
        ner_latency = time.time() - t0
        checklist = format_gliner_checklist(gliner_json)
        extra["ner_json"] = gliner_json

        # Step 2: Few-shot draft (reuse saved few-shot output if available)
        draft_latency = 0.0
        if saved_fewshot_draft:
            draft = saved_fewshot_draft
        else:
            draft_sys, draft_user, _ = build_prompt("simplification", "radiology_cxr", "few-shot", src)
            draft, draft_latency = call_llm(model, draft_sys, draft_user)

        # Step 3: Repair pass checking draft against GLiNER checklist
        repair_user = (
            f"Original report:\n{src.strip()}\n\n"
            f"Checklist:\n{checklist}\n\n"
            f"Draft rewrite:\n{draft.strip()}\n\n"
            f"Final text:"
        )
        output_text, repair_latency = call_llm(model, RADIOLOGY_CXR_REPAIR_SYSTEM_PROMPT, repair_user)
        extra["draft_text"] = draft
        extra["repaired"] = output_text.strip() != draft.strip()
        return {
            "output_text": output_text,
            "total_latency": ner_latency + draft_latency + repair_latency,
            "ner_latency": ner_latency,
            "extra": extra,
        }

    # ── Experiment 3: Negation-Scoped, Schema-Complete GLiNER Ablations ───────

    if strategy == "gliner-negscope-guided":
        if gliner_extractor is None:
            raise RuntimeError("GLiNERExtractor was not initialized for gliner-negscope-guided strategy.")
        t0 = time.time()
        gliner_json = gliner_extractor.extract_negscope_json(src, datatype=datatype)
        ner_latency = time.time() - t0
        extra["ner_json"] = gliner_json

        block = GLiNERExtractor.to_negscope_retention_block(gliner_json)
        sys_prompt = RADIOLOGY_CXR_NEGSCOPE_SIMPLIFY_SYSTEM_PROMPT.replace("{ner_retention_block}", block)
        _, user_prompt, _ = build_prompt("simplification", "radiology_cxr", "zero-shot", src)
        output_text, llm_latency = call_llm(model, sys_prompt, user_prompt)
        return {
            "output_text": output_text,
            "total_latency": ner_latency + llm_latency,
            "ner_latency": ner_latency,
            "extra": extra,
        }

    if strategy == "gliner-negscope-fewshot":
        if gliner_extractor is None:
            raise RuntimeError("GLiNERExtractor was not initialized for gliner-negscope-fewshot strategy.")
        t0 = time.time()
        gliner_json = gliner_extractor.extract_negscope_json(src, datatype=datatype)
        ner_latency = time.time() - t0
        extra["ner_json"] = gliner_json

        block = GLiNERExtractor.to_negscope_retention_block(gliner_json)
        sys_prompt = RADIOLOGY_CXR_NEGSCOPE_SIMPLIFY_SYSTEM_PROMPT.replace("{ner_retention_block}", block)
        _, user_prompt, _ = build_prompt("simplification", "radiology_cxr", "few-shot", src)
        output_text, llm_latency = call_llm(model, sys_prompt, user_prompt)
        return {
            "output_text": output_text,
            "total_latency": ner_latency + llm_latency,
            "ner_latency": ner_latency,
            "extra": extra,
        }

    if strategy == "gliner-negscope-repair":
        if gliner_extractor is None:
            raise RuntimeError("GLiNERExtractor was not initialized for gliner-negscope-repair strategy.")
        t0 = time.time()
        gliner_json = gliner_extractor.extract_negscope_json(src, datatype=datatype)
        ner_latency = time.time() - t0
        checklist = format_negscope_checklist(gliner_json)
        extra["ner_json"] = gliner_json

        draft_latency = 0.0
        if saved_fewshot_draft:
            draft = saved_fewshot_draft
        else:
            draft_sys, draft_user, _ = build_prompt("simplification", "radiology_cxr", "few-shot", src)
            draft, draft_latency = call_llm(model, draft_sys, draft_user)

        repair_user = (
            f"Original report:\n{src.strip()}\n\n"
            f"Verified Clinical Checklist:\n{checklist}\n\n"
            f"Draft rewrite:\n{draft.strip()}\n\n"
            f"Final text:"
        )
        output_text, repair_latency = call_llm(model, RADIOLOGY_CXR_PLAIN_REPAIR_SYSTEM_PROMPT, repair_user)
        extra["draft_text"] = draft
        extra["repaired"] = output_text.strip() != draft.strip()
        return {
            "output_text": output_text,
            "total_latency": ner_latency + draft_latency + repair_latency,
            "ner_latency": ner_latency,
            "extra": extra,
        }

    # ── Experiment 4: Deterministic Clinical Guardrail + Selective Targeted Repair ──
    if strategy == "guarded-selective-repair":
        # Step 1: Few-shot draft (reuse saved few-shot output if available)
        draft_latency = 0.0
        if saved_fewshot_draft:
            draft = saved_fewshot_draft
        else:
            draft_sys, draft_user, _ = build_prompt("simplification", "radiology_cxr", "few-shot", src)
            draft, draft_latency = call_llm(model, draft_sys, draft_user)

        # Step 2: Zero-cost deterministic clinical verifier (<1 ms on CPU)
        t_v0 = time.time()
        draft_report = verify_draft(src, draft)
        verifier_latency = time.time() - t_v0

        extra["draft_text"] = draft

        if not draft_report.has_violations:
            # Fast path: 0 deterministic deficits -> skip Stage-3 LLM repair call completely
            extra["repair_triggered"] = False
            extra["repaired"] = False
            extra["guardrail_gate"] = {
                "gate_decision": "passed_no_repair_needed",
                "reject_reasons": [],
                "draft_audit": draft_report.to_dict(),
                "final_audit": draft_report.to_dict(),
            }
            print("    [Guardrail] 0 deficits -> fast-path (skipped repair LLM call)", flush=True)
            return {
                "output_text": draft.strip(),
                "total_latency": draft_latency + verifier_latency,
                "ner_latency": verifier_latency,
                "extra": extra,
            }

        # Step 3: Selective targeted plain-language repair ONLY for flagged drafts
        deficits_block = format_targeted_deficits(draft_report)
        repair_user = (
            f"Original report:\n{src.strip()}\n\n"
            f"Current plain-English draft:\n{draft.strip()}\n\n"
            f"Specific verified issues to fix:\n{deficits_block}\n\n"
            f"Final corrected plain-English text:"
        )
        candidate_text, repair_latency = call_llm(model, RADIOLOGY_CXR_GUARDED_REPAIR_SYSTEM_PROMPT, repair_user)

        # Step 4: Hard deterministic non-regression acceptance gate
        t_g0 = time.time()
        final_text, gate_meta = evaluate_repair_candidate(
            source_text=src,
            draft_text=draft,
            candidate_text=candidate_text,
            draft_report=draft_report,
        )
        gate_latency = time.time() - t_g0

        extra["candidate_text"] = candidate_text
        extra["repair_triggered"] = True
        extra["repaired"] = final_text.strip() != draft.strip()
        extra["guardrail_gate"] = gate_meta
        d_cnt = len(draft_report.violations)
        f_cnt = gate_meta["final_audit"]["num_violations"]
        print(
            f"    [Guardrail] {d_cnt} deficit(s) {draft_report.categories} -> "
            f"{gate_meta['gate_decision']} ({d_cnt}->{f_cnt} deficits)"
            + (f" reasons={gate_meta['reject_reasons']}" if gate_meta["reject_reasons"] else ""),
            flush=True,
        )
        return {
            "output_text": final_text,
            "total_latency": draft_latency + verifier_latency + repair_latency + gate_latency,
            "ner_latency": verifier_latency + gate_latency,
            "extra": extra,
        }

    raise ValueError(f"Unknown strategy: {strategy}")


# ══════════════════════════════════════════════════════════════════════════════
# 6. DATASET LOADER & EVALUATOR
# ══════════════════════════════════════════════════════════════════════════════

def load_dataset(dataset_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Loads clinical samples from custom CSV or the default openi_30_samples.csv."""
    csv_file = Path(dataset_path) if dataset_path else OPENI_30_CSV
    if not csv_file.exists():
        raise FileNotFoundError(f"Dataset CSV not found at: {csv_file}")

    df = pd.read_csv(csv_file)
    text_col = "report" if "report" in df.columns else ("radiology_report" if "radiology_report" in df.columns else df.columns[0])
    ref_col = "simplified_summary" if "simplified_summary" in df.columns else ("layman_report" if "layman_report" in df.columns else (df.columns[-1] if len(df.columns) > 1 else None))

    # Map report text to original XML sample_id if baseline results exist to maintain exact IDs
    text_to_sid = {}
    if OPENI_BASELINE_JSON.exists():
        try:
            with open(OPENI_BASELINE_JSON, "r", encoding="utf-8") as f:
                b_records = json.load(f)
            text_to_sid = {
                r["source_text"].strip(): r["sample_id"]
                for r in b_records if r.get("source_text") and r.get("sample_id")
            }
        except Exception:
            pass

    samples = []
    for idx, row in df.iterrows():
        rep = str(row[text_col]).strip() if pd.notna(row[text_col]) else ""
        ref = str(row[ref_col]).strip() if (ref_col and pd.notna(row[ref_col])) else ""
        if not rep:
            continue
        sid = str(row.get("sample_id") or text_to_sid.get(rep, f"openi_{idx+1}.xml"))
        samples.append({
            "sample_id": sid,
            "datatype": "radiology",
            "source_text": rep,
            "reference_text": ref,
        })
    return samples


def evaluate_output(source_text: str, generated_text: str, reference_text: str) -> Dict[str, Any]:
    """Runs quality, readability, meaning preservation & factuality evaluations with graceful fallback."""
    scores: Dict[str, Any] = {}
    if not generated_text or not generated_text.strip():
        return scores

    # 1. Readability
    try:
        from analysis.metrics.readability import compute_readability_metrics
        scores.update(compute_readability_metrics(generated_text))
    except Exception:
        try:
            import textstat
            scores["flesch_reading_ease"] = round(textstat.flesch_reading_ease(generated_text), 2)
            scores["flesch_kincaid_grade_level"] = round(textstat.flesch_kincaid_grade(generated_text), 2)
        except Exception:
            pass

    # 2. Quality (SARI, ROUGE, BERTScore)
    try:
        from analysis.metrics.quality import compute_sari, compute_rouge_scores, compute_bertscore
        if reference_text:
            scores["sari"] = compute_sari(source_text, generated_text, [reference_text])
            scores.update(compute_rouge_scores(reference_text, generated_text))
            scores.update(compute_bertscore(reference_text, generated_text))
    except Exception as e:
        print(f"(quality metrics notice: {e})", end=" ")

    # 3. Meaning Preservation (SBERT cosine similarity)
    try:
        from analysis.metrics.meaning_preservation import compute_sbert_cosine_similarity
        if reference_text:
            scores["sim_reference"] = compute_sbert_cosine_similarity(reference_text, generated_text)
    except Exception:
        pass

    # 4. Factuality (AlignScore - requires .cache/alignscore/AlignScore-base.ckpt)
    try:
        from analysis.metrics.factuality import compute_alignscore
        scores["alignscore"] = compute_alignscore(source_text, generated_text)
    except Exception:
        scores["alignscore"] = None

    # 5. Clinical Ontology Metrics (BioLaySumm: CheXbert F1 & RadGraph F1 vs. reference AND vs. source)
    try:
        from analysis.metrics.clinical import compute_clinical_metrics, compute_source_clinical_metrics
        if reference_text:
            scores.update(compute_clinical_metrics(reference_text, generated_text))
        if source_text:
            scores.update(compute_source_clinical_metrics(source_text, generated_text))
    except Exception as e:
        print(f"(clinical metrics notice: {e})", end=" ")

    return scores


CLINICAL_METRIC_KEYS = ("chexbert_f1", "radgraph_f1", "chexbert_src_f1", "radgraph_src_f1")


def backfill_missing_metrics(
    records: List[Dict[str, Any]],
    save_callback: Optional[Any] = None,
    models: Optional[List[str]] = None,
    strategies: Optional[List[str]] = None,
    max_samples: Optional[int] = None,
    include_clinical: bool = True,
) -> int:
    """
    Checks existing successful translations for missing evaluation metrics (core metrics,
    AlignScore, and/or clinical CheXbert + RadGraph F1) and backfills ONLY what is missing
    without re-running LLM generation.

    Supports filtering by `models`, `strategies`, and `max_samples` per (model, strategy)
    so Experiment 1 clinical rescoring can be run cleanly one variant at a time.
    """
    alignscore_ckpt = REPO_ROOT / ".cache" / "alignscore" / "AlignScore-base.ckpt"
    alignscore_ready = alignscore_ckpt.exists() and alignscore_ckpt.stat().st_size > 1_500_000_000

    norm_models = {normalize_model_name(m) for m in models} if models else None
    norm_strategies = {normalize_strategy_name(s) for s in strategies} if strategies else None

    per_variant_counts: Dict[Tuple[str, str], int] = {}
    to_process = []
    for r in records:
        if r.get("status") != "success" or not r.get("output_text"):
            continue

        m = r.get("model")
        s = r.get("strategy")
        if norm_models is not None and m not in norm_models:
            continue
        if norm_strategies is not None and s not in norm_strategies:
            continue

        mets = r.setdefault("metrics", {})
        needs_alignscore = alignscore_ready and (mets.get("alignscore") is None)
        has_rouge = (mets.get("rougeL_f1") is not None) or (mets.get("rouge_l") is not None)
        needs_core = any(
            (mets.get(k) is None) for k in ("sari", "bertscore_f1", "flesch_reading_ease")
        ) or not has_rouge
        needs_clinical = include_clinical and any(mets.get(k) is None for k in CLINICAL_METRIC_KEYS)

        if needs_alignscore or needs_core or needs_clinical:
            key = (m, s)
            if max_samples is not None and per_variant_counts.get(key, 0) >= max_samples:
                continue
            per_variant_counts[key] = per_variant_counts.get(key, 0) + 1
            to_process.append((r, needs_alignscore, needs_core, needs_clinical))

    if not to_process:
        return 0

    scope_desc = ""
    if norm_models or norm_strategies:
        m_str = ", ".join(sorted(norm_models)) if norm_models else "all models"
        s_str = ", ".join(sorted(norm_strategies)) if norm_strategies else "all strategies"
        scope_desc = f" [filter: {m_str} | {s_str}]"

    print(f"\n[Backfill] Found {len(to_process)} records with missing evaluation metrics{scope_desc}. Backfilling now...", flush=True)
    updated = 0
    t0 = time.time()

    for i, (r, needs_alignscore, needs_core, needs_clinical) in enumerate(to_process, 1):
        src = r.get("source_text", "")
        out = r.get("output_text", "")
        ref = r.get("reference_text", "")
        mets = r.setdefault("metrics", {})
        sid = r.get("sample_id", "?")
        m = r.get("model", "?")
        s = r.get("strategy", "?")

        actions = []
        if needs_core:
            actions.append("Core Metrics" + (" + AlignScore" if needs_alignscore else "") + (" + CheXbert/RadGraph" if needs_clinical else ""))
            new_mets = evaluate_output(src, out, ref)
            for k, v in new_mets.items():
                if v is not None:
                    mets[k] = v
        else:
            if needs_alignscore:
                actions.append("AlignScore")
                try:
                    from analysis.metrics.factuality import compute_alignscore
                    score = compute_alignscore(src, out)
                    if score is not None:
                        mets["alignscore"] = score
                except Exception as e:
                    print(f"  [AlignScore error on {sid}: {e}]", flush=True)
            if needs_clinical:
                actions.append("CheXbert+RadGraph")
                try:
                    from analysis.metrics.clinical import compute_clinical_metrics, compute_source_clinical_metrics
                    if ref and (mets.get("chexbert_f1") is None or mets.get("radgraph_f1") is None):
                        mets.update(compute_clinical_metrics(ref, out))
                    if src and (mets.get("chexbert_src_f1") is None or mets.get("radgraph_src_f1") is None):
                        mets.update(compute_source_clinical_metrics(src, out))
                except Exception as e:
                    raise RuntimeError(
                        f"Clinical metrics (CheXbert/RadGraph) failed on {m} | {s} ({sid}): {e}"
                    ) from e

        updated += 1
        cb_note = (
            f" | CB-ref={mets.get('chexbert_f1', 0):.1f}, CB-src={mets.get('chexbert_src_f1', 0):.1f}, "
            f"RG-ref={mets.get('radgraph_f1', 0):.1f}, RG-src={mets.get('radgraph_src_f1', 0):.1f}"
            if needs_clinical and mets.get("chexbert_f1") is not None
            else ""
        )
        print(f"  [Backfill {i}/{len(to_process)}] {', '.join(actions)} for {m} | {s} ({sid}){cb_note}", flush=True)

        if save_callback and (i % 5 == 0 or i == len(to_process)):
            save_callback()

    elapsed = time.time() - t0
    print(f"[Backfill] Finished backfilling {updated} records in {elapsed:.1f}s.\n", flush=True)
    return updated


# ══════════════════════════════════════════════════════════════════════════════
# 7. STORAGE, STATUS, PIPELINE RUNNER & SUMMARY
# ══════════════════════════════════════════════════════════════════════════════

def _load_records() -> List[Dict[str, Any]]:
    if not OUT_JSON.exists():
        return []
    try:
        with open(OUT_JSON, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save_records(records: List[Dict[str, Any]]):
    LOCAL_OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = OUT_JSON.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)
    tmp.replace(OUT_JSON)

    if records:
        flat = [{**{k: v for k, v in r.items() if k != "metrics"}, **(r.get("metrics") or {})} for r in records]
        pd.DataFrame(flat).to_csv(OUT_CSV, index=False)


def print_status(records: List[Dict[str, Any]], total_samples: int):
    """Displays completion progress per (model, strategy), including clinical metric backfill status."""
    print("\n" + "=" * 96)
    print(f"COMPLETION STATUS (Dataset size: {total_samples} samples)")
    print("=" * 96)
    if not records:
        print("No results recorded yet.")
        print(f"Results path: {OUT_JSON}")
        print("=" * 96 + "\n")
        return

    counts: Dict[Tuple[str, str], Dict[str, int]] = {}
    for r in records:
        key = (r.get("model", "?"), r.get("strategy", "?"))
        bucket = counts.setdefault(key, {"success": 0, "error": 0, "clinical": 0})
        if r.get("status") == "success" and r.get("output_text"):
            bucket["success"] += 1
            mets = r.get("metrics") or {}
            if all(mets.get(k) is not None for k in CLINICAL_METRIC_KEYS):
                bucket["clinical"] += 1
        else:
            bucket["error"] += 1

    print(f"{'Model':<26} {'Strategy':<26} {'Done':>8} {'Pending':>8} {'Errors':>7} {'Clinical(CB+RG)':>16}")
    print("-" * 99)
    for (m, s) in sorted(counts.keys()):
        done = counts[(m, s)]["success"]
        errs = counts[(m, s)]["error"]
        clin = counts[(m, s)]["clinical"]
        pending = max(0, total_samples - done)
        print(f"{m:<26} {s:<26} {done:>5}/{total_samples:<2} {pending:>8} {errs:>7} {clin:>13}/{done:<2}")
    print("=" * 96)
    print(f"Results path: {OUT_JSON}\n")


def print_simplification_summary(records: List[Dict[str, Any]]):
    curr_rows = []
    for r in records:
        if r.get("status") == "success" and r.get("metrics"):
            curr_rows.append({
                "model": r.get("model"),
                "strategy": r.get("strategy"),
                **r.get("metrics", {}),
            })

    if not curr_rows:
        print("No evaluated simplification records found.")
        return

    summary_metrics = [
        "sari",
        "rougeL_f1",
        "bertscore_f1",
        "sim_reference",
        "alignscore",
        "chexbert_f1",
        "chexbert_src_f1",
        "radgraph_f1",
        "radgraph_src_f1",
        "flesch_reading_ease",
        "flesch_kincaid_grade_level",
    ]
    df = pd.DataFrame(curr_rows)
    cols = [c for c in summary_metrics if c in df.columns and df[c].notna().any()]

    print("\n" + "=" * 125)
    print("ALL METHODS (OPEN-I 30 SAMPLES) BENCHMARK LEADERBOARD")
    print("=" * 125)
    groups = ["model", "strategy"]
    summary_table = df.groupby(groups)[cols].mean().round(2)
    summary_table.insert(0, "N", df.groupby(groups).size())
    try:
        from analysis.metrics.clinical import corpus_chexbert_f1
        if "chexbert_out" in df.columns and "chexbert_ref" in df.columns and df["chexbert_out"].notna().any():
            def _cb_micro(g, ref_col):
                valid = g[["chexbert_out", ref_col]].dropna()
                return corpus_chexbert_f1(zip(valid["chexbert_out"], valid[ref_col])) if len(valid) else float("nan")

            summary_table["cb_micro_ref"] = df.groupby(groups).apply(lambda g: _cb_micro(g, "chexbert_ref"))
        if "chexbert_out" in df.columns and "chexbert_src" in df.columns and df["chexbert_src"].notna().any():
            summary_table["cb_micro_src"] = df.groupby(groups).apply(
                lambda g: corpus_chexbert_f1(zip(g[["chexbert_out", "chexbert_src"]].dropna()["chexbert_out"],
                                                 g[["chexbert_out", "chexbert_src"]].dropna()["chexbert_src"]))
                if len(g[["chexbert_out", "chexbert_src"]].dropna()) else float("nan")
            )
    except Exception:
        pass
    print(summary_table.to_string())
    print("=" * 125)
    print(f"Outputs written to:\n  {OUT_JSON}\n  {OUT_CSV}\n")


def run_full_pipeline(
    models: List[str],
    strategies: List[str],
    gliner_model_name: str = DEFAULT_GLINER_MODEL,
    dataset_path: Optional[str] = None,
    max_samples: Optional[int] = None,
    threshold: float = 0.4,
    resume: bool = True,
    reuse_draft: bool = True,
):
    norm_models = [normalize_model_name(m) for m in models]
    norm_strategies = [normalize_strategy_name(s) for s in strategies]

    # Ensure few-shot runs before repair strategies if included in the same run, so drafts can be reused
    if "few-shot" in norm_strategies:
        norm_strategies = ["few-shot"] + [s for s in norm_strategies if s != "few-shot"]

    # Lazily initialize GLiNER only if a GLiNER strategy is requested
    gliner_extractor: Optional[GLiNERExtractor] = None
    if any(s in GLINER_STRATEGIES for s in norm_strategies):
        print(f"\nInitializing GLiNER model: {gliner_model_name}...", flush=True)
        gliner_extractor = GLiNERExtractor(model_name=gliner_model_name, threshold=threshold)

    # Load dataset (defaults to openi_30_samples.csv)
    samples = load_dataset(dataset_path=dataset_path)
    ds_label = dataset_path if dataset_path else str(OPENI_30_CSV.relative_to(REPO_ROOT))
    print(f"Loaded {len(samples)} reports from '{ds_label}'.", flush=True)

    records = _load_records() if resume else []

    # 1. Backfill any missing evaluation metrics on already-completed records for the requested variants
    updated_count = backfill_missing_metrics(
        records,
        save_callback=lambda: _save_records(records),
        models=norm_models,
        strategies=norm_strategies,
    )
    if updated_count > 0:
        _save_records(records)

    # 2. Track completed records (only status == "success" with valid output_text; prior errors are retried)
    done_keys = {
        (r.get("sample_id"), r.get("model"), r.get("strategy"))
        for r in records
        if r.get("status") == "success" and r.get("output_text")
    }

    # Index completed few-shot outputs for draft reuse in repair strategies
    fewshot_outputs: Dict[Tuple[str, str], str] = {
        (r["sample_id"], r["model"]): r["output_text"]
        for r in records
        if r.get("strategy") == "few-shot" and r.get("status") == "success" and r.get("output_text")
    }

    print(f"\n--- Running All-Methods Pipeline: {len(norm_models)} model(s) x {len(norm_strategies)} strategy(ies) ---")
    print(f"Models:     {', '.join(norm_models)}")
    print(f"Strategies: {', '.join(norm_strategies)}")
    print(f"Output dir: {LOCAL_OUT_DIR}\n", flush=True)

    for model in norm_models:
        for strategy in norm_strategies:
            pending_samples = [
                s for s in samples
                if not (resume and (s["sample_id"], model, strategy) in done_keys)
            ]
            completed_count = len(samples) - len(pending_samples)
            if not pending_samples:
                print(f"[{model} | {strategy}] All {len(samples)} reports are already completed. Skipping.", flush=True)
                continue

            to_run = pending_samples[:max_samples] if max_samples else pending_samples
            print(
                f"\n[{model} | {strategy}] Total: {len(samples)} | Completed: {completed_count} | "
                f"Pending: {len(pending_samples)} | Processing next batch of {len(to_run)} reports...",
                flush=True,
            )

            for i, s in enumerate(to_run, 1):
                sid = s["sample_id"]
                key = (sid, model, strategy)
                src = s["source_text"]
                ref = s["reference_text"]
                print(f"[{model} | {strategy}] ({i}/{len(to_run)}) Processing report {sid}...", flush=True)

                saved_draft = fewshot_outputs.get((sid, model)) if reuse_draft else None

                t_start = time.time()
                try:
                    res = execute_strategy(
                        model=model,
                        strategy=strategy,
                        src=src,
                        datatype=s.get("datatype", "radiology"),
                        gliner_extractor=gliner_extractor,
                        saved_fewshot_draft=saved_draft,
                    )
                    output_text = (res["output_text"] or "").strip()
                    if not output_text:
                        raise RuntimeError("Empty output_text returned by model")
                    total_latency = res["total_latency"]
                    ner_latency = res["ner_latency"]
                    extra = res["extra"]
                    status = "success"
                    error = None
                except Exception as e:
                    output_text = ""
                    total_latency = time.time() - t_start
                    ner_latency = 0.0
                    extra = {}
                    status = "error"
                    error = str(e)

                metrics = {}
                if status == "success" and ref:
                    metrics = evaluate_output(src, output_text, ref)

                rec: Dict[str, Any] = {
                    "sample_id": sid,
                    "model": model,
                    "strategy": strategy,
                    "status": status,
                    "error": error,
                    "latency_seconds": round(total_latency, 3),
                    "ner_latency_seconds": round(ner_latency, 4),
                    "source_text": src,
                    "reference_text": ref,
                    "output_text": output_text,
                    "metrics": metrics,
                }
                rec.update(extra)

                # Replace prior error record in-place if key exists, else append
                match_idx = next(
                    (
                        idx for idx, existing in enumerate(records)
                        if (existing.get("sample_id"), existing.get("model"), existing.get("strategy")) == key
                    ),
                    None,
                )
                if match_idx is not None:
                    records[match_idx] = rec
                else:
                    records.append(rec)

                if status == "success" and output_text:
                    done_keys.add(key)
                    if strategy == "few-shot":
                        fewshot_outputs[(sid, model)] = output_text

                sari = metrics.get("sari", 0.0) if metrics else 0.0
                status_icon = "✓" if status == "success" else "✗"
                err_note = f" — {error}" if error else ""
                print(
                    f"[{model} | {strategy}] {sid} {status_icon} (SARI: {sari:.1f}, time: {total_latency:.2f}s){err_note}",
                    flush=True,
                )

                _save_records(records)

    _save_records(records)
    print_simplification_summary(records)


def main():
    parser = argparse.ArgumentParser(
        description="Unified Pipeline for all 6 simplification strategies on Open-i 30 samples (Groq Cloud & Local Ollama)."
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=None,
        help="LLM models (default for generation: qwen/qwen3.8-27b; default for --rescore: all models in results.json).",
    )
    parser.add_argument(
        "--strategies",
        nargs="+",
        default=None,
        help=f"Strategies to run/rescore (default generation: 6 core; all supported: {', '.join(SUPPORTED_STRATEGIES)})",
    )
    parser.add_argument("--gliner-model", default=DEFAULT_GLINER_MODEL, help="GLiNER checkpoint for gliner-* strategies.")
    parser.add_argument("--dataset-path", default=None, help="Optional custom CSV dataset path (defaults to openi_30_samples.csv).")
    parser.add_argument("--n", type=int, default=30, help="Max number of pending reports to process/rescore per (model, strategy) in this run (default: 30).")
    parser.add_argument("--threshold", type=float, default=0.4, help="GLiNER confidence threshold (default: 0.4).")
    parser.add_argument("--no-resume", action="store_true", help="Ignore existing results.json and start fresh.")
    parser.add_argument("--no-reuse-draft", action="store_true", help="Generate a fresh few-shot draft for repair strategies instead of reusing saved few-shot output.")
    parser.add_argument("--rescore", action="store_true", help="Backfill missing metrics (AlignScore, CheXbert F1, RadGraph F1) without re-generating. Filter with --models / --strategies / --n.")
    parser.add_argument("--status", action="store_true", help="Show completed vs pending report and clinical-metric counts per (model, strategy).")
    parser.add_argument("--summary", action="store_true", help="Display saved benchmark summary leaderboard.")

    args = parser.parse_args()

    if args.status:
        samples = load_dataset(dataset_path=args.dataset_path)
        records = _load_records()
        print_status(records, len(samples))
        return

    if args.rescore:
        records = _load_records()
        if records:
            updated = backfill_missing_metrics(
                records,
                save_callback=lambda: _save_records(records),
                models=args.models,
                strategies=args.strategies,
                max_samples=args.n,
                include_clinical=True,
            )
            print(f"Rescored and backfilled missing metrics for {updated} records.")
            _save_records(records)
            print_simplification_summary(records)
        else:
            print(f"No results found at {OUT_JSON}")
        return

    if args.summary:
        records = _load_records()
        if records:
            print_simplification_summary(records)
        else:
            print(f"No results file found at {OUT_JSON}")
        return

    run_full_pipeline(
        models=args.models or ["qwen/qwen3.8-27b"],
        strategies=args.strategies or ALL_STRATEGIES,
        gliner_model_name=args.gliner_model,
        dataset_path=args.dataset_path,
        max_samples=args.n,
        threshold=args.threshold,
        resume=not args.no_resume,
        reuse_draft=not args.no_reuse_draft,
    )


if __name__ == "__main__":
    main()
