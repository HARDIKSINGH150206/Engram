"""QLoRA SFT (TRL) of Qwen2.5-1.5B-Instruct. Spec: docs/09 §5.

Written against the pinned training stack (requirements-train.txt: transformers 5.24, peft 0.22,
trl 1.19, bitsandbytes 0.50). Records are TRL *prompt/completion* conversations, so the loss is
on the assistant completion only (``completion_only_loss``; Qwen2.5's chat template has no
generation markers, which ``assistant_only_loss`` would need).

    pip install -r requirements-train.txt
    python training/train.py [--base Qwen/Qwen2.5-1.5B-Instruct] [--out training/out/engram-extractor-lora]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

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
    cfg = SFTConfig(
        output_dir=str(a.out),
        num_train_epochs=a.epochs,
        max_length=HP["max_length"],
        per_device_train_batch_size=HP["per_device_batch"],
        gradient_accumulation_steps=HP["grad_accum"],
        learning_rate=HP["lr"],
        lr_scheduler_type=HP["scheduler"],
        warmup_ratio=HP["warmup_ratio"],
        gradient_checkpointing=True,
        bf16=bf16,
        fp16=not bf16,
        logging_steps=10,
        eval_strategy="steps",
        eval_steps=50,
        save_steps=50,
        save_total_limit=3,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        seed=HP["seed"],
        completion_only_loss=True,
        packing=False,
        report_to="none",
    )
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
    (a.out / "engram_training.json").write_text(json.dumps({"base": a.base, **HP}, indent=1))
    print(f"adapter saved to {a.out}")


if __name__ == "__main__":
    main()
