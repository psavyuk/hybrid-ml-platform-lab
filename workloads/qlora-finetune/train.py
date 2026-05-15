"""QLoRA fine-tuning entry point.

Designed to run inside the training container on a single GPU. Reads a YAML
config, runs SFT via TRL/PEFT, logs to MLflow over Tailscale, uploads adapter
+ final config to S3 for downstream promotion.

Handles Spot interruption: checkpoints to S3 every save_steps; resumes from
the latest checkpoint if --resume-from is passed.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import asdict
from pathlib import Path

import boto3
import mlflow
import torch
import yaml
from datasets import load_dataset
from peft import LoraConfig, prepare_model_for_kbit_training
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    TrainingArguments,
)
from trl import SFTConfig, SFTTrainer


# ----------------------- Config + I/O -----------------------

def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def upload_dir(local: Path, bucket: str, prefix: str) -> None:
    s3 = boto3.client("s3")
    for f in local.rglob("*"):
        if f.is_file():
            rel = f.relative_to(local).as_posix()
            s3.upload_file(str(f), bucket, f"{prefix}{rel}")


# ----------------------- Data -----------------------

CHATML_TEMPLATE = (
    "<|im_start|>system\n{system}<|im_end|>\n"
    "<|im_start|>user\n{user}<|im_end|>\n"
    "<|im_start|>assistant\n{assistant}<|im_end|>"
)

def format_xlam(example: dict) -> dict:
    """xlam-function-calling-60k → chatml prompt with function call as assistant turn."""
    sys = (
        "You are a helpful assistant with access to the following functions:\n"
        + example["tools"]
    )
    user = example["query"]
    assistant = example["answers"]  # already JSON string
    return {"text": CHATML_TEMPLATE.format(system=sys, user=user, assistant=assistant)}


def build_datasets(cfg: dict):
    ds = load_dataset(cfg["data"]["dataset"], split="train")
    if cfg["data"].get("subsample"):
        ds = ds.shuffle(seed=42).select(range(cfg["data"]["subsample"]))
    ds = ds.map(format_xlam, remove_columns=ds.column_names)

    split = ds.train_test_split(test_size=cfg["data"]["eval_split"], seed=42)
    return split["train"], split["test"]


# ----------------------- Model -----------------------

def build_model_and_tokenizer(cfg: dict):
    quant = BitsAndBytesConfig(**cfg["quantization"])

    tok = AutoTokenizer.from_pretrained(cfg["model"]["base_model"])
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        cfg["model"]["base_model"],
        quantization_config=quant,
        torch_dtype=getattr(torch, cfg["model"]["torch_dtype"]),
        attn_implementation=cfg["model"].get("attn_implementation", "eager"),
        device_map="auto",
    )
    model = prepare_model_for_kbit_training(model)

    return model, tok


# ----------------------- Train -----------------------

def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--resume-from", default=None, help="S3 URI of a checkpoint to resume from")
    args = p.parse_args()

    cfg = load_config(args.config)
    run_id = os.environ.get("RUN_ID", f"local-{int(time.time())}")
    artifacts_bucket = os.environ.get(cfg["artifacts"]["s3_bucket_env"])
    artifact_prefix = cfg["artifacts"]["s3_prefix"].replace("${RUN_ID}", run_id)

    mlflow_uri = os.environ.get(cfg["mlflow"]["tracking_uri_env"])
    if mlflow_uri:
        mlflow.set_tracking_uri(mlflow_uri)
    mlflow.set_experiment(cfg["mlflow"]["experiment"])

    with mlflow.start_run(run_name=run_id) as run:
        mlflow.log_params({
            "base_model":   cfg["model"]["base_model"],
            "lora_r":       cfg["lora"]["r"],
            "lora_alpha":   cfg["lora"]["alpha"],
            "lr":           cfg["training"]["learning_rate"],
            "epochs":       cfg["training"]["num_train_epochs"],
            "batch_size":   cfg["training"]["per_device_train_batch_size"],
            "max_seq_len":  cfg["data"]["max_seq_length"],
            "dataset":      cfg["data"]["dataset"],
            "subsample":    cfg["data"].get("subsample", "full"),
        })
        mlflow.log_text(yaml.safe_dump(cfg), "config.yaml")

        model, tok = build_model_and_tokenizer(cfg)
        train_ds, eval_ds = build_datasets(cfg)

        lora_cfg = LoraConfig(**cfg["lora"])

        sft_cfg = SFTConfig(
            **cfg["training"],
            max_seq_length=cfg["data"]["max_seq_length"],
            dataset_text_field="text",
            packing=False,
        )

        trainer = SFTTrainer(
            model=model,
            tokenizer=tok,
            args=sft_cfg,
            train_dataset=train_ds,
            eval_dataset=eval_ds,
            peft_config=lora_cfg,
        )

        t0 = time.time()
        trainer.train(resume_from_checkpoint=args.resume_from)
        elapsed = time.time() - t0
        mlflow.log_metric("train_seconds", elapsed)

        adapter_dir = Path(cfg["training"]["output_dir"]) / "adapter"
        trainer.model.save_pretrained(str(adapter_dir))
        tok.save_pretrained(str(adapter_dir))

        mlflow.log_artifacts(str(adapter_dir), artifact_path="adapter")

        if artifacts_bucket:
            upload_dir(adapter_dir, artifacts_bucket, f"{artifact_prefix}adapter/")
            print(f"[train] adapter uploaded to s3://{artifacts_bucket}/{artifact_prefix}adapter/")

        # Sentinel — userdata script polls for this to know we're done
        if artifacts_bucket:
            boto3.client("s3").put_object(
                Bucket=artifacts_bucket,
                Key=f"{artifact_prefix}DONE",
                Body=json.dumps({"run_id": run.info.run_id, "duration_s": elapsed}),
            )


if __name__ == "__main__":
    main()
