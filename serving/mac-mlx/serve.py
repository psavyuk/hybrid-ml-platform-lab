"""MLX-backed serving on Apple Silicon.

Resolves a model alias from MLflow, fetches the adapter (or merged weights)
from MinIO, loads via mlx-lm, and exposes an OpenAI-compatible API.

Usage:
  python serve.py --model llama32-3b-fncall@production --port 8080
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import boto3
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

# platform/ is the sibling module that owns MLflow + S3 helpers
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "platform"))

from mlflow_client import get_alias  # noqa: E402

try:
    from mlx_lm import load, generate
    from mlx_lm.utils import generate_step  # noqa: F401
except ImportError as e:
    raise SystemExit("mlx-lm not installed. `pip install mlx-lm` (Apple Silicon only).") from e


# ----------------------- Model loading -----------------------

def parse_alias(spec: str) -> tuple[str, str]:
    """'name@alias' -> (name, alias). Default alias 'production'."""
    if "@" in spec:
        n, a = spec.split("@", 1)
    else:
        n, a = spec, "production"
    return n, a


def download_from_minio(s3_uri: str, dst: Path) -> Path:
    """Pull a bucket prefix from MinIO into dst."""
    assert s3_uri.startswith("s3://")
    _, _, rest = s3_uri.partition("s3://")
    bucket, _, prefix = rest.partition("/")

    endpoint = os.environ.get("MINIO_ENDPOINT", "http://ms-a2.tailnet.ts.net:9000")
    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=os.environ.get("MINIO_ACCESS_KEY", "minio"),
        aws_secret_access_key=os.environ["MINIO_SECRET_KEY"],
    )

    p = s3.get_paginator("list_objects_v2")
    for page in p.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            rel = obj["Key"][len(prefix):].lstrip("/")
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            s3.download_file(bucket, obj["Key"], str(out))
    return dst


# ----------------------- API -----------------------

class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    model: str | None = None
    messages: list[ChatMessage]
    max_tokens: int = 256
    temperature: float = 0.7


class CompletionRequest(BaseModel):
    prompt: str
    max_tokens: int = 256
    temperature: float = 0.7


def build_app(model, tokenizer, model_name: str) -> FastAPI:
    app = FastAPI(title=f"hml-mac-mlx · {model_name}")

    def render_chatml(messages: list[ChatMessage]) -> str:
        parts = []
        for m in messages:
            parts.append(f"<|im_start|>{m.role}\n{m.content}<|im_end|>")
        parts.append("<|im_start|>assistant\n")
        return "\n".join(parts)

    @app.get("/health")
    def health():
        return {"status": "ok", "model": model_name}

    @app.post("/v1/chat/completions")
    def chat(req: ChatRequest):
        prompt = render_chatml(req.messages)
        text = generate(
            model, tokenizer, prompt=prompt,
            max_tokens=req.max_tokens, temp=req.temperature,
        )
        return {
            "model": model_name,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                         "finish_reason": "stop"}],
        }

    @app.post("/completion")
    def completion(req: CompletionRequest):
        text = generate(
            model, tokenizer, prompt=req.prompt,
            max_tokens=req.max_tokens, temp=req.temperature,
        )
        return {"text": text}

    return app


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="Registered name, optionally with @alias")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--cache-dir", default=str(Path.home() / ".hml-models"))
    args = ap.parse_args()

    name, alias = parse_alias(args.model)
    mv = get_alias(name, alias)
    print(f"[mlx] resolved {name}@{alias} → v{mv.version}  source={mv.source_uri}")

    cache_root = Path(args.cache_dir) / name / mv.version
    cache_root.mkdir(parents=True, exist_ok=True)

    if not any(cache_root.iterdir()):
        print(f"[mlx] downloading from {mv.source_uri}")
        download_from_minio(mv.source_uri, cache_root)
    else:
        print(f"[mlx] using cached weights at {cache_root}")

    model, tokenizer = load(str(cache_root))
    app = build_app(model, tokenizer, f"{name}@v{mv.version}")
    uvicorn.run(app, host="0.0.0.0", port=args.port)


if __name__ == "__main__":
    main()
