#!/usr/bin/env bash
# Merged fp16 HF model → GGUF (f16 → Q8_0 for eval, Q4_K_M for demo co-residency). docs/09 §6.
#
# Needs a llama.cpp checkout with its Python requirements and a built llama-quantize:
#   git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
#   python -m pip install -r requirements.txt
#   cmake -B build && cmake --build build --config Release -j 8 --target llama-quantize
#
# Usage: training/to_gguf.sh /path/to/llama.cpp [merged_dir] [out_dir] [name]
# Writes out_dir/<name>-f16.gguf and out_dir/<name>-<q>.gguf for each q in $QUANTS
# (default name engram-extractor-1.5b, default QUANTS="Q8_0 Q4_K_M"; gitignored: *.gguf,
# training/out/). Use a new name per model version so earlier GGUFs are kept, e.g.
#   QUANTS=Q8_0 training/to_gguf.sh ~/llama.cpp training/out/merged-v2 training/out/gguf engram-extractor-v2
set -euo pipefail

LLAMA="${1:?usage: training/to_gguf.sh /path/to/llama.cpp [merged_dir] [out_dir]}"
MERGED="${2:-training/out/merged}"
OUT="${3:-training/out/gguf}"
NAME="${4:-engram-extractor-1.5b}"
QUANTS="${QUANTS:-Q8_0 Q4_K_M}"
PY="${PYTHON:-python3}"
QUANT="$LLAMA/build/bin/llama-quantize"

[ -f "$LLAMA/convert_hf_to_gguf.py" ] || { echo "no convert_hf_to_gguf.py in $LLAMA" >&2; exit 2; }
[ -x "$QUANT" ] || { echo "no $QUANT: build it first (see header)" >&2; exit 2; }
[ -f "$MERGED/config.json" ] || { echo "no merged model in $MERGED: run training/merge.py" >&2; exit 2; }
mkdir -p "$OUT"

F16="$OUT/$NAME-f16.gguf"
"$PY" "$LLAMA/convert_hf_to_gguf.py" "$MERGED" --outtype f16 --outfile "$F16"
for q in $QUANTS; do
  "$QUANT" "$F16" "$OUT/$NAME-$q.gguf" "$q"
done
ls -lh "$OUT"
echo "next: lms import -c --user-repo engram/engram-extractor $OUT/$NAME-Q8_0.gguf"
