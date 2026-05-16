# QLoRA fine-tune: Llama-3.2-3B-Instruct for function-calling

## Goal

Fine-tune `meta-llama/Llama-3.2-3B-Instruct` to produce well-formed function calls for a fixed schema. After training, the model should:

- Emit JSON conforming to the tool schema when a tool is needed
- Pass plain text through unchanged when no tool is needed
- Refuse gracefully when arguments are missing

Eval metric: **function-call accuracy** on a held-out set of 500 examples (correct tool name + valid args + matches gold).

## Why this workload anchors the project

- **Single L4 GPU fits**: g6.xlarge Spot ≈ $0.50/hr; one training run ≈ $2–4
- **3B Q4_K_M is ~2 GB**: runs at conversational speed on Mac MLX (~40 tok/s) and at usable batch speed on Ryzen CPU (~6–8 tok/s)
- **Measurable**: clean accuracy metric, easy to dashboard
- **Replicable**: any reader with an AWS account can run it; the cloud bill won't sting

## Dataset

`Salesforce/xlam-function-calling-60k` — 60k function-calling examples covering a wide variety of schemas.

For the first iteration we'll subsample to 20k examples and use a single canonical schema. See `data/README.md` for the prep script.

## Config

`config/llama32-3b.yaml` — base model, LoRA rank/alpha, learning rate, batch size, eval split. Edit this, not the training script.

## Training

End-to-end on Spot:

```bash
# Builds the image, pushes to GHCR, kicks off Spot via the launch template
make train RUN_NAME=fncall-v1
```

In CI, `.github/workflows/build-training-image.yml` builds + pushes to GHCR automatically on every push to `workloads/qlora-finetune/`. The local `make push` is for fast-iteration debugging.

The Airflow DAG `train_qlora` wraps the Spot kickoff for scheduled / triggered runs (it expects the image to already exist on GHCR — usually CI gets there first).

Locally on the Mac (smaller config, MLX-based — see `config/llama32-3b-mlx.yaml`):

```bash
make train-mac
```

## What gets logged to MLflow

- Hyperparams (config dump)
- Per-step loss
- Eval function-call accuracy (every N steps + final)
- Adapter (`adapters/` artifact path)
- Training duration + cost estimate

## Promoting

After training:

```bash
hml-promote --run-id <id> --name llama32-3b-fncall --alias candidate
```

This converts to GGUF (Q4_K_M) and registers in MLflow. The eval DAG promotes `candidate` → `production` on passing the gate.

## File layout

```
config/
  llama32-3b.yaml          # cloud (L4) training config
  llama32-3b-mlx.yaml      # local Mac/MLX config (smaller)
data/
  README.md                # dataset prep instructions
  prep_xlam.py             # subsample + reformat
Dockerfile                 # CUDA training image
train.py                   # HF Transformers + PEFT + bitsandbytes
eval.py                    # function-call accuracy harness
convert_to_gguf.sh         # adapter → merged → GGUF (Q4_K_M)
requirements.txt
Makefile                   # build/push/train shortcuts
```
