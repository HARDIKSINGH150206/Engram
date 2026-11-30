"""Merge LoRA into base (fp16, CPU) for GGUF conversion. Spec: docs/09 §6.

python training/merge.py --adapter training/out/engram-extractor-lora --out training/out/merged
# then GGUF with llama.cpp (convert_hf_to_gguf.py + build/bin/llama-quantize, names checked
# 2026-11-30): training/to_gguf.sh /path/to/llama.cpp  → Q8_0 (eval) + Q4_K_M (demo)

The saved tokenizer_config.json has ``extra_special_tokens`` removed (transformers 5 writes it as a
list; v1 needed this removed by hand before llama.cpp conversion). The same tokens are listed in
tokenizer.json's added_tokens, so nothing is lost.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def fix_tokenizer_config(out: Path) -> None:
    """Drop ``extra_special_tokens`` from the merged tokenizer_config.json (see module docstring)."""
    path = out / "tokenizer_config.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if cfg.pop("extra_special_tokens", None) is not None:
        path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="Qwen/Qwen2.5-1.5B-Instruct")
    ap.add_argument("--adapter", type=Path, default=Path("training/out/engram-extractor-lora"))
    ap.add_argument("--out", type=Path, default=Path("training/out/merged"))
    a = ap.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    base = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.float16, device_map="cpu")
    merged = PeftModel.from_pretrained(base, str(a.adapter)).merge_and_unload()
    a.out.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(str(a.out), safe_serialization=True)
    AutoTokenizer.from_pretrained(str(a.adapter)).save_pretrained(str(a.out))
    fix_tokenizer_config(a.out)
    print(f"merged fp16 model written to {a.out}; convert with llama.cpp (docstring)")


if __name__ == "__main__":
    main()
