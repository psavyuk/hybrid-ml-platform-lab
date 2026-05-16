#!/usr/bin/env bash
# Nightly Proxmox VM backup → AWS S3.
# Cron entry on the Proxmox host:
#   0 3 * * * BUCKET=hml-artifacts-<acct> /root/vzdump-s3.sh >> /var/log/vzdump-s3.log 2>&1
set -euo pipefail

VMID=${VMID:-101}
BUCKET=${BUCKET:?artifacts bucket required, e.g. hml-artifacts-123456789012}
DUMPDIR=${DUMPDIR:-/var/tmp/vzdump}
RETAIN_LOCAL=${RETAIN_LOCAL:-3}
DATE=$(date +%Y%m%d)

mkdir -p "$DUMPDIR"

echo "[vzdump-s3] $(date -Iseconds) starting backup of VMID=$VMID"

vzdump "$VMID" \
  --mode snapshot \
  --compress zstd \
  --dumpdir "$DUMPDIR" \
  --quiet 1

FILE=$(ls -1t "$DUMPDIR"/vzdump-qemu-${VMID}-*.vma.zst | head -1)
SIZE=$(du -h "$FILE" | cut -f1)
echo "[vzdump-s3] uploading $FILE ($SIZE) to s3://${BUCKET}/backups/proxmox/${VMID}/${DATE}/"

aws s3 cp "$FILE" "s3://${BUCKET}/backups/proxmox/${VMID}/${DATE}/" --no-progress

# Local retention: keep the N newest dumps
ls -1t "$DUMPDIR"/vzdump-qemu-${VMID}-*.vma.zst \
  | tail -n +$((RETAIN_LOCAL + 1)) \
  | xargs -r rm -f

echo "[vzdump-s3] done"
