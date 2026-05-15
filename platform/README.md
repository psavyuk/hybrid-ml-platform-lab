# Platform helpers

Shared Python that lives between cloud and homelab. Pip-installable as `hml-platform`.

## What's here

| Module | Role |
|---|---|
| `mlflow_client.py` | Thin wrapper over MLflow; resolve aliases, register versions |
| `data_sync.py`     | S3 ↔ MinIO object copy (boto3-based, for small transfers) |
| `promote_model.py` | The promotion seam — pulls cloud-trained adapter, validates, mirrors to MinIO, converts to GGUF, registers in MLflow |
| `airflow/dags/`    | Airflow DAGs (TBD): `train_qlora`, `sync_datasets`, `run_evals`, `backup_homelab` |

## Install

```bash
cd platform
pip install -e .
```

For GGUF conversion, set `LLAMA_CPP=/path/to/llama.cpp` checkout (with `convert_hf_to_gguf.py` and `build/bin/llama-quantize`).

## Promoting a model

```bash
export MLFLOW_TRACKING_URI=http://ms-a2.tailnet.ts.net:5000
export AWS_ACCESS_KEY_ID=...        # for downloading cloud artifact
export AWS_SECRET_ACCESS_KEY=...
export MINIO_ENDPOINT=http://ms-a2.tailnet.ts.net:9000
export MINIO_ACCESS_KEY=minio
export MINIO_SECRET_KEY=...

hml-promote \
  --run-id 1a2b3c4d5e6f7890 \
  --name llama32-3b-fncall \
  --alias candidate
```

This produces:
- `s3://models/llama32-3b-fncall/<hash>/adapter/` on MinIO
- `s3://models/llama32-3b-fncall/<hash>/model.Q4_K_M.gguf` on MinIO
- A new MLflow model version, aliased `@candidate`

## Promotion lifecycle

```
training run → @candidate → (eval DAG passes) → @production
```

Serving deployments point at `@production`. Rolling back is `mlflow models set-alias production <previous-version>`.
