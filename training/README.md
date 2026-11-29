# training/

Fine-tuning the fact extractor (QLoRA on Qwen2.5-1.5B-Instruct). Full plan: [docs/09-ml-plan.md](../docs/09-ml-plan.md).

1. `python training/gen_inputs.py` → synthetic inputs (1,500 + 87 gold after dropping texts that also occur in training, ADR-0023), disjoint from eval data.
2. `python training/make_labels.py [--local]` → teacher labels (hosted `TEACHER_*` in `.env`, or the local LM Studio 7B with `--local`; resumable, ADR-0022), validated + self-consistency filtered → `data/train.jsonl`, `data/val.jsonl`.
3. `python training/make_labels.py --gold --local` → `data/gold_test_raw.jsonl`; hand-correct → `data/gold_test.jsonl` (87 examples).
4. Train on Colab T4 (`qlora_extractor.ipynb`: clone → `pip install -r requirements-colab.txt` → `python training/train.py`) or locally: `pip install -r requirements-train.txt && python training/train.py`.
5. `python training/merge.py` → convert to GGUF with llama.cpp → load in LM Studio as `engram-extractor`.
6. `python eval/eval_extractor.py` (to create) → F1 / invented-fact rate vs prompt-only.
7. Push adapter + model card to Hugging Face (`HF_REPO_ID`).

Committed: `data/train.jsonl`, `data/val.jsonl` (ADR-0023), `data/gold_test.jsonl`, `data/sample.jsonl`. Inputs, gold drafts and labelling checkpoints are regenerable and ignored.

## Training stack on Colab (ADR-0024)

- **Pins** (resolved together in `requirements-train.txt`): trl 1.19.0, transformers 5.24.1, peft 0.22.0, bitsandbytes 0.50.2, accelerate 1.16.0, datasets 5.2.0. Checked on Python 3.11 and 3.13 (Colab).
- **Colab installs `requirements-colab.txt`**, the same six pins **without torch**. Colab's preinstalled torch (≥ 2.6 required) stays as it is; installing the full lock would pull torch 2.15 + CUDA 13 (several GB).
- **The install cell first runs `!pip uninstall -y torchaudio`.** Colab's preinstalled torchaudio can be built for a different CUDA than its torch (seen: 13.0 vs 13.2), and transformers/peft import it when present, so `train.py` fails at import. torchaudio is not needed for training.
- **API changes in this stack** that break older recipes: `SFTConfig(warmup_ratio=…)` → removed (TypeError); `train.py` computes an integer `warmup_steps` from the ratio (5 of 146 steps for 1,156 rows). Also `max_seq_length` → `max_length`, `SFTTrainer(tokenizer=…)` → `processing_class=…`, `evaluation_strategy` → `eval_strategy`, `from_pretrained(torch_dtype=…)` → `dtype=…`. `packing=False` and `completion_only_loss=True` are unchanged.
- After a fix is pushed, re-clone in Colab (`!rm -rf Engram` first) so the notebook picks it up.
- Changing a pin: edit `requirements-train.in` → `make lock` → copy the six versions into `requirements-colab.txt` (a unit test fails if they drift).
