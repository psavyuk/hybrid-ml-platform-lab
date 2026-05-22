# Hybrid ML Platform Lab

> **Run a production-grade ML training + inference platform for ~$65/month.** Across a homelab, AWS Spot, and a MacBook — measured **~5× cheaper than cloud-only** for the same workload.

A working, opinionated reference architecture for individual builders and small teams who want a real MLflow registry, real cross-tier orchestration, and real GPU training — without a $650/month bill.

📖 [The ML platform: what belongs in the cloud, what belongs under your desk](https://petrosaviuk.substack.com/p/the-ml-platform-what-belongs-in-the) — the article series this repo backs.

---

## The numbers

Measured on this repo's [`bench/`](bench/) scripts. Workload: `meta-llama/Llama-3.2-3B-Instruct` Q4, QLoRA fine-tune + inference.

|                                 | AWS g6.xlarge (L4 24GB) Spot | MS-A2 (Ryzen 9 CPU) | MacBook M4 (MLX) |
|---------------------------------|------------------------------|---------------------|------------------|
| **Inference, tok/s (median)**   | ~80                          | **29**              | **46**           |
| **Effective $/hr**              | **$0.37** (Spot, us-east-1)  | **$0.075** (amortized capex + power) | shared dev box |
| **Cost ratio vs cloud (1.5h workload)** | 1×                  | **~5× cheaper**     | n/a              |
| **Best role**                   | Bursty GPU training          | Always-on platform + batch inference | Interactive dev + small LoRA |

Sources: [`bench/results/cost-baseline-20260520.json`](bench/results/cost-baseline-20260520.json) · [`bench/results/mac-mlx-20260519.json`](bench/results/mac-mlx-20260519.json) · [`bench/results/hml-platform-cpu-20260520.json`](bench/results/hml-platform-cpu-20260520.json)

---

## 5-minute reproducer (no homelab, no AWS account needed)

If you have Python 3.11+ and any local OpenAI-compatible LLM endpoint running (Ollama, llama.cpp server, MLX server, vLLM):

```bash
git clone https://github.com/psavyuk/hybrid-ml-platform-lab
cd hybrid-ml-platform-lab
pip install click requests

# 1. Compute your real $/hr vs AWS Spot for a 1.5h workload
python bench/cost_calculator.py --instance g6.xlarge --hours 1.5

# 2. Benchmark tok/s on any local OpenAI-compatible endpoint
#    (e.g. `ollama serve` → http://localhost:11434)
python bench/latency_bench.py --targets http://localhost:11434
```

You'll get JSON output for your effective $/hr and median tok/s — comparable to the numbers above.

---

## Why this exists

Cloud-only ML infrastructure is priced for teams. For individual builders, researchers, and side projects, a three-tier hybrid setup (homelab + cloud burst + local) is **roughly 5× cheaper** for the same workload — without giving up MLflow registries, Airflow pipelines, or reproducibility.

This repo is the working code behind that thesis. The Substack series walks through every architectural decision.

---

## Architecture

```mermaid
flowchart LR
    subgraph AWS["AWS · us-east-1"]
        S3[("S3<br/>datasets + artifacts")]
        SPOT["EC2 Spot g6.xlarge<br/>L4 24GB · ~$0.37/hr"]
        S3 --> SPOT
        SPOT -->|adapter| S3
    end

    subgraph GH["GitHub"]
        GHCR["GHCR<br/>training image"]
        ACTIONS["Actions<br/>build &amp; push"]
        ACTIONS --> GHCR
    end
    GHCR --> SPOT

    subgraph HL["Homelab · MS-A2 · Ryzen 9 9955HX · 64GB"]
        direction TB
        subgraph PROX["Proxmox VE 9.1.1"]
            direction TB
            subgraph VM["VM: hml-platform · 12 vCPU · 48GB"]
                K3S["k3s single-node"]
                MINIO[("MinIO<br/>S3 mirror")]
                MLF["MLflow<br/>tracking + registry"]
                AF["Airflow<br/>scheduler + workers"]
                PG[("Postgres")]
                LCPP["llama.cpp<br/>CPU batch · 29 tok/s"]
                OBS["Prometheus · Grafana · Loki"]
            end
        end
    end

    subgraph MAC["MacBook M4 · 32GB · Local GPU"]
        MLX["MLX runtime<br/>interactive · 46 tok/s"]
        DEV["Jupyter / VS Code"]
    end

    S3 <-->|rclone sync| MINIO
    SPOT -.->|log runs| MLF
    DEV -.->|track| MLF
    MLF -->|registered| LCPP
    MLF -->|registered| MLX
    AF -.->|orchestrates| SPOT
    AF -.->|orchestrates| LCPP

    AWS <-.Tailscale.-> HL
    HL <-.Tailscale.-> MAC
```

Full architectural rationale, decision log, and seams discussion in [ARCHITECTURE.md](ARCHITECTURE.md).

---

## What's in the box

- **k3s + Proxmox VE** — lightweight Kubernetes on a single mini-PC hypervisor
- **AWS Spot (g6.xlarge L4)** — elastic GPU training, ~$0.37/hr in us-east-1
- **Apple MLX on M4** — interactive inference and small LoRA on Apple Silicon
- **llama.cpp on Ryzen 9** — 29 tok/s CPU-only batch inference, no GPU needed
- **MLflow** — single source of truth for models across all three tiers
- **Airflow** — orchestration spine for cross-boundary jobs (cloud ↔ home)
- **MinIO ↔ S3** — same API, two locations, mirrored by rclone
- **Tailscale** — flat tailnet across all nodes, no public ingress
- **Terraform** — declarative provisioning for AWS *and* the Proxmox VM
- **Sealed-secrets** — credentials live in-cluster, never in the repo
- **Prometheus + Grafana + Loki** — observability across the platform

Each piece has a "what was Claude/Codex-assisted, what wasn't, what broke" note in the article series.

---

## Hardware

| Tier | Hardware | Role |
|---|---|---|
| Cloud | AWS EC2 Spot — g6.xlarge (L4 24GB) | Elastic GPU training, large-batch inference |
| Homelab platform | MINISFORUM MS-A2 — Ryzen 9 9955HX · 16C/32T · 64GB DDR5-5600, running **Proxmox VE 9.1.1** | Hypervisor; one VM (`hml-platform`) runs k3s + MLflow + Airflow + MinIO + Postgres + observability + CPU batch inference |
| Local GPU | MacBook M4 · 32GB unified memory | Apple-Silicon-native training (small LoRA) and interactive inference via MLX |

> The homelab tier is hardware-agnostic. Any similar mini-PC / NUC-class server with ≥32GB RAM works — Beelink GTR, GMKtec NucBox, Minisforum MS-01, generic NUC-class boxes. The MS-A2 is just what this lab happens to use.

---

## Anchor workload

**QLoRA fine-tune of `meta-llama/Llama-3.2-3B-Instruct` for structured function-calling.**

- **Train**: AWS Spot g6.xlarge, single L4 — ~$0.50–1.00 per run
- **Promote**: adapter mirrored cloud → homelab, registered in MLflow, converted to GGUF + MLX
- **Serve**: MacBook M4 / MLX (46 tok/s, interactive) · MS-A2 / llama.cpp (29 tok/s, batch)
- **Evaluate**: function-call accuracy on held-out set, automated via Airflow

Details and config in [workloads/qlora-finetune/README.md](workloads/qlora-finetune/README.md).

---

## Full setup (multi-hour, opt-in)

The 5-minute reproducer above is enough to play with cost and latency. To bring up the full platform:

1. **Homelab**: install Proxmox VE on bare metal → `cd infra/homelab/proxmox/terraform && terraform apply` to provision the platform VM → SSH in → `infra/homelab/bootstrap.sh` (k3s + Tailscale + MinIO + MLflow + Postgres + Airflow + observability)
2. **AWS**: `cd infra/aws && terraform init && terraform apply` (S3, Spot launch template, IAM)
3. **Train**: `make -C workloads/qlora-finetune train` — builds + pushes image, kicks off Spot training, logs to MLflow over Tailscale
4. **Promote**: `python platform/promote_model.py --run-id <id>` — mirrors adapter to MinIO, registers, converts to GGUF + MLX
5. **Serve**: `python serving/mac-mlx/serve.py --model <name>@production` *or* `kubectl apply -f serving/homelab-llamacpp/deployment.yaml`

---

## Repo layout

```
.github/workflows/      CI — builds training image to GHCR on push
infra/aws/              Terraform: VPC, S3, Spot launch template, IAM
infra/homelab/          k3s bootstrap + manifests (MinIO, MLflow, Postgres, Airflow)
infra/homelab/proxmox/  Terraform + cloud-init for the platform VM on Proxmox
platform/               Shared Python: MLflow promotion, S3↔MinIO sync, registry helpers
workloads/              ML workloads (qlora-finetune; more later)
serving/                Inference deployments (mac-mlx, homelab-llamacpp)
bench/                  Cost + latency benchmarks, $/token comparisons, raw results
docs/                   Architecture notes, diagrams, article drafts
scripts/                Convenience wrappers
```

---

## Status

- [x] Cost calculator with AWS Spot snapshot
- [x] Latency benchmark + first measured results (Mac MLX, MS-A2 CPU)
- [x] QLoRA training workload on AWS Spot
- [x] MLX serving on Mac
- [x] llama.cpp serving on MS-A2
- [x] MLflow promotion pipeline + GGUF/MLX conversion
- [x] Airflow DAGs for train / promote / sync / backup
- [ ] Public Grafana dashboard snapshot
- [ ] eGPU passthrough experiment (OCuLink → MS-A2)
- [ ] Multi-node training experiment
- [ ] Cost-per-token comparison at inference scale

Articles drop in [docs/articles/](docs/articles/) as they're published.

---

## Articles

- [The ML platform: what belongs in the cloud, what belongs under your desk](https://petrosaviuk.substack.com/p/the-ml-platform-what-belongs-in-the) *(May 2026)*

More on [petrosaviuk.substack.com](https://petrosaviuk.substack.com).

---

## Contributing & feedback

Found a number that doesn't reproduce, a config that won't apply, or a decision you'd argue against? [Open an issue](https://github.com/psavyuk/hybrid-ml-platform-lab/issues) — disagreement is welcome.

If you build something on top of this, I'd love to see it. Reach out via [Substack](https://petrosaviuk.substack.com) or [LinkedIn](https://www.linkedin.com/in/petro-saviuk).

⭐ **Star the repo** if the cost economics interest you — it helps others discover the project.

---

## License

[MIT](LICENSE)
