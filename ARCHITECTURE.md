# Architecture

## Design principles

1. **Cloud is rented muscle, not a home.** Anything that needs to be online 24/7 lives on the homelab. Cloud is reserved for things that hurt without elasticity — primarily GPU training.
2. **One source of truth for models.** MLflow on the homelab is the registry. Cloud training runs log to it; serving environments pull from it. There is no "prod registry vs dev registry."
3. **S3 is the API, not the location.** Both AWS S3 and homelab MinIO speak the S3 API. Code addresses buckets by alias; an rclone sync mirrors what needs mirroring.
4. **Tailscale is the network.** Every node — Spot instance, MS-A2, Mac — joins the same tailnet. No public ingress, no port forwards, no VPN gateway VM. MagicDNS hostnames are stable identifiers.
5. **Promotion is explicit.** A trained adapter doesn't become a "production" model until `promote_model.py` runs and stamps it in the registry. No implicit "latest" promotion.
6. **AI-assisted, not AI-driven.** Claude Code and Codex generate scaffolding, refactor manifests, and write benchmarks; humans own architecture decisions and approve every irreversible change. The repo documents which artifacts were AI-assisted and what the friction points were.

## Hardware constraints that shape the design

### MS-A2 Ryzen 9 9955HX (16C/32T)

The Ryzen 9 9955HX is a workstation-class CPU (16C/32T Zen 5) but the integrated Radeon 610M is two compute units — useless for ML kernels. Future: an OCuLink eGPU would unlock on-prem fine-tuning and a third GPU serving target; the platform is designed not to need it.

### Proxmox VE as the homelab control plane

The MS-A2 runs **Proxmox VE 9.1.1** at the bare metal. All homelab services live inside a single VM (`hml-platform`, 12 vCPU / 48 GB / 500 GB) that Proxmox manages.

**Why a hypervisor for a one-box lab:** snapshot + rollback before risky changes; clean isolation between the platform and any experimental VMs; out-of-band web UI when k3s is broken; and a clean future path for **PCIe passthrough** if an OCuLink eGPU lands — a separate `hml-edge` VM gets the GPU without disturbing `hml-platform`.

**VM provisioning is declarative:** Terraform (`infra/homelab/proxmox/terraform/`) using the `bpg/proxmox` provider clones a cloud-init-enabled Ubuntu 24.04 template, sets resources, and renders a cloud-init user-data file that installs `qemu-guest-agent` and joins Tailscale on first boot. After cloud-init finishes, `infra/homelab/bootstrap.sh` runs *inside* the VM to lay down k3s + MLflow + MinIO + Postgres + Airflow + observability.

**Backups are the recovery story.** Single-node Proxmox is not HA. A nightly `vzdump` job (`vzdump-s3.sh`) snapshots the whole platform VM and ships the `.vma.zst` to the AWS artifacts bucket under `backups/proxmox/<vmid>/<date>/`. Restore is a `qmrestore` away. Proxmox Backup Server would be nicer but needs a second machine — out of scope here.

### MacBook M4

32GB of unified memory on Apple Silicon runs 7–13B models at conversational latency via MLX. For an indie ML setup, this is the most cost-effective interactive inference target available - there is no cloud equivalent at the same $/token for low-volume usage. The M4 GPU also handles small LoRA training (≤ 3B base models) at acceptable speed.

### AWS Spot is cheap but interruptible

L4-class GPUs (g6.xlarge) on Spot run ~$0.40–0.60/hr — 60–70% off on-demand. **Consequence:** training jobs must checkpoint frequently (every N steps to S3) and resume from the latest checkpoint on restart. Long training jobs (>2hr) need spot-fleet diversification across AZs. The Terraform here provisions a launch template, not a long-lived autoscaling group — Airflow kicks off training as a one-shot per run.

## The seams (where the engineering actually lives)

### S3 ↔ MinIO

Datasets and model artifacts need to live on both sides. Approach: rclone `bisync` or `copy` driven by Airflow DAGs on a schedule. Datasets are write-once, mirrored cloud → home. Trained adapters are write-once, mirrored cloud → home after each training run. Eval datasets and reports flow home → cloud only if a cloud job needs them. Both stores carry the same bucket layout (`datasets/`, `runs/`, `models/`) so application code is portable.

### MLflow tracking from cloud

Cloud training jobs log to the MLflow server running in the homelab over Tailscale. Latency on logging calls is single-digit ms over the tailnet — no buffering needed. Artifacts logged via MLflow are written to MinIO (S3 backend, also over tailnet).

**Failure mode to design for:** if Tailscale or the homelab is down during training, logging fails. The training script writes a local JSONL fallback and retries-and-flushes on reconnect. Loss of telemetry must not kill a $4 training run.

