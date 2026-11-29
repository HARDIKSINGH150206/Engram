"""Merge LoRA into base (fp16, CPU) for GGUF conversion. Spec: docs/09 §6.

python training/merge.py --adapter training/out/engram-extractor-lora --out training/out/merged
# then with llama.cpp (check current script names):
python convert_hf_to_gguf.py training/out/merged --outtype f16 --outfile engram-extractor-1.5b-f16.gguf
llama-quantize engram-extractor-1.5b-f16.gguf engram-extractor-1.5b-Q8_0.gguf Q8_0
"""

from __future__ import annotations

import argparse
from pathlib import Path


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
    print(f"merged fp16 model written to {a.out}; convert with llama.cpp (docstring)")


if __name__ == "__main__":
    main()
