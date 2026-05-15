# The $300/month ML platform: what belongs in the cloud, what belongs under your desk

*Draft. Article 1 of the Hybrid ML Platform series.*

---

## TL;DR

You can run a credible ML platform — experiment tracking, model registry, artifact storage, orchestration, monitoring, and inference — for roughly the cost of a few hours of a managed cloud equivalent each month. The trick is to stop treating "cloud" and "on-prem" as a binary choice. They aren't competitors; they're a complementary pair. Rent muscle from the cloud when you need it. Own everything else.

This article series builds a working reference implementation around three pieces of hardware:

- **AWS EC2 Spot** for elastic GPU training
- **MINISFORUM MS-A2** (Ryzen 9 9955HX, 64 GB DDR5) running k3s for the always-on platform tier
- **MacBook Air M4** (32 GB unified memory) as the local-GPU inference target via MLX

Total burn for a small-team or solo setup: somewhere between $100 and $300 per month, depending on training frequency. Most months it's closer to the low end.

The repo follows along: [github.com/psavyuk/hybrid-ml-platform-lab](https://github.com/psavyuk/hybrid-ml-platform-lab).

---

## The cost math, up front

Imagine running a small ML team's typical month: 10 training runs of a 3B model on a single L4, plus an always-on MLflow + Airflow + MinIO + observability stack, plus interactive inference on the dev laptop.

| Item | Cost per unit | Monthly |
|---|---|---|
| 10× training runs on g6.xlarge Spot, ~1.5 hr each | ~$0.50/hr | ~$8 |
| Homelab capex amortized (MS-A2 + storage + UPS, $1500 over 3 yr) | $0.06/hr | ~$45 |
| Homelab power (90 W average, $0.18/kWh) | $0.016/hr | ~$12 |
| AWS S3 + ECR + Terraform state | flat | ~$3 |
| Egress (adapter pulls + dataset sync) | $0.09/GB | ~$5 |
| **Total** |  | **~$73** |

For comparison: the SageMaker equivalent — managed notebook + model registry + endpoints — costs more than $73 *per week* once you turn anything on.

The savings aren't free. You're spending engineering time setting up k3s, MinIO, MLflow, Airflow, and a Tailscale ACL. The whole point of this series is that you spend that time *once*, and the resulting platform is yours.

---

## What goes where, and why

The split is more constrained than it sounds. Hardware physics forces most of the decision:

**Cloud — GPU training only.** The MS-A2's Ryzen 9 9955HX is a beast for CPU work but has no usable GPU (the integrated Radeon 610M is two compute units). Training a 3B model in any reasonable time requires CUDA-class compute, and you only need it when you're actually training. L4-class GPUs on Spot are $0.40–0.60/hr — cheap enough to be the right answer for elastic GPU.

**Homelab — the platform tier.** Tracking server, model registry, artifact store, orchestrator, and observability all want to be online 24/7 and have negligible compute needs. Running them in the cloud costs $50+/month idle. Running them on a $1500 mini-PC costs about $5/month in electricity. The math is one-sided.

**MacBook M4 — local GPU inference.** 32 GB of unified memory on Apple Silicon runs 7–13B quantized models at conversational speed via MLX. There is literally no cloud equivalent at the same $/token for low-volume usage. The Mac is the *strongest* inference device in the setup and the second-strongest training device.

The fourth thing, the *seams* between these tiers, is where the engineering actually lives.

---

## The seams (this is the article's real content)

Three seams have to work:

### 1. Cloud → homelab artifact sync

Trained adapter lands in AWS S3. It has to get to homelab MinIO. We use boto3-driven copies for individual artifacts (under 1 GB) and rclone for bulk dataset sync, both driven by Airflow DAGs.

### 2. Cross-tier MLflow tracking

The MLflow server runs on the homelab. The Spot training instance on EC2 has to reach it. We do this over Tailscale — every machine joins a tailnet, MagicDNS gives us stable hostnames, and the Spot instance's training script logs to `http://ms-a2.tailnet.ts.net:5000` exactly the same way a local dev script would.

When the homelab is down (it happens), training jobs must degrade gracefully — write to a local JSONL fallback and retry-and-flush on reconnect. Losing telemetry should not kill a $4 training run.

### 3. Model promotion

A run that finishes in the cloud is not yet a "production" model. The `promote_model.py` step:

1. Pulls the adapter from AWS S3
2. Validates it loads cleanly via peft
3. Computes a content hash
4. Mirrors it to MinIO under `models/<name>/<hash>/`
5. Optionally converts to GGUF (for llama.cpp) and MLX format (for Mac)
6. Registers as a new MLflow model version with alias `@candidate`

An eval Airflow DAG then promotes `@candidate` → `@production` if it passes the gate. Serving deployments resolve `@production`; rolling back is a single MLflow alias change.

---

## What's coming in the series

| # | Article | What we build |
|---|---|---|
| 1 | This one | Architecture + cost math |
| 2 | Bootstrapping the homelab | k3s, MinIO, MLflow, Airflow, Tailscale on the MS-A2 |
| 3 | Cloud-side: Spot training that doesn't hurt | Terraform, ECR, Spot launch templates, checkpoint discipline |
| 4 | The promotion seam | S3 ↔ MinIO, MLflow registry, GGUF conversion |
| 5 | Serving on Apple Silicon | MLX vs llama.cpp, quantization, eval parity |
| 6 | Observability + cost dashboards | Grafana, $/token, where the money goes |
| 7 | Claude/Codex in the loop | what AI-assisted infra work actually looks like in practice |

---

## On AI-assisted engineering

This series is also an experiment in how much of a platform like this an engineer + a coding assistant can stand up together. Each article ends with a frank section: what was AI-assisted, what wasn't, where it broke, and where it saved real time. Spoilers for article 7: it's load-bearing for boilerplate and dangerous for IAM.

---

## What this isn't

This isn't a SageMaker replica. It's not multi-tenant. It's not HA. The MS-A2 is a single point of failure and backups go to S3 nightly. If you're standing up an ML platform for a 100-engineer org, you want EKS + Bedrock + a real platform team.

What it *is* is the smallest credible ML platform — a working blueprint for indie ML practitioners, small teams, and engineers who'd rather understand their stack than rent it.

The next article gets the homelab up.

---

*Drafted with Claude Code. Real measurements in `bench/results/` as each tag lands.*
