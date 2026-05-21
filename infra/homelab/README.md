# Homelab

Single-node k3s inside a Proxmox VM on the MINISFORUM MS-A2. This is the always-on platform tier: orchestration, registry, artifact storage, observability.

## Where this runs

The MS-A2 runs **Proxmox VE 9.1.1** at the bare metal — see [`proxmox/`](proxmox/) for VM provisioning. The `bootstrap.sh` in this directory runs **inside the `hml-platform` VM** (Ubuntu 24.04, 12 vCPU, 48 GB RAM, 500 GB disk), not on the Proxmox host directly.

If you're skipping Proxmox and running k3s on bare-metal Ubuntu, the same bootstrap script still works — Proxmox is the recommended-but-not-required base layer.

## Hardware assumed (the VM)

- 12 vCPU (host-pinned), 48 GB RAM, 500 GB virtio disk
- No GPU (CPU-only inference via `llama.cpp`)
- OS: Ubuntu Server 24.04 LTS, cloud-init-provisioned

## What gets installed

| Component | Role | Namespace |
|---|---|---|
| k3s | Single-node Kubernetes | — |
| Tailscale | Mesh VPN (machine identity, MagicDNS) | host-level |
| sealed-secrets | Encrypted secrets in git | `kube-system` |
| MinIO | S3-compatible object store, mirrors AWS S3 | `platform` |
| Postgres | Backend for MLflow + Airflow | `platform` |
| MLflow | Tracking + model registry | `platform` |
| Airflow | Pipeline scheduler | `platform` |
| llama.cpp server | CPU batch inference | `serving` |
| Prometheus + Grafana + Loki | Observability | `observability` |

## Bootstrap

```bash
# As root or with sudo
./bootstrap.sh
```

The script is idempotent. It:

1. Installs k3s (single-node, no traefik — we'll use ingress-nginx or just port-forward)
2. Installs Tailscale and joins the tailnet (you'll be prompted for an auth URL)
3. Installs sealed-secrets controller
4. Applies the `platform` and `serving` namespaces
5. Deploys MinIO, Postgres, MLflow, Airflow in order
6. Deploys the observability stack via Helm

Total time: ~10–15 min on a fresh MS-A2.

## After bootstrap

Verify everything is up:

```bash
kubectl get pods -A
kubectl get svc -n platform
```

Expose MLflow on the tailnet (Tailscale handles the cert + auth):

```bash
sudo tailscale serve --bg --https=443 \
  --set-path=/ http://localhost:5000
```

Or use Tailscale Funnel sparingly if you want to share read-only MLflow UI.

## Tailscale ACL hint

Restrict the tailnet so the Spot training instances can reach MLflow/MinIO but nothing else on the homelab:

```jsonc
{
  "acls": [
    { "action": "accept", "src": ["tag:training"], "dst": ["tag:platform:5000,9000"] },
    { "action": "accept", "src": ["tag:dev"], "dst": ["tag:platform:*"] }
  ],
  "tagOwners": {
    "tag:platform": ["autogroup:admin"],
    "tag:training": ["autogroup:admin"],
    "tag:dev":      ["autogroup:admin"]
  }
}
```

## Backups

Nightly Airflow DAG `backup_homelab`:
- MinIO bucket → S3 `hml-artifacts-*/backups/minio/<date>/`
- Postgres dump → S3 `hml-artifacts-*/backups/postgres/<date>.sql.gz`

Restoring is documented in `docs/runbooks/restore-homelab.md` (TBD).
