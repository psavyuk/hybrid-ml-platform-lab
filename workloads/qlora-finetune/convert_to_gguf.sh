#!/usr/bin/env bash
# Merge a LoRA adapter into the base model and convert to GGUF.
# Run after training, on a machine with the base model cached and `llama.cpp` built.
set -euo pipefail

ADAPTER_DIR=${1:?adapter dir required}
OUT_DIR=${2:?output dir required}
QUANT=${3:-Q4_K_M}
LLAMA_CPP=${LLAMA_CPP:-/opt/llama.cpp}

mkdir -p "$OUT_DIR"

python -c "
from peft import AutoPeftModelForCausalLM
from transformers import AutoTokenizer
m = AutoPeftModelForCausalLM.from_pretrained('$ADAPTER_DIR')
m = m.merge_and_unload()
m.save_pretrained('$OUT_DIR/merged')
tok = AutoTokenizer.from_pretrained(m.config._name_or_path)
tok.save_pretrained('$OUT_DIR/merged')
"

python "$LLAMA_CPP/convert_hf_to_gguf.py" \
    "$OUT_DIR/merged" \
    --outfile "$OUT_DIR/model.f16.gguf"

"$LLAMA_CPP/build/bin/llama-quantize" \
    "$OUT_DIR/model.f16.gguf" \
    "$OUT_DIR/model.${QUANT}.gguf" \
    "$QUANT"

rm -f "$OUT_DIR/model.f16.gguf"
rm -rf "$OUT_DIR/merged"

echo "[gguf] wrote $OUT_DIR/model.${QUANT}.gguf"
