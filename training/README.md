# training/

Fine-tuning the fact extractor (QLoRA on Qwen2.5-1.5B-Instruct). Full plan: [docs/09-ml-plan.md](../docs/09-ml-plan.md).

1. `python training/gen_inputs.py` → synthetic inputs (1,500 + 87 gold after dropping texts that also occur in training, ADR-0023), disjoint from eval data.
2. `python training/make_labels.py` → teacher labels (set `TEACHER_*` in `.env`), validated + self-consistency filtered → `data/train.jsonl`, `data/val.jsonl`.
3. Hand-correct `data/gold_test.jsonl` (150 examples).
4. Train on Colab T4 (`qlora_extractor.ipynb`, to create) or locally: `pip install -r requirements-train.txt && python training/train.py`.
5. `python training/merge.py` → convert to GGUF with llama.cpp → load in LM Studio as `engram-extractor`.
6. `python eval/eval_extractor.py` (to create) → F1 / invented-fact rate vs prompt-only.
7. Push adapter + model card to Hugging Face (`HF_REPO_ID`).

Only `data/gold_test.jsonl` and a 50-example `data/sample.jsonl` are committed.
