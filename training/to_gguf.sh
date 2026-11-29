#!/usr/bin/env bash
# Merged fp16 HF model → GGUF (f16 → Q8_0 for eval, Q4_K_M for demo co-residency). docs/09 §6.
#
# Needs a llama.cpp checkout with its Python requirements and a built llama-quantize:
#   git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
#   python -m pip install -r requirements.txt
#   cmake -B build && cmake --build build --config Release -j 8 --target llama-quantize
#
# Usage: training/to_gguf.sh /path/to/llama.cpp [merged_dir] [out_dir]
# Writes out_dir/engram-extractor-1.5b-{f16,Q8_0,Q4_K_M}.gguf (gitignored: *.gguf, training/out/).
set -euo pipefail

LLAMA="${1:?usage: training/to_gguf.sh /path/to/llama.cpp [merged_dir] [out_dir]}"
MERGED="${2:-training/out/merged}"
OUT="${3:-training/out/gguf}"
PY="${PYTHON:-python3}"
QUANT="$LLAMA/build/bin/llama-quantize"

[ -f "$LLAMA/convert_hf_to_gguf.py" ] || { echo "no convert_hf_to_gguf.py in $LLAMA" >&2; exit 2; }
[ -x "$QUANT" ] || { echo "no $QUANT: build it first (see header)" >&2; exit 2; }
[ -f "$MERGED/config.json" ] || { echo "no merged model in $MERGED: run training/merge.py" >&2; exit 2; }
mkdir -p "$OUT"

F16="$OUT/engram-extractor-1.5b-f16.gguf"
"$PY" "$LLAMA/convert_hf_to_gguf.py" "$MERGED" --outtype f16 --outfile "$F16"
"$QUANT" "$F16" "$OUT/engram-extractor-1.5b-Q8_0.gguf" Q8_0
"$QUANT" "$F16" "$OUT/engram-extractor-1.5b-Q4_K_M.gguf" Q4_K_M
ls -lh "$OUT"
echo "next: lms import -c --user-repo engram/engram-extractor $OUT/engram-extractor-1.5b-Q8_0.gguf"
