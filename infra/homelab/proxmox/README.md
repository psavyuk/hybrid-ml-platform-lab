# Proxmox VE

The MS-A2 runs **Proxmox VE 9.1.1** at the bare metal. Everything else — k3s, MLflow, MinIO, Airflow, observability — runs inside VMs that Proxmox manages.

## Why Proxmox here

- **Snapshot + rollback the entire platform** with one click before risky changes
- **Add throwaway VMs** for upgrade testing without touching the production VM
- **Out-of-band web UI** when k3s breaks
- **Future eGPU passthrough**: when an OCuLink eGPU lands, expose it to a dedicated `hml-edge` VM via PCIe passthrough — no impact on `hml-platform`
- **Backups**: `vzdump` produces a single-file snapshot of the whole VM, easy to ship to S3

## Layout

| Resource | Role | Resources |
|---|---|---|
| Proxmox host | bare metal MS-A2 | 16C/32T · 64GB DDR5 |
| VM `hml-platform` | k3s + MLflow + MinIO + Postgres + Airflow + observability | 12 vCPU · 48GB RAM · 500GB virtio disk |
| VM `hml-edge` *(future)* | eGPU-attached serving target | TBD — provisioned when OCuLink eGPU arrives |

A single platform VM is intentional. Split if you outgrow it.

## Files

| Path | What |
|---|---|
| [`terraform/`](terraform/) | VM provisioning via the `bpg/proxmox` provider |
| [`cloud-init/`](cloud-init/) | first-boot user-data (qemu-guest-agent, Tailscale, hostname) |
| [`vzdump-s3.sh`](vzdump-s3.sh) | nightly backup of platform VM → AWS S3 |

## First-time setup

1. **Install Proxmox VE 9.1.1** on the MS-A2 from the ISO. Defaults are fine for a single-node lab.

2. **Create a cloud-init-enabled Ubuntu 24.04 template.** On the Proxmox host:

   ```bash
   # Download Ubuntu cloud image
   wget https://cloud-images.ubuntu.com/noble/current/noble-server-cloudimg-amd64.img -O /var/lib/vz/template/iso/ubuntu-2404.img

   # Create template VM (id 9000)
   qm create 9000 --memory 2048 --net0 virtio,bridge=vmbr0 --name ubuntu-2404-template
   qm importdisk 9000 /var/lib/vz/template/iso/ubuntu-2404.img local-lvm
   qm set 9000 --scsihw virtio-scsi-pci --scsi0 local-lvm:vm-9000-disk-0
   qm set 9000 --boot c --bootdisk scsi0
   qm set 9000 --ide2 local-lvm:cloudinit
   qm set 9000 --serial0 socket --vga serial0
   qm set 9000 --agent enabled=1
   qm template 9000
   ```

3. **Create a Proxmox API token.** Datacenter → Permissions → API Tokens → Add. Give it permission on `/vms` (PVEVMAdmin role). Export:

   ```bash
   export PROXMOX_VE_ENDPOINT="https://ms-a2.tailnet.ts.net:8006"
   export PROXMOX_VE_API_TOKEN="root@pam!terraform=<uuid-from-proxmox>"
   ```

4. **Create a Tailscale auth key** (reusable, ephemeral, `tag:platform`).

5. **Provision the platform VM:**

   ```bash
   cd terraform
   cp terraform.tfvars.example terraform.tfvars  # fill in tailscale_authkey + ssh_pubkey
   terraform init
   terraform apply
   ```

6. **SSH into the VM and run the existing bootstrap:**

   ```bash
   ssh ubuntu@hml-platform.tailnet.ts.net
   git clone https://github.com/psavyuk/hybrid-ml-platform-lab
   sudo ./hybrid-ml-platform-lab/infra/homelab/bootstrap.sh
   ```

## Backups

Two options, in order of preference:

- **Proxmox Backup Server (PBS)** — best practice. Out of scope here; needs a second machine.
- **Direct vzdump → S3** — `vzdump-s3.sh` runs nightly via cron on the Proxmox host. Uploads to the AWS artifacts bucket under `backups/proxmox/<vmid>/<date>/`.

Install:

```bash
# On the Proxmox host
cp vzdump-s3.sh /root/vzdump-s3.sh
chmod +x /root/vzdump-s3.sh
# AWS CLI for the upload
apt update && apt install -y awscli
# Cron at 03:00 daily
echo "0 3 * * * BUCKET=hml-artifacts-<acct> /root/vzdump-s3.sh >> /var/log/vzdump-s3.log 2>&1" | crontab -
```

Restore is `qmrestore /path/to/vma.zst <vmid>`.

## What this is *not*

- Not HA. Single node, single VM. The whole platform goes away if the MS-A2 dies — nightly S3 backup is the recovery story.
- Not multi-tenant. One platform VM, one user.
- Not a substitute for Proxmox documentation — read [pve-docs](https://pve.proxmox.com/pve-docs/) for the host install and storage decisions.
