---
license: apache-2.0
base_model: Qwen/Qwen2.5-1.5B-Instruct
library_name: peft
tags: [qlora, information-extraction, knowledge-graph, engram]
---

# engram-extractor-qwen2.5-1.5b-lora

LoRA adapter that turns a conversation turn or a short document into Engram's `ExtractionResult`
JSON (entities + atomic facts with verbatim evidence). Used by [Engram](https://github.com/HARDIKSINGH150206/Engram),
a local, auditable graph-memory engine.

## Training data
- **Synthetic only** (`training/gen_inputs.py`, seed 42): personal-assistant chats with changing
  facts, scam chats with fictional organisations and impossible `+91 00000` numbers, short
  documents, adversarial inputs (injection, "remember my PIN"), and chit-chat negatives.
- Labels from a teacher model (named here when the run is done: `TEACHER_MODEL`), labelled twice
  (temperature 0 and 0.3) and kept only where both agree; schema- and evidence-validated.
- Disjoint from every evaluation set by construction and by `eval/check_disjoint.py`.

## Training
QLoRA, 4-bit NF4 + double quant, r=16, alpha=32, dropout 0.05 on all attention and MLP
projections, max length 1,536, effective batch 16, lr 2e-4 cosine, 2 epochs, seed 42,
completion-only loss (`training/train.py`).

## Evaluation
Filled **only** from `eval/results/extractor.md` (entity/fact F1, invented-fact rate, secret
leakage vs the prompt-only base on 150 hand-corrected gold examples). Not run yet.

## Limits and intended use
- English only; tuned to Engram's predicate vocabulary; imitates its teacher, so teacher errors
  propagate. Never outputs secrets by design, but Engram still guards its output.
- For local, single-user memory research. Not for decisions about real people.
