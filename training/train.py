"""QLoRA SFT (TRL) of Qwen2.5-1.5B-Instruct. Spec: docs/09 §5.

Checked against the pinned training stack (transformers 5.24.1, peft 0.22.0, trl 1.19.0,
bitsandbytes 0.50.2) on Python 3.11 and 3.13. API notes for that stack (ADR-0024):
``warmup_ratio`` is gone (``warmup_steps`` takes steps; we pass an explicit integer),
``max_seq_length`` → ``max_length``, ``tokenizer`` → ``processing_class``,
``evaluation_strategy`` → ``eval_strategy``, ``torch_dtype`` → ``dtype``.

Records are TRL *prompt/completion* conversations, so the loss is on the assistant completion
only (``completion_only_loss``; Qwen2.5's chat template has no generation markers, which
``assistant_only_loss`` would need).

    pip install -r requirements-colab.txt      # Colab: keeps Colab's own torch
    pip install -r requirements-train.txt      # laptop: full lock incl. torch
    python training/train.py [--base Qwen/Qwen2.5-1.5B-Instruct] [--out training/out/engram-extractor-lora]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

HP = {  # docs/09 §5
    "lora_r": 16,
    "lora_alpha": 32,
    "lora_dropout": 0.05,
    "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    "max_length": 1536,
    "per_device_batch": 4,
    "grad_accum": 4,
    "lr": 2e-4,
    "scheduler": "cosine",
    "warmup_ratio": 0.03,
    "epochs": 2,
    "seed": 42,
}
DATA = Path(__file__).parent / "data"


def load(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def total_steps(n_train: int, epochs: float) -> int:
    """Optimizer steps: batches per epoch / grad accumulation, times epochs (rounded up)."""
    batches = math.ceil(n_train / HP["per_device_batch"])
    return max(1, math.ceil(math.ceil(batches / HP["grad_accum"]) * epochs))


def warmup_steps(n_train: int, epochs: float) -> int:
    """``HP["warmup_ratio"]`` as an explicit step count (SFTConfig has no ``warmup_ratio``)."""
    return max(1, math.ceil(HP["warmup_ratio"] * total_steps(n_train, epochs)))


def sft_kwargs(out: Path, n_train: int, epochs: float, bf16: bool) -> dict[str, Any]:
    """``SFTConfig`` arguments, kept as plain data so tests can check them without trl."""
    return {
        "output_dir": str(out),
        "num_train_epochs": epochs,
        "max_length": HP["max_length"],
        "per_device_train_batch_size": HP["per_device_batch"],
        "gradient_accumulation_steps": HP["grad_accum"],
        "learning_rate": HP["lr"],
        "lr_scheduler_type": HP["scheduler"],
        "warmup_steps": warmup_steps(n_train, epochs),
        "gradient_checkpointing": True,
        "bf16": bf16,
        "fp16": not bf16,
        "logging_steps": 10,
        "eval_strategy": "steps",
        "eval_steps": 50,
        "save_steps": 50,
        "save_total_limit": 3,
        "load_best_model_at_end": True,
        "metric_for_best_model": "eval_loss",
        "seed": HP["seed"],
        "completion_only_loss": True,
        "packing": False,
        "report_to": "none",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="Qwen/Qwen2.5-1.5B-Instruct")
    ap.add_argument("--out", type=Path, default=Path("training/out/engram-extractor-lora"))
    ap.add_argument("--epochs", type=float, default=HP["epochs"])
    a = ap.parse_args()

    import torch
    from datasets import Dataset
    from peft import LoraConfig, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, set_seed
    from trl import SFTConfig, SFTTrainer

    set_seed(HP["seed"])
    bf16 = torch.cuda.is_available() and torch.cuda.is_bf16_supported()  # 4050 yes, T4 no
    compute = torch.bfloat16 if bf16 else torch.float16
    tok = AutoTokenizer.from_pretrained(a.base)
    model = AutoModelForCausalLM.from_pretrained(
        a.base,
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=compute,
        ),
        device_map="auto",
        dtype=compute,
    )
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    peft_cfg = LoraConfig(
        r=HP["lora_r"],
        lora_alpha=HP["lora_alpha"],
        lora_dropout=HP["lora_dropout"],
        target_modules=HP["target_modules"],
        task_type="CAUSAL_LM",
    )
    cols = ("prompt", "completion")
    train = Dataset.from_list([{k: r[k] for k in cols} for r in load(DATA / "train.jsonl")])
    val = Dataset.from_list([{k: r[k] for k in cols} for r in load(DATA / "val.jsonl")])
    cfg = SFTConfig(**sft_kwargs(a.out, len(train), a.epochs, bf16))
    trainer = SFTTrainer(
        model=model,
        args=cfg,
        train_dataset=train,
        eval_dataset=val,
        processing_class=tok,
        peft_config=peft_cfg,
    )
    trainer.train()
    trainer.save_model(str(a.out))
    tok.save_pretrained(str(a.out))
    meta = {"base": a.base, **HP, "warmup_steps": cfg.warmup_steps}
    (a.out / "engram_training.json").write_text(json.dumps(meta, indent=1))
    print(f"adapter saved to {a.out}")


if __name__ == "__main__":
    main()
