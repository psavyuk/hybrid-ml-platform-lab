# Building a Hybrid ML Platform with AWS + Homelab

Production-like hybrid ML infrastructure built around a local homelab and AWS burst compute. This project explores practical approaches for running ML workloads across lightweight on-prem Kubernetes clusters and cloud infrastructure, focusing on cost-efficient experimentation, model training, orchestration, and inference workflows.

## What's in the box

**K3s for lightweight Kubernetes orchestration across local and cloud environments.** K3s is used as a lightweight Kubernetes distribution to orchestrate workloads across the local homelab and cloud infrastructure. The setup focuses on low operational overhead while still supporting container scheduling, GPU-enabled workloads, service discovery, scaling experiments, and reproducible deployment patterns similar to production Kubernetes environments.

**Airflow for pipeline scheduling and workflow automation.** Airflow orchestrates data pipelines, model training workflows, scheduled inference jobs, and infrastructure-related automation tasks across local and cloud environments.

**MLflow for experiment tracking and model lifecycle management.** MLflow is integrated for experiment tracking, model versioning, artifact storage, and managing the lifecycle of trained models across different training runs and environments.

**Local GPU inference and training workloads.** The platform supports local GPU-based inference and model training workloads (Apple Silicon via MLX, with optional eGPU expansion on the MS-A2 via OCuLink) to enable fast iteration cycles, low-latency experimentation, and reduced dependency on cloud compute for day-to-day development.

**AWS burst compute for scalable training and processing.** AWS burst compute (EC2 Spot, primarily g6.xlarge L4-class) is used for scaling training and processing workloads beyond local hardware limits, allowing larger experiments and distributed processing without maintaining permanently overprovisioned infrastructure.

**Terraform for reproducible infrastructure provisioning.** Terraform provisions and manages reproducible infrastructure configurations for cloud resources, networking, storage, and Kubernetes-related components.

**Monitoring and observability stack for system health and workload visibility.** The monitoring and observability stack (Prometheus + Grafana + Loki) provides visibility into cluster health, workload execution, resource utilization, pipeline failures, and GPU consumption across the platform.

**Claude/Codex-assisted engineering workflows for infrastructure and platform automation.** Claude Code and Codex-assisted workflows are explored throughout — for infrastructure generation, Kubernetes manifests, automation scaffolding, debugging workflows, and accelerating operational engineering tasks. Each section documents which parts were AI-assisted, what worked, and what didn't.

## Hardware

| Tier | Hardware | Role |
|---|---|---|
| Cloud | AWS EC2 Spot — g6.xlarge (L4 24GB) | Elastic GPU training, large-batch inference |
| Homelab platform | MINISFORUM MS-A2 — Ryzen 9 9955HX · 16C/32T · 64GB DDR5-5600 (expandable to 96GB/128GB), running **Proxmox VE 8.x** | Hypervisor; one VM (`hml-platform`) runs k3s + MLflow + Airflow + MinIO + Postgres + observability + CPU batch inference |
| Local GPU | MacBook M4 · 32GB unified memory | Apple-Silicon-native training (small LoRA) and interactive inference via MLX |

> The homelab tier is hardware-agnostic. Any similar mini-PC / NUC-class server with comparable CPU and RAM works — Beelink GTR, GMKtec NucBox, Minisforum MS-01, generic NUC-class boxes with ≥32GB RAM. The MS-A2 is just what this lab happens to use.

## Architecture

```mermaid
flowchart LR
    subgraph AWS["AWS · us-east-1"]
        S3[("S3<br/>datasets + artifacts")]
        SPOT["EC2 Spot g6.xlarge<br/>L4 24GB · ~$0.50/hr"]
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
        subgraph PROX["Proxmox VE 8.x"]
            direction TB
            subgraph VM["VM: hml-platform · 12 vCPU · 48GB"]
                K3S["k3s single-node"]
                MINIO[("MinIO<br/>S3 mirror")]
                MLF["MLflow<br/>tracking + registry"]
                AF["Airflow<br/>scheduler + workers"]
                PG[("Postgres")]
                LCPP["llama.cpp<br/>CPU batch inference"]
                OBS["Prometheus · Grafana · Loki"]
            end
        end
    end

    subgraph MAC["MacBook M4 · 32GB · Local GPU"]
        MLX["MLX runtime<br/>interactive inference + small LoRA"]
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

## Anchor workload

**QLoRA fine-tune of `meta-llama/Llama-3.2-3B-Instruct` for structured function-calling.**

- **Train**: AWS Spot g6.xlarge, single L4 — ~$2–4 per run
- **Promote**: adapter mirrored cloud → homelab, registered in MLflow, converted to GGUF
- **Serve**:
  - MacBook M4 / MLX — interactive, ~40 tok/s
  - MS-A2 / llama.cpp — batch, ~6–8 tok/s, no GPU needed
- **Evaluate**: function-call accuracy on held-out set, automated via Airflow

Details and config in [workloads/qlora-finetune/README.md](workloads/qlora-finetune/README.md).

## Repo layout

```
infra/aws/             Terraform: VPC, S3, Spot launch template, IAM
.github/workflows/     CI — builds training image to GHCR on push
infra/homelab/proxmox/ Terraform + cloud-init for the platform VM on Proxmox
infra/homelab/         k3s bootstrap + manifests (MinIO, MLflow, Postgres, Airflow) — runs inside the VM
platform/           Shared Python: MLflow promotion, S3↔MinIO sync, registry helpers
workloads/          ML workloads (qlora-finetune; more later)
serving/            Inference deployments (mac-mlx, homelab-llamacpp)
bench/              Cost + latency benchmarks, $/token comparisons
docs/               Architecture notes, article drafts, diagrams
scripts/            Convenience wrappers
```

## Quickstart

1. **Homelab**: install Proxmox VE on bare metal, then `cd infra/homelab/proxmox/terraform && terraform apply` to provision the platform VM, then SSH in and run `infra/homelab/bootstrap.sh` — installs k3s + Tailscale, deploys MinIO + MLflow + Postgres + Airflow + observability
2. **AWS**: `cd infra/aws && terraform init && terraform apply` — provisions S3, Spot launch template, IAM
   *(The training image lives on GHCR; CI builds it on push, no AWS-side container registry required.)*
3. **Train**: `make -C workloads/qlora-finetune train` — builds + pushes image, kicks off Spot training, logs to MLflow over Tailscale
4. **Promote**: `python platform/promote_model.py --run-id <id>` — mirrors adapter to MinIO, registers model, converts to GGUF
5. **Serve**:
   - Mac: `python serving/mac-mlx/serve.py --model <name>@production`
   - Homelab: `kubectl apply -f serving/homelab-llamacpp/deployment.yaml`
