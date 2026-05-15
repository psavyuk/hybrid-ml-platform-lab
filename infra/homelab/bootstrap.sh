#!/usr/bin/env bash
# Idempotent homelab bootstrap for the MS-A2 (Ubuntu 24.04 LTS).
# Installs k3s + Tailscale, then deploys MinIO, Postgres, MLflow, Airflow, observability.
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
KUBECONFIG="${KUBECONFIG:-/etc/rancher/k3s/k3s.yaml}"
export KUBECONFIG

log()  { printf "\033[1;34m[bootstrap]\033[0m %s\n" "$*"; }
need() { command -v "$1" >/dev/null 2>&1 || { echo "missing: $1"; exit 1; }; }

# ---------- 1. k3s ----------
if ! command -v k3s >/dev/null 2>&1; then
  log "installing k3s"
  curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="--disable=traefik --write-kubeconfig-mode 644" sh -
else
  log "k3s already installed"
fi

# ---------- 2. Tailscale ----------
if ! command -v tailscale >/dev/null 2>&1; then
  log "installing tailscale"
  curl -fsSL https://tailscale.com/install.sh | sh
fi

if ! sudo tailscale status >/dev/null 2>&1; then
  log "joining tailnet (interactive)"
  sudo tailscale up --ssh --advertise-tags=tag:platform
fi

# ---------- 3. Helm ----------
if ! command -v helm >/dev/null 2>&1; then
  log "installing helm"
  curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
fi

# ---------- 4. Sealed-secrets ----------
log "installing sealed-secrets"
helm repo add sealed-secrets https://bitnami-labs.github.io/sealed-secrets >/dev/null
helm repo update >/dev/null
helm upgrade --install sealed-secrets sealed-secrets/sealed-secrets \
  --namespace kube-system

# ---------- 5. Namespaces ----------
kubectl apply -f "$SCRIPT_DIR/k3s/namespace.yaml"

# ---------- 6. Platform stack ----------
log "deploying MinIO"
kubectl apply -f "$SCRIPT_DIR/k3s/minio.yaml"

log "deploying Postgres"
kubectl apply -f "$SCRIPT_DIR/k3s/postgres.yaml"

log "waiting for Postgres"
kubectl wait --for=condition=ready pod -l app=postgres -n platform --timeout=300s

log "deploying MLflow"
kubectl apply -f "$SCRIPT_DIR/k3s/mlflow.yaml"

# ---------- 7. Airflow (via Helm) ----------
log "deploying Airflow"
helm repo add apache-airflow https://airflow.apache.org >/dev/null
helm repo update >/dev/null
helm upgrade --install airflow apache-airflow/airflow \
  --namespace platform \
  -f "$SCRIPT_DIR/k3s/airflow-values.yaml" \
  --wait --timeout 10m

# ---------- 8. Observability ----------
log "deploying observability stack"
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null
helm repo add grafana https://grafana.github.io/helm-charts >/dev/null
helm repo update >/dev/null

kubectl create namespace observability --dry-run=client -o yaml | kubectl apply -f -

helm upgrade --install kube-prom prometheus-community/kube-prometheus-stack \
  --namespace observability \
  -f "$SCRIPT_DIR/k3s/observability-values.yaml" \
  --wait --timeout 10m

log "done. cluster summary:"
kubectl get pods -A
