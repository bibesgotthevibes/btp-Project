"""
analysis/radeval_scores.py
──────────────────────────
GREEN and RaTEScore for the clinical summaries in a run_summaries.py results file, against the
gold impression. They track radiologists' judgement of clinically significant errors better than
ROUGE / CheXbert / RadGraph (RadEval, EMNLP 2025), so they complement the RadSum23 set.

Runs in its own venv, because RadEval's pins clash with AlignScore's (see analysis/requirements.txt):
  uv venv --python 3.12 .venv-radeval && uv pip install --python .venv-radeval/bin/python RadEval
  (Python 3.12, not 3.11: on 3.11 medspacy pins spacy<3.8, whose thinc needs numpy 1.x, while
  datasets 5 needs pyarrow>=24, which needs numpy 2. On 3.12 medspacy allows spacy 3.8.)
  .venv-radeval/bin/python analysis/radeval_scores.py [--results analysis/results/summaries/results.json]

GREEN model: StanfordAIMI/GREEN-RadPhi2 (2.7B), the small official GREEN model; RadEval's default
(GREEN-RadLlama2-7b) does not fit a 16 GB Mac. RadEval only runs GREEN on CUDA or CPU (fp32, about a
minute per report here), so MPSGreen below runs the same prompt and parser on Apple MPS in fp16.

Output: radeval_scores.json next to the results file, keyed "sample_id|task|model|strategy", with the
output text's hash so a changed output (new prompt version) is rescored. Resumable.
"""

import sys
import json
import time
import hashlib
import argparse
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, GPT2TokenizerFast

from radeval.metrics.green_score.green import GREEN
from radeval.metrics.green_score.utils import clean_responses
from radeval.metrics.RaTEScore.scorer import RaTEScore

GREEN_MODEL = "StanfordAIMI/GREEN-RadPhi2"
DEFAULT_RESULTS = Path(__file__).resolve().parent / "results" / "summaries" / "results.json"

# Same chat template as radeval.metrics.green_score.green.GREEN.__init__
CHAT_TEMPLATE = (
    "{% for message in messages %}\n"
    "{% if message['from'] == 'human' %}\n"
    "{{ '<|user|>\\n' + message['value'] + eos_token }}\n"
    "{% elif message['from'] == 'system' %}\n"
    "{{ '<|system|>\\n' + message['value'] + eos_token }}\n"
    "{% elif message['from'] == 'gpt' %}\n"
    "{{ '<|assistant|>\\n'  + message['value'] + eos_token }}\n"
    "{% endif %}\n"
    "{% if loop.last and add_generation_prompt %}\n"
    "{{ '<|assistant|>' }}\n"
    "{% endif %}\n"
    "{% endfor %}"
)


class MPSGreen(GREEN):
    """RadEval's GREEN (same prompt, decoding and score parsing), with the model on MPS in fp16."""

    def __init__(self, model_id=GREEN_MODEL, device="mps", batch_size=8):
        super().__init__(model_name=None, cpu=True)  # sets categories etc. without loading a model
        self.model_id, self.model_name, self.device, self.batch_size = model_id, model_id.split("/")[-1], device, batch_size
        self.model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=torch.float16).to(device).eval()
        # GREEN ships a custom CheXagentTokenizer that fails on transformers 5 (TF imports, decode
        # signature). It is the CodeGen/GPT-2 BPE over the same vocab.json/merges.txt: the stock
        # GPT2TokenizerFast gives identical ids (checked on GREEN prompts) and adds no EOS either.
        tok = GPT2TokenizerFast.from_pretrained(model_id, padding_side="left")
        tok.chat_template, tok.pad_token, tok.clean_up_tokenization_spaces = CHAT_TEMPLATE, tok.eos_token, True
        self.tokenizer = tok

    @torch.inference_mode()
    def get_response(self, batch):
        chats = [[{"from": "human", "value": p}, {"from": "gpt", "value": ""}] for p in batch["prompt"]]
        texts = [self.tokenizer.apply_chat_template(c, tokenize=False, add_generation_prompt=True) for c in chats]
        toks = self.tokenizer(texts, return_tensors="pt", padding=True, truncation=True,
                              max_length=self.max_length).to(self.device)
        out = self.model.generate(input_ids=toks["input_ids"], attention_mask=toks["attention_mask"],
                                  eos_token_id=self.tokenizer.eos_token_id, pad_token_id=self.tokenizer.pad_token_id,
                                  max_length=self.max_length, do_sample=False)
        return [clean_responses(r) for r in self.tokenizer.batch_decode(out, skip_special_tokens=True)]


def _hash(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    ap.add_argument("--chunk", type=int, default=64, help="Outputs per checkpoint.")
    ap.add_argument("--strategies", nargs="+", help="Only these strategies (default: all).")
    ap.add_argument("--max-reports", type=int, help="Only the first N reports in results order (GREEN takes ~20 s per output on a Mac).")
    args = ap.parse_args()
    out_path = args.results.parent / "radeval_scores.json"
    scores = json.loads(out_path.read_text()) if out_path.exists() else {}

    todo, records = [], json.loads(args.results.read_text())
    keep_ids = list(dict.fromkeys(r["sample_id"] for r in records))[:args.max_reports] if args.max_reports else None
    for r in records:
        if (keep_ids is not None and r["sample_id"] not in keep_ids) or (args.strategies and r["strategy"] not in args.strategies):
            continue
        if r["task"] != "clinical_summary" or r["status"] != "success" or r["model"].startswith("ground-truth"):
            continue
        key = "|".join([r["sample_id"], r["task"], r["model"], r["strategy"]])
        h = _hash(r["output_text"])
        if scores.get(key, {}).get("output_hash") != h:
            todo.append((key, h, r["reference_text"], r["output_text"]))
    print(f"{len(todo)} clinical summaries to score ({len(scores)} cached)", flush=True)
    if not todo:
        return

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    rate, green = RaTEScore(), MPSGreen(device=device)
    start = time.time()
    for i in range(0, len(todo), args.chunk):
        chunk = todo[i:i + args.chunk]
        refs, hyps = [c[2] for c in chunk], [c[3] for c in chunk]
        rate_scores, _, _ = rate.compute_score(candidate_list=hyps, reference_list=refs)
        _, _, green_scores, df = green(refs, hyps)
        for (key, h, _, _), rs, gs, (_, row) in zip(chunk, rate_scores, green_scores, df.iterrows()):
            scores[key] = {"output_hash": h, "ratescore": round(float(rs) * 100.0, 2),
                           "green": None if gs is None else round(float(gs) * 100.0, 2),
                           "green_sig_errors": int(sum(row[c] for c in green.sub_categories)),
                           "green_analysis": row["green_analysis"]}
        tmp = out_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(scores, indent=1, ensure_ascii=False))
        tmp.replace(out_path)
        done = i + len(chunk)
        print(f"scored {done}/{len(todo)} ({(time.time() - start) / done:.1f}s per output)", flush=True)


if __name__ == "__main__":
    sys.exit(main())
