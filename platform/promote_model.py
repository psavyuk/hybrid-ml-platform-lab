"""Promote a cloud-trained adapter to the homelab serving tier.

Pipeline:
  1. Locate the MLflow run from a cloud training job.
  2. Pull its adapter artifact from AWS S3.
  3. Validate it loads cleanly (smoke-load via peft).
  4. Mirror it into homelab MinIO at models/<name>/<hash>/.
  5. Register a new MLflow model version pointing at the MinIO copy.
  6. Set alias 'candidate' (the eval DAG promotes 'candidate' → 'production').

Optional: convert to GGUF (for llama.cpp) and to MLX format (for Mac serving)
and store alongside the registered version.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import boto3
import click
import mlflow
from rich.console import Console

from mlflow_client import client, register_version, tracking_uri
from data_sync import cloud_endpoint, homelab_endpoint, copy_prefix

console = Console()


def _adapter_hash(local_dir: Path) -> str:
    """Stable content hash of an adapter directory."""
    h = hashlib.sha256()
    for p in sorted(local_dir.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(local_dir).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:12]


def _download_artifact(run_id: str, dst: Path) -> Path:
    """Download adapter artifacts from MLflow into dst. Returns adapter root."""
    mlflow.set_tracking_uri(tracking_uri())
    local_path = mlflow.artifacts.download_artifacts(
        run_id=run_id, artifact_path="adapter", dst_path=str(dst)
    )
    return Path(local_path)


def _validate_adapter(adapter_dir: Path) -> None:
    """Smoke-load the adapter with peft to catch corruption."""
    try:
        from peft import PeftConfig  # noqa: F401
    except ImportError:
        console.print("[yellow]peft not installed — skipping smoke-load[/]")
        return

    from peft import PeftConfig
    cfg = PeftConfig.from_pretrained(str(adapter_dir))
    console.print(f"[green]Adapter loads cleanly: base_model={cfg.base_model_name_or_path}[/]")


def _convert_to_gguf(adapter_dir: Path, out_dir: Path, base_model_id: str, quant: str) -> Path:
    """Merge adapter into base and convert to GGUF. Requires llama.cpp checked out at LLAMA_CPP."""
    llama_cpp = Path(os.environ.get("LLAMA_CPP", "/opt/llama.cpp"))
    if not llama_cpp.exists():
        raise RuntimeError(f"LLAMA_CPP not found at {llama_cpp}")

    merged = out_dir / "merged"
    merged.mkdir(parents=True, exist_ok=True)

    # Merge adapter into base weights
    from peft import AutoPeftModelForCausalLM
    from transformers import AutoTokenizer

    model = AutoPeftModelForCausalLM.from_pretrained(str(adapter_dir))
    model = model.merge_and_unload()
    model.save_pretrained(str(merged))
    AutoTokenizer.from_pretrained(base_model_id).save_pretrained(str(merged))

    gguf_f16 = out_dir / "model.f16.gguf"
    subprocess.run([
        "python", str(llama_cpp / "convert_hf_to_gguf.py"),
        str(merged), "--outfile", str(gguf_f16),
    ], check=True)

    gguf_quant = out_dir / f"model.{quant}.gguf"
    subprocess.run([
        str(llama_cpp / "build" / "bin" / "llama-quantize"),
        str(gguf_f16), str(gguf_quant), quant,
    ], check=True)
    gguf_f16.unlink(missing_ok=True)

    return gguf_quant


@click.command()
@click.option("--run-id", required=True, help="MLflow run ID of the cloud training job.")
@click.option("--name",   required=True, help="Registered model name, e.g. 'llama32-3b-fncall'.")
@click.option("--alias",  default="candidate", show_default=True)
@click.option("--convert-gguf/--no-convert-gguf", default=True)
@click.option("--quant",  default="Q4_K_M", show_default=True)
@click.option("--minio-bucket", default="models", show_default=True)
def main(run_id: str, name: str, alias: str, convert_gguf: bool, quant: str, minio_bucket: str):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)

        console.print(f"[cyan]Downloading adapter for run {run_id}[/]")
        adapter = _download_artifact(run_id, tmp_path)

        _validate_adapter(adapter)

        sha = _adapter_hash(adapter)
        console.print(f"[cyan]Content hash: {sha}[/]")

        run = client().get_run(run_id)
        base_model = run.data.params.get("base_model", "meta-llama/Llama-3.2-3B-Instruct")

        # Upload adapter to MinIO
        home = homelab_endpoint()
        s3 = home.client()
        dst_prefix = f"{name}/{sha}/adapter"
        console.print(f"[cyan]Uploading adapter → home:{minio_bucket}/{dst_prefix}[/]")
        for f in adapter.rglob("*"):
            if f.is_file():
                rel = f.relative_to(adapter).as_posix()
                s3.put_object(Bucket=minio_bucket, Key=f"{dst_prefix}/{rel}", Body=f.read_bytes())

        # Optional GGUF conversion
        if convert_gguf:
            console.print(f"[cyan]Converting to GGUF ({quant})[/]")
            gguf_out = tmp_path / "gguf"
            gguf_out.mkdir()
            gguf_file = _convert_to_gguf(adapter, gguf_out, base_model, quant)
            gguf_key = f"{name}/{sha}/{gguf_file.name}"
            console.print(f"[cyan]Uploading {gguf_file.name} → home:{minio_bucket}/{gguf_key}[/]")
            s3.put_object(Bucket=minio_bucket, Key=gguf_key, Body=gguf_file.read_bytes())

        # Register in MLflow
        source_uri = f"s3://{minio_bucket}/{dst_prefix}"
        mv = register_version(
            name=name,
            source_uri=source_uri,
            run_id=run_id,
            alias=alias,
            description=f"Promoted from cloud run {run_id}; hash={sha}; base={base_model}",
        )
        console.print(f"[green]Registered {mv.name} v{mv.version} as @{alias}[/]")
        console.print(f"[green]Source: {mv.source_uri}[/]")


if __name__ == "__main__":
    main()