### Airflow as the orchestration spine

Airflow runs on the homelab and is the only scheduler. DAGs include:

- **`train_qlora`** — triggered manually or on data change; provisions an EC2 Spot instance from the launch template, waits for the job to write `DONE` to S3, then runs the promotion step
- **`sync_datasets`** — periodic rclone job between S3 and MinIO
- **`run_evals`** — pulls latest candidate model, runs eval set, posts metrics to MLflow, fires a Slack/webhook on regression
- **`backup_homelab`** — MinIO + MLflow Postgres → S3 nightly

Airflow's role is *coordination across boundaries* (cloud ↔ home), which is the bit that gets messy if left to ad-hoc scripts.

### Model promotion (cloud-trained → homelab-served)

1. Training job finishes on EC2; adapter at `s3://hml-artifacts/runs/<id>/adapter/`
2. `promote_model.py --run-id <id>`:
   - Validates the adapter loads cleanly
   - Computes a content hash
   - Copies to `s3://homelab-minio/models/<name>/<hash>/`
   - Optionally converts to GGUF (for llama.cpp on MS-A2) and to MLX format (for Mac)
   - Registers as a new MLflow model version with stage `candidate`
3. Eval DAG promotes `candidate` → `production` on passing the eval gate.
4. Serving deployments reference the registry by name + alias (`@production`, `@candidate`), not by path.

### Secrets

- AWS credentials live in two places: the Mac (developer profile) and the homelab Airflow connection store (for kicking off Spot). The Spot instance itself uses an IAM instance profile — no long-lived keys on the GPU box.
- Hugging Face token, MLflow basic auth, MinIO root password live in `sealed-secrets` on the k3s cluster.
- Nothing sensitive lands in the repo. `.env.example` lists required keys.

## The Claude/Codex angle

This isn't a meta-flourish — AI-assisted engineering is a load-bearing part of how the platform gets built and maintained. The repo treats it as a tool with seams worth documenting, not magic.

**Where it works well:**
- Generating Kubernetes manifests from a one-line description, then auditing the output
- Drafting Terraform modules for AWS resources (with explicit "no destructive ops without confirmation")
- Writing Airflow DAG skeletons and parametrizing them
- Producing the first draft of benchmarking code and Grafana dashboard JSON
- Cross-referencing config drift between cloud and homelab deployments

**Where humans stay in the driver's seat:**
- IAM policies (least-privilege requires understanding the threat model)
- Cost-sensitive Spot configuration (one wrong instance family multiplies the bill)
- Anything that touches the production registry or live serving
- Architectural trade-offs (Airflow vs Argo, MinIO vs Garage, k3s vs k0s)

Each article in the series ends with a "what was AI-assisted, what wasn't, and where it broke" section.

## What this is *not*

- Not a multi-tenant platform. Single user, single tailnet.
- Not HA. The MS-A2 is single-node k3s. If it dies, the platform is down until you fix it. Backups go to S3 nightly.
- Not a Kubeflow / SageMaker replica. Smaller scope, fewer moving parts.
- Not opinionated about ML frameworks. The first workload uses HF Transformers + PEFT, but the platform doesn't care.

## Decision log

- **Proxmox VE over bare-metal Ubuntu**: trades a thin hypervisor layer for snapshot, rollback, isolation, and a clean future path for PCIe passthrough. The overhead on Zen 5 is in the low single digits %, well worth it for the operational ergonomics.
- **One VM over multiple**: a single `hml-platform` VM running all services is easier to back up and reason about than splitting MinIO, MLflow, Airflow into separate VMs. Revisit if scale or blast-radius concerns emerge.
- **MLflow over W&B**: self-hostable, free, owns the registry. W&B is nicer for experiment UX but is a SaaS the article reader may not want to depend on.
- **Airflow over Argo Workflows / Prefect**: most readers already know Airflow's mental model; DAGs are first-class in the article narrative; the homelab can run Airflow comfortably on the MS-A2. Argo would be more k8s-native but adds a learning curve for the audience.
- **MinIO over Garage / SeaweedFS**: most mature S3 emulation, broadest client compatibility. Garage is interesting but younger.
- **k3s over k0s / microk8s**: smallest single-node footprint with the broadest ecosystem.
- **Tailscale over hand-rolled WireGuard**: ACLs, MagicDNS, and oauth-based machine auth save days of setup. Free tier is enough.
- **No Ray**: overkill for single-GPU training and adds a control plane. Revisit if multi-node training enters scope.
- **MLX on Mac, llama.cpp on MS-A2**: each is the fastest runtime on its respective hardware; using one runtime everywhere would leave performance on the table.
