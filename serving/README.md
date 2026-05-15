# Serving

Two serving targets, each native to its hardware:

| Target | Runtime | Hardware | When to use |
|---|---|---|---|
| Mac M4 | MLX | Apple Silicon GPU (Metal) | Interactive, conversational latency, dev loop |
| MS-A2  | llama.cpp | Ryzen 9 CPU | Batch inference, scheduled eval, "always on" endpoint |

Both pull from the same MLflow registry alias (`@production`).

## Mac · MLX (`mac-mlx/`)

```bash
cd serving/mac-mlx
pip install -r requirements.txt
python serve.py --model llama32-3b-fncall@production --port 8080
```

Serves an OpenAI-compatible `/v1/chat/completions` endpoint on `localhost:8080`. Speed: ~40 tok/s on M4 with Q4 quantization, ~25 tok/s at fp16 for 3B.

## Homelab · llama.cpp (`homelab-llamacpp/`)

```bash
kubectl apply -f serving/homelab-llamacpp/deployment.yaml
```

Deploys `ghcr.io/ggerganov/llama.cpp:server` to k3s with the registered GGUF mounted from MinIO via an init container. Service is exposed on the tailnet. Speed: ~6–8 tok/s for a Q4 3B on the Ryzen 9 9955HX (CPU-only, all 16 cores).

## Eval parity

Both targets respond on the same `/v1/chat/completions` shape; `bench/latency_bench.py` runs identical prompts against both and against the cloud-served reference to confirm output parity (small temperature variance is expected).
