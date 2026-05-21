# CLAUDE.md

Context for Claude Code and other coding agents working in this repo. Read this first, follow it, and update it when a decision changes. Humans: this is also a useful crib sheet.

## What this repo is

A reference implementation of a hybrid ML platform — AWS Spot for elastic GPU training, an MS-A2 homelab (Proxmox VM → k3s) for the always-on platform tier, MacBook M4 (MLX) for local-GPU inference. Built primarily as an article + workshop series, so working code matters more than placeholder code.

See [README.md](README.md) for the overview and [ARCHITECTURE.md](ARCHITECTURE.md) for full design rationale.

## Stack pins (settled — do not re-litigate)

If you think one of these should change, raise it as a question. Do not silently swap.

- **Orchestration**: Airflow. Not Argo Workflows, not Prefect.
- **Container registry**: GHCR. ECR was removed in PR #1; do not re-introduce it.
- **Hypervisor**: Proxmox VE 9.1.1 with the `bpg/proxmox` Terraform provider. Not `Telmate/proxmox` (dormant).
- **Homelab compute**: a single VM (`hml-platform`). Not multiple VMs, not bare metal.
- **Training**: AWS EC2 Spot, `g6.xlarge` (L4 24GB) via launch template, one-shot per run.
- **Inference runtimes**: MLX on Mac (interactive), llama.cpp on MS-A2 CPU (batch). Each native to its hardware.
- **Tracking + registry**: MLflow, self-hosted on the homelab. Single source of truth for both cloud and homelab.
- **Network**: Tailscale tailnet across all three tiers. MagicDNS hostnames are stable identifiers.
- **MS-A2 has no dGPU.** It is a *platform* tier, not training compute. Frame accordingly in code and prose.

## Where things live

```
.github/workflows/             CI — builds training image to GHCR on push
infra/aws/                     Terraform: VPC, S3, Spot launch template, IAM
infra/homelab/proxmox/         Terraform + cloud-init for the platform VM
infra/homelab/                 k3s + service manifests (run inside the VM)
infra/homelab/tailscale/       Tailscale ACL + auth-key notes
platform/                      Shared Python — MLflow client, S3↔MinIO sync, promote_model
workloads/qlora-finetune/      Anchor workload: Llama-3.2-3B QLoRA for function-calling
serving/mac-mlx/               MLX serving on Apple Silicon
serving/homelab-llamacpp/      llama.cpp on k8s (CPU-only)
bench/                         Cost + latency benchmarks; results in bench/results/
docs/diagrams/                 Mermaid sources (rendered in README + ARCHITECTURE)
```

## Common commands

```bash
# Cloud — always plan before applying
cd infra/aws && terraform plan
cd infra/aws && terraform apply

# Homelab VM (run from the Mac / dev box)
cd infra/homelab/proxmox/terraform && terraform apply

# Homelab services (run inside the platform VM, not on the Proxmox host)
sudo infra/homelab/bootstrap.sh
kubectl get pods -A

# Training
make -C workloads/qlora-finetune image       # local build for debugging
make -C workloads/qlora-finetune push        # CI is the canonical pusher; this is for hot-fix iteration
make -C workloads/qlora-finetune train       # kick off a Spot run

# Model lifecycle
hml-promote --run-id <id> --name <model> --alias candidate
python serving/mac-mlx/serve.py --model <name>@production

# Benchmarks
python bench/cost_calculator.py --instance g6.xlarge --hours 1.5
python bench/latency_bench.py --targets http://localhost:8080
```

## Conventions

- **Small focused PRs.** One concern per PR (see #1 GHCR migration, #2 Proxmox, #3 CI disk fix). Do not bundle unrelated changes.
- **Branch off `main`.** Descriptive branch names: `ecr-to-ghcr`, `add-proxmox`, `fix-ci-disk-space`.
- **Commit messages are sentence-case**, not conventional-commits. Body explains *why*, not *what*.
- **Terraform: plan before apply.** Show the diff. Never `apply` blind.
- **MLflow promotion is explicit**: training → `@candidate` → (eval gate) → `@production`. No implicit "latest".
- **Tailscale is the network.** No public ingress, no port forwards.
- **Secrets**: sealed-secrets in k3s, SSM Parameter Store for AWS, `.env` (gitignored) locally. Never in commits, never in `.tfvars`.
- **AI-assisted, not AI-driven.** Generate scaffolding freely; humans approve anything irreversible (IAM, force pushes, registry promotions, destructive operations).

## Anti-patterns — refuse these

- Pushing to `main` directly. Always via PR.
- `terraform apply` without a plan review.
- Re-adding ECR, Argo Workflows, or bare-metal k3s — those were deliberate removals.
- Force-pushing, `git reset --hard` on shared branches, `--no-verify` to skip hooks.
- Committing `.env`, `terraform.tfvars`, or anything matching `*secret*`, `*credentials*`.
- Editing files under `bench/results/` by hand. Those are append-only artifacts of real runs.
- Adding training compute to the homelab. The MS-A2 is platform tier; training is cloud.

## Things still TBD (flag if you touch the area)

- Tailnet hostname is the placeholder `*.tailnet.ts.net` throughout — replace with the real tailnet before publishing.
- `platform/airflow/dags/` is referenced in `airflow-values.yaml` (gitSync) but the DAGs (`train_qlora`, `sync_datasets`, `run_evals`, `backup_homelab`) are not yet written.
- `serving/homelab-cuda/` does not exist; will be added if/when an OCuLink eGPU lands.
- Article drafts under `docs/articles/` were intentionally removed; will return as articles land.
- A self-hosted GitHub Actions runner on the platform VM would sidestep CI disk/RAM limits — worth doing once the VM is stable.

## Deeper docs

- [ARCHITECTURE.md](ARCHITECTURE.md) — full design rationale + decision log
- [infra/aws/README.md](infra/aws/README.md) — AWS slice + GHCR auth notes
- [infra/homelab/proxmox/README.md](infra/homelab/proxmox/README.md) — VM provisioning + backups
- [infra/homelab/README.md](infra/homelab/README.md) — k3s + platform services
- [workloads/qlora-finetune/README.md](workloads/qlora-finetune/README.md) — the ML workload
